"""板子改造精灵: 把 ESP32-S3 做的 DAPLink / 其他成品板改成可自己写程序的开发板.

流程 (UI 负责串接):
  1. scan()           侦测 USB 装置，判断板子目前是「跑 DAP 固件」还是「下载模式 / USB-JTAG」
  2. toolbox.chip_info 读取芯片
  3. toolbox.backup    备份原固件 (之后可还原)
  4. setup_board()     建立开发板设定 + 体检项目 (主控台改 USB-Serial-JTAG、Flash 大小、PSRAM)
  5. project build_flash
"""

from __future__ import annotations

import re

from ..config import config
from . import project, sdkconfig_opts

ESP_USB_JTAG = ("303A", "1001")
DAP_WORDS = re.compile(r"cmsis[- ]?dap|daplink|dap[- ]?link|wireless.?dap|elaphure", re.I)
KNOWN_VIDS = {"303A": "Espressif", "1A86": "WCH", "0D28": "ARM (DAPLink)", "C251": "Keil", "10C4": "Silicon Labs", "0403": "FTDI", "2E8A": "Raspberry Pi", "0483": "STMicro"}


def _pnp_usb() -> list[dict]:
    """列出目前插着的 USB 装置 (登录档 Enum\\USB + cfgmgr32 判断是否存在)，比 WMI 快很多."""
    import ctypes  # noqa: PLC0415
    import winreg  # noqa: PLC0415

    cfg = ctypes.WinDLL("cfgmgr32")
    out = []
    try:
        root = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Enum\USB")
    except OSError:
        return out
    with root:
        i = 0
        while True:
            try:
                dev = winreg.EnumKey(root, i)
            except OSError:
                break
            i += 1
            if not dev.upper().startswith("VID_"):
                continue
            try:
                dk = winreg.OpenKey(root, dev)
            except OSError:
                continue
            with dk:
                j = 0
                while True:
                    try:
                        inst = winreg.EnumKey(dk, j)
                    except OSError:
                        break
                    j += 1
                    iid = f"USB\\{dev}\\{inst}"
                    node = ctypes.c_uint32()
                    if cfg.CM_Locate_DevNodeW(ctypes.byref(node), ctypes.c_wchar_p(iid), 0) != 0:
                        continue  # 没插着
                    status, problem = ctypes.c_uint32(), ctypes.c_uint32()
                    cfg.CM_Get_DevNode_Status(ctypes.byref(status), ctypes.byref(problem), node, 0)
                    name = svc = ""
                    try:
                        with winreg.OpenKey(dk, inst) as ik:
                            for key in ("FriendlyName", "DeviceDesc"):
                                try:
                                    name = str(winreg.QueryValueEx(ik, key)[0]).split(";")[-1]
                                    break
                                except OSError:
                                    pass
                            try:
                                svc = str(winreg.QueryValueEx(ik, "Service")[0])
                            except OSError:
                                pass
                    except OSError:
                        pass
                    out.append({"Name": name, "DeviceID": iid, "Service": svc, "ConfigManagerErrorCode": problem.value})
    return out


def classify(items: list[dict]) -> list[dict]:
    """把 PnP 装置整理成一台一笔 (同 VID/PID/序号合并)，标出类型."""
    from .ports import list_serial  # noqa: PLC0415

    com_by_vidpid: dict[tuple[str, str], list[str]] = {}
    for p in list_serial():
        if p["vid"]:
            com_by_vidpid.setdefault((p["vid"], p["pid"]), []).append(p["port"])
    devs: dict[tuple[str, str], dict] = {}
    for it in items:
        m = re.search(r"VID_([0-9A-F]{4})&PID_([0-9A-F]{4})", (it.get("DeviceID") or "").upper())
        if not m:
            continue
        vid, pid = m.groups()
        if vid in ("8087", "1D6B", "0BDA", "8086", "046D", "045E", "05AC", "13D3", "0489", "1532", "1038"):  # 常见内建/键鼠/蓝牙, 略过
            continue
        d = devs.setdefault((vid, pid), {"vid": vid, "pid": pid, "names": [], "error": False, "vendor": KNOWN_VIDS.get(vid, "")})
        name = it.get("Name") or ""
        if name and name not in d["names"]:
            d["names"].append(name)
        if it.get("ConfigManagerErrorCode"):
            d["error"] = True
    out = []
    for (vid, pid), d in devs.items():
        names = " ".join(d["names"])
        if (vid, pid) == ESP_USB_JTAG:
            kind = "esp_usb_jtag"
        elif DAP_WORDS.search(names) or vid in ("0D28", "C251"):
            kind = "dap"
        elif vid == "303A":
            kind = "esp_app"
        elif vid == "1A86" and pid in ("55DD", "55DE", "55E7"):
            kind = "ch347"
        else:
            kind = "other"
        d["kind"] = kind
        d["ports"] = com_by_vidpid.get((vid, pid), [])
        out.append(d)
    order = {"esp_usb_jtag": 0, "dap": 1, "esp_app": 2, "ch347": 3, "other": 4}
    return sorted(out, key=lambda x: order[x["kind"]])


def scan() -> dict:
    from . import drivers  # noqa: PLC0415

    devs = classify(_pnp_usb())
    ready = next((d for d in devs if d["kind"] == "esp_usb_jtag" and d["ports"]), None)
    return {"devices": devs, "ready": ready, "has_dap": any(d["kind"] == "dap" for d in devs), "drivers": drivers.status()["checks"]}


def _flash_label(size: str | None) -> str | None:
    m = re.match(r"(\d+)\s*MB", size or "")
    if not m:
        return None
    label = f"{m.group(1)}MB"
    return label if label in sdkconfig_opts.CHOICES["flash_size"]["options"] else None


def setup_board(name: str, port: str, chip: dict, project_name: str) -> dict:
    """建立/更新开发板设定，并建立体检项目 (USB-Serial-JTAG 主控台)."""
    target = "esp32s3"
    if chip.get("chip") and "ESP32-S2" in chip["chip"].upper():
        target = "esp32s2"
    boards = config.get("boards", [])
    b = next((x for x in boards if x.get("name") == name), None) or {}
    b.update({"name": name, "target": target, "port": port, "baud": 115200, "jtag": "builtin" if target == "esp32s3" else "esp-prog",
              "note": f"由板子改造精灵建立 · MAC {chip.get('mac', '?')}"})
    if not b.get("id"):
        import uuid  # noqa: PLC0415

        b["id"] = uuid.uuid4().hex[:8]
    config.update_board(b)
    config.set("active_board", b["id"])

    existing = {p["name"] for p in project.list_projects()}
    pname = project_name
    i = 2
    while pname in existing:
        pname = f"{project_name}_{i}"
        i += 1
    project.create_project(pname, "template:board_probe", target)
    choices = {"console": "USB-Serial-JTAG"}
    fl = _flash_label(chip.get("flash_size") or chip.get("embedded_flash"))
    if fl:
        choices["flash_size"] = fl
    bools = {}
    psram = chip.get("psram")
    if psram and psram not in ("无", None):
        bools["psram"] = True
        if target == "esp32s3":
            # S3 内建 PSRAM: R8 (8MB) 为 Octal，R2 (2MB) 为 Quad
            choices["psram_mode"] = "Octal" if psram.startswith("8") else "Quad"
    sdkconfig_opts.write(pname, choices, bools)
    return {"ok": True, "board": b, "project": pname, "choices": choices, "bools": bools}
