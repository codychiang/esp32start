"""命令列介面 (VS Code tasks.json 与脚本使用).

用法:
    python -m app.cli build <项目>
    python -m app.cli build_flash <项目> [--port COM5]
    python -m app.cli flash|clean|fullclean <项目>
    python -m app.cli diag
    python -m app.cli install [--version v5.5.7] [--targets esp32s3,esp32c3] [--mirror cn]
    python -m app.cli export-docs
    python -m app.cli voice-server [--port 8765]      (打包版: ChipForgeCLI.exe voice-server)
"""

from __future__ import annotations

import argparse
import sys
import threading

from . import paths
from .events import bus


def _wait_task(start_result: dict) -> int:
    if not start_result.get("ok"):
        print("✖", start_result.get("error"), file=sys.stderr)
        return 2
    tid = start_result["task"]["id"]
    done = threading.Event()
    status = {"s": "failed"}

    def listener(t, d):
        if not isinstance(d, dict) or d.get("id") != tid:
            return
        if t == "task.log" and not d.get("transient"):
            print(d["line"], flush=True)
        elif t == "task.progress" and d.get("text"):
            print(f"\r  {d['text']}"[:120].ljust(120), end="", flush=True)
        elif t == "task.hint":
            print(f"\n💡 {d['title']}: {d['cause']}\n   解法: {d['fix']}", flush=True)
        elif t == "task.end":
            status["s"] = d["status"]
            done.set()

    bus.subscribe(listener)
    done.wait()
    print(f"\n== {status['s']} ==")
    return 0 if status["s"] == "ok" else 1


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    ap = argparse.ArgumentParser(prog="chipforge-cli")
    ap.add_argument("action", choices=["build", "build_flash", "flash", "clean", "fullclean", "diag", "install", "export-docs", "voice-server"])
    ap.add_argument("project", nargs="?")
    ap.add_argument("--port")
    ap.add_argument("--version")
    ap.add_argument("--targets", default="esp32s3")
    ap.add_argument("--mirror")
    a, extra = ap.parse_known_args(argv)
    paths.ensure_dirs()

    if a.action == "diag":
        from .core import diagnostics

        print(diagnostics.report_text())
        return 0
    if a.action == "voice-server":
        import runpy

        sys.argv = [str(paths.TOOLS_DIR / "voice_server.py"), *(["--port", a.port] if a.port else []), *extra]
        runpy.run_path(str(paths.TOOLS_DIR / "voice_server.py"), run_name="__main__")
        return 0
    if a.action == "export-docs":
        from .core import docs

        r = docs.export_site()
        print(f"✔ 已导出 {r['pages']} 页 → {r['path']}")
        return 0
    if a.action == "install":
        from .config import config
        from .core import idf_env, installer
        from .core.runner import tasks

        version = a.version or idf_env.RECOMMENDED_VERSION
        installer.save_selection(version, a.targets.split(","), a.mirror or config.get("mirror"), config.get("wizard.method", "zip"))
        return _wait_task(tasks.start("install", f"安装 ESP-IDF {version}", lambda t: installer.full_install(t, version, a.targets.split(","), wizard=True), group="idf"))
    if not a.project:
        ap.error("需要项目名称")
    from .core import project

    return _wait_task(project.start_action(a.project, a.action, a.port))


if __name__ == "__main__":
    sys.exit(main())
