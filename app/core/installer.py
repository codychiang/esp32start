"""安装精灵: 一步一步安装 ESP-IDF. 每步状态存进 config.wizard.steps, 可断点续装."""

from __future__ import annotations

import ctypes
import os
import platform
import re
import shutil
import subprocess
import time
import winreg
from pathlib import Path

from .. import paths
from ..config import config
from . import download, idf_env, ports, project
from .runner import Task, TaskFailed, tasks

STEPS = [
    {"id": "syscheck", "title": "系统检查"},
    {"id": "select", "title": "选择版本与芯片"},
    {"id": "download", "title": "下载 ESP-IDF"},
    {"id": "tools", "title": "安装工具链"},
    {"id": "pyenv", "title": "安装 IDF Python 环境"},
    {"id": "drivers", "title": "USB 驱动"},
    {"id": "verify", "title": "验证 (编译 Hello World)"},
    {"id": "done", "title": "完成"},
]

MIN_FREE_GB = 10


def state() -> dict:
    return {
        "steps": STEPS,
        "status": config.get("wizard.steps", {}),
        "version": config.get("wizard.version") or idf_env.RECOMMENDED_VERSION,
        "targets": config.get("wizard.targets") or ["esp32s3"],
        "method": config.get("wizard.method", "zip"),
        "mirror": config.get("mirror"),
        "mirrors": {k: v["label"] for k, v in idf_env.MIRRORS.items()},
        "installed": idf_env.installed_versions(),
        "active": idf_env.active_version(),
        "all_targets": idf_env.TARGETS,
    }


def mark(step: str, status: str | None) -> None:
    steps = config.get("wizard.steps", {})
    if status is None:
        steps.pop(step, None)
    else:
        steps[step] = status
    config.set("wizard.steps", steps)


def reset() -> None:
    config.set("wizard.steps", {})


# ------------------------------------------------------------------ 1. 系统检查
def _free_gb(p: Path) -> float:
    return shutil.disk_usage(p.anchor or str(p)).free / 1e9


def _long_paths_enabled() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\FileSystem") as k:
            return winreg.QueryValueEx(k, "LongPathsEnabled")[0] == 1
    except OSError:
        return False


def system_checks() -> list[dict]:
    root = str(paths.ROOT)
    checks = []

    def add(id_, title, ok, detail, level="error", fix=None):
        checks.append({"id": id_, "title": title, "status": "ok" if ok else level, "detail": detail, "fix": fix})

    ver = platform.version()
    build = int(ver.split(".")[-1]) if ver.split(".")[-1].isdigit() else 0
    add("os", "Windows 版本", platform.system() == "Windows" and build >= 17763, f"{platform.platform()}", "error")
    free = _free_gb(paths.ROOT)
    add("disk", "磁盘空间", free >= MIN_FREE_GB, f"{paths.ROOT.anchor} 剩余 {free:.1f} GB (需要 ≥ {MIN_FREE_GB} GB)")
    git = shutil.which("git")
    git_ver = ""
    if git:
        try:
            git_ver = subprocess.run([git, "--version"], capture_output=True, text=True, timeout=10).stdout.strip()
        except (OSError, subprocess.TimeoutExpired):
            pass
    add("git", "Git", bool(git), git_ver or "未安装 Git (zip 安装方式可不需要，但组件管理与 git 方式需要)", "warn",
        fix={"type": "link", "url": "https://git-scm.com/download/win", "label": "下载 Git"})
    lp = _long_paths_enabled()
    add("longpath", "长路径支持", lp, "已启用" if lp else "未启用：可能导致编译时路径过长错误", "warn",
        fix=None if lp else {"type": "action", "action": "enable_longpaths", "label": "启用 (需要系统管理员)"})
    ascii_ok = root.isascii() and " " not in root
    add("path", "安装路径", ascii_ok, root + ("" if ascii_ok else " — 路径含中文或空格，ESP-IDF 无法正常编译，请移动到纯英文路径"))
    add("admin", "权限", True, "以系统管理员执行" if _is_admin() else "一般使用者 (正常)", "ok")
    checks.append(_network_check())
    return checks


def _is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except (AttributeError, OSError):
        return False


def _network_check() -> dict:
    results = {}
    for key, m in idf_env.MIRRORS.items():
        t0 = time.time()
        try:
            download.http_get_text(m["versions_url"], timeout=8)
            results[key] = round((time.time() - t0) * 1000)
        except OSError:
            results[key] = None
    best = min((k for k, v in results.items() if v is not None), key=lambda k: results[k], default=None)
    detail = " · ".join(f"{idf_env.MIRRORS[k]['label']}: {'%d ms' % v if v is not None else '无法连线'}" for k, v in results.items())
    return {"id": "network", "title": "网络 / 下载来源", "status": "ok" if best else "error", "detail": detail, "fix": None, "best_mirror": best, "latency": results}


def enable_long_paths() -> bool:
    cmd = "Set-ItemProperty -Path 'HKLM:\\SYSTEM\\CurrentControlSet\\Control\\FileSystem' -Name LongPathsEnabled -Value 1"
    try:
        ctypes.windll.shell32.ShellExecuteW(None, "runas", "powershell", f'-NoProfile -Command "{cmd}"', None, 0)
        time.sleep(3)
    except (AttributeError, OSError):
        return False
    return _long_paths_enabled()


# ------------------------------------------------------------------ 2. 版本
def list_versions() -> dict:
    text = None
    for key in (config.get("mirror", "global"), "cn", "global"):
        try:
            text = download.http_get_text(idf_env.MIRRORS[key]["versions_url"], timeout=10)
            break
        except OSError:
            continue
    versions = [v.strip() for v in (text or "").splitlines() if re.fullmatch(r"v\d+\.\d+(\.\d+)?", v.strip())]
    if not versions:
        versions = idf_env.FALLBACK_VERSIONS
    versions.sort(key=idf_env.version_key, reverse=True)
    return {"versions": versions, "recommended": idf_env.RECOMMENDED_VERSION if idf_env.RECOMMENDED_VERSION in versions else versions[0], "latest": versions[0], "online": text is not None}


def save_selection(version: str, targets: list[str], mirror: str, method: str = "zip") -> None:
    if not re.fullmatch(r"v\d+\.\d+(\.\d+)?", version):
        raise ValueError("版本格式不正确")
    targets = [t for t in targets if t in idf_env.TARGETS] or ["esp32s3"]
    config.set("wizard.version", version, save=False)
    config.set("wizard.targets", targets, save=False)
    config.set("wizard.method", method if method in ("zip", "git") else "zip", save=False)
    config.set("mirror", mirror if mirror in idf_env.MIRRORS else "global")
    board = config.active_board()
    if board.get("target") not in targets:
        board["target"] = targets[0]
        config.update_board(board)
    mark("select", "done")


# ------------------------------------------------------------------ 3. 下载
def do_download(task: Task, version: str, method: str = "zip") -> Path:
    dest = idf_env.idf_path(version)
    if (dest / "tools" / "idf.py").exists():
        task.info(f"ESP-IDF {version} 已存在: {dest}")
        return dest
    m = idf_env.mirror()
    if method == "git":
        git = shutil.which("git")
        if not git:
            raise TaskFailed("找不到 Git，请改用 zip 方式或先安装 Git。")
        part = re.compile(r"(Receiving objects|Resolving deltas|Updating files):\s+(\d+)%")

        def on_line(line, _t):
            mm = part.search(line)
            if mm:
                task.progress(int(mm.group(2)), f"{mm.group(1)} {mm.group(2)}%")

        task.run([git, "clone", "--progress", "--depth", "1", "-b", version, m["git_url"], str(dest)], on_line=on_line)
        task.info("下载子模块 (submodules) ...")
        task.run([git, "-C", str(dest), "submodule", "update", "--init", "--recursive", "--depth", "1", "--progress"], on_line=on_line)
        return dest
    url = m["zip_url"].format(v=version)
    zip_path = paths.DOWNLOAD_DIR / f"esp-idf-{version}.zip"
    download.download(task, url, zip_path, label=f"下载 ESP-IDF {version}")
    task.info("解压缩中 (约 3 万个档案，需要几分钟) ...")
    download.extract_zip(task, zip_path, dest)
    if not (dest / "tools" / "idf.py").exists():
        raise TaskFailed("解压缩后找不到 tools/idf.py，档案可能不完整。")
    task.info(f"✔ ESP-IDF 已放在 {dest}")
    return dest


# ------------------------------------------------------------------ 4. 工具链
def _ensure_python(task: Task) -> None:
    if paths.FROZEN and not paths._managed_python():
        task.info("第一次使用：下载 ESP-IDF 工具需要的 Python 3.12 (约 20 MB) …")
        task.progress(None, "下载 Python 3.12")
        task.info(f"✔ Python：{paths.base_python()}")


def do_tools(task: Task, version: str, targets: list[str]) -> None:
    _ensure_python(task)
    env = idf_env.base_env(version)
    tools_py = idf_env.idf_path(version) / "tools" / "idf_tools.py"
    seen: list[str] = []
    rx = re.compile(r"Installing (\S+)@|Downloading (\S+)")

    def on_line(line, _t):
        mm = rx.search(line)
        if mm:
            name = mm.group(1) or Path(mm.group(2)).name
            if name not in seen:
                seen.append(name)
            task.progress(min(95, len(seen) * 7), f"安装 {name}")

    task.run([str(paths.base_python()), str(tools_py), "--non-interactive", "install", f"--targets={','.join(targets)}", "required"], env=env, on_line=on_line)
    idf_env.invalidate(version)


# ------------------------------------------------------------------ 5. Python 环境
def do_pyenv(task: Task, version: str) -> None:
    _ensure_python(task)
    env = idf_env.base_env(version)
    tools_py = idf_env.idf_path(version) / "tools" / "idf_tools.py"
    n = [0]

    def on_line(line, _t):
        if line.startswith(("Collecting", "Downloading", "Installing")):
            n[0] += 1
            task.progress(min(95, n[0] * 0.8), line[:80])

    task.run([str(paths.base_python()), str(tools_py), "--non-interactive", "install-python-env"], env=env, on_line=on_line)
    idf_env.invalidate(version)
    env2 = idf_env.export_env(version, refresh=True)
    task.info(f"IDF Python: {idf_env.idf_python(env2)}")


def register_installed(version: str, targets: list[str]) -> None:
    inst = config.get("idf.installed", {})
    inst[version] = {"path": str(idf_env.idf_path(version)), "targets": targets, "installed_at": time.time()}
    config.set("idf.installed", inst, save=False)
    config.set("idf.active", version)
    from . import ide

    try:
        ide.sync()
    except Exception:  # noqa: BLE001 - 不影响安装结果
        pass


def full_install(task: Task, version: str, targets: list[str], method: str = "zip", wizard: bool = False) -> None:
    """下载 + 工具链 + Python 环境 (更新/新增版本时使用)."""
    stages = [("download", lambda: do_download(task, version, method)), ("tools", lambda: do_tools(task, version, targets)), ("pyenv", lambda: do_pyenv(task, version))]
    for sid, fn in stages:
        task.info(f"━━ {next(s['title'] for s in STEPS if s['id'] == sid)} ━━")
        if wizard:
            mark(sid, "running")
        try:
            fn()
        except Exception:
            if wizard:
                mark(sid, "failed")
            raise
        if wizard:
            mark(sid, "done")
    register_installed(version, targets)


# ------------------------------------------------------------------ 启动各步骤 (Task)
def start_step(step: str) -> dict:
    version = config.get("wizard.version") or idf_env.RECOMMENDED_VERSION
    targets = config.get("wizard.targets") or ["esp32s3"]
    method = config.get("wizard.method", "zip")

    def wrap(fn):
        def job(task: Task):
            mark(step, "running")
            try:
                r = fn(task)
            except Exception:
                mark(step, "failed")
                raise
            mark(step, "done")
            return r

        return job

    if step == "download":
        fn = lambda t: str(do_download(t, version, method))  # noqa: E731
    elif step == "tools":
        fn = lambda t: do_tools(t, version, targets)  # noqa: E731
    elif step == "pyenv":

        def fn(t):
            do_pyenv(t, version)
            register_installed(version, targets)

    elif step == "verify":
        fn = lambda t: verify(t, version, targets[0])  # noqa: E731
    elif step == "all":
        return tasks.start("install", f"安装 ESP-IDF {version}", lambda t: full_install(t, version, targets, method, wizard=True), group="idf")
    else:
        return {"ok": False, "error": "未知步骤"}
    return tasks.start(f"wizard-{step}", next(s["title"] for s in STEPS if s["id"] == step), wrap(fn), group="idf")


# ------------------------------------------------------------------ 6. 驱动
def driver_status() -> dict:
    return {"ports": ports.list_serial(), "problems": ports.problem_devices(), "links": ports.DRIVER_LINKS}


# ------------------------------------------------------------------ 7. 验证
def verify(task: Task, version: str, target: str) -> dict:
    name = "hello_world"
    d = paths.PROJECTS_DIR / name
    if not d.exists():
        task.info("从 IDF 示例建立 hello_world 项目")
        project.create_project(name, "idf:get-started/hello_world", target)
    project.write_meta(d, target=target)
    cmd, env = idf_env.idf_py_cmd(version, idf_env.export_env(version, refresh=True))
    task.run(cmd + ["--version"], env=env)
    if (d / "sdkconfig").exists() and project.sdkconfig_target(d) != target:
        task.run(cmd + ["-C", str(d), "set-target", target], env=env)
    else:
        env["IDF_TARGET"] = target
    rx = project.NINJA_RE

    def on_line(line, _t):
        m = rx.match(line)
        if m:
            task.progress(int(m.group(1)) * 100 / max(int(m.group(2)), 1), f"编译 {m.group(1)}/{m.group(2)}")

    task.run(cmd + ["-C", str(d), "build"], env=env, on_line=on_line, cwd=d)
    info = project.project_info(name)
    task.info(f"🎉 编译成功！固件大小 {(info['app_size'] or 0)/1024:.0f} KB")
    return info


def summary() -> dict:
    v = idf_env.active_version()
    return {
        "version": v,
        "idf_path": str(idf_env.idf_path(v)) if v else None,
        "tools_path": str(paths.IDF_TOOLS_PATH),
        "projects": str(paths.PROJECTS_DIR),
        "size_gb": _dir_size_gb(paths.IDF_TOOLS_PATH) if paths.IDF_TOOLS_PATH.exists() else 0,
    }


def _dir_size_gb(p: Path) -> float:
    total = 0
    for root, _dirs, files in os.walk(p):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
    return round(total / 1e9, 2)
