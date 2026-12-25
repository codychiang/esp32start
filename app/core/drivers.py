"""USB 驱动检查与安装.

- ESP32-S3/C3/C6 内置 USB-Serial-JTAG (303A:1001):
    介面 0/1 (CDC 串口) 用 Windows 内建 usbser，不用装；
    介面 2 (JTAG) 要 WinUSB，OpenOCD 才能用 → 乐鑫 idf-env `driver install --espressif`
- CP210x → idf-env --silabs；FTDI → idf-env --ftdi
- WCH CH340/CH343/CH9102 → 只能到沁恒官网下载 (idf-env 不含)
- CH347 JTAG → Zadig 换 WinUSB (见 ports.ch347_status)
"""

from __future__ import annotations

import ctypes
import re
import time
from ctypes import wintypes

from .. import paths
from .runner import Task, TaskFailed, tasks

IDF_ENV_URL = "https://dl.espressif.com/dl/idf-env/idf-env.exe"
IDF_ENV = paths.TOOLS_DIR / "idf-env" / "idf-env.exe"
LIBUSB_SERVICES = {"winusb", "libusbk", "libusb0"}
WCH_LINKS = {
    "7523": ("CH340", "https://www.wch.cn/downloads/CH341SER_EXE.html"),
    "55D3": ("CH343", "https://www.wch.cn/downloads/CH343SER_EXE.html"),
    "55D4": ("CH9102", "https://www.wch.cn/downloads/CH343SER_EXE.html"),
}


def _usb_items() -> list[dict]:
    from .convert import _pnp_usb  # noqa: PLC0415

    return _pnp_usb()


def status() -> dict:
    """回传每个相关装置的驱动状况与建议动作."""
    checks: list[dict] = []
    seen: set[str] = set()
    for it in _usb_items():
        did = (it.get("DeviceID") or "").upper()
        m = re.search(r"VID_([0-9A-F]{4})&PID_([0-9A-F]{4})(?:&MI_(\d\d))?", did)
        if not m:
            continue
        vid, pid, mi = m.groups()
        svc = (it.get("Service") or "").lower()
        prob = int(it.get("ConfigManagerErrorCode") or 0)
        name = it.get("Name") or ""
        if (vid, pid) == ("303A", "1001"):
            if mi == "00" and "esp-serial" not in seen:
                seen.add("esp-serial")
                ok = prob == 0 and svc in ("usbser", "")
                checks.append({"id": "esp-serial", "title": "ESP USB 串口 (烧录 / 监视器)", "ok": ok,
                               "detail": "Windows 内建驱动，可正常使用" if ok else f"装置有问题 (代码 {prob}, 驱动 {svc or '无'})",
                               "fix": None if ok else {"type": "install", "kind": "espressif", "label": "安装乐鑫驱动"}})
            elif mi == "02" and "esp-jtag" not in seen:
                seen.add("esp-jtag")
                ok = prob == 0 and svc in LIBUSB_SERVICES
                checks.append({"id": "esp-jtag", "title": "ESP USB-JTAG 介面 (断点除错)", "ok": ok,
                               "detail": f"已安装 WinUSB ({svc})" if ok else "尚未安装 WinUSB 驱动，OpenOCD 会报 LIBUSB_ERROR_NOT_FOUND。烧录不受影响，要用 JTAG 除错才需要。",
                               "fix": None if ok else {"type": "install", "kind": "espressif", "label": "安装 JTAG 驱动"}})
        elif vid == "10C4" and prob and "silabs" not in seen:
            seen.add("silabs")
            checks.append({"id": "silabs", "title": f"CP210x 串口 ({name})", "ok": False, "detail": f"驱动未安装或有问题 (代码 {prob})",
                           "fix": {"type": "install", "kind": "silabs", "label": "安装 Silabs 驱动"}})
        elif vid == "0403" and prob and "ftdi" not in seen:
            seen.add("ftdi")
            checks.append({"id": "ftdi", "title": f"FTDI ({name})", "ok": False, "detail": f"驱动未安装或有问题 (代码 {prob})",
                           "fix": {"type": "install", "kind": "ftdi", "label": "安装 FTDI 驱动"}})
        elif vid == "1A86" and pid in WCH_LINKS and prob and pid not in seen:
            seen.add(pid)
            chip, url = WCH_LINKS[pid]
            checks.append({"id": f"wch-{pid}", "title": f"{chip} 串口", "ok": False, "detail": f"驱动未安装或有问题 (代码 {prob})，请到沁恒官网下载安装",
                           "fix": {"type": "link", "url": url, "label": f"下载 {chip} 驱动"}})
    return {"checks": checks, "all_ok": all(c["ok"] for c in checks), "idf_env": IDF_ENV.exists()}


# ---------------------------------------------------------------- 以系统管理员身分执行并等待
class _SEI(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("fMask", ctypes.c_ulong), ("hwnd", wintypes.HWND), ("lpVerb", wintypes.LPCWSTR),
                ("lpFile", wintypes.LPCWSTR), ("lpParameters", wintypes.LPCWSTR), ("lpDirectory", wintypes.LPCWSTR), ("nShow", ctypes.c_int),
                ("hInstApp", wintypes.HINSTANCE), ("lpIDList", ctypes.c_void_p), ("lpClass", wintypes.LPCWSTR), ("hkeyClass", wintypes.HKEY),
                ("dwHotKey", wintypes.DWORD), ("hIcon", wintypes.HANDLE), ("hProcess", wintypes.HANDLE)]


def run_elevated(exe: str, params: str, timeout: float = 600) -> int:
    """UAC 提升权限执行并等待结束，回传 exit code；使用者拒绝 UAC 时回传 -1."""
    sei = _SEI(cbSize=ctypes.sizeof(_SEI), fMask=0x40, lpVerb="runas", lpFile=exe, lpParameters=params, nShow=0)  # SEE_MASK_NOCLOSEPROCESS
    if not ctypes.windll.shell32.ShellExecuteExW(ctypes.byref(sei)):
        return -1
    k32 = ctypes.windll.kernel32
    k32.WaitForSingleObject(sei.hProcess, int(timeout * 1000))
    code = wintypes.DWORD()
    k32.GetExitCodeProcess(sei.hProcess, ctypes.byref(code))
    k32.CloseHandle(sei.hProcess)
    return int(code.value)


FLAGS = {"espressif": "--espressif", "silabs": "--silabs", "ftdi": "--ftdi"}


def install(kinds: list[str]) -> dict:
    flags = [FLAGS[k] for k in kinds if k in FLAGS]
    if not flags:
        return {"ok": False, "error": "没有可自动安装的驱动"}

    def job(task: Task):
        if not IDF_ENV.exists():
            from .download import download  # noqa: PLC0415

            task.info("下载乐鑫驱动安装工具 idf-env.exe …")
            download(task, IDF_ENV_URL, IDF_ENV, label="idf-env")
        log = paths.ROOT / "logs" / "driver-install.log"
        log.parent.mkdir(exist_ok=True)
        log.unlink(missing_ok=True)
        task.info("请在 Windows 跳出的「使用者帐户控制」视窗按「是」…")
        params = f'/c ""{IDF_ENV}" driver install {" ".join(flags)} --verbose > "{log}" 2>&1"'
        t0 = time.time()
        code = run_elevated("cmd.exe", params)
        if code == -1:
            raise TaskFailed("没有取得系统管理员权限 (UAC 被取消)")
        if log.exists():
            for line in log.read_text("utf-8", errors="replace").splitlines():
                if line.strip():
                    task.log(line)
        if code != 0:
            raise TaskFailed(f"驱动安装程序结束代码 {code}")
        task.info(f"✔ 驱动安装完成 ({time.time() - t0:.0f} 秒)。如果装置仍显示有问题，请拔插一次 USB。")
        return status()

    return tasks.start("driver-install", "安装 USB 驱动 (" + ", ".join(kinds) + ")", job)
