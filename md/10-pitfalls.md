# 10 踩过的坑与规则

## Windows / 脚本
1. **`start.bat` 只能用 ASCII + CRLF**。中文 Windows cmd 以系统编码读 .bat，UTF-8 中文或 LF 换行会让整个脚本失效。`.gitattributes` 已强制 CRLF。
2. `.ps1` 用 **UTF-8 with BOM**，否则 PowerShell 5.1 中文乱码。Inno `.iss` 也需要 BOM (发行脚本会自动转)。
3. PowerShell here-string 传给 `python -c` 会弄坏引号 → 把脚本写成档案再执行。
4. `Compress-Archive` 遇到刚产生、被防毒扫描中的 exe 会锁档失败 → 用 .NET `ZipFile` + 重试。
5. 子行程一律 `CREATE_NO_WINDOW`；输出先 UTF-8 解，失败再用系统编码 (cp950 / cp936)。
6. WMI (`Get-CimInstance Win32_PnPEntity`) 查 USB 要 7~9 秒 → 改读登录档 `Enum\USB` + `cfgmgr32.CM_Locate_DevNodeW` (5 ms)。
7. 需要系统管理员的动作用 `ShellExecuteExW` + `runas` + `SEE_MASK_NOCLOSEPROCESS` 等待结束；无法直接拿输出 → 让 `cmd /c` 导到日志档再读。

## pywebview / WebView2
8. 音效：WebView2 默认要使用者操作后才能播放 → 设 `WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS=--autoplay-policy=no-user-gesture-required`，并在第一次点击时 `AudioContext.resume()`。
9. 视窗图示要在 `shown` 事件用 pythonnet 在 UI 执行绪设定 (`form.Invoke(Action(...))`)。
10. 不要每行 log 都 `evaluate_js` → 事件汇流排 40 ms 批次。

## ESP-IDF
11. `idf_build_set_property(COMPILE_OPTIONS ... APPEND)` **一次只能一个值**，`-fstack-usage` 与 `-fcallgraph-info=su` 要分两行。
12. 堆栈分析：ROM / libgcc 函式没有 .su 资料，用前缀估计，不然会严重高估。
13. 引脚规划只能看项目自己的 Kconfig 符号 (+ Kconfig 的 int 默认值)，不能扫 `CONFIG_SOC_*` (会把芯片能力当成脚位)。
14. NVS 解析要用板子实际的 nvs 分区大小，不是默认值。
15. ESP32-S3 内置 USB-JTAG：要改用外接 JTAG 脚 (GPIO39~42) 必须烧 eFuse，**不可逆**。外接除错器只建议给旧款 ESP32。
16. S3 的原生 USB 一次只能给一个功能：韧体用 TinyUSB (例如 DAP 固件) 时内置 USB-JTAG 消失，要进下载模式或换固件。
17. Windows 上 OpenOCD 的 USB-JTAG 介面需要 WinUSB 驱动 (乐鑫 `idf-env driver install --espressif`)；CDC 串口介面用内建驱动即可。
18. GDB Stub 的 Z0 用硬件断点实作，**没有 Z1** → 不要 `-break-insert -h`。打开串口时把 DTR/RTS 设 False，否则会触发自动重置电路。
19. GDB/MI 的 c-string 参数里反斜线要跳脱 (`\\.\COM10` 要写成 `"\\\\.\\COM10"`)。

## 串口协定
20. 前缀行可能被切在两次读取之间 → 不完整的「像前缀」的行要先保留。
21. 音频解析器曾把文字 `CFAU_RATE` 当成封包吃掉 → 不完整且确定不是封包的要放回文字。
22. 板子端只能有一个任务读 stdin；两个元件都要读时用 weak 符号转交。
23. 用到 Wi-Fi 的功能用 `#pragma weak`，避免没用 Wi-Fi 的项目被连结进几百 KB 的 Wi-Fi 函式库。

## 前端
24. `.hint` 是 flex：内容要包一层 `<div>`。`logview` 是 pre-wrap：模板字串不要换行缩排。
25. 十六进位检视器放在对话视窗里量不到高度 → ResizeObserver。
26. 需要「页面没开也要追踪」的状态 (监视器开关、健康警示) 要在模组层级监听事件。
27. 节流的统计事件要补送最后一批 (trailing)，否则画面停在旧数字。
28. 同一行触发多个规则时要去重 (看门狗那行同时是 E log)。

## 打包
29. 打包版没有 `app/__init__.py` 档案可读、没有 python.exe：建置日期用 exe 时间；IDF 工具用 uv 下载的 Python 3.12；`python -m esptool` 改 `ChipForgeCLI.exe --run-module esptool`。
30. Inno 解除安装的提问要用 `SuppressibleMsgBox`，静默解除安装才不会卡住。

## 流程 (使用者要求)
31. **验证完要关掉**自己开的行程 (devserver、无头 Edge、测试服务器)，并删除测试项目、还原设定。
32. 不要每做完一项就停下来问；自己规划下一步。
33. 有实体硬件才能确认的事情，要明白告诉使用者「只用模拟验证」。
