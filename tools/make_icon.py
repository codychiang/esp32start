"""用 Edge (DevTools) 把 ui/assets/logo.svg 转成多尺寸 .ico (开发/发行用).
用法: .venv\\Scripts\\python.exe tools\\make_icon.py
"""
import asyncio
import base64
import json
import struct
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

import websockets

ROOT = Path(__file__).resolve().parent.parent
SVG = ROOT / "ui" / "assets" / "logo.svg"
OUT = ROOT / "ui" / "assets" / "chipforge.ico"
SIZES = [256, 64, 48, 32, 24, 16]
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
PORT = 9334


async def render() -> dict[int, bytes]:
    prof = tempfile.mkdtemp(prefix="cf-icon-")
    proc = subprocess.Popen([EDGE, "--headless=new", "--disable-gpu", f"--remote-debugging-port={PORT}", f"--user-data-dir={prof}", "about:blank"])
    try:
        for _ in range(50):
            try:
                tabs = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json").read())
                page = next(t for t in tabs if t["type"] == "page")
                break
            except Exception:
                time.sleep(0.2)
        async with websockets.connect(page["webSocketDebuggerUrl"], max_size=20_000_000) as ws:
            n = [0]

            async def send(m, **p):
                n[0] += 1
                await ws.send(json.dumps({"id": n[0], "method": m, "params": p}))
                while True:
                    r = json.loads(await ws.recv())
                    if r.get("id") == n[0]:
                        return r.get("result", {})

            await send("Emulation.setDefaultBackgroundColorOverride", color={"r": 0, "g": 0, "b": 0, "a": 0})
            svg = SVG.read_text("utf-8")
            out = {}
            for s in SIZES:
                await send("Emulation.setDeviceMetricsOverride", width=s, height=s, deviceScaleFactor=1, mobile=False)
                html = f"<html><body style='margin:0;background:transparent'>{svg.replace('<svg ', f'<svg width=\"{s}\" height=\"{s}\" ', 1)}</body></html>"
                await send("Page.navigate", url="data:text/html;base64," + base64.b64encode(html.encode()).decode())
                await asyncio.sleep(0.4)
                shot = await send("Page.captureScreenshot", format="png", clip={"x": 0, "y": 0, "width": s, "height": s, "scale": 1})
                out[s] = base64.b64decode(shot["data"])
            return out
    finally:
        proc.kill()


def write_ico(pngs: dict[int, bytes]) -> None:
    sizes = sorted(pngs, reverse=True)
    header = struct.pack("<HHH", 0, 1, len(sizes))
    offset = 6 + 16 * len(sizes)
    entries, data = b"", b""
    for s in sizes:
        b = pngs[s]
        entries += struct.pack("<BBBBHHII", s % 256, s % 256, 0, 0, 1, 32, len(b), offset + len(data))
        data += b
    OUT.write_bytes(header + entries + data)
    (OUT.parent / "logo-256.png").write_bytes(pngs[256])
    print(f"✔ {OUT} ({len(sizes)} 种尺寸)")


if __name__ == "__main__":
    write_ico(asyncio.run(render()))
