"""长时间作业 (Task) 管理: 子进程即时串流、进度、取消、日志落盘、操作历史."""

from __future__ import annotations

import datetime as dt
import json
import locale
import os
import subprocess
import threading
import time
import traceback
import uuid
from pathlib import Path
from typing import Callable, Iterable

import psutil

from .. import paths
from ..events import bus
from . import error_kb

CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0
_FALLBACK_ENC = locale.getpreferredencoding(False) or "mbcs"


class TaskCancelled(Exception):
    pass


class TaskFailed(Exception):
    pass


def decode(b: bytes) -> str:
    try:
        return b.decode("utf-8")
    except UnicodeDecodeError:
        return b.decode(_FALLBACK_ENC, errors="replace")


def split_stream(buf: bytearray) -> Iterable[tuple[bytes, bool]]:
    """把 buffer 中完整的行切出来. 回传 (line, transient); transient 表示以 \\r 结尾 (进度列)."""
    while True:
        i_n = buf.find(b"\n")
        i_r = buf.find(b"\r")
        if i_n < 0 and i_r < 0:
            return
        if i_r >= 0 and (i_n < 0 or i_r < i_n):
            if i_r + 1 < len(buf) and buf[i_r + 1 : i_r + 2] == b"\n":
                line = bytes(buf[:i_r])
                del buf[: i_r + 2]
                yield line, False
            elif i_r + 1 >= len(buf):
                return  # 等下一块资料, 才知道是不是 \r\n
            else:
                line = bytes(buf[:i_r])
                del buf[: i_r + 1]
                yield line, True
        else:
            line = bytes(buf[:i_n])
            del buf[: i_n + 1]
            yield line, False


class Task:
    def __init__(self, manager: "TaskManager", kind: str, title: str, group: str | None):
        self.manager = manager
        self.id = uuid.uuid4().hex[:10]
        self.kind = kind
        self.title = title
        self.group = group
        self.status = "running"
        self.started = time.time()
        self.ended: float | None = None
        self.error: str | None = None
        self.result = None
        self._cancel = threading.Event()
        self._procs: list[subprocess.Popen] = []
        stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        self.log_file = paths.LOG_DIR / f"{stamp}-{kind}-{self.id}.log"
        paths.LOG_DIR.mkdir(parents=True, exist_ok=True)
        self._fh = open(self.log_file, "a", encoding="utf-8")
        self._hints_seen: set[str] = set()
        self.last_lines: list[str] = []

    # ---------- 日志 / 进度 ----------
    def log(self, line: str, level: str = "out", transient: bool = False) -> None:
        if not transient:
            self._fh.write(line + "\n")
            self._fh.flush()
            self.last_lines.append(line)
            if len(self.last_lines) > 400:
                del self.last_lines[:100]
        bus.emit("task.log", {"id": self.id, "line": line, "level": level, "transient": transient})
        hint = error_kb.match(line)
        if hint and hint["id"] not in self._hints_seen:
            self._hints_seen.add(hint["id"])
            bus.emit("task.hint", {"id": self.id, **hint})

    def info(self, msg: str) -> None:
        self.log(msg, "info")

    def progress(self, pct: float | None, text: str | None = None) -> None:
        bus.emit("task.progress", {"id": self.id, "pct": pct, "text": text})

    # ---------- 取消 ----------
    @property
    def cancelled(self) -> bool:
        return self._cancel.is_set()

    def check_cancel(self) -> None:
        if self._cancel.is_set():
            raise TaskCancelled()

    def cancel(self) -> None:
        self._cancel.set()
        for p in list(self._procs):
            kill_tree(p.pid)

    # ---------- 子进程 ----------
    def run(
        self,
        cmd: list[str],
        cwd: str | Path | None = None,
        env: dict | None = None,
        on_line: Callable[[str, bool], None] | None = None,
        check: bool = True,
        echo: bool = True,
    ) -> int:
        self.check_cancel()
        run_env = dict(os.environ if env is None else env)
        run_env.setdefault("PYTHONUNBUFFERED", "1")
        run_env.setdefault("PYTHONIOENCODING", "utf-8")
        run_env.setdefault("PYTHONUTF8", "1")
        if echo:
            self.log("$ " + " ".join(_q(c) for c in cmd), "cmd")
        try:
            p = subprocess.Popen(
                [str(c) for c in cmd],
                cwd=str(cwd) if cwd else None,
                env=run_env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                creationflags=CREATE_NO_WINDOW,
            )
        except FileNotFoundError as e:
            raise TaskFailed(f"找不到程序: {cmd[0]}") from e
        self._procs.append(p)
        buf = bytearray()
        try:
            assert p.stdout is not None
            while True:
                chunk = p.stdout.read1(65536) if hasattr(p.stdout, "read1") else p.stdout.read(4096)
                if not chunk:
                    break
                buf.extend(chunk)
                for raw, transient in split_stream(buf):
                    line = decode(raw)
                    if on_line:
                        on_line(line, transient)
                    if line.strip() or not transient:
                        self.log(line, "out", transient)
            if buf:
                line = decode(bytes(buf))
                if on_line:
                    on_line(line, False)
                self.log(line)
            rc = p.wait()
        finally:
            self._procs.remove(p)
        self.check_cancel()
        if check and rc != 0:
            raise TaskFailed(f"命令失败 (exit {rc}): {Path(str(cmd[0])).name} {' '.join(map(str, cmd[1:3]))}")
        return rc

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "kind": self.kind,
            "title": self.title,
            "status": self.status,
            "started": self.started,
            "ended": self.ended,
            "error": self.error,
            "log_file": str(self.log_file),
        }


def _q(s) -> str:
    s = str(s)
    return f'"{s}"' if " " in s else s


def kill_tree(pid: int) -> None:
    try:
        parent = psutil.Process(pid)
    except psutil.NoSuchProcess:
        return
    for child in parent.children(recursive=True):
        try:
            child.kill()
        except psutil.Error:
            pass
    try:
        parent.kill()
    except psutil.Error:
        pass


class TaskManager:
    def __init__(self):
        self._tasks: dict[str, Task] = {}
        self._lock = threading.Lock()

    def start(self, kind: str, title: str, fn: Callable[[Task], object], group: str | None = None) -> dict:
        with self._lock:
            if group:
                for t in self._tasks.values():
                    if t.group == group and t.status == "running":
                        return {"ok": False, "error": f"已有作业在执行: {t.title}", "task": t.to_dict()}
            task = Task(self, kind, title, group)
            self._tasks[task.id] = task
        bus.emit("task.start", task.to_dict())
        threading.Thread(target=self._run, args=(task, fn), name=f"task-{kind}", daemon=True).start()
        return {"ok": True, "task": task.to_dict()}

    def _run(self, task: Task, fn: Callable[[Task], object]) -> None:
        try:
            task.result = fn(task)
            task.status = "ok"
        except TaskCancelled:
            task.status = "cancelled"
            task.log("⏹ 已取消", "warn")
        except TaskFailed as e:
            task.status = "failed"
            task.error = str(e)
            task.log("✖ " + str(e), "error")
        except Exception as e:  # noqa: BLE001
            task.status = "failed"
            task.error = f"{type(e).__name__}: {e}"
            task.log(traceback.format_exc(), "error")
        finally:
            task.ended = time.time()
            task._fh.close()
            d = task.to_dict()
            d["result"] = task.result if _jsonable(task.result) else None
            bus.emit("task.end", d)
            history_add(task)

    def cancel(self, task_id: str) -> bool:
        t = self._tasks.get(task_id)
        if t and t.status == "running":
            t.cancel()
            return True
        return False

    def get(self, task_id: str) -> Task | None:
        return self._tasks.get(task_id)

    def running(self) -> list[dict]:
        return [t.to_dict() for t in self._tasks.values() if t.status == "running"]

    def cancel_all(self) -> None:
        for t in list(self._tasks.values()):
            if t.status == "running":
                t.cancel()


def _jsonable(x) -> bool:
    try:
        json.dumps(x)
        return True
    except (TypeError, ValueError):
        return False


# ---------------- 操作历史 ----------------
_hist_lock = threading.Lock()


def history_add(task: Task) -> None:
    rec = {
        "id": task.id,
        "kind": task.kind,
        "title": task.title,
        "status": task.status,
        "started": task.started,
        "duration": round((task.ended or time.time()) - task.started, 1),
        "error": task.error,
        "log_file": str(task.log_file),
    }
    with _hist_lock:
        items = history_list()
        items.insert(0, rec)
        del items[300:]
        paths.HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
        paths.HISTORY_FILE.write_text(json.dumps(items, ensure_ascii=False, indent=1), "utf-8")


def history_list() -> list[dict]:
    try:
        return json.loads(paths.HISTORY_FILE.read_text("utf-8"))
    except (OSError, ValueError):
        return []


def rotate_logs(keep: int = 300) -> None:
    files = sorted(paths.LOG_DIR.glob("*.log"), key=lambda p: p.stat().st_mtime, reverse=True)
    for f in files[keep:]:
        try:
            f.unlink()
        except OSError:
            pass


tasks = TaskManager()
