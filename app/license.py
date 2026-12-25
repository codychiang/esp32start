"""授权介面 (保留位置).

ChipForge 目前为自用，不做授权检查; 若日后要商业发行, 在这里实作
序号验证 / 线上启用, 并让 api.Api.app_info() 回传授权状态即可, 其他模组不需改动.
"""

from __future__ import annotations


def status() -> dict:
    return {"edition": "Personal", "licensed": True, "owner": None, "features": "all"}


def activate(_key: str) -> dict:
    return {"ok": False, "error": "此版本不需要启用"}
