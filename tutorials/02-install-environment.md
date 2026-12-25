# 用精灵安装开发环境

> 跟著 ChipForge 安装精灵，大约 15~30 分钟装好 ESP-IDF，全程不用打任何指令。

## ESP-IDF 是什么？

**ESP-IDF** (Espressif IoT Development Framework) 是乐鑫官方的 ESP32 开发框架，包含：

- 驱动程序 (GPIO、I2S、Wi-Fi、USB…)
- FreeRTOS 即时操作系统
- 编译工具 (CMake、Ninja、GCC 交叉编译器)
- `idf.py` 指令工具：编译、烧录、menuconfig

ChipForge 把这些全部装在自己的资料夹里：

```text
ChipForge\
├─ esp-idf\v5.5.7\      ← ESP-IDF 原始码
├─ .espressif\          ← 编译器、OpenOCD、IDF 专用 Python 环境
├─ projects\            ← 你的项目
└─ .venv\               ← ChipForge 自己的 Python 环境 (与上面完全分开)
```

!!! tip "为什么有两个 Python 环境？"
    ChipForge 介面用的 Python 套件 (pywebview 等) 和 ESP-IDF 需要的套件 (idf-component-manager、esptool 等) 版本要求不同。分开放可以互不干扰，任一边更新都不会弄坏另一边。

## 安装步骤

打开左侧 **安装精灵**：

### 1. 系统检查
确认 Windows 版本、磁盘空间 (≥ 10 GB)、路径没有中文或空格、长路径支持、网络。会测试国际与中国大陆两个下载来源的速度。

### 2. 选择版本与芯片
- **版本**：选标示 ⭐ 推荐的版本。AI 语音组件 (ESP-SR、ESP-ADF) 对 5.x 支持最成熟。
- **芯片**：勾选 **ESP32-S3**。每多一种架构多下载几百 MB。
- **下载来源**：在中国大陆选「乐鑫镜像」。

### 3~5. 下载、工具链、Python 环境
按 **「一键完成下载 + 工具链 + Python」**，然后去泡杯咖啡 ☕。下载约 1.4 GB，支持断点续传；网络中断后再按一次会接著下载。

### 6. USB 驱动
接上开发板。表格会列出每个 COM 口与芯片类型。若出现「驱动程序未正确安装」，点连结下载对应驱动 (CP210x / CH340 / CH343)。

### 7. 验证
ChipForge 会建立 `hello_world` 项目并完整编译一次。看到 **🎉 编译成功** 就代表环境 OK！

## 常见问题

| 状况 | 解法 |
|---|---|
| 下载很慢 / 一直失败 | 在「设定」把下载来源改为中国大陆镜像，再按一次继续 |
| 防毒软件拦截 | 把 ChipForge 资料夹加入白名单 (编译会产生大量小档案) |
| 路径含中文 | 把整个 ChipForge 资料夹移到例如 `D:\ChipForge` |
| 想重新安装 | 精灵右上「重新开始」；或到「更新环境」移除版本 |

下一课我们把程序烧进板子！
