"""开发用: 用一般浏览器打开 ChipForge 介面 (不需 pywebview).

    .venv\\Scripts\\python.exe -m app.devserver [--port 8770]

浏览器开 http://127.0.0.1:8770/ ; window.pywebview.api.* 会透过 HTTP 呼叫真正的 Python API,
事件用长轮询 (/__events) 送回. 只监听 127.0.0.1. 仅供开发与自动化截图测试使用.
"""

from __future__ import annotations

import argparse
import json
import queue
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

from . import paths
from .api import Api
from .events import bus

SHIM = r"""<script>
(function(){
  const call = async (name, args) => {
    const r = await fetch('/__api/' + name, {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(args)});
    return r.json();
  };
  window.pywebview = { api: new Proxy({}, { get: (_, n) => (...a) => call(n, a) }) };
  const errs = [];
  window.addEventListener('error', e => fetch('/__log', {method:'POST', body: 'ERROR ' + e.message + ' @ ' + e.filename + ':' + e.lineno}));
  window.addEventListener('unhandledrejection', e => fetch('/__log', {method:'POST', body: 'REJECT ' + (e.reason && (e.reason.stack || e.reason.message || e.reason))}));
  (async function poll(){
    while (true) {
      try { const r = await fetch('/__events'); const evs = await r.json(); if (evs.length && window.cf) window.cf.dispatch(evs); }
      catch (e) { await new Promise(r => setTimeout(r, 1000)); }
    }
  })();
  setTimeout(() => window.dispatchEvent(new Event('pywebviewready')), 0);
})();
</script>"""

events: "queue.Queue[dict]" = queue.Queue()
api = Api()


class FakeWindow:
    """让 Api.pick_file 等需要视窗的功能在开发模式下不崩溃."""

    def create_file_dialog(self, *a, **k):
        return None

    def destroy(self):
        pass


api._attach(FakeWindow())
bus.subscribe(lambda t, d: events.put({"type": t, "data": d}))


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=str(paths.UI_DIR), **k)

    def log_message(self, fmt, *args):  # 安静
        pass

    def do_GET(self):
        if self.path.startswith("/__events"):
            out = []
            try:
                out.append(events.get(timeout=1.0))
                while len(out) < 500:
                    out.append(events.get_nowait())
            except queue.Empty:
                pass
            return self._json(out)
        if self.path in ("/", "/index.html") or self.path.startswith("/index.html"):
            html = (paths.UI_DIR / "index.html").read_text("utf-8").replace("<head>", "<head>" + SHIM, 1)
            body = html.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return None
        return super().do_GET()

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n)
        if self.path == "/__log":
            line = raw.decode("utf-8", "replace")
            print("[browser]", line, flush=True)
            with open(paths.LOG_DIR / "devserver-browser.log", "a", encoding="utf-8") as f:
                f.write(line + "\n")
            return self._json({"ok": True})
        if self.path.startswith("/__api/"):
            name = self.path[len("/__api/") :]
            fn = getattr(api, name, None)
            if name.startswith("_") or not callable(fn):
                return self._json({"ok": False, "error": f"no api {name}"})
            args = json.loads(raw or b"[]")
            return self._json(fn(*args))
        self.send_error(404)
        return None

    def _json(self, obj):
        body = json.dumps(obj, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8770)
    a = ap.parse_args()
    paths.ensure_dirs()
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    print(f"ChipForge devserver: http://127.0.0.1:{a.port}/", flush=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        srv.shutdown()


if __name__ == "__main__":
    main()
