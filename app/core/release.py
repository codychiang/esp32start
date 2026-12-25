"""固件发布 (合并 bin + 说明) 与 量产烧录站 (多串口并行烧录 + 纪录)."""

from __future__ import annotations

import csv
import hashlib
import json
import re
import shutil
import threading
import time
import zipfile
from pathlib import Path

from .. import paths
from ..events import bus
from . import idf_env, project
from .runner import Task, TaskFailed, tasks
from .serial_monitor import monitor

PCT = re.compile(r"(\d{1,3}(?:\.\d+)?)\s?%")
MAC = re.compile(r"MAC:\s*([0-9a-fA-F:]{17})")
CHIP = re.compile(r"(?:Chip is|Chip type:)\s*([^\r\n(]+)")


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def build_info(name: str) -> dict:
    d = project.project_dir(name)
    b = d / "build"
    try:
        fa = json.loads((b / "flasher_args.json").read_text("utf-8"))
        desc = json.loads((b / "project_description.json").read_text("utf-8"))
    except (OSError, ValueError) as e:
        raise ValueError("请先编译项目 (找不到 build\\flasher_args.json)") from e
    return {"dir": d, "build": b, "flasher": fa, "desc": desc}


def list_releases(name: str) -> list[dict]:
    d = project.project_dir(name) / "release"
    out = []
    if d.exists():
        for m in sorted(d.glob("*/manifest.json"), key=lambda p: p.stat().st_mtime, reverse=True):
            try:
                info = json.loads(m.read_text("utf-8"))
                info["folder"] = str(m.parent)
                zipf = m.parent.with_suffix(".zip")
                info["zip"] = str(zipf) if zipf.exists() else None
                out.append(info)
            except ValueError:
                continue
    return out


def make_release(name: str, notes: str = "") -> dict:
    def job(task: Task):
        info = build_info(name)
        fa, desc, b = info["flasher"], info["desc"], info["build"]
        chip = fa.get("extra_esptool_args", {}).get("chip") or desc.get("target") or "esp32"
        fs = fa.get("flash_settings", {})
        version = desc.get("project_version") or "0.0.0"
        target = desc.get("target", chip)
        stamp = time.strftime("%Y%m%d")
        base = f"{name}-v{version}-{target}-{stamp}"
        out = info["dir"] / "release" / base
        if out.exists():
            shutil.rmtree(out)
        out.mkdir(parents=True)
        merged = out / f"{base}-merged.bin"
        files = sorted(fa["flash_files"].items(), key=lambda kv: int(kv[0], 16))
        args = [*paths.module_cmd("esptool"), "--chip", chip, "merge-bin", "-o", str(merged)]
        for k, flag in (("flash_mode", "--flash-mode"), ("flash_size", "--flash-size"), ("flash_freq", "--flash-freq")):
            if fs.get(k):
                args += [flag, fs[k]]
        for off, f in files:
            args += [off, str(b / f)]
        task.info(f"合并 {len(files)} 个分区映像 → {merged.name}")
        task.run(args, cwd=b)
        app_bin = b / desc["app_bin"] if desc.get("app_bin") else None
        if app_bin and app_bin.exists():
            shutil.copy(app_bin, out / f"{base}-app-ota.bin")
        elf = b / desc.get("app_elf", "")
        if elf.is_file():
            shutil.copy(elf, out / f"{base}.elf")  # 给除错/回溯解码用, 不要交给客户
        manifest = {
            "project": name,
            "version": version,
            "target": target,
            "chip": chip,
            "idf_version": desc.get("git_revision") or idf_env.active_version(),
            "built": time.strftime("%Y-%m-%d %H:%M:%S"),
            "flash": {"mode": fs.get("flash_mode"), "size": fs.get("flash_size"), "freq": fs.get("flash_freq")},
            "merged_bin": merged.name,
            "merged_size": merged.stat().st_size,
            "merged_sha256": _sha256(merged),
            "partitions": [{"offset": o, "file": f} for o, f in files],
            "notes": notes,
        }
        (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), "utf-8")
        (out / "烧录说明.txt").write_text(_readme(manifest), "utf-8-sig")
        task.info("打包 zip (不含 .elf)")
        zpath = out.with_suffix(".zip")
        with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
            for f in out.iterdir():
                if f.suffix != ".elf":
                    z.write(f, f"{base}/{f.name}")
        task.info(f"✔ 发布完成：{zpath}")
        task.info(f"   合并固件 {manifest['merged_size']/1024:.0f} KB · SHA256 {manifest['merged_sha256'][:16]}…")
        return {"folder": str(out), "zip": str(zpath), "merged": str(merged)}

    return tasks.start("release", f"发布固件 · {name}", job, group="idf")


def _readme(m: dict) -> str:
    return f"""{m['project']} 固件 v{m['version']}  ({m['target']})
产生时间：{m['built']}
ESP-IDF：{m['idf_version']}
合并固件：{m['merged_bin']}  ({m['merged_size']:,} bytes)
SHA256：{m['merged_sha256']}
{('更新说明：' + chr(10) + m['notes'] + chr(10)) if m['notes'] else ''}
================ 烧录方式 ================

这个 *-merged.bin 已包含 bootloader、分区表与程序，一律写到位址 0x0。

方式 1：ChipForge
  芯片工具箱 → 烧录 .bin → 选择此档案，位址 0x0 → 烧录
  （大量生产请用「量产烧录站」）

方式 2：esptool 指令
  python -m esptool --chip {m['chip']} --port COM5 -b 921600 write-flash 0x0 {m['merged_bin']}

方式 3：乐鑫 Flash Download Tool (Windows 图形界面)
  选择芯片 {m['target'].upper()}，加入 {m['merged_bin']}，位址 0x0，按 START

烧录失败时：按住 BOOT 键，按一下 RST，放开 BOOT 后再试一次。

*-app-ota.bin 只有程序本身，供 OTA 无线更新使用，不要直接写到 0x0。
"""


# ======================================================================== 量产烧录站
class Production:
    def __init__(self):
        self.state: dict[str, dict] = {}
        self.counter = {"ok": 0, "fail": 0}
        self._lock = threading.Lock()

    def log_file(self) -> Path:
        d = paths.DATA_DIR / "production"
        d.mkdir(parents=True, exist_ok=True)
        return d / time.strftime("production-%Y%m%d.csv")

    def _emit(self, port: str, **kw) -> None:
        self.state.setdefault(port, {}).update(kw, port=port)
        bus.emit("prod.port", self.state[port])

    def start(self, ports: list[str], bin_path: str, erase: bool = False, baud: int = 921600) -> dict:
        b = Path(bin_path)
        if not b.exists():
            return {"ok": False, "error": "固件档不存在"}
        ports = [p for p in dict.fromkeys(ports) if p]
        if not ports:
            return {"ok": False, "error": "请至少选择一个串口"}
        sha = _sha256(b)

        def job(task: Task):
            for p in ports:
                monitor.release(p)
                self._emit(p, status="waiting", pct=0, mac=None, chip=None, error=None)
            results: dict[str, bool] = {}

            def flash_one(port: str):
                t0 = time.time()
                info: dict = {}
                self._emit(port, status="flashing", pct=0)

                def on_line(line, _t):
                    m = MAC.search(line)
                    if m:
                        info["mac"] = m.group(1)
                        self._emit(port, mac=info["mac"])
                    m = CHIP.search(line)
                    if m and "chip" not in info:
                        info["chip"] = m.group(1).strip()
                        self._emit(port, chip=info["chip"])
                    m = PCT.search(line)
                    if m and ("Writing" in line or "Erasing" in line):
                        self._emit(port, pct=float(m.group(1)))

                args = [*paths.module_cmd("esptool"), "--port", port, "-b", str(baud), "write-flash"]
                if erase:
                    args.append("--erase-all")
                args += ["0x0", str(b)]
                try:
                    rc = task.run(args, on_line=on_line, check=False, echo=False)
                except Exception as e:  # noqa: BLE001
                    rc, info["error"] = -1, str(e)
                ok = rc == 0
                results[port] = ok
                self.counter["ok" if ok else "fail"] += 1
                self._emit(port, status="ok" if ok else "fail", pct=100 if ok else self.state[port].get("pct", 0),
                           error=None if ok else (info.get("error") or "烧录失败，请看日志"))
                self._write_log(port, info, b, sha, ok, time.time() - t0)

            threads = [threading.Thread(target=flash_one, args=(p,), daemon=True) for p in ports]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            ok = sum(results.values())
            task.info(f"完成：成功 {ok} / {len(ports)}")
            if ok < len(ports):
                raise TaskFailed(f"{len(ports) - ok} 个串口烧录失败")
            return {"ok": ok, "total": len(ports)}

        return tasks.start("production", f"量产烧录 ×{len(ports)}", job, group="serial")

    def _write_log(self, port: str, info: dict, b: Path, sha: str, ok: bool, secs: float) -> None:
        with self._lock:  # 多个串口同时完成时避免互相覆盖
            self._write_row(port, info, b, sha, ok, secs)

    def _write_row(self, port: str, info: dict, b: Path, sha: str, ok: bool, secs: float) -> None:
        f = self.log_file()
        new = not f.exists()
        with open(f, "a", newline="", encoding="utf-8-sig") as fh:
            w = csv.writer(fh)
            if new:
                w.writerow(["时间", "串口", "MAC", "芯片", "固件", "SHA256", "结果", "秒数"])
            w.writerow([time.strftime("%Y-%m-%d %H:%M:%S"), port, info.get("mac", ""), info.get("chip", ""), b.name, sha[:16], "成功" if ok else "失败", f"{secs:.1f}"])

    def records(self, limit: int = 200) -> dict:
        f = self.log_file()
        rows = []
        if f.exists():
            with open(f, encoding="utf-8-sig") as fh:
                rows = list(csv.reader(fh))[1:]
        return {"file": str(f), "rows": rows[-limit:][::-1], "counter": self.counter, "today_ok": sum(1 for r in rows if r[6] == "成功")}


production = Production()
