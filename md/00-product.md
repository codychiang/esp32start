# 00 产品定位与功能清单

## 一句话

**ChipForge — ESP32 开发工作台**：Windows 桌面程序，把 ESP-IDF 的安装、编译烧录、串口监视、除错、监看、教学整合在一个介面里，主力芯片 ESP32-S3，目标应用是 AI 语音。

## 使用者原始需求 (重建时必须满足)

1. 程序用 **Python** 写，跑在程序**自己建立、自己管理**的 Python 虚拟环境 (venv)，自己安装需要的套件。
2. 介面用 **HTML + JavaScript**。
3. 用**精灵一步一步安装 ESP32 开发环境** (选定 ESP-IDF，默认 v5.5.7、ESP32-S3)。
4. **一键编译烧录**、**一键更新开发环境**。
5. **除错**：串口监视器、崩溃回溯解码、环境诊断、JTAG/GDB (四项全要)。
6. **教学文件与教学网页**。
7. 后续授权：自由加功能、写说明书与「已知限制」页、**做成可以卖的商业软件质感**、「功能越多越好，使用者挑不出毛病」。
8. 后续明确要求：ESP-IDF 终端与 VS Code ESP-IDF 扩充整合、VS Code 以 workspace 开启项目、**任务堆栈分析**、各种**音效**、**打包成 Windows 程序**、读取暂存器 / 内存 / 档案管理、git 版本控制、DAPLink 改造精灵、驱动侦测安装、更多除错与监看功能、本文件夹。

不做 MicroPython / Arduino (使用者确认用 ESP-IDF，因为 AI 语音需要 ESP-SR / ESP-ADF)。

## 技术选型

| 项目 | 选择 | 原因 |
|---|---|---|
| 介面框架 | pywebview (Windows 用 WebView2 / EdgeChromium) | HTML/JS 介面 + Python 后端，同一个行程 |
| Python | 3.12，用 uv 下载与建立 venv | pywebview 依赖 pythonnet，3.12 最稳；系统装的 3.14 不用 |
| 前端 | 原生 ES modules，无打包工具 | 不需要 Node 建置链；xterm.js 放在 `ui/vendor/` |
| ESP-IDF | 官方 release zip，装在程序资料夹内 | 可携带、不写系统环境变数 |
| 除错 | OpenOCD (乐鑫版) + GDB/MI (pygdbmi 解析) | IDF 官方方式 |
| 打包 | PyInstaller onedir + Inno Setup | 产生 `ChipForge-Setup-x.y.z.exe` 与绿色版 zip |
| AI | Anthropic Python SDK，模型 `claude-opus-5-6` | 解释错误、项目问答 |

## 功能清单 (目前版本 1.1.0 + 未发布)

**环境**
- 安装精灵 8 步 (系统检查 → 选版本芯片 → 下载 → 工具链 → Python 环境 → 驱动 → 验证编译 → 完成)，断点续装、镜像选择
- 更新环境：多版本并存、切换、移除、更新工具套件
- 环境诊断 (含一键修复) 与诊断报告打包
- USB 驱动侦测与一键安装 (乐鑫 idf-env)

**项目**
- 9+1 个项目模板 (含 AI 语音、音频、OTA、板子体检)、IDF 示例导入、汇入现有项目
- 一键编译 / 烧录 / 编译烧录 / 清除，编译错误可点击跳到 VS Code
- 常用设置表单 (sdkconfig.defaults)、分区表编辑器 + SPIFFS 映像、引脚规划 (冲突检查)
- 元件库 (按键、舵机、蜂鸣器、类比、DHT、BME280、超声波、WS2812、系统监控、档案管理服务)
- 存档点 (不用 git 的版本管理)、固件大小分析、**任务堆栈分析** (最坏情况调用链)
- VS Code (workspace 开启、ESP-IDF 扩充整合)、ESP-IDF 终端与桌面捷径

**监视与除错**
- 串口监视器 (xterm.js、时间戳、反白、绘图器、存档、自动重连)、崩溃回溯自动解码、错误知识库提示
- Core dump 截取与分析
- 执行仪表板：内存 / PSRAM / 每任务 CPU 与堆栈、泄漏侦测、Wi-Fi 讯号、GPIO 即时状态、**即时变数 (读写，不暂停程序)**、事件标记
- 健康监看：开机原因、当机、看门狗、掉电、Wi-Fi、错误 log、重开机循环、触发条件、长时间测试报告
- 网络工具：内建 MQTT 测试服务器、TCP/UDP、HTTP
- 设备检视器：分区、Flash 十六进位、NVS、eFuse、暂存器、内存
- 档案管理 (板子 SPIFFS)、音频调试 (波形 / 频谱 / 录 WAV)
- JTAG 除错 (内置 USB-JTAG、ESP-Prog、CH347、esp-usb-bridge)，断点、单步、调用栈、变数、监看运算式、资料断点、稳定模式
- 串口 GDB Stub 除错 (不需 JTAG)
- 芯片工具箱 (晶片资讯、擦除、备份还原、烧录 .bin)
- 板子改造精灵 (把 ESP32-S3 DAPLink 改成开发板)

**出货**
- 无线 OTA、固件发布包 (合并 bin + 说明)、量产烧录站 (多串口并行 + 纪录)、功耗计算器

**其他**
- AI 助手 (解释错误 / 崩溃，项目问答)
- 教学课程 10 课 + 使用说明书 18 章，可导出静态网站
- 深色 / 浅色主题、繁简转换、音效、命令面板 (Ctrl+K)、新手导览、更新纪录视窗、当机画面
- 工具自我更新 (update.json)

## 已知限制

见 `manual/13-limitations.md`。重点：只支援 Windows；menuconfig 开外部终端；硬件相关功能 (烧录、JTAG、OTA、音频、档案传输、即时变数、GDB Stub、驱动安装) 开发期间**没有实体板子验证**，只用模拟验证。
