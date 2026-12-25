# ChipForge — ESP32 开发工作台

Windows 桌面工具：用精灵一步一步安装 ESP-IDF，一键编译烧录，串口监视与崩溃解码，JTAG 除错，音频调试，OTA 无线更新，内建教学课程与说明书。

- 后端：Python 3.12 (工具自己用 uv 建立并管理 `.venv`)
- 介面：HTML + JavaScript，透过 pywebview (Edge WebView2) 显示为桌面视窗
- ESP-IDF：装在本资料夹内 (`esp-idf\`、`.espressif\`)，不改系统设定

## 下载与安装

一般使用者请用 `dist\ChipForge-Setup-<版本>.exe` 安装，或解压 `ChipForge-<版本>-win64.zip` 后执行 `ChipForge.exe` (已内含 Python)。

## 从原始码启动 (开发者)

```bat
start.bat              :: 一般启动 (第一次会自动建立 .venv)
start.bat --console    :: 显示主控台, 方便看错误
start.bat --debug      :: 开启 WebView 开发者工具
```

## 目录

| 路径 | 内容 |
|---|---|
| `app\` | Python 后端 (`core\` 为各功能模组，`api.py` 为 JS 呼叫介面) |
| `ui\` | 前端 (无建置步骤的 ES modules) |
| `templates\` | 项目模板 (完整 ESP-IDF 项目 + template.json + wiring.svg) |
| `tutorials\` `manual\` | 教学与说明书 (Markdown) |
| `tools\voice_server.py` | AI 语音客户端模板用的 WebSocket 伺服器 |
| `tests\` | pytest 单元测试 |
| `installer\` | Inno Setup 安装程序脚本 |
| `packaging\` | PyInstaller 设定 (`chipforge.spec`) 与两个 exe 的进入点 |
| `build_release.ps1` | 测试 → 导出文件 → PyInstaller 打包 → 冒烟测试 → zip / 安装程序 → update.json |

## 开发

```bat
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\ruff.exe check app tests
.venv\Scripts\python.exe -m app.cli diag
powershell -ExecutionPolicy Bypass -File bootstrap.ps1 -Upgrade   :: 升级并重新锁定套件
```

详细说明请见程序内的「使用说明书」，或执行 `python -m app.cli export-docs` 后打开 `docs\index.html`。

ESP32 与 ESP-IDF 为 Espressif Systems 的商标；ChipForge 为独立开发的工具。
