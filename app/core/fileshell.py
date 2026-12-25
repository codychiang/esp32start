"""档案管理 (电脑端): 透过串口与韧体的 cf_fileshell 元件沟通 (CFFS 协定).

送出: CFFS <id> <指令> [参数…]       参数以 URL 编码 (空白 → %20)
收到: CFFS <id> OK <json> | CFFS <id> ERR <讯息>   (由 serial_monitor 转交 handle_line)
"""

from __future__ import annotations

import base64
import itertools
import json
import threading
import time
import urllib.parse
from pathlib import Path
from typing import Callable

from .runner import Task, TaskFailed, tasks

CHUNK = 1024  # 每次上传/下载的原始资料大小 (base64 后约 1.4 KB 一行)
TIMEOUT = 6.0


class FileShellError(Exception):
    pass


class FileShell:
    def __init__(self, write_line: Callable[[str], bool] | None = None):
        self._write = write_line
        self._ids = itertools.count(1)
        self._wait: dict[str, dict] = {}
        self._lock = threading.Lock()

    def _writer(self) -> Callable[[str], bool]:
        if self._write:
            return self._write
        from .serial_monitor import monitor

        return lambda s: monitor.write(s, "\n")

    # ---------------- 协定
    def handle_line(self, rest: str) -> None:
        """rest = '<id> OK {...}' 或 '<id> ERR msg'."""
        parts = rest.split(" ", 2)
        if len(parts) < 2:
            return
        rid, status = parts[0], parts[1]
        payload = parts[2] if len(parts) > 2 else ""
        slot = self._wait.get(rid)
        if not slot:
            return
        if status == "OK":
            try:
                slot["resp"] = json.loads(payload or "{}")
            except ValueError:
                slot["error"] = "回应格式错误"
        else:
            slot["error"] = payload or "失败"
        slot["ev"].set()

    def request(self, cmd: str, *args, timeout: float = TIMEOUT) -> dict:
        rid = str(next(self._ids))
        slot = {"ev": threading.Event(), "resp": None, "error": None}
        with self._lock:
            self._wait[rid] = slot
        enc = [urllib.parse.quote(str(a), safe="/._-") if i < 2 and cmd in ("ls", "stat", "get", "put", "rm", "mv") else str(a) for i, a in enumerate(args)]
        line = " ".join(["CFFS", rid, cmd, *enc])
        try:
            if not self._writer()(line):
                raise FileShellError("串口监视器没有连线。请先连线 (板子需执行含「档案管理服务」元件的程序)")
            if not slot["ev"].wait(timeout):
                raise FileShellError("板子没有回应。请确认程序有呼叫 cf_fileshell_start()，且监视器的串口就是板子的主控台")
            if slot["error"]:
                raise FileShellError(slot["error"])
            return slot["resp"] or {}
        finally:
            self._wait.pop(rid, None)

    # ---------------- 操作
    def info(self) -> dict:
        return self.request("info")

    def ls(self, path: str = "") -> list[dict]:
        r = self.request("ls", path or "/")
        return sorted(r.get("entries", []), key=lambda e: (not e.get("dir"), e["name"].lower()))

    def read(self, path: str, limit: int | None = None, progress: Callable[[int, int], None] | None = None) -> bytes:
        out = bytearray()
        size = None
        while True:
            r = self.request("get", path, len(out), CHUNK, timeout=TIMEOUT * 2)
            size = r.get("size", 0)
            out += base64.b64decode(r.get("data", ""))
            if progress:
                progress(len(out), size)
            if r.get("eof") or not r.get("n") or (limit and len(out) >= limit):
                break
        return bytes(out[:limit] if limit else out)

    def write(self, path: str, data: bytes, progress: Callable[[int, int], None] | None = None) -> None:
        if not data:
            self.request("put", path, 0, "")
        for off in range(0, len(data), CHUNK):
            chunk = data[off : off + CHUNK]
            self.request("put", path, off, base64.b64encode(chunk).decode(), timeout=TIMEOUT * 2)
            if progress:
                progress(off + len(chunk), len(data))

    def rm(self, path: str) -> None:
        self.request("rm", path)

    def mv(self, a: str, b: str) -> None:
        self.request("mv", a, b)


shell = FileShell()


# ---------------- 给 API 用的作业 (有进度条)
def _speed(n: int, t0: float) -> str:
    return f"{n / 1024 / max(time.time() - t0, 0.01):.1f} KB/s"


def download(remote: str, local_dir: str | None = None) -> dict:
    from .. import paths

    def job(task: Task):
        d = Path(local_dir) if local_dir else paths.ROOT / "exports" / "device-files"
        d.mkdir(parents=True, exist_ok=True)
        t0 = time.time()
        try:
            data = shell.read(remote, progress=lambda n, s: task.progress(n * 100 / max(s, 1), f"下载 {n:,}/{s:,} bytes · {_speed(n, t0)}"))
        except FileShellError as e:
            raise TaskFailed(str(e)) from e
        f = d / Path(remote).name
        f.write_bytes(data)
        task.info(f"✔ 已下载 {len(data):,} bytes → {f}")
        return {"file": str(f), "size": len(data)}

    return tasks.start("fs-get", f"下载 {remote}", job, group="fileshell")


def upload(local: str, remote_dir: str) -> dict:
    src = Path(local)
    if not src.is_file():
        return {"ok": False, "error": "档案不存在"}

    def job(task: Task):
        data = src.read_bytes()
        remote = remote_dir.rstrip("/") + "/" + src.name
        t0 = time.time()
        try:
            shell.write(remote, data, progress=lambda n, s: task.progress(n * 100 / max(s, 1), f"上传 {n:,}/{s:,} bytes · {_speed(n, t0)}"))
        except FileShellError as e:
            raise TaskFailed(str(e)) from e
        task.info(f"✔ 已上传 {len(data):,} bytes → {remote}")
        return {"remote": remote, "size": len(data)}

    return tasks.start("fs-put", f"上传 {src.name}", job, group="fileshell")


def preview(remote: str) -> dict:
    data = shell.read(remote, limit=32 * 1024)
    try:
        return {"text": data.decode("utf-8"), "binary": False, "truncated": len(data) >= 32 * 1024}
    except UnicodeDecodeError:
        return {"b64": base64.b64encode(data).decode(), "binary": True, "truncated": len(data) >= 32 * 1024}
