# 04 功能规格

每节写：做什么、怎么做 (关键演算法 / 指令)、对应档案。API 名称见 [90-api.md](90-api.md)，事件见 [91-events.md](91-events.md)。

---

## 首页 (`home`)
仪表板：ESP-IDF 版本、开发板连线状态、目前项目、最近作业；ESP-IDF 终端 / VS Code / 捷径快速入口；最近项目与操作历史。

## 项目 (`projects`, `app/core/project.py`)
- 列表、新建 (模板 `template:<id>` 或 IDF 示例 `idf:<相对路径>`，复制后改 `project()` 名称、写 `.chipforge.json`、产生 VS Code 设定)、汇入现有资料夹、删除。
- 动作按钮：编译、烧录、编译烧录 (F5)、清除、完全清除、切换芯片、menuconfig、终端、VS Code。
- 编译错误列表：解析 `file:line:col: error|warning:`，点击用 `code -g file:line` 开启。
- **常用设置** (`sdkconfig_opts.py`)：表单读写 `sdkconfig.defaults` 的 choice 群组 (Flash 大小、PSRAM 模式、CPU 频率、日志等级、分区表、主控台、当机处理、最佳化) 与布林 (PSRAM、看门狗重启、coredump、GDB Stub 执行中除错)。写入时同时从 `sdkconfig` 删掉相关键，让 defaults 生效。开启 GDB Stub 执行中除错时强制当机处理 = GDB Stub (Kconfig 互斥)。
- **固件大小**：`idf.py size-components --format json` 正规化后画图，接近上限警告。
- **分区表编辑器** (`partitions.py`)：解析 / 产生 CSV、版面计算 (对齐、重叠检查)、预设 (单 app、OTA 双分区、OTA + 档案系统)、SPIFFS 映像 (项目 `data/` 资料夹)。
- **存档点** (`snapshots.py`)：不需要 git；编译前自动存；可比较差异、还原、命名、删除。
- **任务堆栈分析** (`stack.py`)：
  1. 扫描原始码中的 `xTaskCreate*` 找出任务与配置的堆栈大小。
  2. 在项目 CMakeLists 加两行 `idf_build_set_property(COMPILE_OPTIONS "-fstack-usage" APPEND)` 与 `"-fcallgraph-info=su"` (**每次只能一个值**)，编译后解析 build 中的 `.su` 与 `.ci` 调用图。
  3. 从每个任务的进入函式做 DFS 找最坏堆栈路径；ROM / libgcc 等没有资料的函式用前缀估计值；递回与函式指标标示为「无法确定」；C++ 名称用 `c++filt` 还原。
  4. 与配置大小比较，给出建议值。
- **固件发布** (`release.py`)：合并 bin (esptool merge_bin) + 个别 bin + flash_args + 说明，产生到 `<项目>/release/`。

## 元件库 (`parts`, `app/core/parts.py`)
把 `parts/<id>/component` 复制成项目的 `components/cf_<id>`，在 `main/CMakeLists.txt` 的 PRIV_REQUIRES 加上组件、把 `part.json` 的 `sdkconfig` 行加入 `sdkconfig.defaults`，回传用法程序码。可移除。格式见 [07-firmware.md](07-firmware.md)。

## 串口监视器 (`monitor`, `app/core/serial_monitor.py`)
- pyserial 读取执行绪；DTR/RTS 重置、进下载模式；断线自动重连 (30 秒)；鲍率选择；可同时存档。
- 资料流程：bytes → `AudioStream.split` (拆出 CFAU) → 解码 → `_filter_telemetry` (拦下 CFTM/CFFS/CFRD/CFWR) → `monitor.data` 事件 → 逐行 `_scan`：
  - `health.feed(line)` (健康监看)
  - 崩溃收集器 (Guru Meditation / Backtrace) → addr2line 解码 → `monitor.crash`
  - Core dump 截取 → 分析
  - 错误知识库 → `monitor.hint`
  - IP 位址 → `ota.host`
  - ELF SHA → 比对板子固件与本机 ELF 是否相符 → `monitor.elf`
  - GDB Stub 停止回报 → `monitor.gdbstub`
- 前端：xterm.js、时间戳、反白关键字、暂停、清除、发送 (历史纪录)、**串口绘图器** (从输出抓 `名称=数字` 画曲线)、崩溃面板 (函数 + 文件:行号，可点开)。
- 监视器状态用模组层级的 `on('monitor.status')` 追踪 (页面没开也要知道)。

## 回溯解码 (`backtrace.py`)
抓 `Backtrace: 0x..:0x..` 与暂存器 dump 中的位址 (只保留程序码区段)，`<toolchain>-addr2line -pfiaC -e <elf>` 解析成函数与档案行号。

## Core dump (`coredump.py`)
UART 模式：从监视器输出截取 `CORE DUMP START … END` 之间的 base64 区块存档，再用 IDF 环境的 esp-coredump 解析；Flash 模式：`idf.py -p <串口> coredump-info` 直接从板子的 coredump 分区读取并解析。报告存到 `reports/` 并送 `coredump.report` 事件。

## 执行仪表板 (`runtime`)
需要「系统监控」元件。显示：执行时间、可用内存 (历史最低)、内部 RAM、PSRAM、Wi-Fi 讯号 (有用 Wi-Fi 时)、内存趋势图 (canvas，最近 900 点)、**泄漏侦测** (最近 2 分钟线性回归斜率 < -200 B/分钟)、CPU 总使用率与前 5 名、任务表 (状态、优先级、核心、CPU、堆栈剩余 < 512 红 / < 1024 黄)、**GPIO 即时状态格** (高低、方向、3 秒内变化闪烁)、**即时变数** (见下)、健康监看事件在曲线上的虚线标记、「请 AI 分析」。

## 即时变数 (`app/core/livewatch.py`)
- 加入：GDB 批次查询 ELF → 位址 / 大小 / ptype → `parse_type` 得到解码方式 (scalar / enum / string / array / raw)。只支援固定位址的全域或 static 变数 (及其成员、元素)；局部变数提示改用 JTAG。
- 轮询：监视器开着且有变数时，每 period 秒对每个变数送 `CFRD`；回覆解码后存数值历史 (300 点) 并送 `live.values`。
- 修改：`encode_value` 依型别编码 (整数含 0x、浮点、true/false、列举名称或数字、字串加 \0 且不可超过阵列长度)，送 `CFWR`，回覆送 `live.written`。
- 每个项目的变数清单存在 `config.livewatch.<项目>`，开仪表板时还原。

## 健康监看 (`health`, `app/core/health.py`)
- `feed(line)`：去 ANSI → 记录 ESP_LOG 等级与 TAG 统计 → 比对 ROM `rst:` (开机原因分类) → 比对事件样式 (当机、看门狗、掉电、Wi-Fi 连线 / IP / 断线、内存失败) → E 等级 log 记为错误事件 (同 TAG 5 秒合并；已被样式比对的不重复记) → 触发条件。
- **重开机循环**：60 秒内 3 次「非上电、非电脑重置、非睡眠」的开机 → `bootloop` 事件。
- `health.alert` (当机 / 看门狗 / 掉电 / 循环) 由 `app.js` 全域处理：音效 + toast + 选单徽章。
- 触发条件 (`config.monitor.triggers`)：文字或正规表示式、区分大小写；动作：通知、音效、暂停监视器、保存前 40 行 + 后 30 行到 `logs/triggers/`。
- 统计每秒最多送一次 `health.stats`，节流期间最后一批用计时器补送。
- 汇出 HTML 报告 (`reports/health-*.html`)：结论 (通过 / 有异常)、各项计数、最低内存、事件表、TAG 表。

## 网络工具 (`net`, `app/core/nettools.py`)
- MQTT 测试服务器 (协定见 [05-protocols.md](05-protocols.md))：启动 / 停止、显示电脑 IP 与板子要连的 URI、已连线装置与订阅、讯息列表 (主题过滤 + #)、发布 (可保留)、板子端 esp-mqtt 范例程式码。
- TCP 客户端 / TCP 服务器 / UDP：文字 (可加 \n / \r\n) 或十六进位送出、接收可切换十六进位显示；板子 IP 从监视器带入。
- HTTP：方法、URL、Headers、Body；显示状态、耗时、Headers，JSON 自动排版 (最多读 512 KB)。

## 设备检视器 (`device`, `app/core/device.py`)
透过 esptool (下载模式) 读取：分区表 (解析 0x8000 的二进位表)、Flash 任意区段 (十六进位检视器：搜寻、跳转、数值检视、映像格式辨识、汇出)、分区备份 / 还原 / 擦除、NVS (IDF 的 `nvs_tool` 解析，敏感值默认遮蔽，可汇出 CSV)、eFuse (`espefuse summary` 摘要：MAC、版本、Flash/PSRAM、安全启动、加密、JTAG 状态)、暂存器 (内建 GPIO 暂存器表逐位元显示；JTAG 除错中改用 GDB 读即时值)、RAM 区段。NVS 使用板子实际的分区大小。

## 档案管理 (`files`, `app/core/fileshell.py`)
需要「档案管理服务」元件 (SPIFFS 挂载在 /data)。程序执行中透过 CFFS 浏览、上传 (拖放)、下载、预览、编辑文字档、改名、删除，显示用量。

## 音频调试 (`audio`, `app/core/audio.py`)
`audio_dump` 模板把 INMP441 麦克风 PCM 以 CFAU 送上来：即时波形、频谱、音量表、掉包数、录成 WAV (`recordings/`) 与回放。

## JTAG 除错 (`debug`, `app/core/jtag_debug.py`)
- 介面：内置 USB-JTAG / ESP-Prog / CH347 / esp-usb-bridge / 串口 GDB Stub (设定见 [03-idf-integration.md](03-idf-integration.md))。外接介面显示接线对照 (TCK/TMS/TDI/TDO 各芯片 GPIO) 与 eFuse 警告 (有内置 USB-JTAG 的芯片改用外接脚要烧 eFuse，不可逆)。
- 控制：继续 F8、暂停、跳过 F10、进入 F11、跳出 Shift+F11、重置。
- 源码检视 (点行号设断点)、调用堆栈 (点选切换 frame)、局部变数、求值。
- **监看运算式**：每次停下自动 `-data-evaluate-expression`，与上次不同的标黄色；清单存 localStorage。
- **资料断点**：`-break-watch [-r|-a] "运算式"` (回覆 `wpt` / `hw-rwpt` / `hw-awpt`)，触发时停止原因 `watchpoint-trigger`，`value.old/new` 显示成 toast。
- **稳定模式**：关 RTOS 感知、关 flash 支援 (只用 2 个硬件断点)、降速。
- 读内存 (`-data-read-memory-bytes`) 给设备检视器使用。

## 串口 GDB Stub 模式
见 [05-protocols.md](05-protocols.md)。常用设置开启 `GDB Stub 执行中除错`，主控台必须是 UART0。限制：2 个硬件断点、不能重置、程序当掉或关中断时连不上。

## 芯片工具箱 (`toolbox`, `app/core/toolbox.py`)
esptool：`flash-id` 读晶片资讯 (型号、特性、晶振、MAC、Flash、PSRAM、USB 模式)、`erase-flash`、`read-flash 0 ALL` 备份 (档名前缀可指定)、`write-flash` 烧录 .bin (可整片擦除)、备份清单。全部在 `serial` 群组 (同时只能一个)。

## 板子改造精灵 (`convert`, `app/core/convert.py`)
目标：把 ESP32-S3 做的 DAPLink 等成品板变成开发板。
1. **进入下载模式**：每 1.2 秒扫描 USB 装置 (登录档 `HKLM\SYSTEM\CurrentControlSet\Enum\USB` + `cfgmgr32.CM_Locate_DevNodeW` 判断是否插着，约 5 ms；WMI 要 8 秒太慢)。分类：303A:1001 (内置 USB-JTAG / 下载模式，可烧录)、DAP (名称含 CMSIS-DAP/DAPLink 或 VID 0D28/C251)、ESP 自订 USB (303A 其他 PID，多半是 DAP 固件)、CH347、其他 (键鼠蓝牙隐藏)。教使用者按住按键插 USB，或 IO0 短接 GND。同时显示驱动状态 (见下)。
2. **读取芯片** (toolbox.chip_info)。
3. **备份原固件** (`daplink-original-<MAC>-<时间>.bin`)，可跳过 (需确认)。
4. **建立开发板并烧录**：新增开发板设定 (JTAG = 内置)、用「板子体检」模板建项目、设定主控台 USB-Serial-JTAG、Flash 大小、PSRAM (S3 内建 8MB = Octal，2MB = Quad)，`build_flash`。
5. **完成**：监视器 / JTAG / 项目入口，一键还原原固件 (write-flash 0x0)。

## USB 驱动 (`app/core/drivers.py`)
- 检查：303A:1001 介面 MI_00 (CDC 串口，Windows 内建 usbser) 与 MI_02 (JTAG，需要 WinUSB/libusbK/libusb0)；CP210x、FTDI、WCH CH340/CH343/CH9102 的问题代码。
- 安装：下载乐鑫 `idf-env.exe` (到 `tools/idf-env/`，不进版本控制)，以 `ShellExecuteExW` + `runas` 提升权限执行 `cmd /c "idf-env.exe driver install --espressif|--silabs|--ftdi --verbose > log 2>&1"`，等待结束并把日志转进作业日志。WCH 驱动只能给官网连结。
- CH347：检查 JTAG 介面是否为 WinUSB，否则指引用 Zadig。
- 显示在改造精灵第一步与环境诊断。

## 环境诊断 (`diagnostics`, `app/core/diagnostics.py`)
检查项 (ok/warn/error + 说明 + 修复动作)：IDF 路径与版本、工具链、Python 环境、`idf.py --version`、长路径、串口、USB 驱动、CH347、开发板串口是否存在 / 被占用 (列出占用的进程，可结束)。修复动作：重装工具链、重建 Python 环境、set-target、开长路径、安装驱动。另有操作历史、错误知识库浏览、**诊断报告 zip** (日志、设定、系统资讯，移除使用者名称路径)。

## OTA (`app/core/ota.py`)
从监视器取得板子 IP，`GET /info` 显示板子版本，`POST /ota` 推送 app .bin (进度)。

## 量产烧录站 (`production`, `release.Production`)
选择发布包 (合并后的 bin)，勾选多个串口并行烧录 (每个串口一条执行绪，可选整片擦除，默认 921600 鲍)，每块板子的结果 (串口、MAC、时间、成功 / 失败) 写入 `production-<日期>.csv` (写入加锁)。

## 功耗计算器 (`power`)
纯前端：规划「醒来做事 → 睡眠」的周期 (醒来时的各阶段与时间、其余时间 Deep sleep / Light sleep / 不睡)、电池容量 (mAh) 与可用比例，估算平均电流与电池寿命，附省电建议；可请 AI 建议。

## AI 助手 (`ai`, `app/core/ai.py`)
- Anthropic SDK，模型 `claude-opus-5-6`，串流 (`client.beta.messages.stream`)，beta `server-side-fallback-2026-07-01` + `fallbacks="default"` (被安全分类器拒绝时自动改由备援模型回答)，处理 `stop_reason == "refusal"`。
- API key 用 Windows DPAPI 加密存在设定 (也可用环境变数 `ANTHROPIC_API_KEY`)。
- 「问 AI」入口：编译错误、崩溃回溯、警告、仪表板、功耗；附带项目上下文 (芯片、sdkconfig 重点、相关原始码片段)。对话纪录可列出 / 删除；Markdown 回覆转 HTML。

## 教学与说明书 (`learn` / `manual`, `app/core/docs.py`)
`tutorials/*.md` (10 课) 与 `manual/*.md` (18 章) 用 python-markdown 转 HTML (程序码高亮、图片转 data URL)，程序码区块有「用此代码新建项目」。可导出静态网站到 `docs/` (目录、搜寻、上一 / 下一篇)。

## 工具自我更新 (`app/core/selfupdate.py`)
读设定的 `update.manifest_url` (https / file / 本机路径)，比较版本，下载后验证 SHA256，执行安装程序 (或解压 zip)。

## 介面体验
深色 / 浅色主题、繁简转换 (`ui/js/s2t.json`)、命令面板 Ctrl+K、快捷键 (F5 编译烧录、Ctrl+B 编译、Ctrl+M 监视器、Ctrl+K 命令面板、Ctrl+L 清除监视器、Ctrl+, 设定、Ctrl+I AI)、新手导览、新版本「新功能」视窗 (CHANGELOG)、当机画面 (可打包诊断报告)、**音效** (`ui/js/sound.js`，Web Audio 合成：编译成功 / 失败、烧录完成、板子插拔、连线、当机、警告；多种音色主题；第一次使用者操作时解锁 AudioContext，另加 WebView2 旗标允许自动播放)。
