"""Python → JavaScript 事件推送.

后台执行绪调用 bus.emit(type, payload); 一个 flush 执行绪每 40ms 把累积的事件
批次送进 webview (window.cf.dispatch([...])). 大量日志不会卡住界面.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from collections import deque
from typing import Any, Callable

log = logging.getLogger(__name__)


class EventBus:
    def __init__(self, interval: float = 0.04, max_batch: int = 2000):
        self._window = None
        self._queue: deque[dict] = deque()
        self._lock = threading.Lock()
        self._interval = interval
        self._max_batch = max_batch
        self._listeners: list[Callable[[str, Any], None]] = []
        self._thread = threading.Thread(target=self._loop, name="event-flush", daemon=True)
        self._running = False

    def attach(self, window) -> None:
        self._window = window
        if not self._running:
            self._running = True
            self._thread.start()

    def subscribe(self, fn: Callable[[str, Any], None]) -> None:
        """Python 端监听 (测试与 CLI 模式使用)."""
        self._listeners.append(fn)

    def emit(self, type_: str, payload: Any = None) -> None:
        for fn in self._listeners:
            try:
                fn(type_, payload)
            except Exception:  # noqa: BLE001
                log.exception("listener failed")
        if self._window is None:
            return
        with self._lock:
            self._queue.append({"type": type_, "data": payload})

    def _loop(self) -> None:
        while self._running:
            time.sleep(self._interval)
            with self._lock:
                if not self._queue:
                    continue
                batch = [self._queue.popleft() for _ in range(min(len(self._queue), self._max_batch))]
            try:
                js = "window.cf && window.cf.dispatch(" + json.dumps(batch, ensure_ascii=False) + ")"
                self._window.evaluate_js(js)
            except Exception:  # noqa: BLE001 - 视窗关闭时会失败
                log.debug("evaluate_js failed", exc_info=True)

    def stop(self) -> None:
        self._running = False


bus = EventBus()
