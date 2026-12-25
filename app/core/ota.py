"""无线 OTA: 把项目的 app .bin 用 HTTP POST 推送到板子 (ota_ready 模板内建 /ota 端点).

板子开机连上 Wi-Fi 后会在串口印出 CHIPFORGE_IP=x.x.x.x, 监视器会自动记录到设定.
"""

from __future__ import annotations

import http.client
import json
import re
import time
from pathlib import Path

from ..config import config
from . import project
from .runner import Task, TaskFailed, tasks

HOST_RE = re.compile(r"^[A-Za-z0-9\.\-]+(:\d+)?$")


def device_info(host: str, timeout: float = 3) -> dict:
    if not HOST_RE.match(host or ""):
        raise ValueError("主机格式不正确")
    h, _, port = host.partition(":")
    c = http.client.HTTPConnection(h, int(port or 80), timeout=timeout)
    try:
        c.request("GET", "/info")
        r = c.getresponse()
        body = r.read().decode("utf-8", "replace")
        return json.loads(body) if r.status == 200 else {"error": f"HTTP {r.status}"}
    finally:
        c.close()


def push(name: str, host: str) -> dict:
    if not HOST_RE.match(host or ""):
        return {"ok": False, "error": "请输入板子的 IP，例如 192.168.1.50"}
    info = project.project_info(name)
    if not info["app_bin"]:
        return {"ok": False, "error": "找不到编译好的 .bin，请先编译"}
    config.set("ota.host", host)
    bin_path = Path(info["app_bin"])

    def job(task: Task):
        data = bin_path.read_bytes()
        h, _, port = host.partition(":")
        task.info(f"推送 {bin_path.name} ({len(data)/1024:.0f} KB) → http://{host}/ota")
        try:
            before = device_info(host)
            task.info(f"板子目前版本: {before.get('version', '?')} · 分区 {before.get('partition', '?')}")
        except (OSError, ValueError) as e:
            raise TaskFailed(f"连不到板子 {host}: {e}。确认板子与电脑在同一个局域网，且烧录的是 ota_ready 类模板。") from e
        c = http.client.HTTPConnection(h, int(port or 80), timeout=60)
        try:
            c.putrequest("POST", "/ota")
            c.putheader("Content-Type", "application/octet-stream")
            c.putheader("Content-Length", str(len(data)))
            c.endheaders()
            sent, step, t0 = 0, 16384, time.time()
            while sent < len(data):
                task.check_cancel()
                c.send(data[sent : sent + step])
                sent += step
                pct = min(100.0, sent * 100 / len(data))
                task.progress(pct, f"上传 {min(sent, len(data))/1024:.0f}/{len(data)/1024:.0f} KB · {sent/1024/max(time.time()-t0, .01):.0f} KB/s")
            r = c.getresponse()
            body = r.read().decode("utf-8", "replace")
        finally:
            c.close()
        if r.status != 200:
            raise TaskFailed(f"板子回应 HTTP {r.status}: {body[:200]}")
        task.info("✔ 上传完成，板子正在验证并重启 …")
        for _ in range(30):
            time.sleep(1)
            try:
                after = device_info(host, timeout=1.5)
                task.info(f"✔ 板子已重启，版本: {after.get('version', '?')} · 分区 {after.get('partition', '?')}")
                return after
            except (OSError, ValueError):
                continue
        task.log("板子没有在 30 秒内回应，请看串口输出确认。", "warn")
        return None

    return tasks.start("ota", f"OTA 无线更新 · {name}", job, group="ota")
