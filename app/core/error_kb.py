"""错误知识库: 把常见错误讯息对应到中文原因与解法."""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

_KB_FILE = Path(__file__).with_name("error_kb.json")
_ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


@lru_cache(maxsize=1)
def entries() -> list[dict]:
    items = json.loads(_KB_FILE.read_text("utf-8"))
    for it in items:
        it["_re"] = re.compile(it["pattern"], re.IGNORECASE)
    return items


def match(line: str) -> dict | None:
    if not line or len(line) > 2000:
        return None
    clean = _ANSI.sub("", line)
    for it in entries():
        m = it["_re"].search(clean)
        if m:
            return {
                "id": it["id"],
                "title": it["title"],
                "cause": it["cause"],
                "fix": it["fix"],
                "severity": it.get("severity", "error"),
                "line": clean.strip(),
            }
    return None


def all_entries() -> list[dict]:
    return [{k: v for k, v in it.items() if not k.startswith("_")} for it in entries()]
