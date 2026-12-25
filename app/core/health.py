"""健康监看: 从串口输出抓事件 (重开机原因、当机、看门狗、掉电、Wi-Fi、错误 log)、
统计 log 等级 / TAG、重开机循环侦测、自订触发条件、汇出长时间测试报告.

监视器每收到一行就呼叫 health.feed(line)；不需要监视器页面开着.
"""

from __future__ import annotations

import html
import re
import threading
import time
from collections import Counter, deque
from pathlib import Path

from .. import paths
from ..config import config
from ..events import bus

ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
LOG_RE = re.compile(r"^([EWIDV]) \((\d+)\) ([^:]{1,40}): ?(.*)$")
RST_RE = re.compile(r"rst:(0x[0-9a-fA-F]+) \(([A-Z0-9_]+)\)")

# ROM 重置原因 → (分类, 说明)
RST_KIND = {
    "POWERON": ("power", "上电"),
    "POWERON_RESET": ("power", "上电"),
    "RTC_SW_SYS_RST": ("sw", "软件重启 (esp_restart)"),
    "SW_RESET": ("sw", "软件重启 (esp_restart)"),
    "RTC_SW_CPU_RST": ("panic", "CPU 软件重置 (多半是当机后重启)"),
    "SW_CPU_RESET": ("panic", "CPU 软件重置 (多半是当机后重启)"),
    "TG0WDT_SYS_RST": ("wdt", "看门狗 TG0 重置"),
    "TG1WDT_SYS_RST": ("wdt", "看门狗 TG1 重置"),
    "TG0WDT_CPU_RST": ("wdt", "看门狗 TG0 重置 CPU"),
    "TG1WDT_CPU_RST": ("wdt", "看门狗 TG1 重置 CPU"),
    "RTCWDT_SYS_RST": ("wdt", "RTC 看门狗重置"),
    "RTCWDT_RTC_RST": ("wdt", "RTC 看门狗重置"),
    "RTCWDT_CPU_RST": ("wdt", "RTC 看门狗重置 CPU"),
    "RTCWDT_BROWN_OUT_RST": ("brownout", "电压不足 (掉电侦测)"),
    "BROWN_OUT_RST": ("brownout", "电压不足 (掉电侦测)"),
    "DEEPSLEEP_RESET": ("sleep", "从深度睡眠唤醒"),
    "DSLEEP": ("sleep", "从深度睡眠唤醒"),
    "USB_UART_CHIP_RESET": ("tool", "由电脑透过 USB 重置 (烧录 / 监视器)"),
    "USB_JTAG_CHIP_RESET": ("tool", "由电脑透过 USB-JTAG 重置"),
    "JTAG_RESET": ("tool", "由 JTAG 重置"),
    "SUPER_WDT_RESET": ("wdt", "超级看门狗重置"),
    "GLITCH_RTC_RESET": ("brownout", "电源毛刺重置"),
    "EFUSE_RESET": ("other", "eFuse 错误重置"),
}

# (分类, 标题, 正则)
PATTERNS = [
    ("crash", "当机 (Guru Meditation)", re.compile(r"Guru Meditation Error")),
    ("crash", "abort() 被呼叫", re.compile(r"abort\(\) was called")),
    ("crash", "堆栈溢位", re.compile(r"stack overflow in task", re.I)),
    ("crash", "堆积内存损毁", re.compile(r"CORRUPT HEAP|heap_caps_.*assert", re.I)),
    ("crash", "assert 失败", re.compile(r"assert failed:")),
    ("wdt", "任务看门狗触发", re.compile(r"Task watchdog got triggered")),
    ("wdt", "中断看门狗逾时", re.compile(r"Interrupt wdt timeout")),
    ("brownout", "掉电侦测触发", re.compile(r"Brownout detector was triggered")),
    ("wifi_up", "Wi-Fi 已连线", re.compile(r"wifi:connected with|WIFI_EVENT_STA_CONNECTED")),
    ("wifi_ip", "取得 IP", re.compile(r"(?:got ip|sta ip):\s*(\d+\.\d+\.\d+\.\d+)")),
    ("wifi_down", "Wi-Fi 断线", re.compile(r"wifi:.*(?:disconnected|state: run -> init)|WIFI_EVENT_STA_DISCONNECTED|wifi:bcn_timeout")),
    ("mem", "内存配置失败", re.compile(r"(?:alloc|malloc).*fail|ESP_ERR_NO_MEM", re.I)),
]

KIND_LABEL = {"boot": "开机", "crash": "当机", "wdt": "看门狗", "brownout": "掉电", "wifi_up": "Wi-Fi 连线", "wifi_ip": "IP",
              "wifi_down": "Wi-Fi 断线", "mem": "内存", "error": "错误 log", "bootloop": "重开机循环", "trigger": "触发条件"}
ALERT_KINDS = {"crash", "wdt", "brownout", "bootloop"}


class Health:
    def __init__(self):
        self._lock = threading.Lock()
        self._last_stats = 0.0
        self._pending: list[dict] = []  # 触发后还在收集后续行的快照
        self._triggers: list[tuple[dict, re.Pattern]] = []
        self.reload_triggers()
        self.reset()

    # ------------------------------------------------------------ 状态
    def reset(self) -> None:
        with self._lock:
            self.started = time.time()
            self.lines = 0
            self.counts: Counter = Counter()
            self.levels: Counter = Counter()
            self.tags: dict[str, Counter] = {}
            self.events: deque = deque(maxlen=500)
            self.recent: deque = deque(maxlen=3000)  # (t, level, tag, line)
            self.boot_times: deque = deque(maxlen=20)
            self.heap_min: int | None = None
            self.heap_last: int | None = None
            self._err_last: dict[str, float] = {}
            self.last_boot_reason: str | None = None
        self._emit_stats(force=True)

    def reload_triggers(self) -> None:
        trig = []
        for t in config.get("monitor.triggers", []) or []:
            if not t.get("enabled", True) or not t.get("pattern"):
                continue
            try:
                rx = re.compile(t["pattern"] if t.get("regex") else re.escape(t["pattern"]), 0 if t.get("case") else re.I)
            except re.error:
                continue
            trig.append((t, rx))
        self._triggers = trig

    # ------------------------------------------------------------ 输入
    def feed(self, raw: str) -> None:
        line = ANSI.sub("", raw).strip()
        if not line:
            return
        now = time.time()
        self.lines += 1
        level = tag = None
        m = LOG_RE.match(line)
        if m:
            level, _ms, tag, _msg = m.groups()
            tag = tag.strip()
            self.levels[level] += 1
            self.tags.setdefault(tag, Counter())[level] += 1
        self.recent.append((now, level, tag, line))
        for snap in list(self._pending):
            snap["after"].append(line)
            if len(snap["after"]) >= snap["need"]:
                self._pending.remove(snap)
                self._save_snapshot(snap)

        rm = RST_RE.search(line)
        if rm:
            self._on_boot(now, rm.group(1), rm.group(2), line)
        matched = False
        for kind, title, rx in PATTERNS:
            mm = rx.search(line)
            if mm:
                detail = mm.group(1) if mm.groups() else ""
                self._event(kind, title, line, detail)
                matched = True
                break
        if level == "E" and matched:
            self.counts["error"] += 1
        elif level == "E":
            key = tag or "?"
            if now - self._err_last.get(key, 0) > 5:  # 同一 TAG 5 秒内只记一笔
                self._err_last[key] = now
                self._event("error", f"错误: {key}", line)
            else:
                self.counts["error"] += 1
        for t, rx in self._triggers:
            if rx.search(line):
                self._fire(t, line)
        self._emit_stats()

    def telemetry(self, data: dict) -> None:
        heap = data.get("heap_min") or data.get("heap")
        if isinstance(heap, int):
            self.heap_last = data.get("heap") if isinstance(data.get("heap"), int) else heap
            self.heap_min = heap if self.heap_min is None else min(self.heap_min, heap)

    # ------------------------------------------------------------ 事件
    def _on_boot(self, now: float, code: str, name: str, line: str) -> None:
        kind, desc = RST_KIND.get(name, ("other", name))
        self.last_boot_reason = desc
        self._event("boot", f"开机 · {desc}", line, f"{name} ({code})", sub=kind)
        if kind in ("wdt", "brownout"):
            self.counts[kind] += 1
        if kind not in ("power", "tool"):
            self.boot_times.append(now)
            recent = [t for t in self.boot_times if now - t < 60]
            if len(recent) >= 3:
                self.boot_times.clear()
                self._event("bootloop", "重开机循环", line, f"60 秒内重开机 {len(recent)} 次，最近原因：{desc}")

    def _event(self, kind: str, title: str, line: str, detail: str = "", sub: str | None = None) -> None:
        ev = {"t": time.time(), "kind": kind, "sub": sub, "title": title, "detail": detail, "line": line[:300]}
        self.counts[kind] += 1
        self.events.append(ev)
        bus.emit("health.event", ev)
        if kind in ALERT_KINDS:
            bus.emit("health.alert", ev)

    def _fire(self, t: dict, line: str) -> None:
        acts = t.get("actions") or ["toast"]
        ev = {"t": time.time(), "kind": "trigger", "sub": None, "title": f"触发: {t.get('name') or t['pattern']}", "detail": "", "line": line[:300]}
        self.counts["trigger"] += 1
        self.events.append(ev)
        bus.emit("health.event", ev)
        bus.emit("health.trigger", {"trigger": t, "line": line, "actions": acts})
        if "snapshot" in acts:
            before = [r[3] for r in list(self.recent)[-41:-1]]
            self._pending.append({"t": time.time(), "name": t.get("name") or t["pattern"], "line": line, "before": before, "after": [], "need": 30})

    def _save_snapshot(self, snap: dict) -> None:
        d = paths.ROOT / "logs" / "triggers"
        d.mkdir(parents=True, exist_ok=True)
        safe = re.sub(r"[^\w.-]+", "_", snap["name"])[:40]
        f = d / time.strftime(f"%Y%m%d-%H%M%S-{safe}.log", time.localtime(snap["t"]))
        body = [f"# 触发条件: {snap['name']}", f"# 时间: {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(snap['t']))}", "",
                *snap["before"], f">>> {snap['line']}", *snap["after"]]
        f.write_text("\n".join(body) + "\n", "utf-8")
        bus.emit("health.snapshot", {"file": str(f), "name": snap["name"]})

    # ------------------------------------------------------------ 输出
    def stats(self) -> dict:
        tags = sorted(({"tag": k, "E": v["E"], "W": v["W"], "I": v["I"], "D": v["D"] + v["V"], "total": sum(v.values())} for k, v in self.tags.items()),
                      key=lambda x: (-x["E"], -x["W"], -x["total"]))
        return {
            "started": self.started, "uptime": time.time() - self.started, "lines": self.lines,
            "counts": dict(self.counts), "levels": dict(self.levels), "tags": tags[:200],
            "heap_min": self.heap_min, "heap_last": self.heap_last, "last_boot_reason": self.last_boot_reason,
        }

    def _emit_stats(self, force: bool = False) -> None:
        now = time.time()
        if force or now - self._last_stats > 1.0:
            self._last_stats = now
            bus.emit("health.stats", self.stats())
        elif not getattr(self, "_trailing", None):
            # 节流期间最后一批也要送出
            def later():
                self._trailing = None
                self._emit_stats(force=True)

            self._trailing = threading.Timer(1.0, later)
            self._trailing.daemon = True
            self._trailing.start()

    def snapshot(self) -> dict:
        return {"stats": self.stats(), "events": list(self.events)}

    def tag_lines(self, tag: str | None, level: str | None = None, limit: int = 400) -> list[str]:
        out = [r[3] for r in self.recent if (tag is None or r[2] == tag) and (level is None or r[1] == level)]
        return out[-limit:]

    def report(self) -> Path:
        """汇出长时间测试报告 (HTML)."""
        st = self.stats()
        c = st["counts"]
        d = paths.ROOT / "reports"
        d.mkdir(exist_ok=True)
        f = d / time.strftime("health-%Y%m%d-%H%M%S.html")
        dur = st["uptime"]
        hrs = dur / 3600
        abnormal = sum(1 for e in self.events if e["kind"] == "boot" and e.get("sub") not in ("power", "tool", "sleep"))
        rows = "".join(
            f"<tr><td>{time.strftime('%m-%d %H:%M:%S', time.localtime(e['t']))}</td><td>{html.escape(KIND_LABEL.get(e['kind'], e['kind']))}</td>"
            f"<td>{html.escape(e['title'])}</td><td><code>{html.escape(e['line'])}</code></td></tr>" for e in self.events)
        tags = "".join(f"<tr><td>{html.escape(t['tag'])}</td><td>{t['E']}</td><td>{t['W']}</td><td>{t['I']}</td><td>{t['D']}</td></tr>" for t in st["tags"][:50])
        verdict = "通过" if not (c.get("crash") or abnormal or c.get("bootloop")) else "有异常"
        heap = f"{st['heap_min']:,} bytes" if st["heap_min"] else "— (未加入系统监控元件)"
        f.write_text(f"""<!DOCTYPE html><html lang="zh"><meta charset="utf-8"><title>ChipForge 健康报告</title>
<style>body{{font-family:system-ui,'Microsoft YaHei';margin:32px;color:#222}}table{{border-collapse:collapse;width:100%;margin:12px 0 28px}}
td,th{{border-bottom:1px solid #ddd;padding:6px 8px;text-align:left;font-size:13px;vertical-align:top}}code{{font-size:12px;word-break:break-all}}
.k{{display:inline-block;margin:0 18px 12px 0}}.k b{{display:block;font-size:26px}}.ok{{color:#1a7f37}}.bad{{color:#c62828}}</style>
<h1>板子健康报告 <span class="{'ok' if verdict == '通过' else 'bad'}">· {verdict}</span></h1>
<p>开始 {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(st['started']))} · 持续 {hrs:.2f} 小时 · 共 {st['lines']:,} 行输出</p>
<div class="k">当机<b>{c.get('crash', 0)}</b></div><div class="k">异常重开机<b>{abnormal}</b></div><div class="k">看门狗<b>{c.get('wdt', 0)}</b></div>
<div class="k">掉电<b>{c.get('brownout', 0)}</b></div><div class="k">重开机循环<b>{c.get('bootloop', 0)}</b></div><div class="k">Wi-Fi 断线<b>{c.get('wifi_down', 0)}</b></div>
<div class="k">错误 log<b>{st['levels'].get('E', 0)}</b></div><div class="k">警告 log<b>{st['levels'].get('W', 0)}</b></div><div class="k">最低可用内存<b style="font-size:18px">{heap}</b></div>
<h2>事件</h2><table><tr><th>时间</th><th>类型</th><th>事件</th><th>原始输出</th></tr>{rows or '<tr><td colspan=4>没有事件</td></tr>'}</table>
<h2>Log 统计 (依 TAG)</h2><table><tr><th>TAG</th><th>E</th><th>W</th><th>I</th><th>D/V</th></tr>{tags}</table>
<p style="color:#888">由 ChipForge 产生</p></html>""", "utf-8")
        return f

    def save_triggers(self, triggers: list[dict]) -> list[dict]:
        clean = []
        for t in triggers or []:
            if not t.get("pattern"):
                continue
            if t.get("regex"):
                re.compile(t["pattern"])  # 格式错误直接丢出给 UI
            clean.append({k: t.get(k) for k in ("id", "name", "pattern", "regex", "case", "enabled", "actions")})
        config.set("monitor.triggers", clean)
        self.reload_triggers()
        return clean


health = Health()

