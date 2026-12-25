"""一键更新开发环境: 检查新版、安装新版本到独立目录 (旧版保留可回退)、切换、移除."""

from __future__ import annotations

import shutil

from .. import paths
from ..config import config
from . import idf_env, installer
from .runner import Task, tasks


def check() -> dict:
    installed = idf_env.installed_versions()
    active = idf_env.active_version()
    lv = installer.list_versions()
    versions = lv["versions"]
    suggestion = None
    if active:
        a = idf_env.version_key(active)
        same_minor = [v for v in versions if idf_env.version_key(v)[:2] == a[:2] and idf_env.version_key(v) > a]
        newer = [v for v in versions if idf_env.version_key(v) > a]
        if same_minor:
            suggestion = {"version": same_minor[0], "kind": "patch", "note": "同一个次版本的修正版，只修 bug，建议更新。"}
        elif newer:
            suggestion = {"version": newer[0], "kind": "minor" if idf_env.version_key(newer[0])[0] == a[0] else "major",
                          "note": "新的功能版本。旧版本会保留，可随时切回。大版本更新时部分 API 可能变动。"}
    return {
        "active": active,
        "installed": [{"version": v, **(config.get("idf.installed", {}).get(v) or {}), "path": str(idf_env.idf_path(v))} for v in installed],
        "available": versions,
        "latest": lv["latest"],
        "recommended": lv["recommended"],
        "suggestion": suggestion,
        "online": lv["online"],
    }


def install(version: str, targets: list[str] | None = None, activate: bool = True) -> dict:
    prev = idf_env.active_version()
    prev_targets = (config.get("idf.installed", {}).get(prev or "", {}) or {}).get("targets")
    targets = targets or prev_targets or config.get("wizard.targets") or ["esp32s3"]

    def job(task: Task):
        installer.full_install(task, version, targets, config.get("wizard.method", "zip"))
        if not activate and prev:
            config.set("idf.active", prev)
        task.info(f"✔ ESP-IDF {version} 安装完成" + ("，已设为使用中版本" if activate else ""))
        task.info("提示: 切换版本后，已编译的项目建议「完全清除」再编译。")

    return tasks.start("idf-update", f"安装 ESP-IDF {version}", job, group="idf")


def switch(version: str) -> dict:
    if version not in idf_env.installed_versions():
        return {"ok": False, "error": "该版本未安装"}
    config.set("idf.active", version)
    from . import ide

    ide.sync()
    return {"ok": True, "active": version}


def remove(version: str, remove_download: bool = True) -> dict:
    if version == idf_env.active_version() and len(idf_env.installed_versions()) > 1:
        return {"ok": False, "error": "不能移除使用中的版本，请先切换到其他版本"}

    def job(task: Task):
        d = idf_env.idf_path(version)
        task.info(f"删除 {d}")
        shutil.rmtree(d, ignore_errors=True)
        if remove_download:
            (paths.DOWNLOAD_DIR / f"esp-idf-{version}.zip").unlink(missing_ok=True)
        inst = config.get("idf.installed", {})
        inst.pop(version, None)
        config.set("idf.installed", inst)
        idf_env.invalidate(version)
        if config.get("idf.active") == version:
            config.set("idf.active", (idf_env.installed_versions() or [None])[0])
        task.info("注意: 共用的工具链 (.espressif\\tools) 保留，供其他版本使用。")
        from . import ide

        ide.activation_path(version).unlink(missing_ok=True)
        ide.sync()

    return tasks.start("idf-remove", f"移除 ESP-IDF {version}", job, group="idf")


def update_tool_packages() -> dict:
    """更新 ChipForge 自己 .venv 中的套件 (uv pip sync)."""

    if paths.FROZEN:
        return {"ok": False, "error": "打包版的套件已内建在 ChipForge.exe 中，请用「设定 → ChipForge 更新」或重新安装新版本。"}

    def job(task: Task):
        if not paths.UV_EXE.exists():
            raise RuntimeError("找不到 tools\\uv\\uv.exe，请重新执行 bootstrap.ps1")
        venv_py = paths.ROOT / ".venv" / "Scripts" / "python.exe"
        env = {"UV_CACHE_DIR": str(paths.CACHE_DIR / "uv"), "UV_PYTHON_INSTALL_DIR": str(paths.TOOLS_DIR / "python")}
        import os

        full = {**os.environ, **env}
        if config.get("mirror") == "cn":
            full["UV_INDEX_URL"] = "https://mirrors.aliyun.com/pypi/simple"
        task.run([str(paths.UV_EXE), "pip", "compile", "requirements.in", "-o", "requirements.lock", "--python-version", "3.12", "--upgrade"], cwd=paths.ROOT, env=full)
        task.run([str(paths.UV_EXE), "pip", "sync", "requirements.lock", "--python", str(venv_py)], cwd=paths.ROOT, env=full)
        task.info("✔ 套件已更新，请重新启动 ChipForge 生效。")

    return tasks.start("app-packages", "更新 ChipForge 套件", job, group="app")


def clean_downloads() -> dict:
    freed = 0
    for f in paths.DOWNLOAD_DIR.glob("*"):
        if f.is_file():
            freed += f.stat().st_size
            f.unlink(missing_ok=True)
    return {"ok": True, "freed_mb": round(freed / 1e6)}
