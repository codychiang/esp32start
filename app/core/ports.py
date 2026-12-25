"""串口列举、USB 晶片辨识、驱动问题侦测、可能占用串口的进程."""

from __future__ import annotations

import json
import subprocess

import psutil
from serial.tools import list_ports

from .runner import CREATE_NO_WINDOW, decode

KNOWN = {
    (0x10C4, 0xEA60): ("CP210x", "Silicon Labs CP210x USB-UART"),
    (0x10C4, 0xEA70): ("CP2105", "Silicon Labs CP2105"),
    (0x1A86, 0x7523): ("CH340", "WCH CH340"),
    (0x1A86, 0x55D4): ("CH9102", "WCH CH9102/CH343"),
    (0x1A86, 0x55D3): ("CH343", "WCH CH343"),
    (0x1A86, 0x55DD): ("CH347", "WCH CH347T (UART + JTAG/SWD)"),
    (0x1A86, 0x55DE): ("CH347", "WCH CH347F (UART + JTAG/SWD)"),
    (0x1A86, 0x55E7): ("CH347", "WCH CH347 (UART + JTAG/SWD)"),
    (0x303A, 0x1002): ("USB-Bridge", "ESP esp-usb-bridge 除错器 (JTAG + UART)"),
    (0x303A, 0x1001): ("USB-JTAG", "ESP 内置 USB-Serial/JTAG (S3/C3/C6/H2)"),
    (0x303A, 0x0002): ("USB-OTG", "ESP32-S2/S3 USB OTG CDC"),
    (0x303A, 0x4001): ("USB-OTG", "ESP TinyUSB CDC"),
    (0x0403, 0x6010): ("FT2232", "FTDI FT2232 (ESP-Prog / WROVER-KIT)"),
    (0x0403, 0x6001): ("FT232", "FTDI FT232"),
}

DRIVER_LINKS = {
    "CP210x": "https://www.silabs.com/developer-tools/usb-to-uart-bridge-vcp-drivers",
    "CH340": "https://www.wch.cn/downloads/CH341SER_EXE.html",
    "CH9102": "https://www.wch.cn/downloads/CH343SER_EXE.html",
    "CH343": "https://www.wch.cn/downloads/CH343SER_EXE.html",
    "USB-JTAG": "https://docs.espressif.com/projects/esp-idf/zh_CN/latest/esp32s3/api-guides/jtag-debugging/configure-builtin-jtag.html",
    "FT2232": "https://zadig.akeo.ie/",
    "CH347": "https://www.wch.cn/downloads/CH343SER_EXE.html",
}

BUSY_SUSPECTS = (
    "arduino", "putty", "teraterm", "ttermpro", "coolterm", "sscom", "termite", "mobaxterm",
    "serial", "realterm", "platformio", "idf_monitor", "minicom", "screen", "thonny",
)


def list_serial() -> list[dict]:
    out = []
    for p in sorted(list_ports.comports(), key=lambda x: x.device):
        chip, desc = KNOWN.get((p.vid or 0, p.pid or 0), (None, None))
        out.append(
            {
                "port": p.device,
                "description": p.description,
                "vid": f"{p.vid:04X}" if p.vid else None,
                "pid": f"{p.pid:04X}" if p.pid else None,
                "serial": p.serial_number,
                "chip": chip,
                "chip_desc": desc,
                "is_esp": bool(chip),
                "native_usb": chip in ("USB-JTAG", "USB-OTG"),
            }
        )
    return out


def problem_devices() -> list[dict]:
    """找出驱动有问题 (ConfigManagerErrorCode != 0) 的 USB 串口/JTAG 装置."""
    ps = (
        "Get-CimInstance Win32_PnPEntity | Where-Object { $_.ConfigManagerErrorCode -ne 0 -and "
        "$_.DeviceID -match 'VID_(10C4|1A86|303A|0403)' } | "
        "Select-Object Name,DeviceID,ConfigManagerErrorCode | ConvertTo-Json -Compress"
    )
    try:
        p = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps],
            capture_output=True, timeout=20, creationflags=CREATE_NO_WINDOW,
        )
        txt = decode(p.stdout).strip()
        if not txt:
            return []
        data = json.loads(txt)
        items = data if isinstance(data, list) else [data]
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return []
    out = []
    for it in items:
        did = it.get("DeviceID", "")
        chip = None
        for (vid, pid), (c, _d) in KNOWN.items():
            if f"VID_{vid:04X}" in did and f"PID_{pid:04X}" in did:
                chip = c
        out.append(
            {
                "name": it.get("Name"),
                "device_id": did,
                "code": it.get("ConfigManagerErrorCode"),
                "chip": chip,
                "link": DRIVER_LINKS.get(chip or ""),
                "is_jtag_interface": "MI_02" in did,
            }
        )
    return out


CH347_PIDS = ("55DD", "55DE", "55E7")
LIBUSB_SERVICES = {"winusb", "libusbk", "libusb0"}


def ch347_status() -> dict:
    """CH347 是否插着、JTAG 介面是否已是 libusb 可用的驱动 (WinUSB/libusbK)."""
    ps = (
        "Get-CimInstance Win32_PnPEntity | Where-Object { $_.DeviceID -match 'VID_1A86&PID_(55DD|55DE|55E7)' } | "
        "Select-Object Name,DeviceID,Service,ConfigManagerErrorCode | ConvertTo-Json -Compress"
    )
    try:
        p = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, timeout=20, creationflags=CREATE_NO_WINDOW)
        txt = decode(p.stdout).strip()
        items = [] if not txt else json.loads(txt)
        items = items if isinstance(items, list) else [items]
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return {"present": False, "libusb": False, "items": [], "error": "无法查询装置"}
    ok = any((it.get("Service") or "").lower() in LIBUSB_SERVICES for it in items)
    return {"present": bool(items), "libusb": ok,
            "items": [{"name": it.get("Name"), "service": it.get("Service"), "device_id": it.get("DeviceID")} for it in items]}


def port_busy(port: str) -> bool:
    import serial

    try:
        s = serial.Serial(port, timeout=0)
        s.close()
        return False
    except serial.SerialException as e:
        msg = str(e).lower()
        return "denied" in msg or "拒绝" in msg or "permission" in msg or "busy" in msg


def suspect_processes() -> list[dict]:
    out = []
    for p in psutil.process_iter(["pid", "name", "cmdline"]):
        try:
            name = (p.info["name"] or "").lower()
            cmd = " ".join(p.info["cmdline"] or []).lower()
        except (psutil.Error, TypeError):
            continue
        if any(s in name for s in BUSY_SUSPECTS) or ("idf.py" in cmd and "monitor" in cmd) or "esptool" in cmd:
            out.append({"pid": p.info["pid"], "name": p.info["name"], "cmdline": cmd[:200]})
    return out


def kill_process(pid: int) -> bool:
    try:
        psutil.Process(pid).terminate()
        return True
    except psutil.Error:
        return False
