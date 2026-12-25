"""JTAG/GDB 除错: 启动 OpenOCD, 用 GDB/MI 控制 (断点、继续、单步、调用栈、变数)."""

from __future__ import annotations

import os
import re
import subprocess
import threading
import time
from pathlib import Path

from pygdbmi import gdbmiparser

from ..config import config
from ..events import bus
from . import idf_env, project
from .runner import CREATE_NO_WINDOW, decode, kill_tree

BUILTIN_CFG = {
    "esp32s3": "board/esp32s3-builtin.cfg",
    "esp32c3": "board/esp32c3-builtin.cfg",
    "esp32c6": "board/esp32c6-builtin.cfg",
    "esp32h2": "board/esp32h2-builtin.cfg",
    "esp32c5": "board/esp32c5-builtin.cfg",
    "esp32p4": "board/esp32p4-builtin.cfg",
}

INTERFACES = {
    "builtin": "芯片内置 USB-JTAG (S3/C3/C6/H2，只接一条 USB)",
    "esp-prog": "ESP-Prog / FT2232 外接 JTAG",
    "ch347": "WCH CH347 外接 JTAG",
    "bridge": "S2/S3 当除错器 (esp-usb-bridge)",
    "gdbstub": "串口 GDB Stub (不需 JTAG，只用 UART)",
}

GDB_CONTINUE = b"+$c#63"  # 结束 GDB 后让 stub 继续执行 (同 idf monitor)
STOP_PACKET_RE = re.compile(rb"\$([TS][0-9a-fA-F]{2}[^#]*)#([0-9a-fA-F]{2})")


def is_stop_packet(data: bytes) -> bool:
    """data 中是否有 checksum 正确的 GDB stop 回报 ($T05...#xx / $S05#xx)."""
    for m in STOP_PACKET_RE.finditer(data):
        if sum(m.group(1)) & 0xFF == int(m.group(2), 16):
            return True
    return False


def gdb_serial_port(port: str) -> str:
    """Windows 上 COM10 以上要写成 \\\\.\\COM10 给 GDB."""
    up = port.upper()
    if up.startswith("COM") and up[3:].isdigit() and int(up[3:]) >= 10:
        return "\\\\.\\" + up
    return port

# 外接 JTAG 接线 (除错器 → 目标芯片 GPIO)
JTAG_PINS = {
    "esp32": {"TCK": 13, "TMS": 14, "TDI": 12, "TDO": 15},
    "esp32s3": {"TCK": 39, "TMS": 42, "TDI": 41, "TDO": 40},
    "esp32s2": {"TCK": 39, "TMS": 42, "TDI": 40, "TDO": 41},
    "esp32c3": {"TCK": 6, "TMS": 4, "TDI": 5, "TDO": 7},
    "esp32c6": {"TCK": 6, "TMS": 4, "TDI": 5, "TDO": 7},
}

CH347_KHZ = 15000  # CH347 只支持 469/938/1875/3750/7500/15000/30000/60000 kHz，15 MHz 最稳


SAFE_VARS = ["-c", "set ESP_RTOS none", "-c", "set ESP_FLASH_SIZE 0"]
SAFE_KHZ = 5000


def openocd_args(target: str, iface: str, safe: bool = False) -> list[str]:
    """safe=True「稳定模式」: 关 RTOS 感知、关 flash 支持 (只用 2 个硬件断点)、降 JTAG 速度."""
    args = _base_args(target, iface)
    if not safe:
        return args
    return [*SAFE_VARS, *args, "-c", f"adapter speed {SAFE_KHZ if iface != 'ch347' else 3750}"]


def _base_args(target: str, iface: str) -> list[str]:
    if iface == "builtin":
        cfg = BUILTIN_CFG.get(target)
        if not cfg:
            raise ValueError(f"{target} 没有内置 USB-JTAG，请改用 ESP-Prog / CH347 等外接 JTAG")
        return ["-f", cfg]
    if iface == "ch347":
        return ["-c", "adapter driver ch347", "-c", "transport select jtag",
                "-f", f"target/{target}.cfg", "-c", f"adapter speed {CH347_KHZ}"]
    if iface == "bridge":
        return ["-f", f"board/{target}-bridge.cfg"]
    if target == "esp32":
        return ["-f", "board/esp32-wrover-kit-3.3v.cfg"]
    return ["-f", "interface/ftdi/esp_ftdi.cfg", "-f", f"target/{target}.cfg"]


def iface_notes(target: str, iface: str) -> list[str]:
    """外接 JTAG 的接线与注意事项 (给 UI 与日志)."""
    if iface == "builtin":
        return []
    if iface == "gdbstub":
        return [
            "固件需开启「常用设置 → GDB Stub 执行中除错」(CONFIG_ESP_SYSTEM_GDBSTUB_RUNTIME)，并且主控台是 UART0 (USB-Serial-JTAG 主控台不支持执行中中断)。",
            "使用开发板设定的串口与波特率；监视器会暂时关闭。",
            "限制：只有 2 个硬件断点、无法重置、程序当掉或关中断时连不上；暂停期间 Wi-Fi/BLE 可能断线。",
        ]
    notes = []
    pins = JTAG_PINS.get(target)
    if pins:
        notes.append("接线: " + "  ".join(f"{k}→GPIO{v}" for k, v in pins.items()) + "  另接 GND (目标独立供电时不要接 3V3)")
    if target in BUILTIN_CFG:
        notes.append(f"{target} 默认 JTAG 走内置 USB；要用外接 JTAG 脚必须先烧 eFuse (DIS_USB_JTAG 或 STRAP_JTAG_SEL)，"
                     "且无法复原。除非有特殊需求，建议改用「芯片内置 USB-JTAG」。")
    if iface == "ch347":
        notes.append("Windows 需把 CH347 的 JTAG 介面驱动换成 WinUSB (Zadig)；OpenOCD 会自动找 1A86:55DD / 55DE / 55E7。"
                     "CH347F 固件需 ≥ 1.1、CH347T ≥ 5.44。")
    if iface == "bridge":
        notes.append("除错器板子需先烧乐鑫 esp-usb-bridge 固件，电脑上会出现 303A:1002。")
    return notes


class JtagDebugger:
    def __init__(self):
        self.oocd: subprocess.Popen | None = None
        self.gdb: subprocess.Popen | None = None
        self._token = 100
        self._pending: dict[int, dict] = {}
        self._lock = threading.Lock()
        self.state = "idle"  # idle | starting | running | stopped
        self.project: str | None = None
        self.elf: Path | None = None
        self.breakpoints: dict[str, dict] = {}
        self._oocd_ready = threading.Event()
        self.stub_port: str | None = None
        self.watchpoints: dict[str, dict] = {}
        self.stub_baud = 115200

    # ------------------------------------------------------- 启动 / 停止
    def start(self, name: str, iface: str = "builtin", break_at_main: bool = True, safe: bool = False) -> dict:
        self.stop()
        d = project.project_dir(name)
        elf = project.elf_path(d)
        if not elf:
            return {"ok": False, "error": "请先编译项目 (建议在常用设置中把最佳化改为 Debug)"}
        version = idf_env.active_version()
        if not version:
            return {"ok": False, "error": "尚未安装 ESP-IDF"}
        env = idf_env.export_env(version)
        target = project.project_target(d)
        oocd = idf_env.which("openocd", env)
        gdb = idf_env.find_toolchain_bin(target, "gdb", env)
        if not oocd or not gdb:
            return {"ok": False, "error": "找不到 OpenOCD 或 GDB，请到环境诊断修复工具链"}
        if iface == "gdbstub":
            return self._start_gdbstub(name, elf, env, gdb)
        try:
            args = openocd_args(target, iface, safe)
        except ValueError as e:
            return {"ok": False, "error": str(e)}
        self.project, self.elf = name, elf
        self._set_state("starting")
        self._oocd_ready.clear()
        if safe:
            bus.emit("jtag.log", {"src": "openocd", "line": "ℹ 稳定模式: 关闭 FreeRTOS 任务感知、关闭 flash 软件断点 (只剩 2 个硬件断点)、降低 JTAG 速度"})
        for n in iface_notes(target, iface):
            bus.emit("jtag.log", {"src": "openocd", "line": "ℹ " + n})
        cmd = [oocd, *args, "-c", "gdb_port 3333", "-c", "telnet_port 4444", "-c", "tcl_port disabled"]
        bus.emit("jtag.log", {"src": "openocd", "line": "$ " + " ".join(cmd)})
        self.oocd = subprocess.Popen(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, creationflags=CREATE_NO_WINDOW)
        threading.Thread(target=self._oocd_reader, daemon=True).start()
        if not self._oocd_ready.wait(12):
            err = "OpenOCD 没有在 12 秒内就绪。常见原因：JTAG 驱动没装、板子不是 USB-JTAG 口、或另一个 OpenOCD 正在执行。"
            if iface == "ch347":
                err = "OpenOCD 连不上 CH347。请确认：① JTAG 介面驱动已用 Zadig 换成 WinUSB ② 4 条 JTAG 线与 GND 接好 ③ CH347 固件版本够新。详见 OpenOCD 日志。"
            self.stop()
            return {"ok": False, "error": err}

        self.gdb = subprocess.Popen(
            [gdb, "--nx", "--quiet", "--interpreter=mi3", str(elf)],
            env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, creationflags=CREATE_NO_WINDOW,
        )
        threading.Thread(target=self._gdb_reader, daemon=True).start()
        for c in (
            "-gdb-set mi-async on",
            "-gdb-set pagination off",
            "-gdb-set confirm off",
            "-target-select extended-remote :3333",
            "-interpreter-exec console \"monitor reset halt\"",
            "-interpreter-exec console \"maintenance flush register-cache\"",
        ):
            r = self.cmd(c, timeout=20)
            if r.get("message") == "error":
                bus.emit("jtag.log", {"src": "gdb", "line": f"✖ {c}: {r.get('payload')}"})
        for bp in list(self.breakpoints.values()):
            self.cmd(f'-break-insert "{bp["file"]}:{bp["line"]}"')
        if break_at_main:
            self.cmd("-break-insert -t app_main")
        self.cmd("-exec-continue")
        self._set_state("running")
        return {"ok": True}

    def _start_gdbstub(self, name: str, elf: Path, env: dict, gdb: str) -> dict:
        import serial  # noqa: PLC0415

        from .serial_monitor import monitor  # noqa: PLC0415

        b = config.active_board()
        port, baud = b.get("port"), int(b.get("baud") or 115200)
        if not port:
            return {"ok": False, "error": "请先在顶部选择开发板的串口"}
        monitor.release(port)
        self.project, self.elf, self.stub_port, self.stub_baud = name, elf, port, baud
        self._set_state("starting")
        bus.emit("jtag.log", {"src": "gdb", "line": f"ℹ 透过 {port} @ {baud} 送出 Ctrl+C，等待 GDB Stub 回应…"})
        try:
            ser = serial.Serial()
            ser.port, ser.baudrate, ser.timeout = port, baud, 0.2
            ser.dtr = ser.rts = False  # 不要触发自动重置电路
            ser.open()
        except (serial.SerialException, OSError) as e:
            self._set_state("idle")
            return {"ok": False, "error": f"无法开启 {port}：{e}"}
        got = bytearray()
        try:
            ser.reset_input_buffer()
            for _ in range(3):
                ser.write(b"\x03")  # 执行中 stub: Ctrl+C 中断
                time.sleep(0.15)
                ser.write(b"$?#3f")  # 当机 stub (panic): 询问停止原因
                end = time.time() + 1.5
                while time.time() < end:
                    got += ser.read(256)
                    if is_stop_packet(bytes(got)):
                        break
                if is_stop_packet(bytes(got)):
                    break
        finally:
            ser.close()
        if not is_stop_packet(bytes(got)):
            self._set_state("idle")
            return {"ok": False, "error": "板子没有回应 GDB Stub。请确认：① 常用设置已开启「GDB Stub 执行中除错」并重新烧录 ② 主控台是 UART0 ③ 串口与波特率正确 ④ 程序正在执行 (没有当掉)。"}
        bus.emit("jtag.log", {"src": "gdb", "line": "✔ GDB Stub 已暂停程序，启动 GDB…"})
        self.gdb = subprocess.Popen(
            [gdb, "--nx", "--quiet", "--interpreter=mi3", str(elf)],
            env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, creationflags=CREATE_NO_WINDOW,
        )
        threading.Thread(target=self._gdb_reader, daemon=True).start()
        for c in (
            "-gdb-set mi-async on",
            "-gdb-set pagination off",
            "-gdb-set confirm off",
            f'-interpreter-exec console "set serial baud {baud}"',
            "-gdb-set remotetimeout 10",
            '-target-select remote "' + gdb_serial_port(port).replace("\\", "\\\\") + '"',  # MI c-string 需跳脱反斜线
        ):
            r = self.cmd(c, timeout=25)
            if r.get("message") == "error":
                bus.emit("jtag.log", {"src": "gdb", "line": f"✖ {c}: {r.get('payload')}"})
                if c.startswith("-target-select"):
                    self.stop()
                    return {"ok": False, "error": f"GDB 连不上 {port}：{(r.get('payload') or {}).get('msg', '')}"}
        for bp in list(self.breakpoints.values()):
            self.cmd(f'-break-insert "{bp["file"]}:{bp["line"]}"')
        frame = (self.cmd("-stack-info-frame").get("payload") or {}).get("frame") or {}
        self._set_state("stopped", {"reason": "signal-received", "frame": _frame(frame)})
        threading.Thread(target=self._after_stop, args=(frame,), daemon=True).start()
        return {"ok": True, "note": "已暂停在 Ctrl+C 当下的位置，可设断点后按「继续」。"}

    @property
    def is_stub(self) -> bool:
        return bool(getattr(self, "stub_port", None)) and self.oocd is None and self.gdb is not None

    def stop(self) -> None:
        stub_port = getattr(self, "stub_port", None) if self.oocd is None else None
        if self.gdb:
            try:
                self._send("-gdb-exit")
                self.gdb.wait(timeout=2)
            except (OSError, subprocess.TimeoutExpired):
                kill_tree(self.gdb.pid)
        if self.oocd:
            kill_tree(self.oocd.pid)
        self.gdb = self.oocd = None
        self.watchpoints = {}
        if stub_port:
            self._resume_stub(stub_port)
        self.stub_port = None
        if self.state != "idle":
            self._set_state("idle")

    def _resume_stub(self, port: str) -> None:
        """GDB 结束后 stub 仍停着, 送 continue 让程序继续 (同 idf monitor)."""
        import serial  # noqa: PLC0415

        time.sleep(0.3)
        try:
            ser = serial.Serial()
            ser.port, ser.baudrate = port, getattr(self, "stub_baud", 115200)
            ser.dtr = ser.rts = False
            ser.open()
            ser.write(GDB_CONTINUE)
            ser.close()
        except (serial.SerialException, OSError):
            pass

    def _set_state(self, s: str, extra: dict | None = None) -> None:
        self.state = s
        bus.emit("jtag.state", {"state": s, "project": self.project, **(extra or {})})

    # ------------------------------------------------------- OpenOCD
    def _oocd_reader(self) -> None:
        p = self.oocd
        assert p and p.stdout
        for raw in iter(p.stdout.readline, b""):
            line = decode(raw).rstrip()
            bus.emit("jtag.log", {"src": "openocd", "line": line})
            if "Listening on port 3333" in line or "starting gdb server" in line.lower():
                self._oocd_ready.set()
        if self.state != "idle":
            bus.emit("jtag.log", {"src": "openocd", "line": "OpenOCD 已结束"})

    # ------------------------------------------------------- GDB/MI
    def _send(self, s: str) -> None:
        if self.gdb and self.gdb.stdin:
            self.gdb.stdin.write((s + "\n").encode("utf-8"))
            self.gdb.stdin.flush()

    def cmd(self, mi: str, timeout: float = 8) -> dict:
        if not self.gdb:
            return {"message": "error", "payload": {"msg": "GDB 未启动"}}
        with self._lock:
            self._token += 1
            tok = self._token
            slot = {"ev": threading.Event(), "resp": None}
            self._pending[tok] = slot
        self._send(f"{tok}{mi}")
        slot["ev"].wait(timeout)
        self._pending.pop(tok, None)
        return slot["resp"] or {"message": "timeout", "payload": None}

    def _gdb_reader(self) -> None:
        p = self.gdb
        assert p and p.stdout
        for raw in iter(p.stdout.readline, b""):
            line = decode(raw).rstrip("\r\n")
            if not line or line == "(gdb)":
                continue
            try:
                r = gdbmiparser.parse_response(line)
            except Exception:  # noqa: BLE001
                bus.emit("jtag.log", {"src": "gdb", "line": line})
                continue
            t = r.get("type")
            if t == "result" and r.get("token") in self._pending:
                slot = self._pending[r["token"]]
                slot["resp"] = r
                slot["ev"].set()
            elif t in ("console", "target", "log"):
                if r.get("payload"):
                    bus.emit("jtag.log", {"src": "gdb", "line": str(r["payload"]).rstrip()})
            elif t == "notify":
                self._on_notify(r)

    def _on_notify(self, r: dict) -> None:
        msg, payload = r.get("message"), r.get("payload") or {}
        if msg == "running":
            self._set_state("running")
        elif msg == "stopped":
            frame = payload.get("frame") or {}
            reason = payload.get("reason", "")
            extra = {"reason": reason, "frame": _frame(frame)}
            if "watchpoint" in reason:
                wpt = payload.get("wpt") or payload.get("hw-awpt") or payload.get("hw-rwpt") or {}
                val = payload.get("value") or {}
                extra["watch"] = {"expr": wpt.get("exp"), "old": val.get("old"), "new": val.get("new"), "value": val.get("value")}
            elif reason == "watchpoint-scope":
                self.watchpoints.pop(str(payload.get("wpnum")), None)
                bus.emit("jtag.watchpoints", list(self.watchpoints.values()))
            self._set_state("stopped", extra)
            threading.Thread(target=self._after_stop, args=(frame,), daemon=True).start()
        elif msg in ("breakpoint-created", "breakpoint-modified", "breakpoint-deleted"):
            bus.emit("jtag.breakpoints", self.list_breakpoints())

    def _after_stop(self, frame: dict) -> None:
        bus.emit("jtag.stack", self.stack())
        bus.emit("jtag.locals", self.locals())
        f = frame.get("fullname")
        if f:
            bus.emit("jtag.source", {"file": f.replace("\\", "/"), "line": int(frame.get("line", 0) or 0), "text": read_source(f)})

    # ------------------------------------------------------- 控制
    def control(self, action: str) -> dict:
        m = {
            "continue": "-exec-continue",
            "pause": "-exec-interrupt",
            "next": "-exec-next",
            "step": "-exec-step",
            "finish": "-exec-finish",
            "reset": '-interpreter-exec console "monitor reset halt"',
        }
        if action not in m:
            return {"ok": False}
        if action == "reset" and self.is_stub:
            return {"ok": False, "error": "GDB Stub 模式无法重置板子，请按板子上的 RST 后重新开始除错"}
        r = self.cmd(m[action])
        if action == "reset":
            self.cmd('-interpreter-exec console "maintenance flush register-cache"')
            self._after_stop({})
            self._set_state("stopped", {"reason": "reset"})
        return {"ok": r.get("message") != "error", "resp": r.get("payload")}

    def toggle_breakpoint(self, file: str, line: int) -> dict:
        key = f"{file}:{line}"
        if key in self.breakpoints:
            num = self.breakpoints.pop(key).get("number")
            if num and self.gdb:
                self.cmd(f"-break-delete {num}")
            return {"ok": True, "removed": True, "breakpoints": self.list_breakpoints()}
        bp = {"file": file, "line": line, "number": None}
        if self.gdb:
            r = self.cmd(f'-break-insert "{file}:{line}"')
            if r.get("message") == "error":
                return {"ok": False, "error": (r.get("payload") or {}).get("msg")}
            bp["number"] = ((r.get("payload") or {}).get("bkpt") or {}).get("number")
        self.breakpoints[key] = bp
        return {"ok": True, "breakpoints": self.list_breakpoints()}

    def list_breakpoints(self) -> list[dict]:
        return list(self.breakpoints.values())

    def stack(self) -> list[dict]:
        r = self.cmd("-stack-list-frames 0 30")
        frames = ((r.get("payload") or {}).get("stack")) or []
        return [_frame(f.get("frame", f) if isinstance(f, dict) else {}) for f in frames]

    def select_frame(self, level: int) -> dict:
        self.cmd(f"-stack-select-frame {int(level)}")
        return {"locals": self.locals()}

    def locals(self) -> list[dict]:
        r = self.cmd("-stack-list-variables --simple-values")
        vs = ((r.get("payload") or {}).get("variables")) or []
        return [{"name": v.get("name"), "type": v.get("type"), "value": v.get("value", "{…}"), "arg": v.get("arg") == "1"} for v in vs]

    # ------------------------------------------------------- 资料断点 (watchpoint)
    def watch_add(self, expr: str, mode: str = "write") -> dict:
        """mode: write (被写入时停) / read / access. ESP32 只有 2 个硬件 watchpoint."""
        if not self.gdb:
            return {"ok": False, "error": "请先开始除错"}
        if self.state == "running":
            return {"ok": False, "error": "请先暂停程序再设定资料断点"}
        flag = {"write": "", "read": "-r ", "access": "-a "}.get(mode, "")
        safe = expr.replace("\\", "\\\\").replace('"', '\\"')
        r = self.cmd(f'-break-watch {flag}"{safe}"')
        if r.get("message") == "error":
            return {"ok": False, "error": (r.get("payload") or {}).get("msg")}
        p = r.get("payload") or {}
        wp = p.get("wpt") or p.get("hw-rwpt") or p.get("hw-awpt") or {}
        num = str(wp.get("number"))
        self.watchpoints[num] = {"number": num, "expr": expr, "mode": mode}
        bus.emit("jtag.watchpoints", list(self.watchpoints.values()))
        return {"ok": True, "watchpoints": list(self.watchpoints.values())}

    def watch_delete(self, number: str) -> dict:
        if self.gdb and self.state != "running":
            self.cmd(f"-break-delete {number}")
        self.watchpoints.pop(str(number), None)
        bus.emit("jtag.watchpoints", list(self.watchpoints.values()))
        return {"ok": True, "watchpoints": list(self.watchpoints.values())}

    def evaluate(self, expr: str) -> dict:
        safe = expr.replace("\\", "\\\\").replace('"', '\\"')
        r = self.cmd(f'-data-evaluate-expression "{safe}"')
        if r.get("message") == "error":
            return {"ok": False, "error": (r.get("payload") or {}).get("msg")}
        return {"ok": True, "value": (r.get("payload") or {}).get("value")}

    def read_memory(self, addr: int, size: int) -> bytes:
        """透过 GDB 读取目标内存 (执行中会先短暂暂停再继续)."""
        if not self.gdb:
            raise RuntimeError("JTAG 除错没有在执行")
        was_running = self.state == "running"
        if was_running:
            self.cmd("-exec-interrupt", timeout=5)
            time.sleep(0.3)
        try:
            out = bytearray()
            pos = addr
            while pos < addr + size:  # 分段读取, 避免单次太大
                n = min(4096, addr + size - pos)
                r = self.cmd(f"-data-read-memory-bytes 0x{pos:x} {n}", timeout=15)
                if r.get("message") == "error":
                    raise RuntimeError((r.get("payload") or {}).get("msg") or f"无法读取 0x{pos:x}")
                for blk in (r.get("payload") or {}).get("memory", []):
                    out += bytes.fromhex(blk.get("contents", ""))
                pos += n
            return bytes(out)
        finally:
            if was_running:
                self.cmd("-exec-continue")

    def _target_hint(self) -> str:
        name = config.get("active_project")
        if name:
            try:
                return project.project_target(project.project_dir(name))
            except (OSError, ValueError):
                pass
        return config.active_board().get("target", "esp32s3")

    def status(self) -> dict:
        return {"state": self.state, "project": self.project, "breakpoints": self.list_breakpoints(), "watchpoints": list(self.watchpoints.values()), "interfaces": INTERFACES, "notes": {k: iface_notes(self._target_hint(), k) for k in INTERFACES},
                "iface": config.active_board().get("jtag", "builtin")}


def _frame(f: dict) -> dict:
    return {
        "level": int(f.get("level", 0) or 0),
        "func": f.get("func", "??"),
        "file": (f.get("fullname") or f.get("file") or "").replace("\\", "/") or None,
        "line": int(f.get("line", 0) or 0) or None,
        "addr": f.get("addr"),
    }


def read_source(file: str, max_bytes: int = 600_000) -> str | None:
    p = Path(file)
    try:
        if p.suffix.lower() not in (".c", ".h", ".cpp", ".cc", ".hpp", ".s", ".S", ".inc") or p.stat().st_size > max_bytes:
            return None
        return p.read_text("utf-8", errors="replace")
    except OSError:
        return None


def list_sources(name: str) -> list[str]:
    d = project.project_dir(name)
    out = []
    for root, dirs, files in os.walk(d):
        dirs[:] = [x for x in dirs if x not in ("build", "managed_components", ".vscode", ".git")]
        for f in files:
            if f.endswith((".c", ".cpp", ".h")):
                out.append(str(Path(root, f)).replace("\\", "/"))
    return sorted(out)


debugger = JtagDebugger()
