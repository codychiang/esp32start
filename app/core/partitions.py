"""分区表编辑器 + 档案系统映像 (SPIFFS).

- 读取项目目前的分区表 (自订 partitions.csv 或 IDF 内建方案)
- 自动计算位址、检查重叠 / 超出 Flash / 对齐 / 程序是否放得下
- 用 ESP-IDF 的 gen_esp32part.py 做最终验证 (与编译时完全相同的规则)
- 一键加入 SPIFFS 档案系统: project/data/ 的档案会在烧录时一起写进 Flash
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

from . import idf_env, project, sdkconfig_opts
from .runner import CREATE_NO_WINDOW, decode

FLASH_SIZES = {"2MB": 2, "4MB": 4, "8MB": 8, "16MB": 16, "32MB": 32}
BUILTIN = {
    "CONFIG_PARTITION_TABLE_SINGLE_APP": "partitions_singleapp.csv",
    "CONFIG_PARTITION_TABLE_SINGLE_APP_LARGE": "partitions_singleapp_large.csv",
    "CONFIG_PARTITION_TABLE_TWO_OTA": "partitions_two_ota.csv",
    "CONFIG_PARTITION_TABLE_TWO_OTA_LARGE": "partitions_two_ota_large.csv",
}
PRESETS = {
    "single": {"label": "单一 app (4MB)", "flash": "4MB", "rows": [
        ["nvs", "data", "nvs", "", "0x6000"], ["phy_init", "data", "phy", "", "0x1000"], ["factory", "app", "factory", "", "3M"]]},
    "ota": {"label": "OTA 双分区 + 档案系统 (4MB)", "flash": "4MB", "rows": [
        ["nvs", "data", "nvs", "", "0x4000"], ["otadata", "data", "ota", "", "0x2000"], ["phy_init", "data", "phy", "", "0x1000"],
        ["ota_0", "app", "ota_0", "", "1600K"], ["ota_1", "app", "ota_1", "", "1600K"], ["storage", "data", "spiffs", "", "800K"]]},
    "ota8": {"label": "OTA 双分区 + 档案系统 (8MB)", "flash": "8MB", "rows": [
        ["nvs", "data", "nvs", "", "0x6000"], ["otadata", "data", "ota", "", "0x2000"], ["phy_init", "data", "phy", "", "0x1000"],
        ["ota_0", "app", "ota_0", "", "3M"], ["ota_1", "app", "ota_1", "", "3M"], ["storage", "data", "spiffs", "", "1900K"]]},
    "sr": {"label": "ESP-SR 语音 (16MB, 含模型分区)", "flash": "16MB", "rows": [
        ["nvs", "data", "nvs", "", "0x6000"], ["phy_init", "data", "phy", "", "0x1000"], ["factory", "app", "factory", "", "4M"],
        ["model", "data", "spiffs", "", "6M"], ["storage", "data", "spiffs", "", "4M"]]},
    "ai16": {"label": "AI 语音 + OTA (16MB)", "flash": "16MB", "rows": [
        ["nvs", "data", "nvs", "", "0x6000"], ["otadata", "data", "ota", "", "0x2000"], ["phy_init", "data", "phy", "", "0x1000"],
        ["ota_0", "app", "ota_0", "", "4M"], ["ota_1", "app", "ota_1", "", "4M"], ["model", "data", "spiffs", "", "6M"], ["coredump", "data", "coredump", "", "64K"]]},
}
TABLE_OFFSET = 0x8000
FIRST_FREE = 0x9000


def parse_size(s: str) -> int | None:
    s = (s or "").strip().upper()
    if not s:
        return None
    m = re.fullmatch(r"(0X[0-9A-F]+|\d+)\s*([KM]?)", s)
    if not m:
        raise ValueError(f"无法解读大小「{s}」(例如 0x6000、64K、3M)")
    v = int(m.group(1), 16) if m.group(1).startswith("0X") else int(m.group(1))
    return v * {"": 1, "K": 1024, "M": 1024 * 1024}[m.group(2)]


def fmt_size(n: int) -> str:
    if n % (1024 * 1024) == 0:
        return f"{n // (1024 * 1024)}M"
    if n % 1024 == 0:
        return f"{n // 1024}K"
    return hex(n)


def parse_csv(text: str) -> list[list[str]]:
    rows = []
    for line in text.splitlines():
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        cols = [c.strip() for c in line.split(",")]
        rows.append((cols + [""] * 6)[:6])
    return rows


def layout(rows: list[list[str]], flash_mb: int) -> dict:
    """计算位址并检查规则. 回传每个分区的 offset/size 与问题清单."""
    out, issues = [], []
    pos = FIRST_FREE
    names = set()
    flash = flash_mb * 1024 * 1024
    for i, r in enumerate(rows):
        r = ([str(x).strip() for x in r] + [""] * 6)[:6]  # 容许栏位不足
        name, typ, sub, off, size = r[0], r[1], r[2], r[3], r[4]
        if not name:
            issues.append({"level": "error", "msg": f"第 {i + 1} 列没有名称"})
            continue
        if len(name) > 16:
            issues.append({"level": "error", "msg": f"「{name}」名称超过 16 个字元"})
        if name in names:
            issues.append({"level": "error", "msg": f"「{name}」名称重复"})
        names.add(name)
        try:
            sz = parse_size(size)
            o = parse_size(off)
        except ValueError as e:
            issues.append({"level": "error", "msg": f"「{name}」{e}"})
            continue
        if not sz:
            issues.append({"level": "error", "msg": f"「{name}」没有设定大小"})
            continue
        align = 0x10000 if typ == "app" else 0x1000
        if o is None:
            o = (pos + align - 1) // align * align
        elif o % align:
            issues.append({"level": "error", "msg": f"「{name}」位址 {hex(o)} 没有对齐 {hex(align)}"})
        if o < pos:
            issues.append({"level": "error", "msg": f"「{name}」与前一个分区重叠 (位址 {hex(o)} < {hex(pos)})"})
        if typ == "app" and sz % 0x10000:
            issues.append({"level": "warn", "msg": f"app 分区「{name}」大小建议为 64K 的倍数"})
        end = o + sz
        if end > flash:
            issues.append({"level": "error", "msg": f"「{name}」超出 Flash 容量 (结束于 {end / 1048576:.2f} MB，Flash 只有 {flash_mb} MB)"})
        out.append({"name": name, "type": typ, "subtype": sub, "offset": o, "size": sz, "end": end, "flags": r[5]})
        pos = end
    types = {(p["type"], p["subtype"]) for p in out}
    if ("data", "nvs") not in types:
        issues.append({"level": "error", "msg": "缺少 nvs 分区 (Wi-Fi、蓝牙与设定储存都需要)"})
    if not any(p["type"] == "app" for p in out):
        issues.append({"level": "error", "msg": "没有任何 app 分区"})
    has_ota = any(p["subtype"].startswith("ota_") for p in out)
    if has_ota and ("data", "ota") not in types:
        issues.append({"level": "error", "msg": "有 OTA app 分区但缺少 otadata (data, ota) 分区"})
    if has_ota and sum(1 for p in out if p["subtype"].startswith("ota_")) < 2:
        issues.append({"level": "warn", "msg": "只有一个 OTA 分区，无法做 OTA 更新 (需要 ota_0 与 ota_1)"})
    used = max((p["end"] for p in out), default=FIRST_FREE)
    return {"parts": out, "issues": issues, "used": used, "flash": flash, "free": max(0, flash - used)}


def _flash_mb(d: Path) -> int:
    cfg = sdkconfig_opts.read(d.name)
    v = cfg["choices"].get("flash_size", {}).get("value") or "2MB"
    return FLASH_SIZES.get(v, 2)


def read(name: str) -> dict:
    d = project.project_dir(name)
    eff = sdkconfig_opts._parse(d / "sdkconfig.defaults")
    eff.update(sdkconfig_opts._parse(d / "sdkconfig"))
    custom = eff.get("CONFIG_PARTITION_TABLE_CUSTOM") == "y"
    source = "builtin"
    text = ""
    if custom:
        fn = eff.get("CONFIG_PARTITION_TABLE_CUSTOM_FILENAME", '"partitions.csv"').strip('"')
        f = d / fn
        text = f.read_text("utf-8") if f.exists() else ""
        source = fn
    else:
        key = next((k for k in BUILTIN if eff.get(k) == "y"), "CONFIG_PARTITION_TABLE_SINGLE_APP")
        v = idf_env.active_version()
        if v:
            f = idf_env.idf_path(v) / "components" / "partition_table" / BUILTIN[key]
            text = f.read_text("utf-8") if f.exists() else ""
        source = f"内建：{BUILTIN[key]}"
    rows = parse_csv(text)
    flash = _flash_mb(d)
    info = layout(rows, flash)
    app_bin = project.project_info(name).get("app_size")
    return {"rows": rows, "source": source, "custom": custom, "flash_mb": flash, "flash_sizes": list(FLASH_SIZES),
            "presets": {k: v["label"] for k, v in PRESETS.items()}, "app_size": app_bin, **info,
            "has_data_dir": (d / "data").is_dir(), "spiffs_image": _has_spiffs_image(d)}


def preset(key: str) -> dict:
    p = PRESETS[key]
    return {"rows": [r + [""] for r in p["rows"]], "flash": p["flash"]}


def validate(name: str, rows: list[list[str]], flash_mb: int) -> dict:
    info = layout(rows, int(flash_mb))
    tool = _gen_tool()
    if tool and not any(i["level"] == "error" for i in info["issues"]):
        d = project.project_dir(name)
        tmp = d / "build" / "chipforge_partitions_check.csv"
        tmp.parent.mkdir(exist_ok=True)
        tmp.write_text(to_csv(rows), "utf-8")
        version = idf_env.active_version()
        _, env = idf_env.idf_py_cmd(version)
        p = subprocess.run([idf_env.idf_python(env), str(tool), "--flash-size", f"{flash_mb}MB", str(tmp), str(tmp.with_suffix(".bin"))],
                           capture_output=True, env=env, timeout=60, creationflags=CREATE_NO_WINDOW)
        if p.returncode != 0:
            info["issues"].append({"level": "error", "msg": "ESP-IDF 验证失败：" + decode(p.stderr or p.stdout).strip()[-300:]})
        else:
            info["idf_ok"] = True
    return info


def _gen_tool() -> Path | None:
    v = idf_env.active_version()
    if not v:
        return None
    t = idf_env.idf_path(v) / "components" / "partition_table" / "gen_esp32part.py"
    return t if t.exists() else None


def to_csv(rows: list[list[str]]) -> str:
    lines = ["# Name,   Type, SubType, Offset,  Size, Flags", "# 由 ChipForge 分区表编辑器产生"]
    for r in rows:
        r = (list(r) + [""] * 6)[:6]
        lines.append(", ".join(r).rstrip(", ") + ",")
    return "\n".join(lines) + "\n"


def save(name: str, rows: list[list[str]], flash_mb: int) -> dict:
    info = validate(name, rows, flash_mb)
    if any(i["level"] == "error" for i in info["issues"]):
        return {"ok": False, "error": "分区表有错误，请先修正", "issues": info["issues"]}
    d = project.project_dir(name)
    (d / "partitions.csv").write_text(to_csv(rows), "utf-8")
    label = next((k for k, v in FLASH_SIZES.items() if v == int(flash_mb)), "4MB")
    sdkconfig_opts.write(name, {"flash_size": label, "partition": "自订 (partitions.csv)"}, {})
    _set_default(d, "CONFIG_PARTITION_TABLE_CUSTOM_FILENAME", '"partitions.csv"')
    return {"ok": True, "issues": info["issues"]}


def _set_default(d: Path, key: str, value: str) -> None:
    f = d / "sdkconfig.defaults"
    lines = [ln for ln in (f.read_text("utf-8").splitlines() if f.exists() else []) if not ln.startswith(key + "=")]
    lines.append(f"{key}={value}")
    f.write_text("\n".join(lines) + "\n", "utf-8")
    sdk = d / "sdkconfig"
    if sdk.exists():
        sdk.write_text("\n".join(ln for ln in sdk.read_text("utf-8").splitlines() if not ln.startswith(key + "=")) + "\n", "utf-8")


# ---------------------------------------------------------------- 档案系统 (SPIFFS)
FS_LINE = "spiffs_create_partition_image(storage ../data FLASH_IN_PROJECT)"


def _has_spiffs_image(d: Path) -> bool:
    cm = d / "main" / "CMakeLists.txt"
    return cm.exists() and "spiffs_create_partition_image" in cm.read_text("utf-8")


def enable_filesystem(name: str) -> dict:
    d = project.project_dir(name)
    info = read(name)
    if not any(r[0] == "storage" for r in info["rows"]):
        return {"ok": False, "error": "分区表没有名为 storage 的分区。请先在分区表加入 (例如套用「OTA 双分区 + 档案系统」方案) 并储存。"}
    data = d / "data"
    data.mkdir(exist_ok=True)
    readme = data / "hello.txt"
    if not any(data.iterdir()):
        readme.write_text("Hello from ChipForge SPIFFS!\n这个资料夹的档案会在烧录时写进 Flash 的 storage 分区。\n", "utf-8")
    cm = d / "main" / "CMakeLists.txt"
    t = cm.read_text("utf-8")
    if "spiffs_create_partition_image" not in t:
        t = t.rstrip() + "\n\n# ChipForge: 把 project/data/ 打包成 SPIFFS 映像, idf.py flash 时一起烧录\n" + FS_LINE + "\n"
        if "PRIV_REQUIRES" in t and "spiffs" not in t.split("spiffs_create")[0]:
            t = re.sub(r"(PRIV_REQUIRES)", r"\1 spiffs", t, count=1)
        cm.write_text(t, "utf-8")
    return {"ok": True, "folder": str(data), "usage": SPIFFS_USAGE}


def list_data_files(name: str) -> list[dict]:
    d = project.project_dir(name) / "data"
    if not d.is_dir():
        return []
    return [{"name": f.relative_to(d).as_posix(), "size": f.stat().st_size} for f in sorted(d.rglob("*")) if f.is_file()]


SPIFFS_USAGE = """#include "esp_spiffs.h"

esp_vfs_spiffs_conf_t conf = {
    .base_path = "/data", .partition_label = "storage",
    .max_files = 5, .format_if_mount_failed = false,
};
ESP_ERROR_CHECK(esp_vfs_spiffs_register(&conf));

FILE *f = fopen("/data/hello.txt", "r");
char line[128];
if (f && fgets(line, sizeof(line), f)) printf("%s", line);
if (f) fclose(f);"""
