"""即时变数: 不暂停程序，透过串口读取全域 / 静态变数.

1. 用 GDB 从项目 ELF 查出运算式的位址、大小、型别 (只支援固定位址的全域 / 静态变数与其成员)
2. 定期送 `CFRD <id> <addr> <len>` 给板子 (cf_telemetry 元件处理)
3. 板子回 `CFRD <id> OK <hex>`，依型别解码后推给 UI
"""

from __future__ import annotations

import re
import struct
import subprocess
import threading
import time

from ..config import config
from ..events import bus
from . import idf_env, project
from .runner import CREATE_NO_WINDOW, decode

MAX_LEN = 256

# ptype 结果 → struct 格式
SCALARS = [
    (r"_Bool|bool", "?"),
    (r"(signed )?char|int8_t", "b"),
    (r"unsigned char|uint8_t", "B"),
    (r"(short|short int|signed short|int16_t)", "h"),
    (r"(unsigned short|short unsigned int|unsigned short int|uint16_t)", "H"),
    (r"(long long|long long int|int64_t)", "q"),
    (r"(unsigned long long|long long unsigned int|uint64_t)", "Q"),
    (r"(unsigned|unsigned int|unsigned long|long unsigned int|uint32_t|size_t)", "I"),
    (r"(int|long|long int|signed int|int32_t)", "i"),
    (r"float", "f"),
    (r"double", "d"),
]


def _fmt_for(base: str) -> str | None:
    base = base.strip()
    if base.endswith("*"):
        return "P"
    if base.startswith("enum"):
        return "i"
    for rx, f in SCALARS:
        if re.fullmatch(rx, base):
            return f
    return None


def _enum_names(body: str) -> dict[int, str]:
    names, nxt = {}, 0
    for item in body.split(","):
        item = item.strip()
        if not item:
            continue
        if "=" in item:
            k, v = item.split("=", 1)
            try:
                nxt = int(v.strip(), 0)
            except ValueError:
                continue
            item = k.strip()
        names[nxt] = item
        nxt += 1
    return names


def parse_type(ptype: str, size: int) -> dict:
    """把 GDB ptype 的结果整理成解码方式."""
    t = re.sub(r"\b(volatile|const|static|register)\s+", "", ptype.strip())
    m = re.fullmatch(r"enum(?:\s+\w+)?\s*\{(.*)\}", t, re.S)
    if m:
        return {"kind": "enum", "fmt": {1: "b", 2: "h"}.get(size, "i"), "count": 1, "type": "enum", "names": _enum_names(m.group(1))}
    m = re.fullmatch(r"(.+?)\s*\[(\d+)\]", t)
    if m:
        base, n = m.group(1), int(m.group(2))
        if re.fullmatch(r"(unsigned |signed )?char|u?int8_t", base.strip()):
            return {"kind": "string", "fmt": None, "count": n, "type": t}
        f = _fmt_for(base)
        return {"kind": "array" if f else "raw", "fmt": f, "count": n, "type": t}
    if "{" in t or t.startswith(("struct", "union")):
        return {"kind": "raw", "fmt": None, "count": 1, "type": t.split("{")[0].strip() or "struct"}
    f = _fmt_for(t)
    return {"kind": "scalar" if f else "raw", "fmt": f, "count": 1, "type": t}


def decode_value(info: dict, data: bytes) -> tuple[str, float | None]:
    """回传 (显示文字, 可画图的数值)."""
    kind, f = info["kind"], info.get("fmt")
    try:
        if kind == "enum":
            v = struct.unpack("<" + f, data[: struct.calcsize(f)])[0]
            return f"{info['names'].get(v, '?')} ({v})", float(v)
        if kind == "string":
            s = data.split(b"\0", 1)[0].decode("utf-8", errors="replace")
            return f'"{s}"', None
        if kind == "scalar":
            ch = "I" if f == "P" else f
            v = struct.unpack("<" + ch, data[: struct.calcsize(ch)])[0]
            if f == "P":
                return f"0x{v:08x}", None
            if f == "?":
                return ("true" if v else "false"), float(bool(v))
            if f in "fd":
                return f"{v:.6g}", float(v)
            return str(v), float(v)
        if kind == "array":
            ch = "I" if f == "P" else f
            sz = struct.calcsize(ch)
            n = min(info["count"], len(data) // sz)
            vals = struct.unpack("<" + ch * n, data[: n * sz])
            shown = ", ".join(f"{v:.4g}" if f in "fd" else (f"0x{v:x}" if f == "P" else ("true" if v else "false") if f == "?" else str(v)) for v in vals[:16])
            more = f", …(+{info['count'] - 16})" if info["count"] > 16 else ""
            return f"[{shown}{more}]", None
    except struct.error:
        pass
    return data.hex(" "), None


def encode_value(info: dict, text: str) -> bytes:
    """把使用者输入的文字依型别编码成要写入的位元组 (失败丢 ValueError)."""
    kind, f, t = info["kind"], info.get("fmt"), text.strip()
    if kind == "enum":
        rev = {v: k for k, v in info["names"].items()}
        n = rev[t] if t in rev else int(t, 0)
        return struct.pack("<" + f, n)
    if kind == "string":
        raw = t.strip('"').encode("utf-8")
        if len(raw) >= info["count"]:
            raise ValueError(f"字串太长 (最多 {info['count'] - 1} bytes)")
        return raw + b"\0"
    if kind != "scalar":
        raise ValueError("只能修改数字、布林、列举与字串；阵列请指定元素，例如 buf[3]")
    if f == "?":
        if t.lower() in ("true", "1", "on", "yes"):
            return b"\x01"
        if t.lower() in ("false", "0", "off", "no"):
            return b"\x00"
        raise ValueError("请输入 true 或 false")
    if f in "fd":
        return struct.pack("<" + f, float(t))
    ch = "I" if f == "P" else f
    try:
        return struct.pack("<" + ch, int(t, 0))
    except struct.error as e:
        raise ValueError(f"数值超出 {info['type']} 的范围") from e


def _gdb_query(gdb: str, elf: str, expr: str, env: dict) -> dict:
    e = expr.replace('"', '\\"')
    cmd = [gdb, "-batch", "-nx", "-ex", f'print/x (unsigned long)&({e})', "-ex", f"print sizeof({e})", "-ex", f"ptype {e}", elf]
    p = subprocess.run(cmd, capture_output=True, timeout=60, env=env, creationflags=CREATE_NO_WINDOW)
    out = decode(p.stdout) + decode(p.stderr)
    addr = re.search(r"\$1 = (0x[0-9a-f]+)", out)
    size = re.search(r"\$2 = (\d+)", out)
    ptype = re.search(r"type = (.+?)(?:\n(?=\S)|\Z)", out, re.S)
    if not addr or not size:
        err = next((ln for ln in out.splitlines() if ln.strip() and not ln.startswith("$")), "无法解析")
        return {"ok": False, "error": err.strip()}
    return {"ok": True, "addr": int(addr.group(1), 16), "size": int(size.group(1)), "ptype": ptype.group(1).strip() if ptype else "?"}


class LiveWatch:
    def __init__(self):
        self.vars: list[dict] = []
        self.period = 0.5
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._seq = 0
        self._lock = threading.Lock()
        self.last_reply = 0.0
        self.last_send = 0.0

    # ------------------------------------------------------------ 变数
    def add(self, name: str, expr: str) -> dict:
        expr = expr.strip()
        if not expr:
            return {"ok": False, "error": "请输入变数名称"}
        d = project.project_dir(name)
        elf = project.elf_path(d)
        if not elf:
            return {"ok": False, "error": "请先编译项目"}
        version = idf_env.active_version()
        if not version:
            return {"ok": False, "error": "尚未安装 ESP-IDF"}
        env = idf_env.export_env(version)
        gdb = idf_env.find_toolchain_bin(project.project_target(d), "gdb", env)
        if not gdb:
            return {"ok": False, "error": "找不到 GDB"}
        q = _gdb_query(gdb, str(elf), expr, env)
        if not q["ok"]:
            msg = q["error"]
            if "No symbol" in msg:
                msg = f"找不到 {expr}。只能看全域或 static 变数 (局部变数请用 JTAG)，也可能被最佳化掉了。"
            return {"ok": False, "error": msg}
        info = parse_type(q["ptype"], q["size"])
        self._seq += 1
        v = {"id": f"v{self._seq}", "expr": expr, "addr": q["addr"], "size": min(q["size"], MAX_LEN), "full_size": q["size"], **info,
             "value": None, "num": None, "hist": [], "error": None, "t": None}
        with self._lock:
            self.vars = [x for x in self.vars if x["expr"] != expr] + [v]
        self._save(name)
        self.ensure_running()
        return {"ok": True, "var": self._pub(v)}

    def remove(self, var_id: str) -> None:
        with self._lock:
            self.vars = [v for v in self.vars if v["id"] != var_id]
        self._save(config.get("active_project"))
        self.emit()

    def _save(self, name: str | None) -> None:
        if name:
            config.set(f"livewatch.{name}", [v["expr"] for v in self.vars])

    def restore(self, name: str) -> dict:
        """切换项目或重新编译后, 重新解析之前的变数清单."""
        exprs = config.get(f"livewatch.{name}", []) or []
        with self._lock:
            self.vars = []
        errors = []
        for e in exprs:
            r = self.add(name, e)
            if not r["ok"]:
                errors.append(f"{e}: {r['error']}")
        self.emit()
        return {"ok": True, "count": len(self.vars), "errors": errors}

    def write(self, var_id: str, text: str) -> dict:
        from .serial_monitor import monitor  # noqa: PLC0415

        v = next((x for x in self.vars if x["id"] == var_id), None)
        if not v:
            return {"ok": False, "error": "变数不存在"}
        if not monitor.ser:
            return {"ok": False, "error": "请先连线监视器"}
        try:
            data = encode_value(v, text)
        except (ValueError, KeyError) as e:
            return {"ok": False, "error": str(e) or "格式错误"}
        if len(data) > 64:
            return {"ok": False, "error": "一次最多写入 64 bytes"}
        monitor.write(f"CFWR {var_id} {v['addr']:x} {data.hex()}", eol="\n")
        return {"ok": True, "sent": data.hex()}

    def on_write_reply(self, line: str) -> None:
        parts = line.strip().split(" ", 2)
        if len(parts) >= 2:
            v = next((x for x in self.vars if x["id"] == parts[0]), None)
            bus.emit("live.written", {"id": parts[0], "expr": v["expr"] if v else "?", "ok": parts[1] == "OK", "error": parts[2] if len(parts) > 2 else None})

    def set_period(self, sec: float) -> None:
        self.period = max(0.1, min(5.0, float(sec)))

    # ------------------------------------------------------------ 轮询
    def ensure_running(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def _loop(self) -> None:
        from .serial_monitor import monitor  # noqa: PLC0415

        while not self._stop.is_set():
            if self.vars and monitor.ser:
                for v in list(self.vars):
                    monitor.write(f"CFRD {v['id']} {v['addr']:x} {v['size']}", eol="\n")
                self.last_send = time.time()
            time.sleep(self.period)
            if self.vars and monitor.ser and self.last_send and self.last_send - self.last_reply > 3 and time.time() - self.last_send < self.period + 1:
                bus.emit("live.status", {"ok": False, "message": "板子没有回应读取指令。请确认项目已加入「系统监控」元件并在 app_main 呼叫 cf_telemetry_start()。"})
            self.emit()

    def on_reply(self, line: str) -> None:
        """处理 'CFRD <id> OK <hex>' / 'CFRD <id> ERR <msg>' (不含 CFRD 前缀)."""
        parts = line.strip().split(" ", 2)
        if len(parts) < 2:
            return
        vid, status = parts[0], parts[1]
        rest = parts[2] if len(parts) > 2 else ""
        v = next((x for x in self.vars if x["id"] == vid), None)
        if not v:
            return
        if self.last_reply < self.last_send - 3:
            bus.emit("live.status", {"ok": True})
        self.last_reply = time.time()
        v["t"] = self.last_reply
        if status != "OK":
            v["error"] = rest or "读取失败"
            return
        try:
            data = bytes.fromhex(rest)
        except ValueError:
            v["error"] = "回覆格式错误"
            return
        v["error"] = None
        v["value"], v["num"] = decode_value(v, data)
        if v["num"] is not None:
            v["hist"].append(v["num"])
            if len(v["hist"]) > 300:
                del v["hist"][:-300]

    def _pub(self, v: dict) -> dict:
        return {k: v.get(k) for k in ("id", "expr", "addr", "size", "full_size", "kind", "type", "count", "value", "error", "t")} | {"hist": v["hist"][-120:]}

    def emit(self) -> None:
        bus.emit("live.values", [self._pub(v) for v in self.vars])

    def list(self) -> list[dict]:
        return [self._pub(v) for v in self.vars]


live = LiveWatch()
