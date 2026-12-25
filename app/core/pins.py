"""引脚规划器: 芯片引脚资料 + 读取项目设定中的 GPIO, 检查冲突."""

from __future__ import annotations

import re
from pathlib import Path

from ..config import config
from . import project

# 每个 GPIO 的属性. tags:
#   strap 开机脚位 / flash SPI Flash / psram_oct Octal PSRAM / usb / jtag / uart0 / input_only
#   adc1 / adc2 (值为通道) / touch / dac / led (常见开发板的板载灯)
CHIPS: dict[str, dict] = {
    "esp32s3": {
        "label": "ESP32-S3",
        "gpios": [*range(0, 22), *range(26, 49)],
        "tags": {
            0: {"strap": "BOOT 键：开机时为低电位会进入下载模式"},
            3: {"strap": "JTAG 来源选择 (eFuse 未烧时影响不大)"},
            45: {"strap": "VDD_SPI 电压选择：开机时为高电位会让 Flash 电压变 1.8V，可能无法开机"},
            46: {"strap": "开机模式：开机时必须为低电位"},
            19: {"usb": "USB D−"}, 20: {"usb": "USB D+"},
            39: {"jtag": "MTCK"}, 40: {"jtag": "MTDO"}, 41: {"jtag": "MTDI"}, 42: {"jtag": "MTMS"},
            43: {"uart0": "U0TXD (主控台)"}, 44: {"uart0": "U0RXD (主控台)"},
            48: {"led": "DevKitC-1 v1.0 板载 WS2812"}, 38: {"led": "DevKitC-1 v1.1 板载 WS2812"},
            **{g: {"flash": "SPI Flash / 内嵌 PSRAM"} for g in range(26, 33)},
            **{g: {"psram_oct": "Octal PSRAM / Octal Flash (N16R8、N8R8 等)"} for g in range(33, 38)},
        },
        "adc1": {g: g - 1 for g in range(1, 11)},
        "adc2": {g: g - 11 for g in range(11, 21)},
        "touch": list(range(1, 15)),
        "default_console": "uart",
    },
    "esp32": {
        "label": "ESP32",
        "gpios": [*range(0, 20), 21, 22, 23, 25, 26, 27, 32, 33, 34, 35, 36, 37, 38, 39],
        "tags": {
            0: {"strap": "BOOT 键：开机时为低电位进入下载模式"},
            2: {"strap": "开机时须为低电位或浮接 (很多板子接 LED)", "led": "常见板载 LED"},
            5: {"strap": "SDIO 时序 (开机时须为高电位)"},
            12: {"strap": "MTDI：开机时为高电位会让 Flash 电压变 1.8V，常导致无法开机！", "jtag": "MTDI"},
            15: {"strap": "开机日志开关 (开机时须为高电位)", "jtag": "MTDO"},
            13: {"jtag": "MTCK"}, 14: {"jtag": "MTMS"},
            1: {"uart0": "U0TXD (主控台)"}, 3: {"uart0": "U0RXD (主控台)"},
            16: {"psram_quad": "WROVER 模组的 PSRAM"}, 17: {"psram_quad": "WROVER 模组的 PSRAM"},
            **{g: {"flash": "SPI Flash (绝对不要使用)"} for g in range(6, 12)},
            **{g: {"input_only": "只能输入，没有内部上拉/下拉"} for g in range(34, 40)},
            25: {"dac": "DAC1"}, 26: {"dac": "DAC2"},
        },
        "adc1": {36: 0, 37: 1, 38: 2, 39: 3, 32: 4, 33: 5, 34: 6, 35: 7},
        "adc2": {4: 0, 0: 1, 2: 2, 15: 3, 13: 4, 12: 5, 14: 6, 27: 7, 25: 8, 26: 9},
        "touch": [4, 0, 2, 15, 13, 12, 14, 27, 33, 32],
        "default_console": "uart",
    },
    "esp32c3": {
        "label": "ESP32-C3",
        "gpios": list(range(0, 22)),
        "tags": {
            2: {"strap": "开机时须为高电位"},
            8: {"strap": "开机时须为高电位 (下载模式需要)", "led": "C3-DevKitM 板载 WS2812"},
            9: {"strap": "BOOT 键：开机时为低电位进入下载模式"},
            18: {"usb": "USB D−"}, 19: {"usb": "USB D+"},
            4: {"jtag": "MTMS"}, 5: {"jtag": "MTDI"}, 6: {"jtag": "MTCK"}, 7: {"jtag": "MTDO"},
            20: {"uart0": "U0RXD (主控台)"}, 21: {"uart0": "U0TXD (主控台)"},
            **{g: {"flash": "SPI Flash (绝对不要使用)"} for g in range(12, 18)},
        },
        "adc1": {g: g for g in range(0, 5)},
        "adc2": {5: 0},
        "touch": [],
        "default_console": "uart",
    },
}

PIN_WORDS = r"(?:GPIO|_PIN|_IO|_SDA|_SCL|_TRIG|_ECHO|_TX|_RX|_MOSI|_MISO|_SCLK|_CS)"
GPIO_KEY = re.compile(r"^CONFIG_(\w*?" + PIN_WORDS + r"\w*)=(-?\d+)\s*$", re.M)
SKIP_KEYS = re.compile(r"(NUM_GPIO|GPIO_NUM_MAX|_RANGE|_COUNT|ISR|CTRL_FUNC_IN_IRAM|INTR|_DRIVE|STRENGTH|FILTER|HYS)", re.I)
LABEL_HINT = {
    "MIC_SCK": "麦克风 SCK", "MIC_WS": "麦克风 WS", "MIC_SD": "麦克风 SD",
    "SPK_BCLK": "喇叭 BCLK", "SPK_LRC": "喇叭 LRC", "SPK_DIN": "喇叭 DIN",
    "LED": "LED", "BUTTON": "按键", "PTT": "按住说话键", "BME280_SDA": "BME280 SDA", "BME280_SCL": "BME280 SCL",
    "HCSR04_TRIG": "超音波 Trig", "HCSR04_ECHO": "超音波 Echo", "SERVO": "舵机", "BUZZER": "蜂鸣器", "ANALOG": "类比输入",
    "DHT": "DHT 温湿度", "WS2812": "WS2812 灯条",
}


def _label(key: str) -> str:
    for k, v in LABEL_HINT.items():
        if k in key:
            return v
    return key.replace("_GPIO_NUM", "").replace("_GPIO", "").replace("CF_", "").replace("_", " ").title()


KCONFIG_SYM = re.compile(r"^\s*(?:menu)?config\s+(\w+)", re.M)


def _kconfig_texts(d: Path) -> list[str]:
    out = []
    for f in [*d.glob("main/Kconfig*"), *d.glob("components/*/Kconfig*")]:
        try:
            out.append(f.read_text("utf-8", errors="replace"))
        except OSError:
            pass
    return out


def project_symbols(d: Path) -> set[str]:
    """项目自己 (main/ 与 components/) 的 Kconfig 定义了哪些设定."""
    syms: set[str] = set()
    for t in _kconfig_texts(d):
        syms |= set(KCONFIG_SYM.findall(t))
    return syms


def kconfig_int_defaults(d: Path, target: str) -> dict[str, int]:
    """Kconfig 里整数设定的默认值 (支持 default N if IDF_TARGET_xxx). 尚未编译 (没有 sdkconfig) 时使用."""
    out: dict[str, int] = {}
    tgt = "IDF_TARGET_" + target.upper()
    for t in _kconfig_texts(d):
        for block in re.split(r"^\s*(?=(?:menu)?config\s+\w+)", t, flags=re.M):
            m = re.match(r"\s*(?:menu)?config\s+(\w+)", block)
            if not m or not re.search(r"^\s*int\b", block, re.M):
                continue
            chosen = None
            for val, cond in re.findall(r"^\s*default\s+(-?\d+)(?:\s+if\s+(.+))?$", block, re.M):
                if not cond:
                    chosen = chosen if chosen is not None else int(val)
                    break
                if tgt in cond:
                    chosen = int(val)
                    break
            if chosen is not None:
                out[m.group(1)] = chosen
    return out


def _read_cfg(d: Path) -> str:
    txt = ""
    for f in ("sdkconfig.defaults", "sdkconfig"):  # sdkconfig 在后面, 优先
        p = d / f
        if p.exists():
            txt += p.read_text("utf-8", errors="replace") + "\n"
    return txt


def analyze(name: str | None = None, target: str | None = None) -> dict:
    assignments: list[dict] = []
    cfg = ""
    if name:
        d = project.project_dir(name)
        target = target or project.project_target(d)
        cfg = _read_cfg(d)
        own = project_symbols(d)  # 只采用项目自己 Kconfig 定义的设定, 排除 ESP-IDF 内部 (例如 CONFIG_SOC_*)
        found: dict[str, int] = {k: v for k, v in kconfig_int_defaults(d, target).items() if re.search(PIN_WORDS, k) and not SKIP_KEYS.search(k)}
        for k, v in GPIO_KEY.findall(cfg):
            if SKIP_KEYS.search(k) or k not in own:
                continue
            found[k] = int(v)  # 后出现的 (sdkconfig) 覆盖 defaults
        for k, v in found.items():
            if v >= 0:
                assignments.append({"key": "CONFIG_" + k, "label": _label(k), "gpio": v})
    target = target if target in CHIPS else "esp32s3"
    chip = CHIPS[target]
    octal = "CONFIG_SPIRAM_MODE_OCT=y" in cfg
    psram = "CONFIG_SPIRAM=y" in cfg
    wifi_used = any(x in cfg for x in ("CONFIG_CF_WIFI_SSID", "CONFIG_EXAMPLE_WIFI_SSID", "CONFIG_ESP_WIFI_SSID"))
    console_usb = "CONFIG_ESP_CONSOLE_USB_SERIAL_JTAG=y" in cfg
    jtag_ext = config.active_board().get("jtag") == "esp-prog"

    pins = []
    for g in chip["gpios"]:
        tags = dict(chip["tags"].get(g, {}))
        if g in chip["adc1"]:
            tags["adc1"] = f"ADC1_CH{chip['adc1'][g]}"
        if g in chip["adc2"]:
            tags["adc2"] = f"ADC2_CH{chip['adc2'][g]} (Wi-Fi 开启时不能用)"
        if g in chip["touch"]:
            tags["touch"] = "触控"
        level = "free"
        if "flash" in tags or (octal and "psram_oct" in tags) or (target == "esp32" and psram and "psram_quad" in tags):
            level = "reserved"
        elif "strap" in tags or "usb" in tags or "uart0" in tags or "input_only" in tags or "psram_oct" in tags:
            level = "caution"
        users = [a for a in assignments if a["gpio"] == g]
        pins.append({"gpio": g, "tags": tags, "level": level, "users": [u["label"] for u in users]})

    issues: list[dict] = []
    by_gpio: dict[int, list[dict]] = {}
    for a in assignments:
        by_gpio.setdefault(a["gpio"], []).append(a)
    valid = set(chip["gpios"])
    for g, users in sorted(by_gpio.items()):
        names = "、".join(u["label"] for u in users)
        tags = next((p["tags"] for p in pins if p["gpio"] == g), {})
        if g not in valid:
            issues.append({"level": "error", "gpio": g, "msg": f"{names} 设为 GPIO{g}，但 {chip['label']} 没有这个脚位"})
            continue
        if len(users) > 1:
            issues.append({"level": "error", "gpio": g, "msg": f"GPIO{g} 同时被 {names} 使用"})
        if "flash" in tags:
            issues.append({"level": "error", "gpio": g, "msg": f"{names} 用了 GPIO{g}，这是 Flash 专用脚，程序会崩溃或无法开机"})
        if octal and "psram_oct" in tags:
            issues.append({"level": "error", "gpio": g, "msg": f"{names} 用了 GPIO{g}，但已启用 Octal PSRAM，这个脚被 PSRAM 占用"})
        elif "psram_oct" in tags:
            issues.append({"level": "warn", "gpio": g, "msg": f"{names} 用了 GPIO{g}：若模组是 N16R8 / N8R8 (Octal PSRAM)，这个脚不能用"})
        if target == "esp32" and psram and "psram_quad" in tags:
            issues.append({"level": "error", "gpio": g, "msg": f"{names} 用了 GPIO{g}，已启用 PSRAM (WROVER)，这个脚被占用"})
        keys = " ".join(u["key"] for u in users)
        is_boot_key = "BOOT" in tags.get("strap", "") and any(x in keys for x in ("BUTTON", "PTT", "BOOT"))
        if "strap" in tags and "led" not in tags and not is_boot_key:
            issues.append({"level": "warn", "gpio": g, "msg": f"GPIO{g} 是开机脚位：{tags['strap']}。外接电路请确认开机时电位正确"})
        if "usb" in tags:
            issues.append({"level": "warn" if console_usb else "info", "gpio": g, "msg": f"GPIO{g} 是 USB 脚，使用后内置 USB-JTAG / USB 串口会失效" + ("，而主控台正设定为 USB-Serial-JTAG！" if console_usb else "")})
        if "uart0" in tags and not console_usb:
            issues.append({"level": "warn", "gpio": g, "msg": f"GPIO{g} 是 UART0 主控台脚，使用后日志输出 / 烧录可能受影响"})
        if "jtag" in tags and jtag_ext:
            issues.append({"level": "warn", "gpio": g, "msg": f"GPIO{g} 是 JTAG {tags['jtag']}，使用 ESP-Prog 除错时会冲突"})
        if "adc2" in tags and wifi_used:
            issues.append({"level": "info", "gpio": g, "msg": f"GPIO{g} 是 ADC2，Wi-Fi 开启时无法做类比读取 (数位 I/O 不受影响)"})
        if "input_only" in tags:
            issues.append({"level": "info", "gpio": g, "msg": f"GPIO{g} 只能当输入：{names} 若需要输出 (例如 LED、I2S 时脉) 会无法动作"})

    safe = [p["gpio"] for p in pins if p["level"] == "free" and not p["users"] and "adc2" not in p["tags"]]
    return {
        "target": target,
        "label": chip["label"],
        "pins": pins,
        "assignments": sorted(assignments, key=lambda a: a["gpio"]),
        "issues": sorted(issues, key=lambda i: ({"error": 0, "warn": 1, "info": 2}[i["level"]], i["gpio"])),
        "context": {"octal_psram": octal, "psram": psram, "wifi": wifi_used, "console_usb": console_usb},
        "recommended": safe,
        "chips": {k: v["label"] for k, v in CHIPS.items()},
    }
