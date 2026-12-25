"""芯片工具箱 (esptool): 晶片资讯、擦除、备份/还原 Flash、烧录现成 .bin."""

from __future__ import annotations

import re
import time
from pathlib import Path

from .. import paths
from ..events import bus
from .runner import Task, TaskFailed, tasks
from .serial_monitor import monitor

PCT = re.compile(r"(\d{1,3}(?:\.\d+)?)\s?%")


def _esptool(task: Task, port: str, args: list[str], before: str = "default-reset") -> list[str]:
    if not port:
        raise TaskFailed("请先选择 COM 口")
    monitor.release(port)
    lines: list[str] = []

    def on_line(line, _t):
        lines.append(line)
        m = PCT.search(line)
        if m and ("Writing" in line or "Reading" in line or "Read " in line or "Erasing" in line):
            task.progress(float(m.group(1)), line.strip()[:90])

    task.run([*paths.module_cmd("esptool"), "--port", port, "--before", before, *args], on_line=on_line)
    return lines


def parse_chip_info(lines: list[str]) -> dict:
    text = "\n".join(lines)
    info: dict = {}
    pats = {
        "chip": r"(?:Chip is|Chip type:)\s*(.+)",
        "features": r"Features:\s*(.+)",
        "crystal": r"Crystal (?:is|frequency:)\s*(.+)",
        "mac": r"MAC:\s*([0-9a-fA-F:]{17})",
        "flash_size": r"Detected flash size:\s*(\S+)",
        "flash_id": r"Device:\s*(\w+)",
        "manufacturer": r"Manufacturer:\s*(\w+)",
        "usb_mode": r"USB mode:\s*(.+)",
    }
    for k, p in pats.items():
        m = re.search(p, text)
        if m:
            info[k] = m.group(1).strip()
    m = re.search(r"Embedded PSRAM (\d+MB)", text) or re.search(r"PSRAM.*?(\d+\s?MB)", info.get("features", ""))
    info["psram"] = m.group(1) if m else ("无" if "features" in info else None)
    m = re.search(r"Embedded Flash (\d+MB)", text)
    if m:
        info["embedded_flash"] = m.group(1)
    return info


def chip_info(port: str) -> dict:
    def job(task: Task):
        lines = _esptool(task, port, ["flash-id"])
        info = parse_chip_info(lines)
        bus.emit("toolbox.chip", info)
        return info

    return tasks.start("chip-info", "读取晶片资讯", job, group="serial")


def erase(port: str) -> dict:
    return tasks.start("erase", "擦除整片 Flash", lambda t: _esptool(t, port, ["erase-flash"]) and None, group="serial")


def backup(port: str, label: str = "flash-backup") -> dict:
    d = paths.ROOT / "backups"
    d.mkdir(exist_ok=True)
    label = re.sub(r"[^\w.-]+", "_", label)[:60] or "flash-backup"
    out = d / time.strftime(f"{label}-%Y%m%d-%H%M%S.bin")

    def job(task: Task):
        _esptool(task, port, ["-b", "921600", "read-flash", "0", "ALL", str(out)])
        task.info(f"✔ 已备份到 {out} ({out.stat().st_size/1e6:.1f} MB)")
        return str(out)

    return tasks.start("backup", "备份整片 Flash", job, group="serial")


def write_bin(port: str, file: str, offset: str = "0x0", erase_all: bool = False) -> dict:
    p = Path(file)
    if not p.exists():
        return {"ok": False, "error": "档案不存在"}
    if not re.fullmatch(r"0x[0-9a-fA-F]+|\d+", offset):
        return {"ok": False, "error": "位址格式不正确 (例如 0x0 或 0x10000)"}

    def job(task: Task):
        args = ["-b", "921600", "write-flash"]
        if erase_all:
            args.append("--erase-all")
        _esptool(task, port, args + [offset, str(p)])
        task.info("✔ 烧录完成")

    return tasks.start("write-bin", f"烧录 {p.name} → {offset}", job, group="serial")


def list_backups() -> list[dict]:
    d = paths.ROOT / "backups"
    if not d.exists():
        return []
    return [{"name": f.name, "path": str(f), "size": f.stat().st_size, "mtime": f.stat().st_mtime} for f in sorted(d.glob("*.bin"), reverse=True)]
