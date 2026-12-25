"""所有路径集中在这里. 工具与 ESP-IDF 都装在 ROOT 底下, 整个资料夹可携带.

两种执行方式:
- 原始码版: start.bat → .venv\\Scripts\\pythonw.exe -m app      ROOT = 原始码资料夹
- 打包版:   ChipForge.exe (PyInstaller onedir)                 ROOT = exe 所在资料夹
"""

from __future__ import annotations

import glob
import os
import subprocess
import sys
from pathlib import Path

FROZEN = bool(getattr(sys, "frozen", False))
_default_root = Path(sys.executable).resolve().parent if FROZEN else Path(__file__).resolve().parent.parent
ROOT = Path(os.environ.get("CHIPFORGE_ROOT", _default_root))

APP_DIR = ROOT / "app"
UI_DIR = ROOT / "ui"
DATA_DIR = ROOT / "data"
LOG_DIR = ROOT / "logs"
CACHE_DIR = ROOT / ".cache"
DOWNLOAD_DIR = CACHE_DIR / "downloads"
PROJECTS_DIR = ROOT / "projects"
TEMPLATES_DIR = ROOT / "templates"
TUTORIALS_DIR = ROOT / "tutorials"
MANUAL_DIR = ROOT / "manual"
DOCS_DIR = ROOT / "docs"
IDF_ROOT = ROOT / "esp-idf"  # esp-idf\v5.5.7\ ...
IDF_TOOLS_PATH = ROOT / ".espressif"
TOOLS_DIR = ROOT / "tools"
UV_EXE = TOOLS_DIR / "uv" / "uv.exe"
PY_INSTALL_DIR = TOOLS_DIR / "python"

GUI_EXE = ROOT / "ChipForge.exe"
CLI_EXE = ROOT / "ChipForgeCLI.exe"

CONFIG_FILE = DATA_DIR / "config.json"
HISTORY_FILE = DATA_DIR / "history.json"

_CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0


def _managed_python() -> Path | None:
    hits = sorted(glob.glob(str(PY_INSTALL_DIR / "cpython-3.12*" / "python.exe")))
    return Path(hits[-1]) if hits else None


def base_python() -> Path:
    """执行 idf_tools.py 用的完整 Python 3.12 (不是 .venv, 也不是打包版的 exe).

    打包版没有内建可执行的 python.exe, 第一次需要时用附带的 uv 下载 Python 3.12 到 tools\\python (约 20 MB).
    """
    if not FROZEN:
        exe = Path(sys.base_prefix) / ("python.exe" if os.name == "nt" else "bin/python3")
        return exe if exe.exists() else Path(sys.executable)
    py = _managed_python()
    if py:
        return py
    if not UV_EXE.exists():
        raise RuntimeError(f"找不到 {UV_EXE}，请重新安装 ChipForge")
    env = {**os.environ, "UV_PYTHON_INSTALL_DIR": str(PY_INSTALL_DIR), "UV_CACHE_DIR": str(CACHE_DIR / "uv")}
    p = subprocess.run([str(UV_EXE), "python", "install", "3.12"], env=env, capture_output=True, creationflags=_CREATE_NO_WINDOW, timeout=900)
    py = _managed_python()
    if p.returncode != 0 or not py:
        raise RuntimeError("下载 Python 3.12 失败：" + (p.stderr or p.stdout).decode("utf-8", "replace")[-500:])
    return py


def module_cmd(module: str) -> list[str]:
    """执行一个已打包的 Python 模组 (例如 esptool) 的指令."""
    if FROZEN:
        return [str(CLI_EXE), "--run-module", module]
    return [sys.executable, "-m", module]


def cli_cmd() -> list[str]:
    """ChipForge 命令列 (VS Code tasks 等使用)."""
    if FROZEN:
        return [str(CLI_EXE)]
    return [str(ROOT / ".venv" / "Scripts" / "python.exe"), "-m", "app.cli"]


def gui_launch() -> tuple[str, str]:
    """(执行档, 参数) 用来建立 ChipForge 捷径."""
    if FROZEN:
        return str(GUI_EXE), ""
    return str(ROOT / ".venv" / "Scripts" / "pythonw.exe"), "-m app"


def ensure_dirs() -> None:
    for d in (DATA_DIR, LOG_DIR, DOWNLOAD_DIR, PROJECTS_DIR, IDF_ROOT, IDF_TOOLS_PATH):
        d.mkdir(parents=True, exist_ok=True)
