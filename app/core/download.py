"""可续传、带进度与 SHA256 验证的下载器, 以及带进度的 zip 解压缩."""

from __future__ import annotations

import hashlib
import os
import shutil
import ssl
import time
import urllib.request
import zipfile
from pathlib import Path

from .. import __version__
from .runner import Task, TaskFailed

UA = f"ChipForge/{__version__}"


def http_get_text(url: str, timeout: float = 15) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout, context=ssl.create_default_context()) as r:
        return r.read().decode("utf-8", errors="replace")


def download(task: Task, url: str, dest: Path, sha256: str | None = None, label: str = "下载") -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(dest.suffix + ".part")
    if dest.exists():
        task.info(f"已存在，跳过下载: {dest.name}")
        return dest
    for attempt in range(1, 6):
        task.check_cancel()
        have = part.stat().st_size if part.exists() else 0
        headers = {"User-Agent": UA}
        if have:
            headers["Range"] = f"bytes={have}-"
        task.info(f"{label}: {url}" + (f" (续传 {have/1e6:.1f} MB)" if have else ""))
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=30, context=ssl.create_default_context()) as r:
                if have and r.status != 206:
                    have = 0  # 服务器不支持续传
                total = r.length + have if r.length is not None else None
                mode = "ab" if have else "wb"
                with open(part, mode) as f:
                    got, t0, last = have, time.time(), 0.0
                    while True:
                        task.check_cancel()
                        chunk = r.read(1 << 20)
                        if not chunk:
                            break
                        f.write(chunk)
                        got += len(chunk)
                        now = time.time()
                        if now - last > 0.3:
                            last = now
                            speed = (got - have) / max(now - t0, 0.001)
                            pct = got * 100 / total if total else None
                            eta = (total - got) / speed if total and speed > 0 else None
                            task.progress(
                                pct,
                                f"{label} {got/1e6:,.0f}/{(total or 0)/1e6:,.0f} MB · {speed/1e6:.1f} MB/s"
                                + (f" · 剩余 {_fmt_eta(eta)}" if eta else ""),
                            )
                if total and got < total:
                    raise OSError(f"下载不完整 {got}/{total}")
            break
        except OSError as e:
            if task.cancelled:
                raise
            task.log(f"下载中断 (第 {attempt} 次): {e}", "warn")
            time.sleep(min(2 * attempt, 10))
    else:
        raise TaskFailed("下载失败，已重试 5 次。请检查网络，或在设定中切换下载镜像。")
    if sha256:
        task.info("验证 SHA256 ...")
        if file_sha256(part).lower() != sha256.lower():
            part.unlink(missing_ok=True)
            raise TaskFailed("SHA256 不符，档案可能损坏，已删除，请重试。")
    os.replace(part, dest)
    return dest


def file_sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _fmt_eta(s: float) -> str:
    s = int(s)
    return f"{s // 60} 分 {s % 60:02d} 秒" if s >= 60 else f"{s} 秒"


def extract_zip(task: Task, zip_path: Path, dest: Path, strip_root: bool = True) -> Path:
    """解压缩到 dest. strip_root=True 时去掉 zip 内唯一的顶层资料夹."""
    tmp = dest.with_name(dest.name + ".extracting")
    if tmp.exists():
        shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    try:
        zf = zipfile.ZipFile(zip_path)
    except zipfile.BadZipFile as e:
        zip_path.unlink(missing_ok=True)
        raise TaskFailed("zip 档案损坏，已删除，请重新下载。") from e
    with zf:
        members = zf.infolist()
        total = sum(m.file_size for m in members) or 1
        done, last = 0, 0.0
        for i, m in enumerate(members):
            task.check_cancel()
            zf.extract(m, _long(tmp))
            done += m.file_size
            now = time.time()
            if now - last > 0.3:
                last = now
                task.progress(done * 100 / total, f"解压缩 {i + 1:,}/{len(members):,} 个档案")
    root = tmp
    if strip_root:
        children = list(tmp.iterdir())
        if len(children) == 1 and children[0].is_dir():
            root = children[0]
    if dest.exists():
        shutil.rmtree(_long(dest))
    shutil.move(str(root), str(dest))
    shutil.rmtree(tmp, ignore_errors=True)
    return dest


def _long(p: Path) -> str:
    """Windows 长路径前缀."""
    s = str(p.resolve())
    if os.name == "nt" and not s.startswith("\\\\?\\"):
        return "\\\\?\\" + s
    return s
