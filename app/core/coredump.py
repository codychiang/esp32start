"""Core dump: 从串口截取 (UART 模式) 或从 Flash 读出, 用 esp-coredump 解析成人看得懂的报告."""

from __future__ import annotations

import time
from pathlib import Path

from .. import paths
from ..config import config
from ..events import bus
from . import idf_env, project
from .runner import Task, TaskFailed, tasks

START = "CORE DUMP START"
END = "CORE DUMP END"
DIR = paths.DATA_DIR / "coredumps"


class CoreCapture:
    """逐行喂入串口输出, 截取 ===== CORE DUMP START ===== 与 END 之间的 base64."""

    def __init__(self):
        self.active = False
        self.lines: list[str] = []

    def feed(self, line: str) -> Path | None:
        if START in line:
            self.active, self.lines = True, []
            bus.emit("coredump.capturing", {})
            return None
        if not self.active:
            return None
        if END in line:
            self.active = False
            data = "\n".join(x.strip() for x in self.lines if x.strip() and not x.startswith(("=", "I (", "E (", "W (")))
            if not data:
                return None
            DIR.mkdir(parents=True, exist_ok=True)
            f = DIR / time.strftime("coredump-%Y%m%d-%H%M%S.b64")
            f.write_text(data + "\n", "ascii", errors="ignore")
            return f
        self.lines.append(line)
        if len(self.lines) > 20000:  # 保护: 异常长的输出
            self.active = False
        return None


def _env_for(name: str):
    version = idf_env.active_version()
    if not version:
        raise TaskFailed("尚未安装 ESP-IDF")
    d = project.project_dir(name)
    elf = project.elf_path(d)
    if not elf:
        raise TaskFailed("找不到项目的 ELF 档，请先编译 (而且要和板子上的程序相同)")
    cmd, env = idf_env.idf_py_cmd(version)
    return d, elf, cmd, env


def _save_report(src: str, text: str) -> Path:
    DIR.mkdir(parents=True, exist_ok=True)
    rep = DIR / (Path(src).stem + "-report.txt")
    rep.write_text(text, "utf-8")
    return rep


def analyze(name: str, b64_file: str) -> dict:
    f = Path(b64_file)
    if not f.exists() or DIR.resolve() not in f.resolve().parents:
        return {"ok": False, "error": "找不到 core dump 档"}

    def job(task: Task):
        d, elf, cmd, env = _env_for(name)
        out: list[str] = []
        task.run([cmd[0], "-m", "esp_coredump", "info_corefile", "-c", str(f), "-t", "b64", str(elf)],
                 cwd=d, env=env, on_line=lambda ln, _t: out.append(ln))
        rep = _save_report(f.name, "\n".join(out))
        bus.emit("coredump.report", {"file": str(f), "report": str(rep), "text": "\n".join(out)})
        return {"report": str(rep)}

    return tasks.start("coredump", "解析 Core dump", job, group="idf")


def read_from_flash(name: str, port: str | None = None) -> dict:
    from .serial_monitor import monitor

    port = port or config.active_board().get("port")
    if not port:
        return {"ok": False, "error": "请先选择串口"}

    def job(task: Task):
        d, _elf, cmd, env = _env_for(name)
        monitor.release(port)
        out: list[str] = []
        task.run(cmd + ["-C", str(d), "-p", port, "coredump-info"], cwd=d, env=env, on_line=lambda ln, _t: out.append(ln))
        rep = _save_report(time.strftime("flash-%Y%m%d-%H%M%S"), "\n".join(out))
        bus.emit("coredump.report", {"file": None, "report": str(rep), "text": "\n".join(out)})
        return {"report": str(rep)}

    return tasks.start("coredump-flash", "从 Flash 读取 Core dump", job, group="serial")


def list_dumps() -> list[dict]:
    if not DIR.exists():
        return []
    out = []
    for f in sorted(DIR.glob("*.b64"), reverse=True):
        rep = DIR / (f.stem + "-report.txt")
        out.append({"name": f.name, "file": str(f), "time": f.stat().st_mtime, "report": str(rep) if rep.exists() else None})
    for rep in sorted(DIR.glob("flash-*-report.txt"), reverse=True):
        out.append({"name": rep.name, "file": None, "time": rep.stat().st_mtime, "report": str(rep)})
    return sorted(out, key=lambda x: x["time"], reverse=True)


def read_report(path: str) -> str:
    p = Path(path)
    if DIR.resolve() not in p.resolve().parents:
        raise ValueError("不允许读取")
    return p.read_text("utf-8", errors="replace")
