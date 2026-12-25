"""ESP-IDF 环境: 版本目录、环境变量 (idf_tools.py export)、执行 idf.py 的指令."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from .. import paths
from ..config import config
from .runner import CREATE_NO_WINDOW, decode

MIRRORS = {
    "global": {
        "label": "国际 (GitHub)",
        "assets": "https://github.com",
        "versions_url": "https://dl.espressif.com/dl/esp-idf/idf_versions.txt",
        "zip_url": "https://github.com/espressif/esp-idf/releases/download/{v}/esp-idf-{v}.zip",
        "git_url": "https://github.com/espressif/esp-idf.git",
        "env": {},
    },
    "cn": {
        "label": "中国大陆 (乐鑫镜像)",
        "versions_url": "https://dl.espressif.cn/dl/esp-idf/idf_versions.txt",
        "zip_url": "https://dl.espressif.cn/github_assets/espressif/esp-idf/releases/download/{v}/esp-idf-{v}.zip",
        "git_url": "https://gitee.com/EspressifSystems/esp-idf.git",
        "env": {
            # idf_tools.py 下载工具链时改走乐鑫国内镜像
            "IDF_GITHUB_ASSETS": "dl.espressif.cn/github_assets",
            # pip 套件
            "PIP_INDEX_URL": "https://mirrors.aliyun.com/pypi/simple",
            # 组件管理器 (idf_component.yml) 的档案镜像
            "IDF_COMPONENT_STORAGE_URL": "https://components-file.espressif.cn",
        },
    },
}

FALLBACK_VERSIONS = ["v6.1.1", "v6.0.3", "v5.5.7", "v5.4.5", "v5.3.6"]
RECOMMENDED_VERSION = "v5.5.7"  # ESP-SR / ESP-ADF 等组件对 5.x 支持最成熟

TARGETS = {
    "esp32": {"arch": "xtensa", "label": "ESP32"},
    "esp32s2": {"arch": "xtensa", "label": "ESP32-S2"},
    "esp32s3": {"arch": "xtensa", "label": "ESP32-S3"},
    "esp32c2": {"arch": "riscv", "label": "ESP32-C2"},
    "esp32c3": {"arch": "riscv", "label": "ESP32-C3"},
    "esp32c5": {"arch": "riscv", "label": "ESP32-C5"},
    "esp32c6": {"arch": "riscv", "label": "ESP32-C6"},
    "esp32h2": {"arch": "riscv", "label": "ESP32-H2"},
    "esp32p4": {"arch": "riscv", "label": "ESP32-P4"},
}


def mirror() -> dict:
    return MIRRORS.get(config.get("mirror", "global"), MIRRORS["global"])


def idf_path(version: str) -> Path:
    return paths.IDF_ROOT / version


def active_version() -> str | None:
    v = config.get("idf.active")
    if v and (idf_path(v) / "tools" / "idf.py").exists():
        return v
    for v in installed_versions():
        return v
    return None


def installed_versions() -> list[str]:
    if not paths.IDF_ROOT.exists():
        return []
    out = [d.name for d in paths.IDF_ROOT.iterdir() if (d / "tools" / "idf.py").exists()]
    return sorted(out, key=version_key, reverse=True)


def version_key(v: str) -> tuple:
    nums = [int(x) for x in re.findall(r"\d+", v)[:3]]
    return tuple(nums + [0] * (3 - len(nums)))


def read_source_version(path: Path) -> str | None:
    f = path / "tools" / "cmake" / "version.cmake"
    try:
        t = f.read_text("utf-8")
    except OSError:
        return None
    parts = [re.search(rf"IDF_VERSION_{k}\s+(\d+)", t) for k in ("MAJOR", "MINOR", "PATCH")]
    if all(parts):
        return "v" + ".".join(m.group(1) for m in parts)  # type: ignore[union-attr]
    return None


def base_env(version: str | None = None) -> dict[str, str]:
    env = dict(os.environ)
    # MSYSTEM: 从 Git Bash / MSYS 启动时 idf.py 会拒绝执行
    for k in ("PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV", "IDF_PYTHON_ENV_PATH", "MSYSTEM"):
        env.pop(k, None)
    # 移除我们自己的 .venv, 避免 IDF 误用
    venv_scripts = str(Path(sys.prefix) / "Scripts").lower()
    env["PATH"] = os.pathsep.join(p for p in env.get("PATH", "").split(os.pathsep) if p.lower() != venv_scripts)
    env["IDF_TOOLS_PATH"] = str(paths.IDF_TOOLS_PATH)
    if version:
        env["IDF_PATH"] = str(idf_path(version))
    env.update(mirror()["env"])
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def parse_export(text: str, current_path: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or "=" not in line or line.startswith("#"):
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", k):
            continue
        v = v.strip().strip('"')
        if k == "PATH":
            v = v.replace("%PATH%", current_path).replace("$PATH", current_path)
        out[k] = v
    return out


def export_env(version: str, refresh: bool = False) -> dict[str, str]:
    """取得完整 IDF 环境. 结果缓存在 config.idf.env_cache (只存与 base 不同的变数)."""
    base = base_env(version)
    cache = config.get(f"idf.env_cache.{_key(version)}")
    if cache and not refresh:
        env = dict(base)
        extra = cache.get("PATH_PREFIX", "")
        env.update({k: v for k, v in cache.items() if k != "PATH_PREFIX"})
        env["PATH"] = extra + os.pathsep + base["PATH"] if extra else base["PATH"]
        return env
    tools_py = idf_path(version) / "tools" / "idf_tools.py"
    p = subprocess.run(
        [str(paths.base_python()), str(tools_py), "export", "--format", "key-value"],
        env=base,
        capture_output=True,
        creationflags=CREATE_NO_WINDOW,
        timeout=120,
    )
    if p.returncode != 0:
        raise RuntimeError("idf_tools.py export 失败:\n" + decode(p.stdout + p.stderr)[-2000:])
    vals = parse_export(decode(p.stdout), "__CF_PATH__")
    store = {k: v for k, v in vals.items() if k != "PATH"}
    prefix = ""
    if "PATH" in vals:
        prefix = vals["PATH"].replace("__CF_PATH__", "").strip(os.pathsep)
    store["PATH_PREFIX"] = prefix
    config.set(f"idf.env_cache.{_key(version)}", store)
    return export_env(version, refresh=False)


def invalidate(version: str | None = None) -> None:
    cache = config.get("idf.env_cache", {})
    if version:
        cache.pop(_key(version), None)
    else:
        cache = {}
    config.set("idf.env_cache", cache)


def _key(version: str) -> str:
    return version.replace(".", "_")


def idf_python(env: dict) -> str:
    venv = env.get("IDF_PYTHON_ENV_PATH")
    if venv:
        exe = Path(venv) / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        if exe.exists():
            return str(exe)
    return str(paths.base_python())


def idf_py_cmd(version: str, env: dict | None = None) -> tuple[list[str], dict]:
    env = env or export_env(version)
    return [idf_python(env), str(idf_path(version) / "tools" / "idf.py")], env


def which(name: str, env: dict) -> str | None:
    return shutil.which(name, path=env.get("PATH"))


def arch_of(target: str) -> str:
    return TARGETS.get(target, {}).get("arch", "xtensa")


def toolchain_prefix(target: str) -> str:
    return f"xtensa-{target}-elf" if arch_of(target) == "xtensa" else "riscv32-esp-elf"


def find_toolchain_bin(target: str, tool: str, env: dict) -> str | None:
    """找 addr2line / gdb 等. 先找芯片专属名称, 再找通用名称."""
    names = [f"{toolchain_prefix(target)}-{tool}"]
    if arch_of(target) == "xtensa":
        names.append(f"xtensa-esp-elf-{tool}")
    for n in names:
        p = which(n, env)
        if p:
            return p
    # 后备: 直接在 IDF_TOOLS_PATH\tools 下搜寻
    for n in names:
        hits = list(paths.IDF_TOOLS_PATH.glob(f"tools/*/*/*/bin/{n}.exe"))
        if hits:
            return str(sorted(hits)[-1])
    return None
