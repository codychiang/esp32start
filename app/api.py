"""JavaScript 可调用的 API (window.pywebview.api.*). 只做参数检查与转发, 逻辑在 core/."""

from __future__ import annotations

import functools
import logging
import os
import re
import time
import traceback
import uuid
import webbrowser
from pathlib import Path

from . import APP_NAME, APP_TAGLINE, __version__, license, paths
from .config import config
from .core import (
    ai,
    audio,
    convert,
    coredump,
    device,
    diagnostics,
    docs,
    drivers,
    error_kb,
    fileshell,
    ide,
    idf_env,
    installer,
    nettools,
    ota,
    partitions,
    parts,
    pins,
    ports,
    project,
    release,
    sdkconfig_opts,
    selfupdate,
    snapshots,
    stack,
    toolbox,
    updater,
)
from .core.health import health
from .core.jtag_debug import debugger, list_sources, read_source
from .core.livewatch import live
from .core.runner import history_list, tasks
from .core.serial_monitor import monitor

log = logging.getLogger(__name__)

SETTABLE = {"language", "theme", "mirror", "monitor.baud", "monitor.auto_open_after_flash", "monitor.decode_backtrace",
            "update.manifest_url", "onboarded", "last_seen_version", "flash_baud", "ota.host", "wizard.method"}


def safe(fn):
    """把例外转成 {ok:false,error} 回给前端, 避免 JS 端 promise reject 没处理."""

    @functools.wraps(fn)
    def wrapper(*a, **kw):
        try:
            r = fn(*a, **kw)
            return r if r is not None else {"ok": True}
        except Exception as e:  # noqa: BLE001
            log.warning("api %s failed: %s", fn.__name__, traceback.format_exc())
            return {"ok": False, "error": str(e) or type(e).__name__}

    return wrapper


class Api:
    def __init__(self):
        self._window = None

    def _attach(self, window) -> None:
        self._window = window

    # ================================================================ App
    @safe
    def app_info(self):
        return {
            "name": APP_NAME,
            "tagline": APP_TAGLINE,
            "version": __version__,
            "root": str(paths.ROOT),
            "license": license.status(),
            "build_date": _build_date(),
            "first_run": not config.get("onboarded"),
            "show_whats_new": config.get("last_seen_version") != __version__ and bool(config.get("onboarded")),
        }

    @safe
    def get_config(self):
        return config.data

    @safe
    def set_config(self, key: str, value):
        if key not in SETTABLE:
            raise ValueError(f"不允许修改 {key}")
        if key == "mirror":
            idf_env.invalidate()
        config.set(key, value)
        return {"ok": True}

    @safe
    def dashboard(self):
        v = idf_env.active_version()
        plist = ports.list_serial()
        return {
            "idf": {"active": v, "installed": idf_env.installed_versions(), "path": str(idf_env.idf_path(v)) if v else None},
            "wizard": config.get("wizard.steps", {}),
            "ports": plist,
            "board": config.active_board(),
            "projects": project.list_projects()[:6],
            "active_project": config.get("active_project"),
            "history": history_list()[:8],
            "running": tasks.running(),
        }

    @safe
    def open_url(self, url: str):
        if not re.match(r"^https?://", url):
            raise ValueError("只允许 http(s) 连结")
        webbrowser.open(url)

    @safe
    def open_path(self, path: str):
        p = Path(path)
        if not p.exists():
            raise ValueError("路径不存在")
        os.startfile(str(p))  # type: ignore[attr-defined]

    @safe
    def reveal(self, path: str):
        import subprocess

        p = Path(path)
        if p.exists():
            subprocess.Popen(["explorer", "/select,", str(p)])

    @safe
    def open_file(self, file: str, line: int = 1):
        if not Path(file).exists():
            raise ValueError(f"找不到文件 {file}")
        project.open_file_at(file, int(line or 1))

    @safe
    def pick_file(self, kind: str = "bin"):
        import webview

        types = {"bin": ("固件档 (*.bin)",), "wav": ("WAV 音档 (*.wav)",), "any": ("所有档案 (*.*)",)}[kind]
        fd = getattr(webview, "FileDialog", None)
        mode = fd.OPEN if fd is not None else webview.OPEN_DIALOG  # pywebview 6 / 旧版
        r = self._window.create_file_dialog(mode, allow_multiple=False, file_types=types)
        return {"ok": True, "file": r[0] if r else None}

    @safe
    def changelog(self):
        f = paths.ROOT / "CHANGELOG.md"
        import markdown

        return {"html": markdown.markdown(f.read_text("utf-8"), extensions=["sane_lists"]) if f.exists() else ""}

    @safe
    def licenses(self):
        f = paths.ROOT / "THIRD_PARTY_LICENSES.txt"
        return {"text": f.read_text("utf-8") if f.exists() else ""}

    # ================================================================ Tasks
    @safe
    def tasks_running(self):
        return tasks.running()

    @safe
    def task_cancel(self, task_id: str):
        return {"ok": tasks.cancel(task_id)}

    @safe
    def task_log(self, log_file: str):
        p = Path(log_file).resolve()
        if paths.LOG_DIR.resolve() not in p.parents:
            raise ValueError("不允许读取")
        return {"text": p.read_text("utf-8", errors="replace")[-300_000:]}

    @safe
    def history(self):
        return history_list()

    # ================================================================ Wizard
    @safe
    def wizard_state(self):
        return installer.state()

    @safe
    def wizard_checks(self):
        return installer.system_checks()

    @safe
    def wizard_versions(self):
        return installer.list_versions()

    @safe
    def wizard_save(self, version: str, targets: list, mirror: str, method: str = "zip"):
        installer.save_selection(version, targets, mirror, method)
        return installer.state()

    @safe
    def wizard_run(self, step: str):
        return installer.start_step(step)

    @safe
    def wizard_mark(self, step: str, status):
        installer.mark(step, status)

    @safe
    def wizard_reset(self):
        installer.reset()

    @safe
    def wizard_drivers(self):
        return installer.driver_status()

    @safe
    def wizard_summary(self):
        return installer.summary()

    @safe
    def enable_longpaths(self):
        return {"ok": installer.enable_long_paths()}

    # ================================================================ Boards / ports
    @safe
    def ports_list(self):
        return ports.list_serial()

    @safe
    def boards(self):
        return {"boards": config.get("boards", []), "active": config.get("active_board"), "targets": idf_env.TARGETS}

    @safe
    def board_save(self, board: dict):
        if not board.get("id"):
            board["id"] = uuid.uuid4().hex[:8]
        if board.get("target") not in idf_env.TARGETS:
            raise ValueError("芯片型号不正确")
        board["baud"] = int(board.get("baud") or 115200)
        config.update_board(board)
        return board

    @safe
    def board_select(self, board_id: str):
        config.set("active_board", board_id)
        return config.active_board()

    @safe
    def board_set_port(self, port: str):
        b = config.active_board()
        b["port"] = port
        config.update_board(b)
        return b

    @safe
    def board_delete(self, board_id: str):
        boards = [b for b in config.get("boards", []) if b.get("id") != board_id]
        if not boards:
            raise ValueError("至少要保留一个开发板")
        config.set("boards", boards, save=False)
        if config.get("active_board") == board_id:
            config.set("active_board", boards[0]["id"], save=False)
        config.save()

    # ================================================================ Projects
    @safe
    def projects_list(self):
        return {"projects": project.list_projects(), "active": config.get("active_project")}

    @safe
    def project_info(self, name: str):
        return project.project_info(name)

    @safe
    def project_select(self, name: str):
        project.project_dir(name)
        config.set("active_project", name)

    @safe
    def project_create(self, name: str, source: str, target: str | None = None):
        return project.create_project(name, source, target)

    @safe
    def project_import(self):
        import webview

        fd = getattr(webview, "FileDialog", None)
        r = self._window.create_file_dialog(fd.FOLDER if fd is not None else webview.FOLDER_DIALOG)
        if not r:
            return {"ok": True, "cancelled": True}
        return project.import_project(r[0] if isinstance(r, (list, tuple)) else r)

    @safe
    def project_import_path(self, folder: str):
        return project.import_project(folder)

    @safe
    def project_duplicate(self, name: str):
        return project.duplicate_project(name)

    @safe
    def project_export(self, name: str):
        return {"path": project.export_project(name)}

    @safe
    def project_delete(self, name: str):
        project.delete_project(name)

    @safe
    def project_action(self, name: str, action: str, port: str | None = None, target: str | None = None):
        return project.start_action(name, action, port, target)

    @safe
    def project_size(self, name: str):
        return project.size_report(name)

    @safe
    def project_terminal(self, name: str | None = None):
        project.open_terminal(name)

    @safe
    def project_menuconfig(self, name: str):
        project.open_menuconfig(name)

    @safe
    def project_vscode(self, name: str):
        project.generate_vscode(name)
        if not project.open_in_vscode(name):
            raise ValueError("找不到 VS Code (code 指令)。请安装 VS Code 并勾选「加入 PATH」。")

    @safe
    def project_folder(self, name: str):
        os.startfile(str(project.project_dir(name)))  # type: ignore[attr-defined]

    @safe
    def templates(self):
        return project.list_templates()

    @safe
    def idf_examples(self):
        return project.list_idf_examples()

    @safe
    def sdk_read(self, name: str):
        return sdkconfig_opts.read(name)

    @safe
    def sdk_write(self, name: str, choices: dict, bools: dict):
        return sdkconfig_opts.write(name, choices, bools)

    # ================================================================ Monitor
    @safe
    def monitor_open(self, port: str | None = None, baud: int | None = None):
        port = port or config.active_board().get("port")
        if not port:
            raise ValueError("请先选择 COM 口")
        return monitor.open(port, baud)

    @safe
    def monitor_close(self):
        monitor.close()

    @safe
    def monitor_write(self, text: str, eol: str = "\r\n"):
        return {"ok": monitor.write(text, {"crlf": "\r\n", "lf": "\n", "cr": "\r", "none": ""}.get(eol, eol))}

    @safe
    def monitor_reset(self, bootloader: bool = False):
        return {"ok": monitor.reset(bool(bootloader))}

    @safe
    def monitor_status(self):
        return monitor.status()

    @safe
    def monitor_logging(self, on: bool):
        return {"file": monitor.set_logging(bool(on))}

    @safe
    def audio_record(self, on: bool):
        if on:
            return {"path": monitor.audio.start_record()}
        return monitor.audio.stop_record() or {}

    @safe
    def audio_recordings(self):
        return audio.list_recordings()

    @safe
    def audio_read(self, name: str):
        return audio.read_wav_b64(name)

    # ================================================================ Diagnostics
    @safe
    def diag_run(self):
        return diagnostics.run_all()

    @safe
    def diag_fix(self, action: str):
        return diagnostics.fix(action)

    @safe
    def diag_kill(self, pids: list):
        return {"killed": [p for p in pids if ports.kill_process(int(p))]}

    @safe
    def diag_report(self):
        return {"path": diagnostics.make_report_zip()}

    @safe
    def error_kb(self):
        return error_kb.all_entries()

    # ================================================================ Update IDF
    @safe
    def update_check(self):
        return updater.check()

    @safe
    def update_install(self, version: str, activate: bool = True):
        return updater.install(version, activate=activate)

    @safe
    def update_switch(self, version: str):
        return updater.switch(version)

    @safe
    def update_remove(self, version: str):
        return updater.remove(version)

    @safe
    def update_packages(self):
        return updater.update_tool_packages()

    @safe
    def clean_downloads(self):
        return updater.clean_downloads()

    # ================================================================ Toolbox
    @safe
    def toolbox_chip(self, port: str):
        return toolbox.chip_info(port)

    @safe
    def toolbox_erase(self, port: str):
        return toolbox.erase(port)

    @safe
    def toolbox_backup(self, port: str, label: str = "flash-backup"):
        return toolbox.backup(port, label)

    # ================================================================ 健康监看
    @safe
    def health_snapshot(self):
        return health.snapshot()

    @safe
    def health_reset(self):
        health.reset()

    @safe
    def health_report(self):
        f = health.report()
        return {"ok": True, "path": str(f)}

    @safe
    def health_lines(self, tag: str | None = None, level: str | None = None):
        return health.tag_lines(tag, level)

    @safe
    def health_triggers(self):
        return config.get("monitor.triggers", []) or []

    @safe
    def health_triggers_save(self, triggers: list):
        return health.save_triggers(triggers)

    # ================================================================ 即时变数
    @safe
    def live_add(self, name: str, expr: str):
        return live.add(name, expr)

    @safe
    def live_remove(self, var_id: str):
        live.remove(var_id)

    @safe
    def live_list(self):
        return live.list()

    @safe
    def live_restore(self, name: str):
        return live.restore(name)

    @safe
    def live_write(self, var_id: str, text: str):
        return live.write(var_id, text)

    @safe
    def live_period(self, sec: float):
        live.set_period(sec)

    # ================================================================ 网络工具
    @safe
    def mqtt_start(self, port: int = 1883):
        return nettools.broker.start(port)

    @safe
    def mqtt_stop(self):
        nettools.broker.stop()

    @safe
    def mqtt_status(self):
        return nettools.broker.status()

    @safe
    def mqtt_publish(self, topic: str, payload: str, retain: bool = False):
        if not nettools.broker.running:
            raise ValueError("请先启动 MQTT 测试服务器")
        if not topic or "+" in topic or "#" in topic:
            raise ValueError("主题不能空白，也不能含 + 或 #")
        return {"ok": True, "to": nettools.broker.publish(topic, payload.encode("utf-8"), retain)}

    @safe
    def net_open(self, mode: str, host: str, port: int, local_port: int | None = None):
        return nettools.console.open(mode, host, port, local_port)

    @safe
    def net_send(self, text: str, as_hex: bool = False, eol: str = ""):
        if as_hex:
            data = bytes.fromhex(text.replace(" ", "").replace("0x", ""))
        else:
            data = (text + {"lf": "\n", "crlf": "\r\n", "": ""}.get(eol, "")).encode("utf-8")
        return nettools.console.send(data)

    @safe
    def net_close(self):
        nettools.console.close()
        return nettools.console.status()

    @safe
    def net_status(self):
        return {**nettools.console.status(), "ips": nettools.local_ips()}

    @safe
    def http_test(self, method: str, url: str, headers: dict | None = None, body: str = ""):
        return nettools.http_request(method, url, headers, body)

    # ================================================================ USB 驱动
    @safe
    def drivers_status(self):
        return drivers.status()

    @safe
    def drivers_install(self, kinds: list):
        return drivers.install(kinds)

    # ================================================================ 板子改造精灵
    @safe
    def convert_scan(self):
        return convert.scan()

    @safe
    def convert_setup(self, name: str, port: str, chip: dict, project_name: str = "my_board"):
        return convert.setup_board(name, port, chip, project_name)

    @safe
    def toolbox_write(self, port: str, file: str, offset: str = "0x0", erase_all: bool = False):
        return toolbox.write_bin(port, file, offset, erase_all)

    @safe
    def toolbox_backups(self):
        return toolbox.list_backups()

    # ================================================================ JTAG
    @safe
    def jtag_status(self):
        return debugger.status()

    @safe
    def jtag_start(self, name: str, iface: str = "builtin", break_at_main: bool = True, safe: bool = False):
        return debugger.start(name, iface, break_at_main, safe)

    @safe
    def jtag_stop(self):
        debugger.stop()

    @safe
    def jtag_control(self, action: str):
        return debugger.control(action)

    @safe
    def jtag_toggle_bp(self, file: str, line: int):
        return debugger.toggle_breakpoint(file, int(line))

    @safe
    def jtag_watch_add(self, expr: str, mode: str = "write"):
        return debugger.watch_add(expr, mode)

    @safe
    def jtag_watch_delete(self, number: str):
        return debugger.watch_delete(number)

    @safe
    def jtag_eval(self, expr: str):
        return debugger.evaluate(expr)

    @safe
    def jtag_select_frame(self, level: int):
        return debugger.select_frame(level)

    @safe
    def jtag_sources(self, name: str):
        return list_sources(name)

    @safe
    def jtag_read_source(self, file: str):
        return {"file": file, "text": read_source(file)}

    # ================================================================ ESP-IDF 开发环境入口
    @safe
    def ide_status(self):
        st = ide.vscode_status()
        try:
            st["shortcuts"] = ide.shortcut_status()
        except Exception:  # noqa: BLE001
            st["shortcuts"] = {}
        return st

    @safe
    def ide_terminal(self, name: str | None = None):
        ide.open_terminal(project.project_dir(name) if name else None)

    @safe
    def ide_shortcuts(self, kinds: list):
        kinds = [k for k in kinds if k in ("idf_terminal", "chipforge")]
        return ide.create_shortcuts(kinds)

    @safe
    def ide_install_extension(self):
        return ide.install_extension()

    @safe
    def ide_sync(self):
        return ide.sync()

    # ================================================================ 存档点
    @safe
    def snap_list(self, name: str):
        return snapshots.list_snapshots(name)

    @safe
    def snap_create(self, name: str, label: str = ""):
        return snapshots.create(name, label)

    @safe
    def snap_diff(self, name: str, sid: str):
        return snapshots.diff(name, sid)

    @safe
    def snap_file_diff(self, name: str, sid: str, rel: str):
        return snapshots.file_diff(name, sid, rel)

    @safe
    def snap_restore(self, name: str, sid: str):
        return snapshots.restore(name, sid)

    @safe
    def snap_delete(self, name: str, sid: str):
        snapshots.delete(name, sid)

    @safe
    def snap_rename(self, name: str, sid: str, label: str):
        snapshots.rename(name, sid, label)

    # ================================================================ 发布 / 量产
    @safe
    def release_make(self, name: str, notes: str = ""):
        return release.make_release(name, notes)

    @safe
    def release_list(self, name: str):
        return release.list_releases(name)

    @safe
    def prod_start(self, ports: list, bin_path: str, erase: bool = False, baud: int = 921600):
        return release.production.start(ports, bin_path, bool(erase), int(baud))

    @safe
    def prod_records(self):
        return release.production.records()

    @safe
    def prod_state(self):
        return list(release.production.state.values())

    # ================================================================ 引脚规划
    @safe
    def pins_analyze(self, name: str | None = None, target: str | None = None):
        return pins.analyze(name or None, target or None)

    # ================================================================ AI 助手
    @safe
    def ai_status(self):
        return ai.status()

    @safe
    def ai_set_key(self, key: str):
        ai.set_key(key)
        return ai.status()

    @safe
    def ai_clear_key(self):
        ai.clear_key()
        return ai.status()

    @safe
    def ai_send(self, cid: str | None, text: str, attach: dict | None = None):
        return ai.send(cid or None, text or "", attach)

    @safe
    def ai_cancel(self, cid: str):
        ai.cancel(cid)

    @safe
    def ai_list(self):
        return ai.list_conversations()

    @safe
    def ai_get(self, cid: str):
        c = ai.get_conversation(cid)
        for m in c["display"]:
            if m["role"] == "assistant":
                m["html"] = ai.render_md(m["text"])
        return c

    @safe
    def ai_delete(self, cid: str):
        ai.delete_conversation(cid)

    # ================================================================ 元件库
    @safe
    def parts_list(self):
        return parts.list_parts()

    @safe
    def parts_installed(self, name: str):
        return parts.installed(name)

    @safe
    def parts_add(self, name: str, part_id: str):
        return parts.add_part(name, part_id)

    @safe
    def parts_remove(self, name: str, part_id: str):
        return parts.remove_part(name, part_id)

    # ================================================================ 任务堆栈分析
    @safe
    def stack_analyze(self, name: str):
        return stack.analyze(name, monitor.last_telemetry)

    @safe
    def stack_enable(self, name: str, on: bool = True):
        return stack.enable(name, bool(on))

    # ================================================================ 分区表 / 档案系统
    @safe
    def part_read(self, name: str):
        return partitions.read(name)

    @safe
    def part_preset(self, key: str):
        return partitions.preset(key)

    @safe
    def part_validate(self, name: str, rows: list, flash_mb: int):
        return partitions.validate(name, rows, flash_mb)

    @safe
    def part_save(self, name: str, rows: list, flash_mb: int):
        return partitions.save(name, rows, flash_mb)

    @safe
    def fs_enable(self, name: str):
        return partitions.enable_filesystem(name)

    @safe
    def fs_files(self, name: str):
        return partitions.list_data_files(name)

    # ================================================================ 执行仪表板 / Core dump
    @safe
    def telemetry_last(self):
        return monitor.last_telemetry

    @safe
    def coredump_list(self):
        return coredump.list_dumps()

    @safe
    def coredump_analyze(self, name: str, file: str):
        return coredump.analyze(name, file)

    @safe
    def coredump_flash(self, name: str):
        return coredump.read_from_flash(name)

    @safe
    def coredump_report(self, path: str):
        return {"text": coredump.read_report(path)}

    # ================================================================ 设备检视器
    @safe
    def dev_partitions(self):
        return device.read_partitions()

    @safe
    def dev_read_flash(self, addr: int, size: int):
        return device.read_flash(int(addr), int(size))

    @safe
    def dev_dump_mem(self, addr: int, size: int):
        return device.dump_mem(int(addr), int(size))

    @safe
    def dev_load_file(self, path: str, addr: int = 0):
        return device.load_file(path, int(addr))

    @safe
    def dev_backup(self, part: dict):
        return device.backup_partition(part)

    @safe
    def dev_restore(self, part: dict, file: str):
        return device.restore_partition(part, file)

    @safe
    def dev_erase(self, part: dict):
        return device.erase_partition(part)

    @safe
    def dev_nvs(self, part: dict):
        return device.read_nvs(part)

    @safe
    def dev_nvs_file(self, file: str):
        return device.parse_nvs_local(file)

    @safe
    def dev_efuse(self):
        return device.read_efuse()

    @safe
    def dev_registers(self, extra: list | None = None):
        return device.read_registers(extra=[int(x) for x in (extra or [])])

    @safe
    def dev_register_map(self):
        t = config.active_board().get("target", "esp32s3")
        return {"target": t, "registers": device.register_map(t)}

    @safe
    def save_bytes(self, filename: str, b64: str):
        import base64

        d = paths.ROOT / "exports"
        d.mkdir(exist_ok=True)
        f = d / Path(filename).name
        f.write_bytes(base64.b64decode(b64))
        return {"path": str(f)}

    # ================================================================ 档案管理 (板子上的档案系统)
    @safe
    def fs_info(self):
        return fileshell.shell.info()

    @safe
    def fs_ls(self, path: str = "/data"):
        return fileshell.shell.ls(path)

    @safe
    def fs_download(self, remote: str):
        return fileshell.download(remote)

    @safe
    def fs_upload(self, remote_dir: str, local: str | None = None):
        if not local:
            r = self.pick_file("any")
            local = r.get("file")
            if not local:
                return {"ok": True, "cancelled": True}
        return fileshell.upload(local, remote_dir)

    @safe
    def fs_rm(self, path: str):
        fileshell.shell.rm(path)

    @safe
    def fs_mv(self, a: str, b: str):
        fileshell.shell.mv(a, b)

    @safe
    def fs_preview(self, path: str):
        return fileshell.preview(path)

    @safe
    def fs_write_b64(self, path: str, b64: str):
        import base64

        fileshell.shell.write(path, base64.b64decode(b64))

    @safe
    def fs_write_text(self, path: str, text: str):
        fileshell.shell.write(path, text.encode("utf-8"))

    # ================================================================ 杂项
    @safe
    def save_export(self, filename: str, text: str):
        d = paths.ROOT / "exports"
        d.mkdir(exist_ok=True)
        f = d / Path(filename).name
        f.write_text(text, "utf-8-sig")
        return {"path": str(f)}

    # ================================================================ OTA
    @safe
    def ota_push(self, name: str, host: str):
        return ota.push(name, host)

    @safe
    def ota_info(self, host: str):
        return ota.device_info(host)

    # ================================================================ Docs
    @safe
    def docs_list(self, kind: str):
        return docs.list_docs(kind)

    @safe
    def docs_render(self, kind: str, doc_id: str):
        return docs.render(kind, doc_id)

    @safe
    def docs_image(self, kind: str, name: str):
        return {"src": docs.image_data_url(kind, name)}

    @safe
    def docs_css(self):
        return {"css": docs.code_css()}

    @safe
    def docs_export(self):
        return docs.export_site()

    # ================================================================ Self update
    @safe
    def selfupdate_check(self):
        return selfupdate.check()

    @safe
    def selfupdate_apply(self):
        return selfupdate.apply()

    @safe
    def quit(self):
        if self._window:
            self._window.destroy()


def _build_date() -> str:
    f = paths.GUI_EXE if paths.FROZEN else paths.APP_DIR / "__init__.py"
    return time.strftime("%Y-%m-%d", time.localtime(f.stat().st_mtime))
