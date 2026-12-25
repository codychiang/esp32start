# JTAG 断点除错

> 不用加任何 printf，直接停下程序看变数。

## 支持的介面

| 介面 | 芯片 | 接法 |
|---|---|---|
| 芯片内置 USB-JTAG | ESP32-S3 / C3 / C6 / H2 / C5 / P4 | 一条 USB 线接板子的 **USB** 口 |
| ESP-Prog (FT2232) | 所有 ESP32 | TMS/TDI/TDO/TCK 四线 + GND |
| WCH CH347 (CH347F / CH347T) | 所有 ESP32 | 同上四线 + GND；硬件 JTAG，默认 15 MHz |
| ESP32-S2/S3 当除错器 | 所有 ESP32 | 另一片 S2/S3 烧乐鑫 esp-usb-bridge 固件 (电脑上为 303A:1002)，四线 + GND |

外接 JTAG 接线 (除错器 → 目标)：

| 目标芯片 | TCK | TMS | TDI | TDO |
|---|---|---|---|---|
| ESP32 | GPIO13 | GPIO14 | GPIO12 | GPIO15 |
| ESP32-S3 | GPIO39 | GPIO42 | GPIO41 | GPIO40 |
| ESP32-S2 | GPIO39 | GPIO42 | GPIO40 | GPIO41 |
| ESP32-C3 / C6 | GPIO6 | GPIO4 | GPIO5 | GPIO7 |

> ⚠ **有内置 USB-JTAG 的芯片 (S3 / C3 / C6…) 默认 JTAG 走 USB**。要改用上面的外接 JTAG 脚，必须先烧 eFuse (`DIS_USB_JTAG` 或 `STRAP_JTAG_SEL`)，**无法复原**。除非有特殊需求，这些芯片请直接用内置 USB-JTAG。外接除错器主要给没有内置 USB-JTAG 的旧款 ESP32 使用。

### CH347 的驱动

OpenOCD 透过 libusb 存取 CH347，Windows 上要把 CH347 的 **JTAG 介面** (不是 COM 口那个) 驱动换成 WinUSB：

1. 下载 [Zadig](https://zadig.akeo.ie/)，选单 Options → List All Devices。
2. 选 CH347 里不是 COM 口的那个介面，驱动选 **WinUSB**，按 Replace Driver。
3. 回 ChipForge「环境诊断」，「CH347 除错器」应显示绿色。

CH347F 固件需 ≥ 1.1、CH347T ≥ 5.44，过旧时 OpenOCD 日志会提示。

## 准备

1. 常用设置 → 编译最佳化 → **Debug (-Og)**，重新烧录 (否则变数常显示 `<optimized out>`)。
2. 板子接上 JTAG 介面。

## 操作

- **开始除错**：启动 OpenOCD 与 GDB，重置板子，(可选) 停在 `app_main`。
- 工具列：继续 (F8)、暂停、跳过 (F10)、进入 (F11)、跳出 (Shift+F11)、重置。
- **断点**：点源码左侧空白处；右侧「断点」列表可快速跳转。
- **调用堆栈**：点任一层查看该层的局部变数与源码位置。
- **求值**：输入 C 运算式，例如 `count`、`buf[3]`、`*config`。
- 下方日志显示 OpenOCD 与 GDB 的原始输出。
- **监看运算式**：在右侧加入变数或运算式 (例如 `g_count`、`cfg.rate`)，每次断点或单步都会自动更新；数值有变化的会标黄色。
- **资料断点** (watchpoint)：在监看运算式旁按准星图示，程序**写入**该变数时会自动停下，并显示旧值 → 新值。适合抓「谁把这个变数改坏了」。ESP32 只有 2 个硬件 watchpoint。
- **稳定模式** (工具列勾选)：连线常断、单步卡住、OpenOCD 报 flash 相关错误时打开。它会
  - 关闭 FreeRTOS 任务感知 (`ESP_RTOS none`)
  - 关闭 flash 支持 (`ESP_FLASH_SIZE 0`)：不再用软件断点，**只剩 2 个硬件断点**
  - 降低 JTAG 速度 (USB-JTAG 5 MHz、CH347 3.75 MHz)

## 需要在固件里加东西吗？

不需要。JTAG 是芯片内的除错硬件，固件不用加任何代码。OpenOCD 写 flash / 设 flash 断点时会自动把一小段辅助程序放进 RAM，全自动处理；稳定模式下连这一步也省略。
（只有走 UART 的 GDB Stub 才需要编进固件，那是另一种方式。）

## 疑难排解

| 讯息 | 解法 |
|---|---|
| OpenOCD 没有在 12 秒内就绪 | 确认接的是 USB 口；关闭其他 OpenOCD；检查驱动 |
| `CH347 not found` | CH347 没插、或 JTAG 介面不是 WinUSB (见上方「CH347 的驱动」) |
| 连线常断 / 单步卡住 / `DSR` 错误 | 打开「稳定模式」；缩短 JTAG 线、确认 GND |
| `LIBUSB_ERROR_NOT_FOUND` / `ACCESS` | USB-JTAG 介面驱动问题，见环境诊断 |
| 断点设不上 | 档案没有编译进固件，或最佳化把那行删掉了 |
| 单步时跳来跳去 | 最佳化等级不是 Debug |

ESP32 只有 2 个硬件断点 (S3 为 2 个)，超过时 GDB 会报错，请先删除不需要的断点。
