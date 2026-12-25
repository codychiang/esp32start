"""环境诊断: 每项检查回传 ok / warn / error, 附说明与修复动作."""

from __future__ import annotations

import platform
import re
import subprocess
import sys
from pathlib import Path

from .. import __version__, paths
from ..config import config
from . import idf_env, installer, ports, project
from .runner import CREATE_NO_WINDOW, Task, decode, tasks


def _c(id_, title, status, detail, fix=None, group="环境") -> dict:
    return {"id": id_, "title": title, "status": status, "detail": detail, "fix": fix, "group": group}


def _run(cmd: list[str], env=None, timeout=60) -> tuple[int, str]:
    try:
        p = subprocess.run(cmd, env=env, capture_output=True, timeout=timeout, creationflags=CREATE_NO_WINDOW)
        return p.returncode, decode(p.stdout + p.stderr)
    except (OSError, subprocess.TimeoutExpired) as e:
        return -1, str(e)


def run_all() -> list[dict]:
    out: list[dict] = []
    out.append(_c("app", "ChipForge", "ok", f"v{__version__} · Python {platform.python_version()} ({sys.executable})", group="工具"))
    for c in installer.system_checks():
        if c["id"] in ("os", "disk", "git", "longpath", "path"):
            out.append(_c(c["id"], c["title"], c["status"], c["detail"], c.get("fix"), group="系统"))

    version = idf_env.active_version()
    if not version:
        out.append(_c("idf", "ESP-IDF", "error", "尚未安装 ESP-IDF", {"type": "goto", "page": "wizard", "label": "打开安装精灵"}, "ESP-IDF"))
        out += _serial_checks()
        return out
    ip = idf_env.idf_path(version)
    src_ver = idf_env.read_source_version(ip)
    out.append(_c("idf", "ESP-IDF", "ok", f"{version} · {ip}" + (f" (源码版本 {src_ver})" if src_ver and src_ver != version else ""), group="ESP-IDF"))

    base = idf_env.base_env(version)
    tools_py = ip / "tools" / "idf_tools.py"
    rc, txt = _run([str(paths.base_python()), str(tools_py), "check"], env=base, timeout=120)
    missing = re.findall(r"^\s*(\S+): (?:not found|version .* is not supported|.*not installed)", txt, re.M)
    if rc == 0 and not missing:
        out.append(_c("tools", "工具链", "ok", "所有必要工具都已安装", group="ESP-IDF"))
    else:
        out.append(_c("tools", "工具链", "error", "缺少或版本不符: " + (", ".join(missing) or txt[-300:]), {"type": "action", "action": "fix_tools", "label": "重新安装工具链"}, "ESP-IDF"))

    try:
        env = idf_env.export_env(version, refresh=True)
    except Exception as e:  # noqa: BLE001
        out.append(_c("env", "IDF 环境变量", "error", str(e)[:400], {"type": "action", "action": "fix_pyenv", "label": "重建 Python 环境"}, "ESP-IDF"))
        return out + _serial_checks()

    py = idf_env.idf_python(env)
    if "python_env" in py.replace("\\", "/"):
        rc, txt = _run([py, str(tools_py), "check-python-dependencies"], env=env, timeout=120)
        out.append(_c("pyenv", "IDF Python 环境", "ok" if rc == 0 else "error",
                      py if rc == 0 else "套件不完整: " + txt.strip()[-300:],
                      None if rc == 0 else {"type": "action", "action": "fix_pyenv", "label": "重建 Python 环境"}, "ESP-IDF"))
    else:
        out.append(_c("pyenv", "IDF Python 环境", "error", "没有找到 IDF 专用 Python 环境", {"type": "action", "action": "fix_pyenv", "label": "建立 Python 环境"}, "ESP-IDF"))

    cmd, env = idf_env.idf_py_cmd(version, env)
    rc, txt = _run(cmd + ["--version"], env=env)
    out.append(_c("idfpy", "idf.py", "ok" if rc == 0 else "error", txt.strip().splitlines()[-1] if txt.strip() else "无输出", group="ESP-IDF"))

    for tool in ("cmake", "ninja"):
        p = idf_env.which(tool, env)
        out.append(_c(tool, tool, "ok" if p else "error", p or "找不到", None if p else {"type": "action", "action": "fix_tools", "label": "重新安装工具链"}, "工具链"))

    target = config.active_board().get("target", "esp32s3")
    gcc = idf_env.find_toolchain_bin(target, "gcc", env)
    out.append(_c("gcc", f"编译器 ({target})", "ok" if gcc else "error", gcc or f"找不到 {idf_env.toolchain_prefix(target)}-gcc，可能安装时没有勾选这个芯片",
                  None if gcc else {"type": "action", "action": "fix_tools", "label": "安装工具链"}, "工具链"))
    gdb = idf_env.find_toolchain_bin(target, "gdb", env)
    out.append(_c("gdb", "GDB", "ok" if gdb else "warn", gdb or "找不到 GDB (JTAG 除错需要)", group="工具链"))
    oocd = idf_env.which("openocd", env)
    out.append(_c("openocd", "OpenOCD", "ok" if oocd else "warn", oocd or "找不到 OpenOCD (JTAG 除错需要)", group="工具链"))

    active = config.get("active_project")
    if active:
        try:
            info = project.project_info(active)
            if info["target"] != target:
                out.append(_c("target", "项目目标芯片", "warn", f"项目 {active} 是 {info['target']}，但当前开发板设定为 {target}",
                              {"type": "action", "action": "set_target", "label": f"切换项目到 {target}"}, "项目"))
            else:
                out.append(_c("target", "项目目标芯片", "ok", f"{active} → {target}", group="项目"))
        except (ValueError, OSError):
            pass
    return out + _serial_checks()


def _serial_checks() -> list[dict]:
    out = []
    plist = ports.list_serial()
    esp = [p for p in plist if p["is_esp"]]
    if not plist:
        out.append(_c("ports", "串口", "warn", "没有侦测到任何 COM 口。请接上开发板 (USB 线需可传资料)。", group="开发板"))
    else:
        desc = "; ".join(f"{p['port']} {p['chip'] or ''} {p['description']}" for p in plist)
        out.append(_c("ports", "串口", "ok" if esp else "warn", desc, group="开发板"))
    from . import drivers  # noqa: PLC0415

    for dc in drivers.status()["checks"]:
        f = dc["fix"]
        fx = None if not f else ({"type": "action", "action": "driver:" + f["kind"], "label": f["label"]} if f["type"] == "install" else f)
        out.append(_c("drv-" + dc["id"], dc["title"], "ok" if dc["ok"] else ("warn" if dc["id"] == "esp-jtag" else "error"), dc["detail"], fx, "开发板"))
    probs = [p for p in ports.problem_devices() if not re.search(r"VID_(303A&PID_1001|10C4|0403|1A86&PID_(7523|55D3|55D4))", p["device_id"])]
    for pr in probs:
        out.append(_c("driver", f"驱动: {pr['name']}", "error", f"装置有问题 (代码 {pr['code']})" + (" — 这是 USB-JTAG 介面" if pr["is_jtag_interface"] else ""),
                      {"type": "link", "url": pr["link"], "label": "下载驱动"} if pr.get("link") else None, "开发板"))
    if config.active_board().get("jtag") == "ch347":
        cs = ports.ch347_status()
        if not cs["present"]:
            out.append(_c("ch347", "CH347 除错器", "warn", "开发板设定使用 CH347，但目前没有侦测到 (VID 1A86, PID 55DD/55DE/55E7)。", group="开发板"))
        elif not cs["libusb"]:
            names = ", ".join(f"{i['name']} [{i['service'] or '无驱动'}]" for i in cs["items"])
            out.append(_c("ch347", "CH347 除错器", "error",
                          "已插入，但 JTAG 介面不是 WinUSB，OpenOCD 无法使用。用 Zadig (Options → List All Devices) 选 CH347 里「不是 COM 口」的那个介面，换成 WinUSB。目前: " + names,
                          {"type": "link", "url": "https://zadig.akeo.ie/", "label": "下载 Zadig"}, "开发板"))
        else:
            out.append(_c("ch347", "CH347 除错器", "ok", "已插入，JTAG 介面驱动可供 OpenOCD 使用", group="开发板"))
    port = config.active_board().get("port")
    if port:
        if port not in [p["port"] for p in plist]:
            out.append(_c("board_port", f"开发板串口 {port}", "error", "设定的 COM 口目前不存在 (板子没插或号码变了)", group="开发板"))
        elif ports.port_busy(port):
            sus = ports.suspect_processes()
            detail = f"{port} 被其他程序占用" + (": " + ", ".join(f"{s['name']} (PID {s['pid']})" for s in sus) if sus else "")
            out.append(_c("board_port", f"开发板串口 {port}", "error", detail,
                          {"type": "kill", "pids": [s["pid"] for s in sus], "label": "结束这些程序"} if sus else None, "开发板"))
        else:
            out.append(_c("board_port", f"开发板串口 {port}", "ok", "可以使用", group="开发板"))
    return out


def fix(action: str) -> dict:
    version = idf_env.active_version()
    targets = (config.get("idf.installed", {}).get(version or "", {}) or {}).get("targets") or config.get("wizard.targets") or ["esp32s3"]
    board_target = config.active_board().get("target", "esp32s3")
    if board_target not in targets:
        targets = targets + [board_target]
    if action == "enable_longpaths":
        return {"ok": installer.enable_long_paths()}
    if action.startswith("driver:"):
        from . import drivers  # noqa: PLC0415

        return drivers.install(action.split(":", 1)[1].split(","))
    if not version:
        return {"ok": False, "error": "尚未安装 ESP-IDF"}
    if action == "fix_tools":
        def job(t: Task):
            installer.do_tools(t, version, targets)
            inst = config.get("idf.installed", {})
            inst.setdefault(version, {})["targets"] = targets
            config.set("idf.installed", inst)

        return tasks.start("fix-tools", "重新安装工具链", job, group="idf")
    if action == "fix_pyenv":
        return tasks.start("fix-pyenv", "重建 IDF Python 环境", lambda t: installer.do_pyenv(t, version), group="idf")
    if action == "set_target":
        name = config.get("active_project")
        return project.start_action(name, "set_target", target=board_target)
    return {"ok": False, "error": "未知修复动作"}


def report_text() -> str:
    lines = [f"ChipForge {__version__}", platform.platform(), f"Python {sys.version}", ""]
    for c in run_all():
        lines.append(f"[{c['status'].upper():5}] {c['group']} / {c['title']}: {c['detail']}")
    return "\n".join(lines)


def make_report_zip() -> str:
    """打包诊断报告 (日志、设定、系统资讯), 移除用户名路径."""
    import getpass
    import json
    import time
    import zipfile

    user = getpass.getuser()
    home = str(Path.home())

    def scrub(s: str) -> str:
        return s.replace(home, "%USERPROFILE%").replace(user, "<user>")

    out_dir = paths.ROOT / "reports"
    out_dir.mkdir(exist_ok=True)
    out = out_dir / time.strftime("chipforge-report-%Y%m%d-%H%M%S.zip")
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("diagnostics.txt", scrub(report_text()))
        cfg = dict(config.data)
        cfg.pop("idf", None)
        z.writestr("config.json", scrub(json.dumps(cfg, ensure_ascii=False, indent=2)))
        logs = sorted(paths.LOG_DIR.glob("*.log"), key=lambda p: p.stat().st_mtime, reverse=True)[:15]
        for f in logs:
            z.writestr("logs/" + f.name, scrub(f.read_text("utf-8", errors="replace")[-400_000:]))
        crash = paths.LOG_DIR / "crash.log"
        if crash.exists():
            z.writestr("crash.log", scrub(crash.read_text("utf-8", errors="replace")[-200_000:]))
        if paths.HISTORY_FILE.exists():
            z.writestr("history.json", scrub(paths.HISTORY_FILE.read_text("utf-8")))
    return str(out)
