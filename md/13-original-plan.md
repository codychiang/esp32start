# 13 最初的规划文件 (原文)

> 专案开始时与使用者确认的规划，保留原文。产品名称后来由暂定的 ESP32 Studio 改为 **ChipForge**；实际完成的内容见 [00-product.md](00-product.md) 与 [04-features.md](04-features.md)。

---

## ESP32 Studio：ESP-IDF 安装精灵 + 编译烧录 + 除错 + 教学（规划）

## Context
`d:\workspace_esp32` 目前是空的（只有 `esp32.code-workspace`）。目标是做一个 Windows 桌面工具：
- 后端 Python，跑在工具**自己建立、自己管理**的 Python 虚拟环境里
- 界面 HTML + JavaScript，用 **pywebview** 开桌面视窗
- 精灵一步一步安装 **ESP-IDF**（主力芯片 ESP32-S3，日后做 AI 语音：ESP-SR / ESP-ADF）
- 一键「编译并烧录」、一键「更新开发环境」
- 除错：串口监视器、崩溃回溯解码、环境诊断、JTAG/GDB
- 教学：程序内教学页 + 导出静态教学网站

本机现况：Python 3.14、Node 26、Git 2.54 已安装。

## 关键设计决定
1. **两套 Python 环境分开**
   - 工具自己的 venv：`.venv/`，用 `uv` 建立并锁定 **Python 3.12**（pywebview 在 Windows 依赖 pythonnet，3.14 支持不稳；uv 会自动下载 3.12，不影响系统 Python）。
   - ESP-IDF 的 Python 环境：由 `idf_tools.py install-python-env` 自己建立，放在 `IDF_TOOLS_PATH` 下。工具不混用。
2. **全部装在工作区内，可携带**：`IDF_TOOLS_PATH=d:\workspace_esp32\.espressif`，ESP-IDF 源码在 `d:\workspace_esp32\esp-idf\<版本>`。不写系统环境变量；每次执行时用 `idf_tools.py export --format key-value` 取得环境并缓存于 `config.json`。
3. **中国大陆镜像选项**：精灵可选 GitHub / 乐鑫国内镜像（`IDF_GITHUB_ASSETS=dl.espressif.cn/github_assets`、Gitee 镜像克隆）。
4. **前端不需打包工具**：纯 HTML + ES modules + 本地 vendor 的 xterm.js，避免 Node 构建链。
5. 串口监视器自己用 pyserial 写（`idf.py monitor` 需要 TTY，嵌进 webview 不好用），回溯解码自己调用 `addr2line`。

## 目录结构
```
d:\workspace_esp32\
  start.bat                 # 双击启动：没 venv 就跑 bootstrap，再启动 app
  bootstrap.ps1             # 下载 uv.exe → tools\，uv venv --python 3.12 .venv，uv pip sync requirements.lock
  requirements.in / requirements.lock   # pywebview, pyserial, pygdbmi, markdown, packaging, psutil
  app\
    main.py                 # 建 pywebview 视窗，注册 Api 类给 JS 调用
    api.py                  # JS 可调用的方法（薄层，转给 core）
    events.py               # Python → JS 推送事件：window.evaluate_js("bus.emit(...)")，带节流
    config.py               # config.json 读写（IDF 版本、路径、芯片、COM 口、镜像）
    core\
      runner.py             # 子进程执行：即时串流 stdout、进度解析、取消、日志落盘 logs\
      idf_env.py            # 取得/缓存 IDF 环境变量，组合 subprocess env
      installer.py          # 精灵各步骤（见下）
      updater.py            # 更新开发环境
      project.py            # 新建项目（从 examples 复制）、set-target、build、flash、menuconfig
      serial_monitor.py     # pyserial 读写线程、DTR/RTS 重置、自动重连
      backtrace.py          # 解析 "Backtrace: 0x..:0x.." / Guru Meditation → addr2line -pfiaC -e build\*.elf
      diagnostics.py        # 环境诊断检查项
      jtag_debug.py         # OpenOCD 进程 + pygdbmi 控制 GDB
      tutorial.py           # Markdown 教学 → HTML（程序内显示 + 导出静态站）
  ui\
    index.html, css\app.css
    js\ bus.js api.js router.js
    js\pages\ wizard.js build.js monitor.js debug.js diagnostics.js update.js tutorial.js
    vendor\ xterm.js, xterm.css
  tutorials\                # 教学 Markdown + 图片
  docs\                     # 导出的教学网站（tutorial.py 生成）
```

## 功能规格

### 1. 安装精灵（installer.py + pages/wizard.js）
每一步显示：说明 → 「执行」按钮 → 即时日志 + 进度条 → 成功✅/失败❌（失败给出原因和「重试」）。状态存进 config，关掉再开会从断点继续。
1. **系统检查**：Windows 版本、磁盘剩余空间（≥ 10 GB）、Git、长路径支持（`LongPathsEnabled`）、路径不含中文/空格、网络与镜像选择。
2. **选择版本与芯片**：从 GitHub/镜像抓取 ESP-IDF 稳定版 tag（默认最新 v5.x 稳定版）；芯片默认 `esp32s3`，可多选。
3. **下载 ESP-IDF**：`git clone --recursive --depth 1 -b <tag>`，解析 git 进度为百分比。
4. **安装工具链**：`python idf_tools.py install --targets=<chips>`（工具链、OpenOCD、CMake、Ninja）。
5. **安装 IDF Python 环境**：`idf_tools.py install-python-env`。
6. **USB 驱动**：列出 COM 口与 VID/PID，辨认 CP210x / CH340 / ESP32-S3 内置 USB-JTAG；缺驱动就提供下载链接，或执行 `idf-env driver install`。
7. **验证**：复制 `examples/get-started/hello_world` 到 `projects\hello_world`，`set-target` + `build`；有板子就可选烧录并打开监视器看到 "Hello world!"。
8. **完成**：总结安装路径，并带去教学页第一课。

### 2. 编译与烧录（project.py + pages/build.js）
- 项目列表（`projects\` 底下）、新建项目（从 IDF examples 选模板，含 `i2s_recorder`、ESP-SR 示例）。
- 下拉选 COM 口 + 芯片；按钮：**一键编译烧录**（`idf.py -p COMx build flash`，自动先关掉占用该口的监视器，烧完自动打开监视器）、只编译、全部清除、menuconfig（开外部终端，因为它需要 TTY）。
- 解析编译错误（`file:line:col: error:`）列成可点击清单，可用 VS Code 打开（`code -g file:line`）。

### 3. 一键更新开发环境（updater.py + pages/update.js）
- 显示目前 IDF 版本与最新的可用稳定版。
- 同一个 minor 版本内：`git fetch` → `checkout <新tag>` → `submodule update --init --recursive` → 重跑步骤 4、5。
- 跨 minor 版本：装到新目录 `esp-idf\<新版本>`，旧版本保留，可切换和回退。
- 另有「更新工具本身的 Python 套件」：`uv pip sync`。

### 4. 除错
- **串口监视器**：xterm.js 显示、ANSI 颜色、波特率选择、发送指令、重置板子（DTR/RTS）、暂停/清除/存档、关键词过滤。
- **崩溃回溯解码**：监视器侦测到 `Guru Meditation` / `Backtrace:` / `abort()`，自动调用对应芯片的 `xtensa-esp32s3-elf-addr2line` 或 `riscv32-esp-elf-addr2line`，在旁边面板显示「函数 + 文件:行号」，可点击打开源码。
- **环境诊断**：一键检查 IDF 路径、工具链版本、Python 环境、`idf.py --version`、COM 口与驱动、端口被占用（列出占用的进程）、ELF 与板子是否相符，每项给出修复建议或「自动修复」按钮。
- **JTAG/GDB**：
  - 启动 OpenOCD（ESP32-S3 内置 USB-JTAG 用 `board/esp32s3-builtin.cfg`，外接 ESP-Prog 用 `esp32-wrover-kit-3.3v.cfg` 等），显示日志。
  - 用 pygdbmi 驱动 `xtensa-esp32s3-elf-gdb`：连 `target remote :3333`、`mon reset halt`、断点（文件:行）、继续、单步、调用栈、局部变量、寄存器。
  - UI：源码面板（只读、可点行号设断点）+ 调用栈 + 变量 + 控制按钮。
  - 如果 Windows JTAG 驱动缺失，提示用诊断页修复。

### 5. 教学（tutorial.py + tutorials/ + pages/tutorial.js）
- 用 Markdown 写课程，程序内渲染；代码块旁有「用此代码新建项目」按钮。
- 「导出教学网站」：生成 `docs\index.html` 静态站（目录、搜索、上一课/下一课），可直接分享或放上 GitHub Pages。
- 初版课程：
  1. 认识 ESP32-S3 与开发板
  2. 用精灵安装环境
  3. Hello World、编译、烧录、监视
  4. GPIO 点灯与按键
  5. Wi-Fi 连线
  6. I2S 麦克风录音（INMP441）
  7. I2S 播放（MAX98357A）
  8. ESP-SR 唤醒词 + 命令词
  9. 云端 AI 语音流程（录音 → 上传 → 语音识别 / 大模型 / 语音合成 → 播放）
  10. 除错实战：看懂 Guru Meditation 与 JTAG 断点

## 6. 我追加的功能（用户授权「尽量做」）
- **使用说明书**：`manual\` 底下用 Markdown 写，内容包括每个页面的操作说明、截图、常见问题。程序内「说明」按钮会打开对应章节；可导出成 `docs\manual\` 静态网页，也可用 webview 打印成 PDF。
- **「已知限制与不足」页**：放在说明书里，诚实列出工具做不到的地方，例如：
  - 只支持 Windows
  - menuconfig 要开外部终端
  - JTAG 驱动依赖 Windows 签章
  - 不支持 Arduino / MicroPython
  - 不做程序代码编辑器（交给 VS Code）
  - OTA 需要同一个局域网
- **错误知识库**（`app\core\error_kb.json`）：把常见错误对应到中文原因和解法，编译、烧录、监视器的输出会即时比对。例如：
  - `Failed to connect ... No serial data received` → 按住 BOOT 再按 EN
  - `Permission denied COMx` → 端口被占用
  - `region 'iram0_0_seg' overflowed`
  - `PSRAM not found`
  - `Brownout detector`
  - `Task watchdog`
- **芯片工具箱**（esptool）：
  - 读取芯片型号、MAC、Flash/PSRAM 大小
  - 整片擦除
  - 备份 / 还原整片 Flash
  - 烧录现成的 .bin，例如别人给的固件
- **常用设置表单**：用图形界面改 `sdkconfig.defaults` 的常用项，包括 Flash 大小、PSRAM、CPU 频率、日志等级、分区表（含 OTA 双分区）、主控台输出（UART / USB-Serial-JTAG）。
- **固件大小分析**：解析 `idf.py size-components --format json`，用图表显示各组件占用的 Flash/RAM，并在接近上限时警告。
- **无线 OTA 一键更新**：
  - 项目模板内建 OTA 组件。
  - 工具在 PC 开 HTTP 服务器提供 `.bin`，通过串口或 mDNS 通知板子去下载更新。
  - 板子不在手边也能更新程序。
- **音频调试工具**（为 AI 语音准备）：
  - 板子用模板中的 `audio_dump` 组件，把 I2S 麦克风的 PCM 通过 USB-CDC 传上来。
  - UI 即时显示波形和音量（VU 表）、频谱，可录成 WAV 存盘和回放。
  - 用来检查麦克风接线、增益、噪音。
- **项目模板库**：
  - 基础类：hello、blink、wifi
  - 声音类：`i2s_mic_record`、`i2s_speaker_play`、`esp_sr_wakeword`
  - 云端 AI 语音客户端骨架：WebSocket + Opus，服务器地址留空
  - `ota_ready`
  - 附接线图（SVG）
- **VS Code 整合**：新建项目时生成 `.vscode\` 设置（`compile_commands.json` 的 IntelliSense、tasks.json 调用本工具的 build/flash），以及「用 VS Code 打开」按钮。
- **多版本 / 多板子**：可保存多个开发板设置（名称、芯片、COM 口、JTAG 类型），也可切换已安装的 IDF 版本。
- **诊断报告一键打包**：把日志、config、系统信息、`idf.py --version`、最后一次错误打包成 zip，并移除用户名路径，方便求助。
- **界面**：繁体中文 / 简体中文 / English 切换（`ui\i18n\*.json`）、深色和浅色主题、首页仪表板（环境状态、最近项目、已连接板子）。
- **操作历史**：每次 build/flash/update 都记录时间、结果、耗时，可查看日志。

## 7. 商业产品级的外观与质量（用户要求「做成可以卖的样子」，实际自用）
- **品牌**：
  - 产品名暂定 **ChipForge**（可改），副标「ESP32 开发工作台」。
  - 自绘 Logo 和图标（SVG → .ico），不使用乐鑫 Logo，ESP32 只作为描述用词。
  - 统一的配色、字体（系统字体 + 等宽字体）和设计变量（`ui\css\tokens.css`）。
- **界面打磨**：
  - 启动画面（splash）。
  - 首次启动的引导导览（onboarding）。
  - 空状态插图、骨架加载动画、Toast 通知、确认对话框。
  - 全部图标用内建 SVG 图标集，不依赖外网。
  - 键盘快捷键：F5 编译烧录、Ctrl+M 监视器。
  - 视窗大小和位置记忆。
- **安装包**：用 **Inno Setup** 产生 `ChipForge-Setup-x.y.z.exe`，内容包括：
  - 安装时附带 `uv.exe` 和 app 源码；首次启动在安装目录建立 venv。仍符合「自己建 VM、自己管 libraries」的要求。
  - 开始菜单和桌面快捷方式、卸载程序（可选是否一起删除 IDF 和工具链）、文件关联 `.cfproj`。
  - 也保留「免安装绿色版」zip。
- **工具自我更新**：读取一个可设置的 `update.json`（版本号、下载 URL、SHA256、更新说明），在 app 内显示「有新版本」并一键下载安装。默认来源可以留空，或设成 GitHub Releases。
- **版本与发行**：
  - 语义化版本号；`CHANGELOG.md` 也显示在 app 的「新功能」对话框。
  - 「关于」页包括版本、构建日期、开源第三方授权清单 `THIRD_PARTY_LICENSES.txt`（pywebview、xterm.js、pyserial 等）。
- **稳定性**：
  - 全局例外捕获，崩溃时在本机写 crash log，并显示友善错误页，附「打包诊断报告」按钮。不做网络上传。
  - 日志轮替。
  - 长时间作业都可以取消。
- **质量**：
  - `pytest` 单元测试；`ruff` 格式和检查。
  - `build_release.ps1` 一键完成：测试 → 生成版本号 → 导出说明书网站 → 打包安装程序。
- **不做的**：授权序号、付费功能锁、联网统计（自用不需要，但在架构上保留 `license.py` 接口位置）。
- **程序代码签章**：说明书说明如何用自己的证书签 exe，避免 SmartScreen 警告。默认不签。

## 实作阶段（按顺序，每阶段都可运行）
1. **骨架**：`bootstrap.ps1`、`start.bat`、venv、pywebview 视窗、JS ↔ Python 双向事件、runner.py（串流日志）、i18n、主题、首页仪表板。
2. **安装精灵**：步骤 1–8 与断点续装。
3. **编译与烧录**页 + 串口监视器 + 回溯解码 + 错误知识库。
4. **环境诊断** + **更新开发环境** + 芯片工具箱 + 诊断报告打包。
5. **项目模板库** + 常用设置表单 + 大小分析 + VS Code 整合 + 多板子。
6. **JTAG/GDB**。
7. **OTA 无线更新** + **音频调试工具**。
8. **教学课程** + **使用说明书** + 「已知限制」页 + 导出静态网站。
9. **产品化**：品牌图标、引导导览、关于页和授权清单、自我更新、crash log、Inno Setup 安装包、`build_release.ps1`。（设计变量和 splash 在阶段 1 就先做好，确保整体风格一致。）

## 验证方式
- 阶段 1：删掉 `.venv` 后双击 `start.bat`，应自动建立环境并打开视窗；在 JS 按钮调用 Python 执行 `git --version`，日志即时显示。
- 阶段 2：在乾净目录跑完精灵，`hello_world` 编译成功；中途关掉程序再开，可从断点继续；切换镜像也能装好。
- 阶段 3：接 ESP32-S3 一键编译烧录，监视器看到输出；在示例里故意写 `*(int*)0 = 0;`，确认回溯解码出正确的文件和行号。
- 阶段 4：拔掉板子或占用 COM 口，诊断要能正确报告；更新到较新的 patch 版本后仍可编译。
- 阶段 5：每个模板都能新建并编译成功；用设置表单开启 PSRAM 后，开机日志能看到 PSRAM；VS Code 打开项目后 IntelliSense 没有红线。
- 阶段 6：用 S3 内置 USB-JTAG 在 `app_main` 设断点、单步、看变量。
- 阶段 7：OTA 推送后板子重启为新版本；音频工具录出的 WAV 能正常播放，波形随说话变化。
- 阶段 8：导出的 `docs\index.html` 直接用浏览器打开，链接和图片都正常。
- 阶段 9：在一台乾净的 Windows（或新的用户账号）执行 `ChipForge-Setup.exe`，确认安装、首次启动、精灵、卸载全部流程正常；把 `update.json` 指向本机文件，测试自我更新。
- 核心模块（backtrace 解析、git 进度解析、编译错误解析、IDF env 解析）用 pytest 写单元测试。
