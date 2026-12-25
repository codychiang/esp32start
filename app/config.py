"""config.json 读写 (执行绪安全, 原子写入)."""

from __future__ import annotations

import copy
import json
import os
import threading
from typing import Any

from . import paths

DEFAULTS: dict[str, Any] = {
    "language": "zh-CN",
    "theme": "dark",
    "mirror": "global",  # global | cn
    "idf": {
        "active": None,  # 例如 "v5.5.7"
        "installed": {},  # version -> {"path": ..., "targets": [...], "installed_at": ...}
        "env_cache": {},  # version -> {env dict}
    },
    "wizard": {
        "version": "v5.5.7",
        "targets": ["esp32s3"],
        "steps": {},  # step_id -> "done" | "failed"
    },
    "boards": [
        {"id": "default", "name": "我的 ESP32-S3", "target": "esp32s3", "port": "", "baud": 115200, "jtag": "builtin"}
    ],
    "active_board": "default",
    "active_project": None,
    "monitor": {"baud": 115200, "auto_open_after_flash": True, "decode_backtrace": True},
    "ota": {"host": ""},
    "update": {"manifest_url": ""},
    "window": {"width": 1320, "height": 860, "x": None, "y": None, "maximized": False},
    "onboarded": False,
    "last_seen_version": None,
}


def _merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


class Config:
    def __init__(self, file=paths.CONFIG_FILE):
        self.file = file
        self._lock = threading.RLock()
        self.data = copy.deepcopy(DEFAULTS)
        self.load()

    def load(self) -> None:
        with self._lock:
            if self.file.exists():
                try:
                    self.data = _merge(DEFAULTS, json.loads(self.file.read_text("utf-8")))
                except (OSError, ValueError):
                    bak = self.file.with_suffix(".broken.json")
                    os.replace(self.file, bak)

    def save(self) -> None:
        with self._lock:
            self.file.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.file.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=2), "utf-8")
            os.replace(tmp, self.file)

    def get(self, dotted: str, default: Any = None) -> Any:
        with self._lock:
            cur: Any = self.data
            for part in dotted.split("."):
                if not isinstance(cur, dict) or part not in cur:
                    return default
                cur = cur[part]
            return copy.deepcopy(cur)

    def set(self, dotted: str, value: Any, save: bool = True) -> None:
        with self._lock:
            parts = dotted.split(".")
            cur = self.data
            for part in parts[:-1]:
                cur = cur.setdefault(part, {})
            cur[parts[-1]] = value
            if save:
                self.save()

    # ---- 便利方法 ----
    def active_board(self) -> dict:
        boards = self.get("boards", [])
        bid = self.get("active_board")
        for b in boards:
            if b.get("id") == bid:
                return b
        return boards[0] if boards else copy.deepcopy(DEFAULTS["boards"][0])

    def update_board(self, board: dict) -> None:
        with self._lock:
            boards = self.data.setdefault("boards", [])
            for i, b in enumerate(boards):
                if b.get("id") == board.get("id"):
                    boards[i] = {**b, **board}
                    break
            else:
                boards.append(board)
            self.save()


config = Config()
