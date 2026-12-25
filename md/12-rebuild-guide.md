# 12 从零重建指南

依这个顺序做，每一步都可以执行与验证。细节分别在其他文件。

## 0. 准备
- Windows 10/11 x64，安装 Git。不需要预先装 Python 或 Node。
- 建立资料夹 (路径**不要有中文或空白**)，例如 `D:\workspace_esp32`。

## 1. 自管环境 ([02-environment.md](02-environment.md))
1. 写 `requirements.in`，`bootstrap.ps1` (下载 uv → 装 Python 3.12 到 `tools\python` → `.venv` → `uv pip sync requirements.lock`)，`start.bat` (纯 ASCII、CRLF)。
2. 用 `uv pip compile requirements.in -o requirements.lock` 锁版本。
3. ✅ 验证：删掉 `.venv` 后双击 `start.bat` 会自动建好环境。

## 2. 骨架 ([01-architecture.md](01-architecture.md))
1. `app/paths.py`、`app/config.py` (DEFAULTS 见 [92-config.md](92-config.md))、`app/events.py` (批次 EventBus)、`app/core/runner.py` (TaskManager)。
2. `app/api.py` (`Api` + `@safe`)、`app/main.py` (pywebview 视窗)。
3. 前端骨架 ([06-frontend.md](06-frontend.md))：`index.html`、`tokens.css`、`app.css`、`api.js`、`bus.js`、`router.js`、`state.js`、`ui.js`、`icons.js`、`tasks.js`、首页。
4. `app/devserver.py`，以便用浏览器测试。
5. ✅ 验证：JS 按钮呼叫 Python 执行 `git --version`，日志即时出现在画面。

## 3. ESP-IDF ([03-idf-integration.md](03-idf-integration.md))
1. `download.py` (续传、SHA256、解压进度)、`idf_env.py`、`installer.py` + 精灵页面 8 步。
2. `project.py` (建立、动作、编译错误解析)、`ports.py`、`serial_monitor.py` (先不含协定拦截)、`backtrace.py`、`error_kb.json`。
3. ✅ 验证：干净资料夹跑完精灵，hello_world 编译成功；关掉程序再开能续装。

## 4. 除错与环境 ([04-features.md](04-features.md))
诊断、更新环境、芯片工具箱、coredump、JTAG (`jtag_debug.py`：OpenOCD + GDB/MI)、IDE 整合 (`ide.py`)。

## 5. 项目工具
模板 (`templates/`，格式见 [07-firmware.md](07-firmware.md)，清单见 [94-templates-parts.md](94-templates-parts.md))、常用设置、分区表、存档点、大小分析、堆栈分析、引脚规划、元件库 (`parts/`)、发布与量产。
✅ 每个模板与元件在 ESP32-S3 实际编译。

## 6. 板子沟通协定 ([05-protocols.md](05-protocols.md))
依序加入监视器的前缀拦截与：音频 (CFAU)、系统监控元件与执行仪表板 (CFTM)、档案管理 (CFFS)、即时变数 (CFRD/CFWR)、GDB Stub。

## 7. 监看与工具
健康监看、网络工具 (MQTT broker 照协定文件自己实作，用 paho-mqtt 测互通)、设备检视器、USB 驱动、板子改造精灵、OTA、AI 助手。

## 8. 内容
教学 `tutorials/` (10 课)、说明书 `manual/` (18 章，含已知限制)、`docs.py` (Markdown → HTML、导出网站)。

## 9. 产品化 ([08-build-release.md](08-build-release.md))
主题、导览、命令面板、音效、当机画面、新功能视窗、自我更新、`THIRD_PARTY_LICENSES.txt`、图示 (`tools/make_icon.py`)、PyInstaller spec、Inno Setup、`build_release.ps1`。
✅ 在干净的 Windows 使用者帐号安装、启动、跑精灵、解除安装。

## 10. 收尾
- 测试 ([09-testing.md](09-testing.md))：pytest + ruff 全过。
- 读一遍 [10-pitfalls.md](10-pitfalls.md)，确认每一条都处理了。
- `tools/gen_md.py` 产生参考文件，与 [90-api.md](90-api.md)、[91-events.md](91-events.md) 对照是否齐全。

## 对照清单

重建完成后，下列项目应与本资料夹的自动产生文件一致：
- API 方法数量与名称 ([90-api.md](90-api.md))
- 事件名称 ([91-events.md](91-events.md))
- 设定键 ([92-config.md](92-config.md))
- 页面与选单分组 ([93-pages.md](93-pages.md))
- 模板与元件 ([94-templates-parts.md](94-templates-parts.md))
