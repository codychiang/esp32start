"""元件库: 把常用元件的驱动组件一键加入项目.

parts\\<id>\\part.json        元件说明、用法、需要的 IDF 组件 / 外部组件 / sdkconfig
parts\\<id>\\component\\      复制到 项目\\components\\cf_<id>\\
"""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

from .. import paths
from . import project

PARTS_DIR = paths.ROOT / "parts"


def list_parts() -> list[dict]:
    out = []
    for f in sorted(PARTS_DIR.glob("*/part.json")):
        try:
            p = json.loads(f.read_text("utf-8"))
        except ValueError:
            continue
        p["id"] = f.parent.name
        kc = f.parent / "component" / "Kconfig"
        p["pins"] = re.findall(r"config\s+(\w+)\s*\n\s*int\s+\"([^\"]+)\"", kc.read_text("utf-8")) if kc.exists() else []
        out.append(p)
    out.sort(key=lambda p: (p.get("order", 99), p["id"]))
    return out


def installed(name: str) -> list[str]:
    d = project.project_dir(name) / "components"
    return sorted(x.name[3:] for x in d.glob("cf_*") if x.is_dir()) if d.exists() else []


def _add_requires(cm: Path, comp: str) -> bool:
    """在 main/CMakeLists.txt 的 PRIV_REQUIRES / REQUIRES 加入元件. 没有列清单时 IDF 默认全部可见, 不需修改."""
    t = cm.read_text("utf-8")
    if re.search(rf"\b{re.escape(comp)}\b", t):
        return False
    m = re.search(r"(PRIV_REQUIRES|REQUIRES)([^)]*)", t)
    if not m:
        return False
    t = t[: m.end()] + f" {comp}" + t[m.end():]
    cm.write_text(t, "utf-8")
    return True


def _merge_managed(d: Path, deps: dict) -> None:
    if not deps:
        return
    f = d / "main" / "idf_component.yml"
    text = f.read_text("utf-8") if f.exists() else "dependencies:\n"
    if "dependencies:" not in text:
        text += "\ndependencies:\n"
    for k, v in deps.items():
        if k not in text:
            text = text.rstrip("\n") + f'\n  {k}: "{v}"\n'
    f.write_text(text, "utf-8")


def _merge_sdkconfig(d: Path, lines: list[str]) -> None:
    if not lines:
        return
    f = d / "sdkconfig.defaults"
    text = f.read_text("utf-8") if f.exists() else ""
    add = [ln for ln in lines if ln.split("=")[0] not in text]
    if add:
        text = text.rstrip("\n") + ("\n" if text else "") + "# --- ChipForge 元件库 ---\n" + "\n".join(add) + "\n"
        f.write_text(text, "utf-8")
    sdk = d / "sdkconfig"  # 已编译过的项目: 移除旧值让 defaults 生效
    if sdk.exists():
        keys = {ln.split("=")[0] for ln in lines}
        keep = [ln for ln in sdk.read_text("utf-8").splitlines() if not any(ln.startswith(k + "=") or ln == f"# {k} is not set" for k in keys)]
        sdk.write_text("\n".join(keep) + "\n", "utf-8")


def add_part(name: str, part_id: str) -> dict:
    src = PARTS_DIR / Path(part_id).name
    meta_f = src / "part.json"
    if not meta_f.exists():
        raise ValueError("元件不存在")
    meta = json.loads(meta_f.read_text("utf-8"))
    d = project.project_dir(name)
    comp = f"cf_{part_id}"
    dst = d / "components" / comp
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src / "component", dst)
    changed = ["components/" + comp]
    if _add_requires(d / "main" / "CMakeLists.txt", comp):
        changed.append("main/CMakeLists.txt")
    if meta.get("managed"):
        _merge_managed(d, meta["managed"])
        changed.append("main/idf_component.yml")
    if meta.get("sdkconfig"):
        _merge_sdkconfig(d, meta["sdkconfig"])
        changed.append("sdkconfig.defaults")
    return {"ok": True, "component": comp, "changed": changed, "usage": meta.get("usage", ""), "title": meta.get("title")}


def remove_part(name: str, part_id: str) -> dict:
    d = project.project_dir(name)
    comp = f"cf_{Path(part_id).name}"
    shutil.rmtree(d / "components" / comp, ignore_errors=True)
    cm = d / "main" / "CMakeLists.txt"
    t = cm.read_text("utf-8")
    cm.write_text(re.sub(rf"\s+{re.escape(comp)}\b", "", t), "utf-8")
    return {"ok": True}
