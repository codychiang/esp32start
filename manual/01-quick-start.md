# 快速开始

> 5 分钟认识 ChipForge：从安装到第一次烧录。

## 系统需求

| 项目 | 需求 |
|---|---|
| 作业系统 | Windows 10 (1809 以上) / Windows 11，64 位元 |
| 磁盘 | 至少 10 GB 可用空间 (每多一个 ESP-IDF 版本约 +3 GB) |
| 网路 | 首次安装需下载约 2~3 GB |
| 路径 | ChipForge 资料夹路径**不能有中文或空格** (例如 `D:\ChipForge`) |
| 其他 | Microsoft Edge WebView2 Runtime (Windows 11 内建) |

## 启动

- **安装版**：执行 `ChipForge-Setup-<版本>.exe`，之后从开始选单或桌面开启 **ChipForge**。
- **绿色版**：解压 `ChipForge-<版本>-win64.zip`，双击 `ChipForge.exe`。
- **原始码版** (开发者)：双击 `start.bat`，第一次会自动建立 Python 环境。

安装版与绿色版已内含 Python 与所有套件，不需要另外安装 Python。第一次安装 ESP-IDF 时，会自动下载 ESP-IDF 工具需要的 Python 3.12 (约 20 MB)。

## 三步骤开始开发

1. **安装精灵**：左侧「安装精灵」→ 依序完成 8 个步骤 (主要是等待下载)。
2. **选择开发板串口**：接上板子，在顶部串口选单选择 (会显示 `CP210x`、`USB-JTAG` 等芯片类型)。
3. **按 F5**：在「项目」选好项目后按 F5，完成编译 → 烧录 → 自动打开串口监视器。

## 资料夹结构

```text
ChipForge\
├─ app\  ui\           ChipForge 程序本体
├─ .venv\              ChipForge 专用 Python 环境
├─ tools\              uv 套件管理器、Python 3.12、voice_server.py
├─ esp-idf\<版本>\     ESP-IDF 原始码 (可多版本并存)
├─ .espressif\         工具链、OpenOCD、IDF 专用 Python 环境
├─ projects\           你的项目
├─ templates\          项目模板
├─ tutorials\ manual\  教学与说明书原稿 (Markdown)
├─ docs\               导出的静态网站
├─ data\               设定 (config.json)、操作历史
├─ logs\               作业日志、crash.log、串口存档
├─ recordings\         音频调试录音、语音伺服器录音
└─ backups\            Flash 备份
```

整个资料夹可以复制到另一台电脑使用 (路径规则相同)。
