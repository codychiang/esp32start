# 项目、编译与烧录

> 新建项目、编译烧录、常用设置、固件大小分析、VS Code 整合。

## 新建项目

「项目」→「新建」，两种来源：

- **ChipForge 模板**：精心整理、含中文注解与接线图的模板 (见下表)。
- **ESP-IDF 官方示例**：可搜寻 IDF 内建的数百个示例 (i2s、wifi、ble、http…)。

| 模板 | 分类 | 说明 |
|---|---|---|
| Hello ChipForge | 基础 | 印出芯片资讯 |
| LED 闪烁 + 按键 | 基础 | GPIO、WS2812、中断 |
| I2S 麦克风录音 | 音频 | INMP441 音量条 |
| I2S 喇叭播放 | 音频 | MAX98357A 扫频与旋律 |
| 音频串流 | 音频 | 配合音频调试工具 |
| Wi-Fi 连线 + HTTP | 网路 | 自动重连、CHIPFORGE_IP |
| OTA 无线更新骨架 | OTA | /ota 端点、自动回退 |
| ESP-SR 离线唤醒词 | AI | AFE + WakeNet |
| AI 语音助手客户端 | AI | WebSocket 语音串流 |

## 动作按钮

| 按钮 | 对应指令 | 说明 |
|---|---|---|
| 编译并烧录 (F5) | `idf.py build flash` | 烧录前自动关闭监视器，完成后自动重开 |
| 编译 (Ctrl+B) | `idf.py build` | |
| 只烧录 | `idf.py flash` | |
| 清除 / 完全清除 | `clean` / `fullclean` | 切换 IDF 版本后建议完全清除 |
| menuconfig | `idf.py menuconfig` | 在外部 PowerShell 视窗开启 |
| 切换芯片 | `idf.py set-target` | 会重设 sdkconfig |
| IDF 终端 | — | 已载入 ESP-IDF 环境的 PowerShell，可直接打 `idf.py` |

编译时「错误与警告」面板会列出每个错误，点一下用 VS Code 打开到该行。

## 常用设置

不用进 menuconfig 也能改最常用的选项：Flash 大小、PSRAM、CPU 频率、日志等级、分区表、主控台输出、编译最佳化、看门狗、Core dump。设定写入 `sdkconfig.defaults`，下次编译自动套用。

## 固件大小

编译后在「固件大小」分页查看前 25 大组件的 Flash / RAM 用量，找出是谁让固件变胖。

## VS Code 整合

新建项目时会自动产生 `.vscode\`：

- `c_cpp_properties.json`：指向 `build\compile_commands.json` 与正确的交叉编译器，IntelliSense 不会满江红 (需先编译一次)。
- `tasks.json`：在 VS Code 按 `Ctrl+Shift+B` 即可呼叫 ChipForge 编译 / 烧录。

### 搭配 VS Code ESP-IDF 扩充套件

首页「ESP-IDF 开发环境」卡片可一键安装乐鑫官方的 VS Code ESP-IDF 扩充套件 (v2.x)。ChipForge 会产生 `data\eim_idf.json` 并在项目 `.vscode\settings.json` 写入 `idf.eimIdfJsonPath` / `idf.currentSetup`，扩充套件会直接使用 ChipForge 装好的 ESP-IDF，**不会重复下载**。之后在 VS Code 也能用扩充套件的编译、烧录、监视、除错按钮。

### ESP-IDF 终端

首页「打开终端」或桌面捷径「ESP-IDF 终端 (ChipForge)」会开启已载入环境的 PowerShell，可直接使用 `idf.py`、`esptool.py`。捷径永远对应目前使用中的 ESP-IDF 版本 (切换版本后自动跟著变)。

ChipForge 不内建程序编辑器——写程序请用 VS Code，编译烧录除错交给 ChipForge。

## 命令列

```bat
.venv\Scripts\python.exe -m app.cli build hello
.venv\Scripts\python.exe -m app.cli build_flash hello --port COM5
.venv\Scripts\python.exe -m app.cli diag
.venv\Scripts\python.exe -m app.cli export-docs
```
