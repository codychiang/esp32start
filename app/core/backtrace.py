"""崩溃回溯解码: 从串口输出中找出 PC 位址, 用 addr2line 对应到 函数 + 文件:行号."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

from .runner import CREATE_NO_WINDOW, decode

ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
XTENSA_BT = re.compile(r"Backtrace:\s*((?:0x[0-9a-fA-F]{8}:0x[0-9a-fA-F]{8}\s*)+)")
PC_PAIR = re.compile(r"0x([0-9a-fA-F]{8}):0x[0-9a-fA-F]{8}")
ABORT_PC = re.compile(r"abort\(\) was called at PC (0x[0-9a-fA-F]{8})")
RISCV_REG = re.compile(r"\b(MEPC|RA)\s*:\s*(0x[0-9a-fA-F]{8})")
GURU = re.compile(r"Guru Meditation Error|abort\(\) was called|Stack canary watchpoint|\*\*\*ERROR\*\*\* A stack overflow|assert failed|panic'ed")
ELF_SHA = re.compile(r"ELF file SHA256:\s*([0-9a-fA-F]+)")


def is_code_addr(a: int) -> bool:
    # Xtensa: 0x40000000-0x42FFFFFF (IROM/IRAM); RISC-V: 0x40000000-0x42FFFFFF 也涵盖
    return 0x40000000 <= a < 0x43000000


def extract_addrs(line: str) -> list[str]:
    line = ANSI.sub("", line)
    out: list[str] = []
    m = ABORT_PC.search(line)
    if m:
        out.append(m.group(1))
    m = XTENSA_BT.search(line)
    if m:
        out += ["0x" + a for a in PC_PAIR.findall(m.group(1))]
    for _reg, a in RISCV_REG.findall(line):
        out.append(a)
    return [a for a in out if is_code_addr(int(a, 16))]


class CrashCollector:
    """逐行喂入串口输出; 当一次崩溃的位址收集完成时回传 (标题, 位址列表)."""

    def __init__(self):
        self.active = False
        self.title = ""
        self.addrs: list[str] = []
        self.lines = 0

    def feed(self, line: str) -> tuple[str, list[str]] | None:
        clean = ANSI.sub("", line).strip()
        if GURU.search(clean) and not self.active:
            self.active, self.title, self.addrs, self.lines = True, clean[:200], [], 0
        if not self.active:
            # 单独出现的 Backtrace (例如 esp_backtrace_print) 也解码
            addrs = extract_addrs(clean)
            if addrs and "Backtrace" in clean:
                return ("Backtrace", addrs)
            return None
        self.lines += 1
        for a in extract_addrs(clean):
            if a not in self.addrs:
                self.addrs.append(a)
        done = (
            ("Backtrace:" in clean and self.addrs)
            or clean.startswith(("ELF file SHA256", "Rebooting", "CPU halted"))
            or self.lines > 60
        )
        if done:
            self.active = False
            if self.addrs:
                return (self.title, self.addrs)
        return None


FRAME_RE = re.compile(r"^(0x[0-9a-fA-F]+):\s*(.+?)\s+at\s+(.+?):(\d+|\?)(?:\s*\(discriminator \d+\))?$")
INLINE_RE = re.compile(r"^\s*\(inlined by\)\s*(.+?)\s+at\s+(.+?):(\d+|\?)")


def decode_addrs(addr2line: str, elf: str | Path, addrs: list[str]) -> list[dict]:
    if not addrs:
        return []
    p = subprocess.run(
        [addr2line, "-pfiaC", "-e", str(elf), *addrs],
        capture_output=True, timeout=20, creationflags=CREATE_NO_WINDOW,
    )
    return parse_addr2line(decode(p.stdout))


def parse_addr2line(text: str) -> list[dict]:
    frames: list[dict] = []
    for line in text.splitlines():
        m = FRAME_RE.match(line.strip())
        if m:
            frames.append(_frame(m.group(1), m.group(2), m.group(3), m.group(4)))
            continue
        m = INLINE_RE.match(line)
        if m and frames:
            fr = _frame(frames[-1]["addr"], m.group(1), m.group(2), m.group(3))
            fr["inlined"] = True
            frames.append(fr)
        elif line.strip().startswith("0x") and ":" in line:
            addr, rest = line.strip().split(":", 1)
            rest = rest.strip()
            frames.append({"addr": addr, "func": "(未知)" if rest.startswith("??") else rest, "file": None, "line": None, "user": False})
    return frames


def _frame(addr, func, file, line) -> dict:
    known = file not in ("??", "")
    f = file.replace("\\", "/") if known else None
    return {
        "addr": addr,
        "func": func if func != "??" else "(未知)",
        "file": f,
        "line": int(line) if line.isdigit() else None,
        # 用户程序 (非 IDF / 工具链内部) 优先显示
        "user": bool(f) and "/esp-idf/" not in f and "/.espressif/" not in f and "/managed_components/" not in f,
    }
