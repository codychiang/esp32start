"""ChipForge 工具自我更新.

update.json 格式:
{
  "version": "1.0.0",
  "url": "https://.../ChipForge-Setup-1.0.0.exe"  (或 .zip),
  "sha256": "…",
  "notes": "更新说明 (Markdown)",
  "published": "2026-12-25"
}
manifest_url 可设为 https:// 或 file:/// 或本机路径.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import urllib.parse
from pathlib import Path

from packaging.version import InvalidVersion, Version

from .. import __version__, paths
from ..config import config
from . import download
from .runner import Task, TaskFailed, tasks


def _fetch(url: str) -> str:
    if url.startswith("file:"):
        return Path(urllib.parse.urlparse(url).path.lstrip("/")).read_text("utf-8")
    if os.path.exists(url):
        return Path(url).read_text("utf-8")
    return download.http_get_text(url, timeout=10)


def check() -> dict:
    url = config.get("update.manifest_url") or ""
    if not url:
        return {"ok": True, "configured": False, "current": __version__}
    try:
        m = json.loads(_fetch(url))
        newer = Version(m["version"]) > Version(__version__)
    except (OSError, ValueError, KeyError, InvalidVersion) as e:
        return {"ok": False, "configured": True, "current": __version__, "error": f"无法读取更新资讯: {e}"}
    return {"ok": True, "configured": True, "current": __version__, "latest": m["version"], "update": newer, "notes": m.get("notes", ""), "manifest": m}


def apply() -> dict:
    info = check()
    if not info.get("update"):
        return {"ok": False, "error": "目前已是最新版本"}
    m = info["manifest"]
    url: str = m["url"]

    def job(task: Task):
        name = Path(urllib.parse.urlparse(url).path).name or f"ChipForge-{m['version']}"
        dest = paths.DOWNLOAD_DIR / name
        if os.path.exists(url) or url.startswith("file:"):
            src = Path(urllib.parse.urlparse(url).path.lstrip("/")) if url.startswith("file:") else Path(url)
            dest.write_bytes(src.read_bytes())
            if m.get("sha256") and download.file_sha256(dest) != m["sha256"].lower():
                raise TaskFailed("SHA256 不符")
        else:
            download.download(task, url, dest, sha256=m.get("sha256"), label="下载新版本")
        if dest.suffix.lower() == ".exe":
            task.info("启动安装程序，ChipForge 将关闭 …")
            subprocess.Popen([str(dest), "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART"], close_fds=True)
            return {"restart": "installer"}
        if dest.suffix.lower() == ".zip":
            stage = paths.CACHE_DIR / "update-stage"
            download.extract_zip(task, dest, stage, strip_root=True)
            bat = paths.CACHE_DIR / "apply-update.bat"
            dirs = ["app", "ui", "templates", "parts", "tutorials", "manual"]
            if paths.FROZEN:
                bat = paths.CACHE_DIR / "apply-update.bat"
                bat.write_text("\r\n".join([
                    "@echo off", "timeout /t 3 /nobreak >nul",
                    f'robocopy "{stage}" "{paths.ROOT}" /E /XD data logs projects esp-idf .espressif .cache recordings backups /NJH /NJS /NFL /NDL >nul',
                    f'start "" "{paths.GUI_EXE}"',
                ]), "utf-8")
                subprocess.Popen(["cmd", "/c", str(bat)], creationflags=0x08000000, close_fds=True)
                task.info("更新已准备好，ChipForge 将重新启动 …")
                return {"restart": "zip"}
            lines = [
                "@echo off", "chcp 65001 >nul", "timeout /t 2 /nobreak >nul",
                *[f'if exist "{stage / d}" robocopy "{stage / d}" "{paths.ROOT / d}" /MIR /NJH /NJS /NFL /NDL >nul' for d in dirs],
                *[f'if exist "{stage / f}" copy /y "{stage / f}" "{paths.ROOT / f}" >nul' for f in ("requirements.in", "requirements.lock", "CHANGELOG.md", "start.bat", "bootstrap.ps1")],
                f'"{paths.UV_EXE}" pip sync "{paths.ROOT / "requirements.lock"}" --python "{paths.ROOT / ".venv" / "Scripts" / "python.exe"}"',
                f'start "" "{paths.ROOT / "start.bat"}"',
            ]
            bat.write_text("\r\n".join(lines), "utf-8")
            subprocess.Popen(["cmd", "/c", str(bat)], creationflags=subprocess.CREATE_NEW_CONSOLE, close_fds=True)
            task.info("更新已准备好，ChipForge 将重新启动 …")
            return {"restart": "zip"}
        raise TaskFailed("不支持的更新档格式 (需要 .exe 或 .zip)")

    return tasks.start("self-update", f"更新 ChipForge 到 {m['version']}", job, group="app")


def is_frozen() -> bool:
    return getattr(sys, "frozen", False)
