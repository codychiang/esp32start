"""ChipForge 进入点: 建立 pywebview 视窗."""

from __future__ import annotations

import argparse
import logging
import os
import sys
import threading
import traceback
from logging.handlers import RotatingFileHandler

from . import APP_NAME, __version__, paths
from .config import config
from .events import bus


def setup_logging(debug: bool) -> None:
    paths.LOG_DIR.mkdir(parents=True, exist_ok=True)
    h = RotatingFileHandler(paths.LOG_DIR / "chipforge.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.addHandler(h)
    root.setLevel(logging.DEBUG if debug else logging.INFO)
    if debug:
        root.addHandler(logging.StreamHandler())


def install_crash_handler() -> None:
    """未捕获的例外写入 logs/crash.log, 并通知前端显示友善错误画面."""

    def write(exc_type, exc, tb, where="main"):
        text = "".join(traceback.format_exception(exc_type, exc, tb))
        with open(paths.LOG_DIR / "crash.log", "a", encoding="utf-8") as f:
            import datetime as dt

            f.write(f"\n===== {dt.datetime.now():%Y-%m-%d %H:%M:%S} [{where}] ChipForge {__version__} =====\n{text}")
        logging.getLogger("crash").error(text)
        bus.emit("app.crash", {"message": f"{exc_type.__name__}: {exc}", "where": where})

    sys.excepthook = lambda t, e, tb: write(t, e, tb)
    threading.excepthook = lambda a: write(a.exc_type, a.exc_value, a.exc_traceback, a.thread.name if a.thread else "thread")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="chipforge")
    ap.add_argument("--debug", action="store_true", help="开启 webview 开发者工具与详细日志")
    ap.add_argument("--open", help="开启指定项目 (.cfproj 或项目资料夹)")
    args, _ = ap.parse_known_args(argv)

    paths.ensure_dirs()
    setup_logging(args.debug)
    install_crash_handler()
    logging.info("ChipForge %s starting, root=%s", __version__, paths.ROOT)

    from .core.runner import rotate_logs

    rotate_logs()

    def _sync_ide():
        try:
            from .core import ide

            ide.sync()
        except Exception:  # noqa: BLE001
            logging.debug("ide sync failed", exc_info=True)

    threading.Thread(target=_sync_ide, name="ide-sync", daemon=True).start()

    if args.open:
        from pathlib import Path

        p = Path(args.open)
        name = p.stem if p.suffix == ".cfproj" else p.name
        config.set("active_project", name)

    # 让音效 (编译完成、板子插入…) 不需要先点击画面就能播放
    os.environ.setdefault("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS", "--autoplay-policy=no-user-gesture-required")
    import webview

    from .api import Api

    try:  # 工作列使用自己的图示与分组, 而不是 Python 的
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ChipForge.Workbench")
    except (AttributeError, OSError):
        pass

    api = Api()
    w = config.get("window", {})
    window = webview.create_window(
        f"{APP_NAME}",
        url=str(paths.UI_DIR / "index.html"),
        js_api=api,
        width=int(w.get("width") or 1320),
        height=int(w.get("height") or 860),
        x=w.get("x"),
        y=w.get("y"),
        min_size=(1060, 680),
        background_color="#0f1218",
        text_select=True,
        maximized=bool(w.get("maximized")),
    )
    api._attach(window)

    def on_loaded():
        bus.attach(window)

    def on_shown():
        # WinForms 视窗默认用 pythonw.exe 的图示; 换成 ChipForge 图示
        try:
            import clr  # noqa: F401  (pythonnet, pywebview 已依赖)
            from System import Action  # type: ignore[import-not-found]
            from System.Drawing import Icon  # type: ignore[import-not-found]

            ico = paths.UI_DIR / "assets" / "chipforge.ico"
            form = window.native
            if ico.exists() and form is not None:
                form.Invoke(Action(lambda: setattr(form, "Icon", Icon(str(ico)))))
        except Exception:  # noqa: BLE001 - 图示失败不影响使用
            logging.debug("set icon failed", exc_info=True)

    def on_closing():
        from .core.jtag_debug import debugger
        from .core.runner import tasks
        from .core.serial_monitor import monitor

        running = tasks.running()
        if running:
            ok = window.create_confirmation_dialog("仍有作业在执行", f"「{running[0]['title']}」仍在执行，确定要关闭并中止吗？")
            if not ok:
                return False
        try:
            config.set("window", {"width": window.width, "height": window.height, "x": window.x, "y": window.y, "maximized": False})
        except Exception:  # noqa: BLE001 - 视窗资讯取不到时不影响关闭
            pass
        tasks.cancel_all()
        monitor.close()
        debugger.stop()
        bus.stop()
        return True

    window.events.loaded += on_loaded
    window.events.shown += on_shown
    window.events.closing += on_closing
    webview.start(debug=args.debug, gui="edgechromium", private_mode=False, storage_path=str(paths.DATA_DIR / "webview"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
