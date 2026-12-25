# 11 开发历程

使用者的需求与每次决策，按时间排列。git 从 v1.1.0 才开始，之前的阶段依开发对话整理。

## 阶段一：规划 (v0.x)

| 使用者要求 | 决策 |
|---|---|
| 用 Python 写程序，自己建 Python VM 并管理套件；介面用 HTML/JS；精灵一步一步装 ESP32 开发环境；一键更新；除错；教学文件与网页 | pywebview + 自管 venv (uv + Python 3.12)；规划原文见 [13-original-plan.md](13-original-plan.md) |
| 问 MicroPython 能不能做 AI 语音 / 收音 | 说明 MicroPython 缺 ESP-SR / ESP-ADF、I2S 与效能限制 → 使用者选 **ESP-IDF** |
| 再选一次：一键编译烧录 + 一键更新 IDF；介面 pywebview；除错四项全要 | 确定范围 |
| 「另外你自己补充功能，可以做说明书、教学网页、该应用程序不足之处，随你做尽量做」 | 加入：说明书、已知限制页、错误知识库、芯片工具箱、常用设置、大小分析、OTA、音频调试、模板库、VS Code 整合、多板子、诊断报告 |
| 「做成商业可以卖的样子」 | 品牌 ChipForge、自绘 logo、设计变量、启动画面、导览、Toast、安装程序、自我更新、关于页与授权清单、crash log |

## 阶段二：实作 v1.0

依规划的 9 个阶段完成：骨架 → 安装精灵 → 编译烧录与监视器 → 诊断与更新 → 模板与设置 → JTAG → OTA 与音频 → 教学与说明书 → 产品化。

插曲：使用者执行 `start.bat` 失败 (UTF-8 中文 + LF)，并问「你没验证吗」→ 改成纯 ASCII + CRLF，之后一律用真正的进入点验证 (见 [10-pitfalls.md](10-pitfalls.md) #1)。

## 阶段三：v1.x 功能扩充

| 使用者要求 | 结果 |
|---|---|
| 有没有直接开 IDE / ESP-IDF 的连结？ | ESP-IDF 终端 (PowerShell + 启动脚本)、桌面捷径、VS Code ESP-IDF 扩充整合 (EIM json) |
| 「想像这个软件卖不出去，还要加各种功能」、「公司快倒了，功能越多越好，使用者挑不出毛病」 | 元件库、引脚规划、分区表编辑器、存档点、固件发布、量产烧录站、功耗计算器、AI 助手、执行仪表板、命令面板… |
| 项目的 VS Code 用 workspace 方式开启 | 产生 `<项目>.code-workspace` |
| 项目一定要有 task stack 分析 | `stack.py`：GCC stack-usage + callgraph 最坏路径 |
| 加各种音效 | `sound.js` Web Audio 合成 + WebView2 自动播放旗标 |
| 「验证后要记得关」 | 规则：关掉验证用的行程、清掉测试资料 |
| 打包成 Windows 程序 | PyInstaller 双 exe + Inno Setup + 绿色版 zip + 发行脚本 |
| 能读 ESP32 暂存器、内存内容、档案管理 | 设备检视器 (分区 / Flash / NVS / eFuse / 暂存器 / 内存)、档案管理 + cf_fileshell 元件 |
| 「自己想啦，不要我一直提醒」 | 之后自行规划下一批功能 |

## 阶段四：git 之后 (2026-12-25)

| commit | 使用者要求 / 讨论 | 内容 |
|---|---|---|
| `5ec6111` | 「新增 git 并且 commit」 | 初始提交 (v1.1.0)，`.gitattributes` 固定 bat/ps1/iss 为 CRLF；推到 GitHub `codychiang/esp32start` |
| — | 讨论：ESP32 做的无线 DAPLink 能不能除错 ESP32？有线也不稳；ST-Link V3 mini 很稳 | 结论：ESP 晶片做的 DAPLink 是软件模拟时序，不稳；ST-Link 不能除错 ESP32；S3 用内置 USB-JTAG。查到使用者的是 **CH347F** (WCH 硬件 JTAG 桥)，OpenOCD 内建驱动 |
| `00aa8b0` `9f5dc5f` | 「对」(加 CH347)、「OpenOCD 好像都不太稳」、「好像还要写入起始码」 | JTAG 新增 CH347、esp-usb-bridge、稳定模式、CH347 驱动诊断；说明 JTAG 不需要在固件加代码 |
| `5208417` | 「USB 转 UART 那一路可以即时除错吗」「所以是靠 FW 功能除错？」 | 串口 GDB Stub 模式 |
| — | 「STM32 进 HardFault 能用一样的方法吗」 | 说明 HardFault 现场印出、CmBacktrace、noinit 保存、DebugMonitor；建议直接用 ST-Link attach |
| `f5ef8ca` | 「我的目的是把 DAPLink 弄成可以自己写程序的开发板，你弄个精灵帮我」(板子是 ESP32-S3、只有原生 USB、两颗模式切换键) | 板子改造精灵 + 「板子体检」模板 |
| `1a51304` | 「一开始是不是要先辨识 driver 并且安装 driver」 | USB 驱动检查与一键安装 (乐鑫 idf-env)，显示在精灵第一步与诊断 |
| `f0faf71` | 「想想还可以加什么辅助除错、监看状况的」 | 健康监看 (事件、重开机循环、触发条件、报告)、JTAG 监看运算式与资料断点 |
| `8f37983` | 「go」 | 即时变数 (不暂停读取)、Wi-Fi 讯号、内存曲线事件标记 |
| `a21241a` `97193ab` | 「好 继续」 | 即时修改变数、GPIO 即时状态；网络工具 (MQTT 测试服务器、TCP/UDP、HTTP) |
| `9933263` 起 | 「增加 md 资料夹，把这个 project 该有的纪录 md 都放那里，可以按照这些 md 还原程序」 | 本资料夹 + `tools/gen_md.py` |

## 待办 (ROADMAP)

- OLED / LCD 显示元件与画面预览
- 英文介面
- Wi-Fi 配网工具
- 实体硬件验证 (见 [09-testing.md](09-testing.md) 最后一节)
