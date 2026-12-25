# 板子改造精灵 (DAPLink → 开发板)

> 把 ESP32-S3 做的 DAPLink、无线调试器等成品板，变成可以自己写程序、用同一条 USB 线烧录与 JTAG 除错的开发板。

## 适用的板子

- 主控是 **ESP32-S3** (或 S2) 的成品板，例如各种「ESP32-S3 无线 DAPLink」。
- Type-C 直接接到芯片的原生 USB (GPIO19/20)。板子上没有 USB 转 UART 芯片也没关系。

## 步骤

1. **进入下载模式**
   DAP 固件会占用 USB，所以要先让芯片进入下载模式。拔掉 USB，按住板子上的一颗按键，插上 USB 后放开；两颗按键轮流试。
   页面每秒侦测一次，出现绿色的「ESP 内置 USB-JTAG / 下载模式 (303A:1001)」就是成功了。
   两颗按键都不是 BOOT 时：把模组的 IO0 短接到 GND 再插 USB。ESP32-S3-WROOM-1 的 IO0 是第 27 脚。
   **驱动**：进入下载模式后，页面会自动检查驱动。
   - 串口 (烧录、监视器) 用 Windows 10/11 内建驱动，不用另外装。
   - JTAG 除错用的介面需要 WinUSB 驱动，按「安装 JTAG 驱动」即可。它用的是乐鑫官方的 `idf-env driver install --espressif`，Windows 会跳出 UAC，请按「是」。不装也能烧录，只有 JTAG 除错才需要。
2. **读取芯片**：确认是 ESP32-S3，并读出 Flash、PSRAM 与 MAC。
3. **备份原固件**：读出整片 Flash 存到 `backups/daplink-original-<MAC>-<时间>.bin`。
4. **建立开发板并烧录**，会自动完成：
   - 新增一个开发板设定 (JTAG 用芯片内置 USB-JTAG)
   - 用「板子体检」模板建立项目
   - 主控台改为 **USB-Serial-JTAG**，Flash 大小与 PSRAM 依读到的芯片设定
   - 编译并烧录
5. **完成**：打开监视器看体检结果。

## 板子体检程序

板子没有原理图时，用它找出按键与 LED 接在哪里：

- 按任何按键，会印出 `>>> GPIO0 变成 低 (按下?)  ← 这就是 BOOT 键`。
- LED 测试会轮流让每个候选 GPIO 输出高、低电平各 1 秒，并印出 `[LED 测试] GPIO15 高电平`。看到 LED 亮时，记下当时印出的脚位。
- 这些脚不会去动：Flash/PSRAM 脚、USB 脚 (19/20)、UART0；strapping 脚只读不写。

## 变回 DAPLink

在精灵的「完成」页按「还原原固件」，或到「芯片工具箱 → 烧录 .bin」，把备份档写到位址 `0x0`。

## 注意

- 烧了自己的程序后，USB 就是 USB-Serial-JTAG，之后烧录不用再按 BOOT。
- 自己的程序如果把 USB 拿去做别的用途 (TinyUSB)、或程序一开机就当掉，又需要用 BOOT 进下载模式。
- 不要改用外接 JTAG 脚 (GPIO39~42)，那需要烧 eFuse，而且无法复原。
