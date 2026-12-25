"""设备检视器: 直接从开发板读取分区表、Flash、内存、NVS、eFuse、暂存器.

全部透过 esptool / espefuse (下载模式, 会重置板子), 或在 JTAG 除错执行中时透过 GDB 读取即时内存.
写入类操作 (还原分区、擦除分区) 只在使用者确认后执行; eFuse 只读, 绝不烧写.
"""

from __future__ import annotations

import base64
import json
import re
import struct
import time
from pathlib import Path

from .. import paths
from ..config import config
from . import idf_env
from .runner import Task, TaskFailed, tasks
from .serial_monitor import monitor

WORK = paths.DATA_DIR / "device"
MAX_VIEW = 256 * 1024  # 十六进位检视一次最多读取的大小
PCT = re.compile(r"(\d{1,3}(?:\.\d+)?)\s?%")

TYPES = {0: "app", 1: "data"}
APP_SUB = {0x00: "factory", 0x20: "test", **{0x10 + i: f"ota_{i}" for i in range(16)}}
DATA_SUB = {0x00: "ota", 0x01: "phy", 0x02: "nvs", 0x03: "coredump", 0x04: "nvs_keys", 0x05: "efuse", 0x06: "undefined",
            0x80: "esphttpd", 0x81: "fat", 0x82: "spiffs", 0x83: "littlefs"}

# GPIO 暂存器区块 (位址偏移在各芯片相同)
GPIO_BASE = {"esp32": 0x3FF44000, "esp32s2": 0x3F404000, "esp32s3": 0x60004000, "esp32c3": 0x60004000, "esp32c6": 0x60091000, "esp32h2": 0x60091000}
GPIO_REGS = [
    ("GPIO_OUT_REG", 0x04, "输出电位 GPIO0~31 (1=高)"),
    ("GPIO_OUT1_REG", 0x10, "输出电位 GPIO32~"),
    ("GPIO_ENABLE_REG", 0x20, "输出致能 GPIO0~31 (1=输出)"),
    ("GPIO_ENABLE1_REG", 0x2C, "输出致能 GPIO32~"),
    ("GPIO_STRAP_REG", 0x38, "开机脚位锁存值 (开机模式、Flash 电压…)"),
    ("GPIO_IN_REG", 0x3C, "输入电位 GPIO0~31"),
    ("GPIO_IN1_REG", 0x40, "输入电位 GPIO32~"),
]
SINGLE_BANK = {"esp32c3", "esp32c6", "esp32h2"}  # 只有 GPIO0~31, 没有 *1_REG


def _port(port: str | None) -> str:
    p = port or config.active_board().get("port")
    if not p:
        raise TaskFailed("请先在顶部选择开发板串口")
    return p


def _esptool(task: Task, port: str, args: list[str], label: str = "") -> list[str]:
    monitor.release(port)
    lines: list[str] = []

    def on_line(line, _t):
        lines.append(line)
        m = PCT.search(line)
        if m and any(w in line for w in ("Read", "Writ", "Eras", "Dump")):
            task.progress(float(m.group(1)), f"{label} {m.group(1)}%")

    task.run([*paths.module_cmd("esptool"), "--port", port, *args], on_line=on_line)
    return lines


def _new_file(name: str) -> Path:
    WORK.mkdir(parents=True, exist_ok=True)
    return WORK / f"{time.strftime('%Y%m%d-%H%M%S')}-{name}"


# ---------------------------------------------------------------- 分区表
def parse_partition_table(data: bytes) -> list[dict]:
    out = []
    for i in range(0, len(data) - 31, 32):
        e = data[i : i + 32]
        if e[:2] == b"\xeb\xeb" or e[:2] == b"\xff\xff":
            break  # MD5 或结尾
        if e[:2] != b"\xaa\x50":
            continue
        typ, sub, off, size = struct.unpack_from("<BBII", e, 2)
        label = e[12:28].split(b"\x00", 1)[0].decode("ascii", "replace")
        flags = struct.unpack_from("<I", e, 28)[0]
        out.append({
            "label": label, "type": TYPES.get(typ, hex(typ)), "type_id": typ,
            "subtype": (APP_SUB if typ == 0 else DATA_SUB).get(sub, hex(sub)), "subtype_id": sub,
            "offset": off, "size": size, "encrypted": bool(flags & 1), "readonly": bool(flags & 2),
        })
    return out


def read_partitions(port: str | None = None) -> dict:
    def job(task: Task):
        p = _port(port)
        f = _new_file("partition-table.bin")
        lines = _esptool(task, p, ["read-flash", "0x8000", "0xC00", str(f)], "读取分区表")
        parts = parse_partition_table(f.read_bytes())
        if not parts:
            raise TaskFailed("板子上没有有效的分区表 (可能尚未烧录程序，或 Flash 已被擦除)")
        flash = next((m.group(1) for ln in lines for m in [re.search(r"Detected flash size:\s*(\S+)", ln)] if m), None)
        return {"partitions": parts, "flash_size": flash}

    return tasks.start("dev-parts", "读取板子的分区表", job, group="serial")


# ---------------------------------------------------------------- Flash / 内存 读取
def _check_range(addr: int, size: int) -> None:
    if addr < 0 or size <= 0:
        raise TaskFailed("位址或长度不正确")
    if size > 64 * 1024 * 1024:
        raise TaskFailed("长度太大")


def read_flash(addr: int, size: int, port: str | None = None, view: bool = True) -> dict:
    def job(task: Task):
        _check_range(addr, size)
        p = _port(port)
        f = _new_file(f"flash-0x{addr:x}-{size}.bin")
        _esptool(task, p, ["-b", str(config.get("flash_baud", 921600)), "read-flash", hex(addr), hex(size), str(f)], "读取 Flash")
        return _view_result(f, addr, view)

    return tasks.start("dev-flash", f"读取 Flash 0x{addr:x} ({size:,} bytes)", job, group="serial")


def dump_mem(addr: int, size: int, port: str | None = None) -> dict:
    """透过下载模式读取 RAM / 暂存器区段 (内容是 ROM bootloader 当下的状态)."""
    from .jtag_debug import debugger

    if debugger.state in ("running", "stopped"):
        def jtag_job(task: Task):
            data = debugger.read_memory(addr, min(size, MAX_VIEW))
            f = _new_file(f"mem-jtag-0x{addr:x}.bin")
            f.write_bytes(data)
            task.info(f"透过 JTAG 读取 {len(data)} bytes (程序执行中的即时内容)")
            return _view_result(f, addr, True, source="jtag")

        return tasks.start("dev-mem", f"读取内存 0x{addr:x} (JTAG)", jtag_job, group="jtag")

    def job(task: Task):
        _check_range(addr, size)
        if size > 1024 * 1024:
            raise TaskFailed("下载模式一次最多读取 1 MB 内存")
        p = _port(port)
        f = _new_file(f"mem-0x{addr:x}-{size}.bin")
        _esptool(task, p, ["dump-mem", hex(addr), str(size), str(f)], "读取内存")
        return _view_result(f, addr, True, source="esptool")

    return tasks.start("dev-mem", f"读取内存 0x{addr:x} ({size:,} bytes)", job, group="serial")


def _view_result(f: Path, addr: int, view: bool, source: str = "esptool") -> dict:
    size = f.stat().st_size
    r = {"file": str(f), "addr": addr, "size": size, "source": source}
    if view and size <= MAX_VIEW:
        r["b64"] = base64.b64encode(f.read_bytes()).decode()
    elif view:
        r["too_big"] = True
    return r


def load_file(path: str, addr: int = 0) -> dict:
    """把本机的 .bin 档载入十六进位检视器."""
    f = Path(path)
    if not f.is_file():
        raise ValueError("档案不存在")
    data = f.read_bytes()[:MAX_VIEW]
    return {"file": str(f), "addr": addr, "size": f.stat().st_size, "b64": base64.b64encode(data).decode(), "truncated": f.stat().st_size > MAX_VIEW}


# ---------------------------------------------------------------- 分区备份 / 还原 / 擦除
def backup_partition(part: dict, port: str | None = None) -> dict:
    def job(task: Task):
        p = _port(port)
        d = paths.ROOT / "backups"
        d.mkdir(exist_ok=True)
        f = d / time.strftime(f"part-{part['label']}-%Y%m%d-%H%M%S.bin")
        _esptool(task, p, ["-b", str(config.get("flash_baud", 921600)), "read-flash", hex(part["offset"]), hex(part["size"]), str(f)], f"备份 {part['label']}")
        task.info(f"✔ 已备份到 {f}")
        return {"file": str(f)}

    return tasks.start("dev-backup", f"备份分区 {part['label']}", job, group="serial")


def restore_partition(part: dict, file: str, port: str | None = None) -> dict:
    f = Path(file)
    if not f.is_file():
        return {"ok": False, "error": "档案不存在"}
    if f.stat().st_size > part["size"]:
        return {"ok": False, "error": f"档案 ({f.stat().st_size:,} bytes) 比分区 ({part['size']:,} bytes) 大"}

    def job(task: Task):
        p = _port(port)
        _esptool(task, p, ["-b", str(config.get("flash_baud", 921600)), "write-flash", hex(part["offset"]), str(f)], f"写入 {part['label']}")
        task.info("✔ 写入完成")

    return tasks.start("dev-restore", f"还原分区 {part['label']}", job, group="serial")


def erase_partition(part: dict, port: str | None = None) -> dict:
    def job(task: Task):
        if part["offset"] < 0x9000:
            raise TaskFailed("不能擦除 bootloader / 分区表区域")
        p = _port(port)
        _esptool(task, p, ["erase-region", hex(part["offset"]), hex(part["size"])], f"擦除 {part['label']}")
        task.info("✔ 已擦除")

    return tasks.start("dev-erase", f"擦除分区 {part['label']}", job, group="serial")


# ---------------------------------------------------------------- NVS
SECRET = re.compile(r"pass|psk|pmk|key|token|secret|pwd", re.I)


def _nvs_tool() -> tuple[str, Path]:
    v = idf_env.active_version()
    if not v:
        raise TaskFailed("解析 NVS 需要 ESP-IDF，请先完成安装精灵")
    tool = idf_env.idf_path(v) / "components" / "nvs_flash" / "nvs_partition_tool" / "nvs_tool.py"
    if not tool.exists():
        raise TaskFailed("这个 ESP-IDF 版本没有 nvs_tool.py")
    return idf_env.idf_python(idf_env.export_env(v)), tool


def parse_nvs_file(task: Task, f: Path) -> dict:
    py, tool = _nvs_tool()
    out: list[str] = []
    task.run([py, str(tool), "-d", "minimal", "-f", "json", str(f)], on_line=lambda ln, _t: out.append(ln), echo=False)
    text = "\n".join(out)
    i = text.find("[")
    items = json.loads(text[i:]) if i >= 0 else []
    entries = []
    for e in items:
        data, enc = e.get("data"), e.get("encoding", "")
        shown, hexv = data, None
        if enc.startswith("blob") and isinstance(data, str):
            try:
                raw = base64.b64decode(data)
                hexv = raw.hex(" ")
                printable = raw.rstrip(b"\x00")
                shown = printable.decode("utf-8") if printable and all(32 <= c < 127 for c in printable) else f"{len(raw)} bytes"
            except ValueError:
                pass
        entries.append({"namespace": e.get("namespace"), "key": e.get("key"), "type": enc, "value": shown, "hex": hexv,
                        "secret": bool(SECRET.search(e.get("key") or ""))})
    return {"entries": entries, "namespaces": sorted({x["namespace"] for x in entries if x["namespace"]}), "file": str(f)}


def read_nvs(part: dict, port: str | None = None) -> dict:
    def job(task: Task):
        p = _port(port)
        f = _new_file(f"nvs-{part['label']}.bin")
        _esptool(task, p, ["read-flash", hex(part["offset"]), hex(part["size"]), str(f)], "读取 NVS")
        return parse_nvs_file(task, f)

    return tasks.start("dev-nvs", f"读取 NVS ({part['label']})", job, group="serial")


def parse_nvs_local(file: str) -> dict:
    return tasks.start("dev-nvs", "解析 NVS 档案", lambda t: parse_nvs_file(t, Path(file)), group="idf")


# ---------------------------------------------------------------- eFuse (只读)
CATEGORY_LABEL = {"identity": "芯片识别", "mac_sys": "MAC / 系统", "security": "安全性", "flash": "Flash", "spi_pad_config": "SPI 脚位",
                  "config": "设定", "jtag": "JTAG", "usb": "USB", "wdt": "看门狗", "calibration": "校正资料", "adc_tp": "ADC 校正",
                  "MAC": "MAC", "mac": "MAC", "spi pad": "SPI 脚位", "vdd": "电压", "efuse": "eFuse", "other": "其他"}


def read_efuse(port: str | None = None) -> dict:
    def job(task: Task):
        p = _port(port)
        monitor.release(p)
        f = _new_file("efuse.json")
        task.run([*paths.module_cmd("espefuse"), "--port", p, "summary", "--format", "json", "--file", str(f)])
        return summarize_efuse(json.loads(f.read_text("utf-8")))

    return tasks.start("dev-efuse", "读取 eFuse (只读)", job, group="serial")


def summarize_efuse(raw: dict) -> dict:
    groups: dict[str, list] = {}
    for name, e in raw.items():
        if not isinstance(e, dict):
            continue
        cat = e.get("category", "other")
        groups.setdefault(cat, []).append({
            "name": name, "value": e.get("value"), "raw": e.get("raw_value"), "desc": e.get("description", ""),
            "readable": e.get("readable", True), "writeable": e.get("writeable", True), "block": e.get("block"),
        })
    def val(n):
        e = raw.get(n) or {}
        return e.get("value")
    secure = {
        "secure_boot": bool(val("SECURE_BOOT_EN")),
        "flash_encryption": str(val("SPI_BOOT_CRYPT_CNT") or val("FLASH_CRYPT_CNT") or "0") not in ("0", "Disable", "False"),
        "jtag_disabled": bool(val("DIS_PAD_JTAG") or val("JTAG_DISABLE") or val("HARD_DIS_JTAG")),
        "download_disabled": bool(val("DIS_DOWNLOAD_MODE")),
    }
    highlights = {k: val(k) for k in ("MAC", "WAFER_VERSION_MAJOR", "WAFER_VERSION_MINOR", "FLASH_CAP", "FLASH_VENDOR", "PSRAM_CAP", "PSRAM_VENDOR", "PKG_VERSION") if val(k) is not None}
    return {
        "groups": [{"id": k, "label": CATEGORY_LABEL.get(k, k), "items": sorted(v, key=lambda x: x["name"])} for k, v in sorted(groups.items())],
        "secure": secure, "highlights": highlights, "count": sum(len(v) for v in groups.values()),
    }


# ---------------------------------------------------------------- 暂存器
def register_map(target: str) -> list[dict]:
    base = GPIO_BASE.get(target)
    if base is None:
        return []
    return [{"name": n, "addr": base + off, "desc": d, "group": "GPIO"} for n, off, d in GPIO_REGS if not (target in SINGLE_BANK and "1_REG" in n)]


def read_registers(target: str | None = None, port: str | None = None, extra: list[int] | None = None) -> dict:
    from .jtag_debug import debugger

    target = target or config.active_board().get("target", "esp32s3")
    regs = register_map(target)
    for a in extra or []:
        regs.append({"name": f"0x{a:08X}", "addr": a, "desc": "自订位址", "group": "自订"})
    if not regs:
        return {"ok": False, "error": f"{target} 尚未内建暂存器表，可在下方输入位址读取"}
    live = debugger.state in ("running", "stopped")

    def job(task: Task):
        if live:
            for r in regs:
                r["value"] = struct.unpack("<I", debugger.read_memory(r["addr"], 4))[0]
            source = "jtag"
        else:
            p = _port(port)
            base = regs[0]["addr"]
            gpio = [r for r in regs if r["group"] == "GPIO"]
            if gpio:  # 一次读整个 GPIO 区块 (每次 esptool 呼叫都会重置板子, 越少越好)
                end = max(r["addr"] for r in gpio) + 4
                f = _new_file("regs.bin")
                _esptool(task, p, ["dump-mem", hex(base), str(end - base), str(f)], "读取暂存器")
                blob = f.read_bytes()
                for r in gpio:
                    r["value"] = struct.unpack_from("<I", blob, r["addr"] - base)[0]
            for r in regs:
                if r["group"] != "GPIO":
                    lines = _esptool(task, p, ["read-mem", hex(r["addr"])], "读取")
                    m = next((re.search(r"=\s*(0x[0-9a-fA-F]+)", ln) for ln in lines if re.search(r"=\s*0x", ln)), None)
                    r["value"] = int(m.group(1), 16) if m else None
            source = "esptool"
        return {"target": target, "registers": regs, "source": source, "time": time.time()}

    return tasks.start("dev-regs", "读取暂存器", job, group="jtag" if live else "serial")
