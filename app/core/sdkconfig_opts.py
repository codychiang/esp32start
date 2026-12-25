"""常用设置表单: 读写项目 sdkconfig.defaults 的常用选项.

写入 sdkconfig.defaults 并从 sdkconfig 中移除相关键 → 下次编译时 IDF 会从 defaults 重新套用.
"""

from __future__ import annotations

import re
from pathlib import Path

from . import project

# choice 群组: 同一组只能有一个 =y
CHOICES = {
    "flash_size": {
        "label": "Flash 大小",
        "help": "必须与模组实际容量一致 (可用芯片工具箱读取)。N8 = 8MB, N16 = 16MB。",
        "options": {
            "2MB": "CONFIG_ESPTOOLPY_FLASHSIZE_2MB",
            "4MB": "CONFIG_ESPTOOLPY_FLASHSIZE_4MB",
            "8MB": "CONFIG_ESPTOOLPY_FLASHSIZE_8MB",
            "16MB": "CONFIG_ESPTOOLPY_FLASHSIZE_16MB",
            "32MB": "CONFIG_ESPTOOLPY_FLASHSIZE_32MB",
        },
    },
    "psram_mode": {
        "label": "PSRAM 模式",
        "help": "ESP32-S3 N16R8/N8R8 为 Octal；N8R2/N4R2 为 Quad。原版 ESP32 只有 Quad。",
        "targets": ["esp32s3"],
        "options": {"Quad": "CONFIG_SPIRAM_MODE_QUAD", "Octal": "CONFIG_SPIRAM_MODE_OCT"},
    },
    "cpu_freq": {
        "label": "CPU 频率",
        "help": "语音处理建议 240 MHz。",
        "options": {
            "80 MHz": "CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ_80",
            "160 MHz": "CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ_160",
            "240 MHz": "CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ_240",
        },
    },
    "log_level": {
        "label": "日志等级",
        "help": "正式版可改成 Warning 以减少输出。",
        "options": {
            "无": "CONFIG_LOG_DEFAULT_LEVEL_NONE",
            "Error": "CONFIG_LOG_DEFAULT_LEVEL_ERROR",
            "Warning": "CONFIG_LOG_DEFAULT_LEVEL_WARN",
            "Info": "CONFIG_LOG_DEFAULT_LEVEL_INFO",
            "Debug": "CONFIG_LOG_DEFAULT_LEVEL_DEBUG",
            "Verbose": "CONFIG_LOG_DEFAULT_LEVEL_VERBOSE",
        },
    },
    "partition": {
        "label": "分区表",
        "help": "要使用无线 OTA 更新请选「两个 OTA 分区」；程序很大时选 large。",
        "options": {
            "单一 app": "CONFIG_PARTITION_TABLE_SINGLE_APP",
            "单一 app (large)": "CONFIG_PARTITION_TABLE_SINGLE_APP_LARGE",
            "两个 OTA 分区": "CONFIG_PARTITION_TABLE_TWO_OTA",
            "自订 (partitions.csv)": "CONFIG_PARTITION_TABLE_CUSTOM",
        },
    },
    "console": {
        "label": "主控台输出",
        "help": "ESP32-S3 只接 USB 口 (没有 USB 转串口晶片) 时选 USB-Serial-JTAG。",
        "options": {
            "UART0 (默认)": "CONFIG_ESP_CONSOLE_UART_DEFAULT",
            "USB-Serial-JTAG": "CONFIG_ESP_CONSOLE_USB_SERIAL_JTAG",
        },
    },
    "panic": {
        "label": "当机时的处理",
        "help": "选「进入 GDB Stub」时，当机会停在当下，ChipForge 监视器会提示用 GDB 连上检查变数与调用堆栈。",
        "options": {
            "印出并重启 (默认)": "CONFIG_ESP_SYSTEM_PANIC_PRINT_REBOOT",
            "印出并停住": "CONFIG_ESP_SYSTEM_PANIC_PRINT_HALT",
            "进入 GDB Stub": "CONFIG_ESP_SYSTEM_PANIC_GDBSTUB",
        },
    },
    "optimization": {
        "label": "编译最佳化",
        "help": "除错时用 Debug (-Og) 方便 GDB 单步；正式版用 Size 或 Performance。",
        "options": {
            "Debug (-Og)": "CONFIG_COMPILER_OPTIMIZATION_DEBUG",
            "Size (-Os)": "CONFIG_COMPILER_OPTIMIZATION_SIZE",
            "Performance (-O2)": "CONFIG_COMPILER_OPTIMIZATION_PERF",
        },
    },
}

BOOLS = {
    "psram": {"label": "启用 PSRAM", "key": "CONFIG_SPIRAM", "help": "AI 语音 (ESP-SR) 必须启用。"},
    "wdt_panic": {"label": "看门狗超时时重启", "key": "CONFIG_ESP_TASK_WDT_PANIC", "help": "开发时可关闭以便观察。"},
    "gdbstub_runtime": {"label": "GDB Stub 执行中除错", "key": "CONFIG_ESP_SYSTEM_GDBSTUB_RUNTIME",
                        "help": "不用 JTAG，只用 UART 就能暂停、设断点 (2 个)、单步。主控台须为 UART0；开启后当机处理固定为 GDB Stub，UART 输入会交给 GDB Stub。"},
    "coredump_flash": {"label": "Core dump 存到 Flash", "key": "CONFIG_ESP_COREDUMP_ENABLE_TO_FLASH", "help": "崩溃资料保存下来事后分析 (需要 coredump 分区)。"},
}

LINE_RE = re.compile(r"^(?:(CONFIG_\w+)=(.*)|# (CONFIG_\w+) is not set)\s*$")


def _parse(f: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    if f.exists():
        for line in f.read_text("utf-8", errors="replace").splitlines():
            m = LINE_RE.match(line.strip())
            if m:
                if m.group(1):
                    out[m.group(1)] = m.group(2)
                else:
                    out[m.group(3)] = "n"
    return out


def read(name: str) -> dict:
    d = project.project_dir(name)
    target = project.project_target(d)
    eff = _parse(d / "sdkconfig.defaults")
    eff.update(_parse(d / "sdkconfig"))  # sdkconfig 优先 (实际生效值)
    choices = {}
    for cid, c in CHOICES.items():
        if "targets" in c and target not in c["targets"]:
            continue
        cur = next((label for label, key in c["options"].items() if eff.get(key) == "y"), None)
        choices[cid] = {"label": c["label"], "help": c["help"], "options": list(c["options"].keys()), "value": cur}
    bools = {bid: {"label": b["label"], "help": b["help"], "value": eff.get(b["key"]) == "y"} for bid, b in BOOLS.items()}
    return {"target": target, "choices": choices, "bools": bools, "has_sdkconfig": (d / "sdkconfig").exists()}


def write(name: str, choices: dict, bools: dict) -> dict:
    d = project.project_dir(name)
    defaults_f = d / "sdkconfig.defaults"
    lines = defaults_f.read_text("utf-8").splitlines() if defaults_f.exists() else []
    touched: dict[str, str] = {}
    for cid, label in (choices or {}).items():
        c = CHOICES.get(cid)
        if not c or label not in c["options"]:
            continue
        for lab, key in c["options"].items():
            touched[key] = "y" if lab == label else None  # None = 移除
    for bid, val in (bools or {}).items():
        b = BOOLS.get(bid)
        if b:
            touched[b["key"]] = "y" if val else "n"
    if touched.get("CONFIG_ESP_SYSTEM_GDBSTUB_RUNTIME") == "y":
        # 执行中 GDB Stub 与「印出并重启/停住」互斥 (Kconfig depends on !GDBSTUB_RUNTIME)
        for key in CHOICES["panic"]["options"].values():
            touched[key] = "y" if key.endswith("PANIC_GDBSTUB") else None
    keep = []
    for line in lines:
        m = LINE_RE.match(line.strip())
        key = (m.group(1) or m.group(3)) if m else None
        if key in touched:
            continue
        keep.append(line)
    if keep and keep[-1].strip():
        keep.append("")
    keep.append("# --- ChipForge 常用设置 ---")
    for key, val in touched.items():
        if val == "y":
            keep.append(f"{key}=y")
        elif val == "n":
            keep.append(f"# {key} is not set")
    defaults_f.write_text("\n".join(_dedupe_header(keep)) + "\n", "utf-8")

    # 从 sdkconfig 移除相关键, 让 defaults 生效
    sdk = d / "sdkconfig"
    if sdk.exists():
        groups = set(touched)
        for c in CHOICES.values():
            if any(k in touched for k in c["options"].values()):
                groups.update(c["options"].values())
        out = []
        for line in sdk.read_text("utf-8").splitlines():
            m = LINE_RE.match(line.strip())
            key = (m.group(1) or m.group(3)) if m else None
            if key not in groups:
                out.append(line)
        sdk.write_text("\n".join(out) + "\n", "utf-8")
    return {"ok": True, "note": "已写入 sdkconfig.defaults。下次编译会自动套用 (建议先「重新设定」)。"}


def _dedupe_header(lines: list[str]) -> list[str]:
    out, seen = [], False
    for line in reversed(lines):
        if line.strip() == "# --- ChipForge 常用设置 ---":
            if seen:
                continue
            seen = True
        out.append(line)
    return list(reversed(out))
