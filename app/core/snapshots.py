"""项目存档点: 不需要 Git 的简单版本管理.

data\\snapshots\\<项目>\\<id>.zip + index.json
- 只存原始码与设定 (排除 build、managed_components 等可重建的内容)
- 还原前会自动替目前状态再存一份, 所以还原永远可以反悔
- 编译前自动存档 (内容与上一份相同时略过)
"""

from __future__ import annotations

import difflib
import hashlib
import json
import os
import shutil
import time
import zipfile
from pathlib import Path

from .. import paths
from ..config import config
from . import project

EXCLUDE_DIRS = {"build", "managed_components", ".git", "__pycache__", ".cache"}
EXCLUDE_FILES = {"sdkconfig.old"}
MAX_FILE = 5 * 1024 * 1024
MAX_AUTO = 30
TEXT_EXT = {".c", ".h", ".cpp", ".hpp", ".cc", ".txt", ".cmake", ".csv", ".yml", ".yaml", ".json", ".md", ".projbuild", ".defaults", ".py", ".s", ".S", ".ld", ""}


def _dir(name: str) -> Path:
    return paths.DATA_DIR / "snapshots" / name


def _index_file(name: str) -> Path:
    return _dir(name) / "index.json"


def _load(name: str) -> list[dict]:
    try:
        return json.loads(_index_file(name).read_text("utf-8"))
    except (OSError, ValueError):
        return []


def _save(name: str, items: list[dict]) -> None:
    _dir(name).mkdir(parents=True, exist_ok=True)
    _index_file(name).write_text(json.dumps(items, ensure_ascii=False, indent=1), "utf-8")


def tracked_files(d: Path) -> dict[str, Path]:
    out: dict[str, Path] = {}
    for root, dirs, files in os.walk(d):
        dirs[:] = [x for x in dirs if x not in EXCLUDE_DIRS and not x.startswith("build")]
        for f in files:
            p = Path(root, f)
            if f in EXCLUDE_FILES or p.stat().st_size > MAX_FILE:
                continue
            out[p.relative_to(d).as_posix()] = p
    return out


def _hash(b: bytes) -> str:
    return hashlib.sha1(b).hexdigest()


def fingerprint(d: Path) -> dict[str, str]:
    return {rel: _hash(p.read_bytes()) for rel, p in sorted(tracked_files(d).items())}


def create(name: str, label: str = "", auto: bool = False) -> dict | None:
    d = project.project_dir(name)
    fp = fingerprint(d)
    items = _load(name)
    total_fp = _hash(json.dumps(fp, sort_keys=True).encode())
    if auto and items and items[0].get("fingerprint") == total_fp:
        return None  # 没有变更, 不重复存
    sid = time.strftime("%Y%m%d-%H%M%S") + ("-auto" if auto else "")
    _dir(name).mkdir(parents=True, exist_ok=True)
    base, n = sid, 1
    while (_dir(name) / f"{sid}.zip").exists():
        n += 1
        sid = f"{base}-{n}"
    zpath = _dir(name) / f"{sid}.zip"
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for rel, p in tracked_files(d).items():
            z.write(p, rel)
        z.writestr(".chipforge-fingerprint.json", json.dumps(fp))
    rec = {
        "id": sid,
        "label": label or ("编译前自动存档" if auto else "手动存档"),
        "created": time.time(),
        "auto": auto,
        "files": len(fp),
        "size": zpath.stat().st_size,
        "fingerprint": total_fp,
    }
    items.insert(0, rec)
    autos = [i for i in items if i.get("auto")]
    for old in autos[MAX_AUTO:]:
        (_dir(name) / f"{old['id']}.zip").unlink(missing_ok=True)
        items.remove(old)
    _save(name, items)
    return rec


def auto_before_build(name: str) -> dict | None:
    if not config.get("snapshots.auto_before_build", True):
        return None
    try:
        return create(name, auto=True)
    except (OSError, ValueError):
        return None


def list_snapshots(name: str) -> list[dict]:
    return _load(name)


def _zip(name: str, sid: str) -> zipfile.ZipFile:
    p = _dir(name) / f"{Path(sid).name}.zip"
    if not p.exists():
        raise ValueError("存档点不存在")
    return zipfile.ZipFile(p)


def diff(name: str, sid: str) -> dict:
    """比较存档点与目前档案: 新增 / 删除 / 修改."""
    d = project.project_dir(name)
    with _zip(name, sid) as z:
        old = json.loads(z.read(".chipforge-fingerprint.json"))
    cur = fingerprint(d)
    added = sorted(k for k in cur if k not in old)
    removed = sorted(k for k in old if k not in cur)
    modified = sorted(k for k in cur if k in old and cur[k] != old[k])
    return {"added": added, "removed": removed, "modified": modified, "same": not (added or removed or modified)}


def file_diff(name: str, sid: str, rel: str) -> dict:
    d = project.project_dir(name)
    with _zip(name, sid) as z:
        try:
            old = z.read(rel)
        except KeyError:
            old = b""
    cur_p = d / rel
    cur = cur_p.read_bytes() if cur_p.exists() else b""
    if Path(rel).suffix not in TEXT_EXT:
        return {"binary": True, "text": ""}
    a = old.decode("utf-8", "replace").splitlines()
    b = cur.decode("utf-8", "replace").splitlines()
    text = "\n".join(difflib.unified_diff(a, b, f"存档点/{rel}", f"目前/{rel}", lineterm="", n=3))
    return {"binary": False, "text": text}


def restore(name: str, sid: str) -> dict:
    d = project.project_dir(name)
    safety = create(name, label=f"还原 {sid} 之前的自动备份")
    with _zip(name, sid) as z:
        members = [m for m in z.namelist() if m != ".chipforge-fingerprint.json"]
        # 删除目前追踪中的档案, 再解出存档点内容 (build 等不受影响)
        for p in tracked_files(d).values():
            p.unlink(missing_ok=True)
        for m in members:
            target = (d / m).resolve()
            if not str(target).startswith(str(d.resolve())):
                continue  # 防止路径穿越
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(m) as src, open(target, "wb") as dst:
                shutil.copyfileobj(src, dst)
    # 清掉空资料夹
    for root, dirs, files in sorted(os.walk(d), key=lambda x: -len(x[0])):
        if Path(root) != d and not dirs and not files and Path(root).name not in EXCLUDE_DIRS:
            try:
                Path(root).rmdir()
            except OSError:
                pass
    return {"ok": True, "restored": sid, "backup": safety["id"] if safety else None, "files": len(members)}


def delete(name: str, sid: str) -> None:
    items = [i for i in _load(name) if i["id"] != sid]
    (_dir(name) / f"{Path(sid).name}.zip").unlink(missing_ok=True)
    _save(name, items)


def rename(name: str, sid: str, label: str) -> None:
    items = _load(name)
    for i in items:
        if i["id"] == sid:
            i["label"] = label[:80]
            i["auto"] = False  # 命名后视为手动存档, 不会被自动清理
    _save(name, items)
