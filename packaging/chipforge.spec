# PyInstaller spec — ChipForge (onedir, 两个 exe 共用同一份 Python 与套件)
#   pyinstaller packaging\chipforge.spec --noconfirm --distpath dist\pyi --workpath .cache\pyi-build
# 产出: dist\pyi\ChipForge\ChipForge.exe + ChipForgeCLI.exe + _internal\
# ui / templates / parts / tutorials / manual 等资源由 build_release.ps1 复制到 exe 旁边 (方便修改与自我更新)
import re
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_submodules

ROOT = Path(SPECPATH).parent
VERSION = re.search(r'__version__ = "([^"]+)"', (ROOT / "app" / "__init__.py").read_text("utf-8")).group(1)
ICON = str(ROOT / "ui" / "assets" / "chipforge.ico")

datas, binaries, hiddenimports = [], [], []
for pkg in ("webview", "esptool", "pygdbmi", "serial", "markdown", "pygments", "anthropic", "websockets", "certifi"):
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hiddenimports += h
hiddenimports += collect_submodules("app") + ["clr", "clr_loader", "pythonnet", "espefuse", "espsecure", "esp_rfc2217_server"]
datas += [(str(ROOT / "app" / "core" / "error_kb.json"), "app/core")]

def analysis(script: str):
    return Analysis(
        [str(ROOT / "packaging" / script)],
        pathex=[str(ROOT)],
        binaries=binaries,
        datas=datas,
        hiddenimports=hiddenimports,
        excludes=["tkinter", "pytest", "ruff", "_pytest", "IPython", "matplotlib", "numpy", "PyInstaller"],
        noarchive=False,
    )


a_gui = analysis("gui_entry.py")
a_cli = analysis("cli_entry.py")
pyz_gui = PYZ(a_gui.pure)
pyz_cli = PYZ(a_cli.pure)


def version_file(name: str, desc: str) -> str:
    """Windows 档案内容 (右键 → 内容 → 详细资料) 的版本资讯."""
    nums = (VERSION.split(".") + ["0"] * 4)[:4]
    tup = ", ".join(n if n.isdigit() else "0" for n in nums)
    f = ROOT / ".cache" / f"version-{name}.txt"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers=({tup}), prodvers=({tup}), mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[StringFileInfo([StringTable('040904B0', [
    StringStruct('CompanyName', 'ChipForge'),
    StringStruct('FileDescription', '{desc}'),
    StringStruct('FileVersion', '{VERSION}'),
    StringStruct('InternalName', '{name}'),
    StringStruct('OriginalFilename', '{name}.exe'),
    StringStruct('ProductName', 'ChipForge'),
    StringStruct('ProductVersion', '{VERSION}'),
    StringStruct('LegalCopyright', 'ChipForge')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])])
""", "utf-8")
    return str(f)


gui = EXE(
    pyz_gui, a_gui.scripts, [], exclude_binaries=True, name="ChipForge", console=False,
    icon=ICON, version=version_file("ChipForge", "ChipForge ESP32 Workbench"), upx=False,
)
cli = EXE(
    pyz_cli, a_cli.scripts, [], exclude_binaries=True, name="ChipForgeCLI", console=True,
    icon=ICON, version=version_file("ChipForgeCLI", "ChipForge Command Line"), upx=False,
)
coll = COLLECT(gui, cli, a_gui.binaries, a_gui.datas, a_cli.binaries, a_cli.datas, strip=False, upx=False, name="ChipForge")
