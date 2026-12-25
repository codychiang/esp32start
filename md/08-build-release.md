# 08 建置、打包与发行

## 一键发行：`build_release.ps1`

```powershell
powershell -ExecutionPolicy Bypass -File build_release.ps1 [-SkipTests]
```

| 步骤 | 内容 |
|---|---|
| 1 | `ruff check` + `pytest` (可 `-SkipTests`) |
| 2 | 导出教学 / 说明书网站到 `docs/` (`python -m app.cli export-docs`) |
| 3 | 产生图示 `ui/assets/chipforge.ico` (`tools/make_icon.py`) |
| 4 | PyInstaller (`packaging/chipforge.spec`) |
| 5 | 组装 `dist\ChipForge\` (robocopy)：PyInstaller 输出 + `ui/ templates/ parts/ tutorials/ manual/ docs/` + `tools/uv/uv.exe` + `tools/voice_server.py` + CHANGELOG / README / 授权 |
| 6 | 冒烟测试：`ChipForgeCLI.exe --run-module esptool version` 必须有输出 |
| 7 | 绿色版 `dist\ChipForge-<版本>-win64.zip` (用 .NET `ZipFile`，档案被锁时重试；不要用 `Compress-Archive`) |
| 8 | 有安装 Inno Setup 6 时：先把 .iss 改存成 UTF-8 BOM (Inno 需要)，`ISCC /DAppVersion=<版本>` → `dist\ChipForge-Setup-<版本>.exe` |
| 9 | `dist\update.json`：version、url (有 `-BaseUrl` 参数时组成网址，否则为本机路径)、sha256、notes (CHANGELOG 最上面一段)、published |

脚本存成 **UTF-8 with BOM**。

## PyInstaller (`packaging/chipforge.spec`)

- **onedir**，两个 exe 共用 `_internal`：
  - `ChipForge.exe` (windowed，`packaging/gui_entry.py` → `app.main`)
  - `ChipForgeCLI.exe` (console，`packaging/cli_entry.py`)：`ChipForgeCLI.exe <动作>` → `app.cli`；`ChipForgeCLI.exe --run-module <模组> <参数>` → `runpy.run_module` (用来执行 esptool、espefuse 等，代替 `python -m`)
- `collect_all`：webview、esptool、pygdbmi、serial、markdown、pygments、anthropic、websockets、certifi；hidden imports：`app.*`、clr / pythonnet、espefuse、espsecure、esp_rfc2217_server；资料：`app/core/error_kb.json`。
- 排除 tkinter、pytest、ruff、numpy、matplotlib、PyInstaller。
- 每个 exe 有 Windows 版本资讯与图示。
- 打包版注意：
  - 不能读 `app/__init__.py` 当档案 (不存在)：建置日期改用 GUI exe 的修改时间。
  - 执行 `idf_tools.py` 需要真的 python.exe → 第一次用附带的 uv 下载 Python 3.12 到 `tools\python`。
  - 资源路径一律用 `paths.ROOT` (exe 所在资料夹)。

## Inno Setup (`installer/chipforge.iss`)

- 安装到 `{sd}\ChipForge` (路径不可有中文 / 空白，IDF 需要)；可改。
- 语言：简中 / 繁中 (`.isl` 存在才加入，用 `#if FileExists`) / 英文。
- 开始选单与桌面捷径、`.cfproj` 档案关联 (选用)。
- 解除安装时询问是否一起删除 ESP-IDF 与工具链：用 **`SuppressibleMsgBox`** (静默解除安装 `/SILENT` 时不会卡住)。
- 安装完成可立即启动。

## 版本与更新纪录

- 改版本号：`app/__init__.py` 的 `__version__` + `pyproject.toml`。
- `CHANGELOG.md`：「## 未发布」区段累积，发行时改成「## vX.Y.Z — 日期 · 标题」。
- 程序第一次以新版本启动时显示最上面那段 (新功能视窗)。

## 程序码签章 (选用)

说明书 `manual/14-release.md` 写了如何用自己的凭证 `signtool sign` 两个 exe 与安装程序，避免 SmartScreen 警告。默认不签。

## 第三方授权

`THIRD_PARTY_LICENSES.txt` 列出 pywebview、pyserial、pygdbmi、esptool、xterm.js、markdown、psutil、anthropic 等授权；「关于」页显示。
