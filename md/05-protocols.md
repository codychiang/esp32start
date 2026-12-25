# 05 通讯协定

板子与 ChipForge 共用**同一条串口** (UART0 或 USB-Serial-JTAG)。一般 log 照常显示，下列以固定前缀开头的**整行**由 ChipForge 拦下解析、不显示在监视器 (`serial_monitor._filter_telemetry`)：

| 前缀 | 方向 | 用途 | 板子端 |
|---|---|---|---|
| `CFTM ` | 板 → 电脑 | 系统监控遥测 (JSON) | `cf_telemetry` 元件 |
| `CFFS ` | 双向 | 档案管理 | `cf_fileshell` 元件 |
| `CFRD ` | 双向 | 即时读取内存 | `cf_telemetry` 元件 |
| `CFWR ` | 双向 | 即时写入内存 | `cf_telemetry` 元件 |
| `CFAU` (二进位) | 板 → 电脑 | 音频 PCM 串流 | `audio_dump` 模板 |

规则：
- 解析器以「行」为单位，行可能被切在两次读取之间：开头像前缀的不完整行先保留 (`_tm_hold`)，收完整才处理；已开始显示的一般行不会被误吞。
- 板子端读取 stdin 时：**只能有一个任务读 stdin**。有 `cf_fileshell` 时由它读并把 `CFRD/CFWR` 转给 `cf_telemetry_handle_line/handle_write` (weak 符号)；没有时 `cf_telemetry` 自己开读取任务。`cf_fileshell_present` (const int，weak 参照) 用来判断。
- 读 stdin 前要安装 UART 或 USB-Serial-JTAG 驱动并 `*_vfs_use_driver()`，`setvbuf(stdin, NULL, _IONBF, 0)`。

## CFTM：系统监控遥测

每 `period_ms` 一行：

```
CFTM {"up":12345,"heap":180000,"heap_min":150000,"heap_int":140000,"psram":8000000,"largest":110000,
      "cores":2,"tasks":[{"n":"main","p":1,"s":2100,"st":0,"c":0,"cpu":12.5},...],
      "gpio":{"in":[w0,w1],"out":[w0,w1],"oe":[w0,w1]},
      "wifi":{"rssi":-61,"ch":6,"ssid":"MyAP"} }
```

| 栏位 | 意义 |
|---|---|
| up | 开机后毫秒 |
| heap / heap_min / heap_int / psram / largest | 可用堆积、历史最低、内部 RAM、PSRAM、最大连续区块 (bytes) |
| tasks | 需要 `CONFIG_FREERTOS_USE_TRACE_FACILITY` + `GENERATE_RUN_TIME_STATS`。n 名称、p 优先级、s 堆栈剩余 (bytes)、st 状态 (0 执行中 1 就绪 2 阻塞 3 暂停 4 删除)、c 核心 (-1 任意)、cpu 百分比 (两次取样差值，除以核心数) |
| gpio | `GPIO_IN_REG/IN1`、`GPIO_OUT_REG/OUT1`、`GPIO_ENABLE_REG/ENABLE1` 原始值；输出脚电平取 out，输入脚取 in |
| wifi | 只有专案有用 Wi-Fi 时才有 (`#pragma weak esp_wifi_sta_get_ap_info`)；未连线时为 `null` |

电脑端：`serial_monitor._telemetry` → `telemetry` 事件，并交给 `health.telemetry()` 记录最低内存。

## CFRD / CFWR：即时变数

```
电脑 → 板子:  CFRD <id> <位址hex> <长度>          长度 1~256
板子 → 电脑:  CFRD <id> OK <资料hex>   |   CFRD <id> ERR <原因>

电脑 → 板子:  CFWR <id> <位址hex> <资料hex>       1~64 bytes
板子 → 电脑:  CFWR <id> OK             |   CFWR <id> ERR <原因>
```

- 读：位址范围必须 `esp_ptr_byte_accessible()` (RAM/PSRAM) 或 `esp_ptr_in_drom()` (Flash 常数)，否则回 ERR，**不会当机**。
- 写：只允许 `esp_ptr_byte_accessible()`。
- 电脑端 (`app/core/livewatch.py`)：用 GDB 批次模式对 ELF 执行 `print/x (unsigned long)&(运算式)`、`print sizeof(运算式)`、`ptype 运算式` 取得位址、大小、型别；依型别解码 (整数、浮点、布林、列举名称、字串、阵列、指标)。轮询间隔 0.2~5 秒；3 秒没回应送 `live.status` 警告。

## CFFS：档案管理

```
电脑 → 板子:  CFFS <id> <指令> [参数…]        参数 URL 编码 (空白 → %20)
板子 → 电脑:  CFFS <id> OK <json>  |  CFFS <id> ERR <讯息>
```

| 指令 | 参数 | 回覆 |
|---|---|---|
| info | — | 总容量、已用、挂载点 |
| ls | 路径 | 档案清单 (名称、大小、是否资料夹) |
| stat | 路径 | 大小 |
| get | 路径 偏移 长度 | base64 资料 (每块 1024 bytes) |
| put | 路径 偏移 base64 | `{"written":n}` (偏移 0 = 新建档，否则附加) |
| rm | 路径 | — |
| mv | 旧 新 | — |

电脑端每个请求等回覆 (逾时 6 秒)，上传 / 下载分块并回报进度。板子端一行最长 4096 bytes。

## CFAU：音频串流 (二进位)

```
'CFAU' | uint16 seq | uint16 nbytes | int16 PCM 单声道 × (nbytes/2)      (little endian)
```

- 取样率由板子开机印出 `CFAU_RATE=16000` 告知 (默认 16000)。
- 电脑端 `AudioStream.split(buf)`：从串流中切出封包，剩下的当文字；看起来像 magic 但不完整的资料先保留，若确定不是封包 (例如文字 `CFAU_RATE`) 要放回文字。
- 用 seq 计算掉包；计算 RMS / 峰值送 `audio.level`，可录成 WAV。
- UART 需 921600 鲍；S3 走 USB-Serial-JTAG 不受鲍率限制。

## GDB Stub (串口除错)

IDF `CONFIG_ESP_SYSTEM_GDBSTUB_RUNTIME`：
- 执行中：送 `0x03` (Ctrl+C) → stub 停住并回 `$T..#xx`；之后标准 GDB remote 协定。
- 当机 (panic stub)：送 `$?#3f` 询问停止原因。
- 电脑端先用 pyserial (DTR/RTS 设为 False，避免触发自动重置) 送 `0x03` 与 `$?#3f`，确认收到 checksum 正确的停止回报后关闭串口，再让 GDB `-target-select remote <port>` 接手 (COM10 以上要写成 `\\.\COM10`，MI 字串内反斜线要跳脱)。
- 结束时送 `+$c#63` 让程序继续。
- 监视器看到 checksum 正确的 `$T..#xx` 会送 `monitor.gdbstub` 事件，询问是否直接用 GDB 检查。
- 只有 2 个硬件断点 (Z0 由 stub 用硬件断点实作，**不支援 Z1**，所以不要用 `-break-insert -h`)。

## ROM 重置原因 (健康监看)

ROM 开机印 `rst:0xN (名称),boot:...`。分类：POWERON=上电；RTC_SW_SYS_RST/SW_RESET=软件重启；RTC_SW_CPU_RST/SW_CPU_RESET=多半当机后重启；*WDT*=看门狗；BROWN_OUT_RST/RTCWDT_BROWN_OUT_RST=掉电；DEEPSLEEP_RESET=睡眠唤醒；USB_UART_CHIP_RESET/USB_JTAG_CHIP_RESET/JTAG_RESET=电脑重置。完整表见 `app/core/health.py` 的 `RST_KIND`。

## MQTT 测试服务器 (`app/core/nettools.py`)

自己实作，只用标准函式库：MQTT 3.1 (MQIsdp) / 3.1.1，CONNECT/CONNACK、PUBLISH (QoS 0/1/2：回 PUBACK 或 PUBREC，收到 PUBREL 回 PUBCOMP)、SUBSCRIBE/SUBACK (一律授予 QoS 0)、UNSUBSCRIBE、PINGREQ、DISCONNECT、保留讯息、遗嘱讯息、同 client ID 重连踢旧连线。转发给订阅者一律 QoS 0。主题过滤支援 `+`、`#`，`$` 开头的主题不匹配万用字元。不支援帐号密码、TLS、MQTT 5。

## OTA

`ota_ready` 模板内建 HTTP 服务器：`GET /info` 回版本资讯，`POST /ota` 接收 app .bin 写入另一个 OTA 分区后重启。板子连上 Wi-Fi 后印 `CHIPFORGE_IP=x.x.x.x`，监视器自动记到 `ota.host`。

## 档案格式

- `update.json` (工具自我更新)：`{"version","url","sha256","notes","published"}`，url 可为 https / file:/// / 本机路径。
- 固件发布包：`<项目>/release/<名称>-v<版本>-<芯片>-<日期>/`，含合并后的单一 bin (从 0x0 烧)、个别 bin、flash_args、说明 README。
