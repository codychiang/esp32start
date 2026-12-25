# 09 验证方法

开发期间**没有实体 ESP32 板子**，所以硬件相关功能都用「模拟」验证；能用真工具验证的 (编译、GDB、OpenOCD 设定、MQTT 互通) 一律用真的。

## 1. 单元测试 (`tests/`)

```powershell
.venv\Scripts\python.exe -m pytest -q        # 目前 42 个
```

| 档案 | 涵盖 |
|---|---|
| `tests/test_core.py` | 串流切行、错误知识库、崩溃收集 (Xtensa / RISC-V / abort)、addr2line 解析、编译错误解析、大小报告、项目名称、IDF export 解析、版本排序、音频封包切分、晶片资讯、sdkconfig 读写、文件导出、模板合法性 (lesson 存在)、存档点、引脚冲突、AI 附件、堆栈调用图、分区版面、CFFS 协定与路由、分区表解析、JTAG 参数、GDB Stub 辅助函式、改造精灵装置分类、驱动状态 |
| `tests/test_health.py` | 健康监看 (用一段模拟的开机 / 当机 / 循环 / 掉电 / 看门狗 / Wi-Fi 输出)、即时变数型别解码与编码 |
| `tests/test_nettools.py` | MQTT 主题比对、broker 协定往返 (连线、保留讯息、QoS1 PUBACK、PING、遗嘱) |

静态检查：`ruff check app tests tools` (设定在 `pyproject.toml`)。

## 2. 介面验证：devserver + 无头 Edge (CDP)

1. `python -m app.devserver --port 8770` (或自订脚本先 import devserver、预先灌资料、再 `devserver.main()`)。
2. 用 Edge 无头模式开远端除错：`msedge --headless=new --remote-debugging-port=9333 --user-data-dir=<暂存> --window-size=1400,880`。
3. Python 脚本透过 Chrome DevTools Protocol (websockets)：`Page.navigate` 到 `http://127.0.0.1:8770/index.html#/<页面>`、`Runtime.evaluate` 执行 JS (点按钮、填表单、`import('./js/pages/x.js')` 呼叫页面方法灌假资料)、`Page.captureScreenshot` 截图、收集 `console.error` 与例外。
4. 人工看截图确认版面。

注意：
- 每次用新的 `--user-data-dir` (否则会读到快取的旧 JS)。
- 第一次开会跳「新功能」视窗，先移除 `.modal-bg`。
- 结束时只关自己开的行程：**依行程名称 (python.exe / msedge.exe) + 命令列关键字**筛选；不要只用命令列关键字，否则会把执行这个清理指令的 shell 自己也杀掉。

## 3. 模拟板子

| 功能 | 模拟方式 |
|---|---|
| 健康监看 | `health.feed(line)` 灌入模拟输出 |
| 执行仪表板 / 即时变数 / GPIO / Wi-Fi | 把 `monitor.ser` 设成假物件、`monitor.write` 换成假函式：收到 `CFRD/CFWR` 就用 `monitor._filter_telemetry("CFRD id OK hex\n")` 回覆；定时送 `CFTM {...}`。变数用 hello_world ELF 里真的全域变数 (`g_startup_time`、`esp_log_default_level`、`s_cpu_up`) |
| 改造精灵 | 呼叫页面的 `renderDevs()` 灌入假的 USB 装置与驱动状态 |
| MQTT | 用 paho-mqtt (装在暂存资料夹，不加入相依) 扮演板子：连线、遗嘱、订阅、QoS1 发布 |
| TCP / HTTP | Python socket 扮演板子；HTTP 打 devserver 自己 |
| GDB / OpenOCD | 用真的 GDB 对 ELF 执行 MI 指令确认格式 (`-break-watch` 回 `wpt`/`hw-rwpt`)；用真的 OpenOCD 跑每种介面参数，确认只会停在「找不到装置」(设定档正确) |

## 4. 实际编译

```powershell
.venv\Scripts\python.exe -m app.cli build <项目>
```

- 所有模板、所有元件、韧体改动 (系统监控 + 档案管理、Wi-Fi 组合) 都用 IDF 5.5.7 对 ESP32-S3 实际编译过。
- 用 `xtensa-esp32s3-elf-nm` 检查符号 (例如确认没用 Wi-Fi 时 `esp_wifi_sta_get_ap_info` 没被连结)。
- 测试项目用完要删掉，并把 `data/config.json` 还原 (建立项目会改 `active_project`)。

## 5. 打包验证

`build_release.ps1` 跑完后：执行 `dist\ChipForge\ChipForgeCLI.exe` 编译 hello_world；安装 `ChipForge-Setup-*.exe` → 启动 → 用 CDP 连到 WebView2 检查版本、错误知识库、音效状态、无 crash.log → 静默解除安装。

## 尚未用实体硬件验证的

烧录、串口即时资料、JTAG / CH347 / esp-usb-bridge 实际连线、GDB Stub、OTA、音频串流、档案传输、即时变数读写、驱动安装 (需要 UAC)、改造精灵实际改板子。
