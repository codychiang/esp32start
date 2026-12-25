# 01 程序架构

## 行程与执行绪

```
ChipForge (单一 Python 行程)
├─ 主执行绪：pywebview / WinForms 讯息回圈 (webview.start)
├─ event-flush：每 40 ms 把事件批次送进网页
├─ TaskManager 的作业执行绪 (每个长时间作业一条)
├─ 串口监视器读取执行绪、即时变数轮询、健康监看计时器
├─ JTAG：OpenOCD / GDB 子行程 + 读取执行绪
├─ 网络工具：MQTT 服务器 (ThreadingTCPServer)、TCP/UDP 收发执行绪
└─ 子行程：idf.py、esptool、idf_tools.py、OpenOCD、GDB、addr2line、esp-coredump…
```

所有子行程都用 `CREATE_NO_WINDOW` 启动 (不跳黑色视窗)，输出以 bytes 读取再解码 (`runner.decode`：先 UTF-8，失败用系统编码)。

## 进入点

| 指令 | 用途 |
|---|---|
| `python -m app` → `app/main.py` | 桌面程序 |
| `python -m app.cli <动作> [项目]` | 命令列：build / build_flash / flash / clean / fullclean / diag / install / export-docs / voice-server (VS Code tasks.json 使用) |
| `python -m app.devserver --port 8770` | 开发用：用一般浏览器开介面，API 走 HTTP |
| 打包版 `ChipForge.exe` / `ChipForgeCLI.exe` | 同上两者；`ChipForgeCLI.exe --run-module esptool …` 代替 `python -m esptool` |

`app/main.py` 做的事：建立资料夹 → 日志 (轮替 2 MB × 3) → 全域例外处理 (写 `logs/crash.log` 并送 `app.crash` 事件) → 背景同步 IDE 设定 → 设 WebView2 自动播放旗标 → 设 AppUserModelID → 建立视窗 (记住大小位置，最小 1060×680，背景色 `#0f1218`) → `loaded` 时接上事件汇流排 → `shown` 时用 pythonnet 换视窗图示 → `closing` 时若有作业执行中先确认，再取消作业、关监视器、停 JTAG。

## Python ↔ JavaScript 桥接

**JS → Python**：pywebview 的 `js_api`。`app/api.py` 的 `Api` 类别每个公开方法都能在 JS 用 `window.pywebview.api.<方法>(...)` 呼叫。前端包一层 Proxy：`api.<方法>(...)` (`ui/js/api.js`)，会先等 `pywebviewready`。

- `Api` 只做参数检查与转发，逻辑全在 `app/core/`。
- 每个方法都加 `@safe`：例外 → `{ok: false, error: str(e)}`，前端用 `r.ok === false` 判断；`must()` 会自动 toast 并 throw。
- 长时间的动作回传 `{ok: true, task: {...}}`，进度用事件回报 (见下)。
- 完整清单见 [90-api.md](90-api.md)。

**Python → JS**：`app/events.py` 的 `EventBus`。任何执行绪都能 `bus.emit(type, payload)`；flush 执行绪每 40 ms 取最多 2000 笔，用 `window.evaluate_js("window.cf.dispatch([...])")` 一次送出 (大量日志不会卡介面)。前端 `ui/js/bus.js` 的 `on(type, fn)` 订阅，回传取消函式。完整清单见 [91-events.md](91-events.md)。
`bus.subscribe(fn)` 让 Python 端也能监听 (CLI 与测试使用)。

## 长时间作业 (TaskManager, `app/core/runner.py`)

```python
tasks.start(kind, title, fn, group=None) -> {"ok": True, "task": {...}}
```

- `fn(task)` 在新执行绪跑。`task.run(cmd, env, cwd, on_line)` 执行子行程并逐行串流 (区分 `\r` 进度列 → `transient`)。
- `task.log / info / progress(pct, text) / hint`，各自送 `task.log / task.progress / task.hint` 事件；结束送 `task.end` (含 `status` ok/failed/cancelled、`result`、`error`)。
- 同一个 `group` 同时只能有一个作业 (例如 `serial` 群组避免同时占用串口、`idf` 群组避免同时安装)。
- 取消：`task.cancel()` 用 psutil 杀整个子行程树 (`kill_tree`)。
- 每个作业的完整日志写到 `logs/tasks/`，历史纪录写 `data/history.json` (诊断页「操作历史」)。
- 每行输出会比对错误知识库 (`error_kb.json`)，命中就送 `task.hint` (中文原因 + 解法)。
- 前端 `ui/js/tasks.js` 的 `follow(start, {log, progress, text, hints})` 把作业串到画面，回传 promise (resolve 为 `task.end` 的内容)。底部工作列显示执行中的作业。

## 设定 (`app/config.py`)

- 档案 `data/config.json`；`Config` 执行绪安全 (RLock)、原子写入 (先写 .tmp 再 replace)、载入时与 `DEFAULTS` 深度合并。
- 点号路径：`config.get("monitor.baud")`、`config.set("ota.host", ip)`。
- `config.active_board()` / `update_board()`：开发板设定 (名称、芯片、串口、鲍率、JTAG 介面)。
- 前端只能透过 `set_config` 写 `SETTABLE` 白名单内的键。
- 键与默认值见 [92-config.md](92-config.md)。

## 路径 (`app/paths.py`)

全部集中定义，整个资料夹可携带：

| 路径 | 内容 |
|---|---|
| `ROOT` | 原始码版 = 专案根目录；打包版 = exe 所在资料夹；可用环境变数 `CHIPFORGE_ROOT` 覆盖 |
| `.venv/` | ChipForge 自己的 Python 环境 |
| `tools/uv/uv.exe`、`tools/python/` | uv 与它下载的 Python 3.12 |
| `esp-idf/<版本>/` | ESP-IDF 原始码 |
| `.espressif/` | `IDF_TOOLS_PATH`：工具链、OpenOCD、IDF 的 Python 环境 |
| `data/` | config.json、history.json、webview 储存、启动脚本、eim_idf.json |
| `logs/` | chipforge.log、crash.log、tasks/、triggers/ |
| `projects/` | 使用者项目 |
| `backups/`、`reports/`、`recordings/`、`docs/` | 备份、报告、录音、导出的网站 |
| `.cache/downloads/` | 下载暂存 (可续传) |

`FROZEN` (PyInstaller) 时：`base_python()` 用 uv 下载 Python 3.12 到 `tools/python` (执行 idf_tools.py 需要真的 python.exe)；`module_cmd("esptool")` 改用 `ChipForgeCLI.exe --run-module esptool`。

## 两套 Python 环境 (不能混用)

1. **ChipForge 的环境**：`.venv` (uv 建立，Python 3.12)，套件来自 `requirements.lock`。
2. **ESP-IDF 的环境**：`.espressif/python_env/idf5.5_py3.12_env`，由 `idf_tools.py install-python-env` 建立。所有 `idf.py`、esp-coredump、nvs_tool 都在这个环境执行。

## 模组分层

```
app/api.py           ← JS 入口 (薄)
app/core/*.py        ← 各功能逻辑，彼此可呼叫
app/core/runner.py   ← 子行程与作业
app/core/idf_env.py  ← 所有 IDF 指令的环境
app/config.py / paths.py / events.py ← 基础
```

各模组职责见 [95-files.md](95-files.md)，功能规格见 [04-features.md](04-features.md)。

## 错误处理原则

- 后端：使用者可理解的错误用 `ValueError` / `TaskFailed` 丢出，讯息写中文、说明下一步怎么做。
- 前端：`ok:false` → toast；作业失败 → 日志 + 错误知识库提示卡。
- 未预期的例外 → `crash.log` + 前端当机画面 (可打包诊断报告)。
- 分析类功能 (健康监看、遥测解析) 的例外一律吞掉，不能影响监视器。
