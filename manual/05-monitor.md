# 串口监视器与崩溃解码

> 读取板子输出、送出指令、崩溃自动解码、问题提示。

## 基本操作

- 选择串口与鲍率 → **连线**。烧录完成后会自动打开 (可在设定关闭)。
- **重置**：透过 RTS 拉 EN 脚重启板子。
- **下载模式**：同时拉低 IO0，让板子进入 bootloader。
- **时间戳**：每行前面加上 `时:分:秒.毫秒`。
- **反白关键字**：输入文字后，符合的内容会以黄底标示。
- **暂停**：暂停画面更新 (资料仍在接收，恢复后补上)。
- **存档**：同时把输出写入 `logs\serial\` 的文字档。
- 下方输入框送出文字，可选择行尾 (CR+LF / LF / CR / 无)，↑↓ 键翻历史。

USB-Serial-JTAG 板子在重置时 COM 口会短暂消失，监视器会**自动重新连线**。

## 崩溃自动解码

侦测到下列讯息时，自动用当前项目的 ELF 与 `addr2line` 解码：

- `Guru Meditation Error`
- `abort() was called`
- `Stack canary watchpoint` / `stack overflow`
- 独立出现的 `Backtrace:`

右侧会列出每一层的**函数名称与 文件:行号**，你自己的程序以橘色反白。点一下用 VS Code 开启。

## 固件比对

板子开机时会印出 `ELF file SHA256`，ChipForge 会与当前项目的 ELF 比对。不符时会警告——这表示板上跑的不是当前项目，回溯解码可能指到错的地方。

## 问题提示

监视器输出也会比对错误知识库，例如：

- `Brownout detector was triggered` → 电源不足
- `Task watchdog got triggered` → 任务没有让出 CPU
- `PSRAM ID read error` → PSRAM 设定与硬件不符

## 特殊输出

| 板子印出 | ChipForge 动作 |
|---|---|
| `CHIPFORGE_IP=x.x.x.x` | 记住板子 IP，OTA 页自动填入 |
| `CFAU` 音频封包 | 分流到音频调试工具，不会显示成乱码 |
| `CFAU_RATE=16000` | 设定音频取样率 |
