"""串口监视器: 读写、DTR/RTS 重置、自动重连、崩溃回溯解码、错误提示、音频封包分流."""

from __future__ import annotations

import hashlib
import json
import re
import threading
import time
from pathlib import Path

import serial

from .. import paths
from ..config import config
from ..events import bus
from . import backtrace, coredump, error_kb, idf_env, project
from .audio import AudioStream
from .health import health

IP_RE = re.compile(r"CHIPFORGE_IP=(\d+\.\d+\.\d+\.\d+)")
OTA_VER_RE = re.compile(r"CHIPFORGE_FW=([\w\.\-]+)")


class SerialMonitor:
    def __init__(self):
        self.ser: serial.Serial | None = None
        self.port: str | None = None
        self.baud = 115200
        self.project: str | None = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._user_closed = True
        self._lock = threading.Lock()
        self._linebuf = ""
        self._crash = backtrace.CrashCollector()
        self._core = coredump.CoreCapture()
        self._hints_seen: dict[str, float] = {}
        self.audio = AudioStream()
        self._log_fh = None
        self.bytes_in = 0
        self._tm_hold = ""
        self._tm_shown = False
        self.last_telemetry: dict | None = None

    # ------------------------------------------------ 状态
    def status(self) -> dict:
        return {
            "open": bool(self.ser and self.ser.is_open),
            "port": self.port,
            "baud": self.baud,
            "project": self.project,
            "bytes_in": self.bytes_in,
            "audio": self.audio.enabled,
            "logging": self._log_fh is not None,
        }

    def _emit_status(self, state: str, msg: str = "") -> None:
        bus.emit("monitor.status", {**self.status(), "state": state, "message": msg})

    # ------------------------------------------------ 开关
    def open(self, port: str, baud: int | None = None, project_name: str | None = None) -> dict:
        self.close()
        self.port = port
        self.baud = int(baud or config.get("monitor.baud", 115200))
        self.project = project_name or config.get("active_project")
        self._user_closed = False
        self._stop.clear()
        self._crash = backtrace.CrashCollector()
        self.audio.reset()
        try:
            self._connect()
        except serial.SerialException as e:
            self._user_closed = True
            hint = error_kb.match(f"could not open port {port}: {e}")
            return {"ok": False, "error": str(e), "hint": hint}
        self._thread = threading.Thread(target=self._reader, name="serial-reader", daemon=True)
        self._thread.start()
        self._emit_status("open")
        self._check_elf_later = True
        return {"ok": True, **self.status()}

    def _connect(self) -> None:
        s = serial.Serial()
        s.port = self.port
        s.baudrate = self.baud
        s.timeout = 0.05
        # 打开时不要让 DTR/RTS 把板子拉进下载模式
        s.dtr = False
        s.rts = False
        s.open()
        self.ser = s

    def close(self) -> None:
        self._user_closed = True
        self._stop.set()
        t = self._thread
        if t and t.is_alive() and t is not threading.current_thread():
            t.join(timeout=1.5)
        with self._lock:
            if self.ser:
                try:
                    self.ser.close()
                except serial.SerialException:
                    pass
            self.ser = None
        self._thread = None
        self.audio.stop_record()
        if self.port:
            self._emit_status("closed")

    def release(self, port: str) -> bool:
        """烧录前释放串口. 回传原本是否开启 (之后可自动重开)."""
        if self.ser and self.port and self.port.upper() == port.upper():
            self.close()
            return True
        return False

    # ------------------------------------------------ 读取执行绪
    def _reader(self) -> None:
        buf = bytearray()
        while not self._stop.is_set():
            try:
                with self._lock:
                    s = self.ser
                if s is None:
                    raise serial.SerialException("closed")
                n = s.in_waiting
                data = s.read(n or 1)
            except (serial.SerialException, OSError, TypeError) as e:
                if self._user_closed or self._stop.is_set():
                    break
                self._emit_status("reconnecting", f"连线中断：{e}，正在重新连线…")
                if not self._reconnect():
                    self._emit_status("closed", "无法重新连线，请检查开发板。")
                    break
                self._emit_status("open", "已重新连线")
                continue
            if not data:
                continue
            self.bytes_in += len(data)
            buf.extend(data)
            text_bytes = self.audio.split(buf)  # 取出音频封包, 剩下文字
            if text_bytes:
                raw_text = text_bytes.decode("utf-8", errors="replace")
                text = self._filter_telemetry(raw_text)  # CFTM 遥测行不显示, 改送仪表板
                if text:
                    bus.emit("monitor.data", text)
                if self._log_fh:
                    self._log_fh.write(raw_text)
                self._scan(text)
                if b"$T" in text_bytes or b"$S" in text_bytes or self._stub_tail:
                    self._check_stub(text_bytes)

    _stub_tail = b""

    def _check_stub(self, data: bytes) -> None:
        """侦测 GDB Stub 停止回报 ($T..#xx)，可能被切在两次读取之间."""
        from .jtag_debug import is_stop_packet  # noqa: PLC0415

        buf = self._stub_tail + data
        self._stub_tail = buf[-16:] if b"$" in buf[-16:] else b""
        if is_stop_packet(buf):
            self._stub_tail = b""
            bus.emit("monitor.gdbstub", {"port": self.port})

    # ------------------------------------------------ 遥测 (cf_telemetry 元件)
    def _filter_telemetry(self, text: str) -> str:
        out: list[str] = []
        buf = self._tm_hold + text
        self._tm_hold = ""
        while buf:
            nl = buf.find("\n")
            seg, buf = (buf, "") if nl < 0 else (buf[: nl + 1], buf[nl + 1 :])
            complete = seg.endswith("\n")
            if self._tm_shown:  # 这一行已开始显示, 剩下的照常显示
                out.append(seg)
                self._tm_shown = not complete
            elif seg.startswith(("CFTM ", "CFFS ", "CFRD ", "CFWR ")):
                if complete:
                    if seg.startswith("CFTM "):
                        self._telemetry(seg[5:].strip())
                    elif seg.startswith("CFRD "):
                        from .livewatch import live

                        live.on_reply(seg[5:])
                    elif seg.startswith("CFWR "):
                        from .livewatch import live

                        live.on_write_reply(seg[5:])
                    else:
                        from .fileshell import shell

                        shell.handle_line(seg[5:].strip())
                elif len(seg) < 64000:
                    self._tm_hold = seg  # 等这一行收完整
            elif not complete and any(p[: len(seg)] == seg for p in ("CFTM ", "CFFS ", "CFRD ", "CFWR ")):
                self._tm_hold = seg  # 可能是 CFTM / CFFS 的开头, 先保留
            else:
                out.append(seg)
                self._tm_shown = not complete
        return "".join(out)

    def _telemetry(self, raw: str) -> None:
        try:
            data = json.loads(raw)
        except ValueError:
            return
        data["t"] = time.time()
        self.last_telemetry = data
        health.telemetry(data)
        bus.emit("telemetry", data)

    def _reconnect(self) -> bool:
        with self._lock:
            try:
                if self.ser:
                    self.ser.close()
            except serial.SerialException:
                pass
            self.ser = None
        deadline = time.time() + 30
        while time.time() < deadline and not self._stop.is_set():
            try:
                with self._lock:
                    self._connect()
                return True
            except serial.SerialException:
                time.sleep(0.5)
        return False

    # ------------------------------------------------ 行分析
    def _scan(self, text: str) -> None:
        self._linebuf += text
        lines = self._linebuf.split("\n")
        self._linebuf = lines.pop()
        if len(self._linebuf) > 4000:
            self._linebuf = ""
        for raw in lines:
            line = raw.rstrip("\r")
            try:
                health.feed(line)
            except Exception:  # noqa: BLE001 - 分析失败不能影响监视器
                pass
            if config.get("monitor.decode_backtrace", True):
                res = self._crash.feed(line)
                if res:
                    threading.Thread(target=self._decode, args=res, daemon=True).start()
            dump = self._core.feed(line)
            if dump:
                bus.emit("coredump.captured", {"file": str(dump)})
                name = self.project or config.get("active_project")
                if name:
                    coredump.analyze(name, str(dump))
            hint = error_kb.match(line)
            if hint:
                last = self._hints_seen.get(hint["id"], 0)
                if time.time() - last > 10:
                    self._hints_seen[hint["id"]] = time.time()
                    bus.emit("monitor.hint", hint)
            m = IP_RE.search(line)
            if m:
                config.set("ota.host", m.group(1))
                bus.emit("ota.device", {"host": m.group(1)})
            m = backtrace.ELF_SHA.search(backtrace.ANSI.sub("", line))
            if m:
                self._check_elf(m.group(1))

    def _project_elf(self) -> tuple[Path | None, str]:
        name = self.project or config.get("active_project")
        if not name:
            return None, config.active_board().get("target", "esp32s3")
        try:
            d = project.project_dir(name)
        except ValueError:
            return None, "esp32s3"
        return project.elf_path(d), project.project_target(d)

    def _check_elf(self, board_sha: str) -> None:
        elf, _ = self._project_elf()
        if not elf:
            return
        h = hashlib.sha256(elf.read_bytes()).hexdigest()
        match = h.startswith(board_sha.lower())
        bus.emit("monitor.elf", {"match": match, "board": board_sha, "local": h[: len(board_sha)], "elf": str(elf)})

    def _decode(self, title: str, addrs: list[str]) -> None:
        elf, target = self._project_elf()
        payload = {"title": title, "addrs": addrs, "frames": [], "elf": str(elf) if elf else None, "error": None}
        version = idf_env.active_version()
        try:
            if not elf:
                raise RuntimeError("找不到项目 ELF 档 (请先编译当前项目)")
            if not version:
                raise RuntimeError("尚未安装 ESP-IDF")
            env = idf_env.export_env(version)
            a2l = idf_env.find_toolchain_bin(target, "addr2line", env)
            if not a2l:
                raise RuntimeError(f"找不到 {idf_env.toolchain_prefix(target)}-addr2line")
            payload["frames"] = backtrace.decode_addrs(a2l, elf, addrs)
        except Exception as e:  # noqa: BLE001
            payload["error"] = str(e)
        bus.emit("monitor.crash", payload)

    # ------------------------------------------------ 写入 / 控制
    def write(self, text: str, eol: str = "\r\n") -> bool:
        with self._lock:
            if not self.ser:
                return False
            self.ser.write((text + eol).encode("utf-8"))
        return True

    def write_raw(self, data: bytes) -> None:
        with self._lock:
            if self.ser:
                self.ser.write(data)

    def reset(self, bootloader: bool = False) -> bool:
        """EN 重置 (RTS) ; bootloader=True 时同时拉低 IO0 (DTR) 进入下载模式."""
        with self._lock:
            s = self.ser
            if not s:
                return False
            s.dtr = False
            s.rts = True  # EN = LOW
            if bootloader:
                s.dtr = True  # IO0 = LOW
            time.sleep(0.12)
            s.rts = False  # EN = HIGH
            time.sleep(0.05)
            s.dtr = False
        self._crash = backtrace.CrashCollector()
        return True

    def set_logging(self, on: bool) -> str | None:
        if on and not self._log_fh:
            d = paths.LOG_DIR / "serial"
            d.mkdir(parents=True, exist_ok=True)
            f = d / time.strftime(f"{(self.port or 'COM').replace(':', '')}-%Y%m%d-%H%M%S.txt")
            self._log_fh = open(f, "w", encoding="utf-8")
            return str(f)
        if not on and self._log_fh:
            name = self._log_fh.name
            self._log_fh.close()
            self._log_fh = None
            return name
        return None


monitor = SerialMonitor()
