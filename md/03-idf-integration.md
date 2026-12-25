# 03 ESP-IDF 整合

## 安装位置

- 原始码：`esp-idf/<版本>/` (例如 `esp-idf/v5.5.7`)，来自官方 **release zip** (含子模组)，也支援 git clone。
- 工具：`IDF_TOOLS_PATH=.espressif`。工具链、OpenOCD、CMake、Ninja、GDB、IDF 的 Python 环境全部在这里。
- 不写系统环境变数、不动登录档 (长路径支援除外，需要使用者同意 UAC)。

## 安装精灵 (`app/core/installer.py` + `ui/js/pages/wizard.js`)

8 个步骤，每步状态存在 `config.wizard.steps`，关掉再开会从断点继续：

| 步骤 | 内容 |
|---|---|
| `syscheck` | Windows 版本、磁碟空间 ≥ 10 GB、路径不含中文与空白、长路径支援 (可一键开启)、Git、网络与各镜像延迟 (自动推荐较快的) |
| `select` | 版本 (从 GitHub / 镜像抓稳定版清单，离线用内建清单；推荐 v5.5.7)、芯片 (可多选，默认 esp32s3)、下载来源 (global / cn)、方式 (zip / git) |
| `download` | 下载 zip (可续传、SHA256、进度) 并解压到 `esp-idf/<版本>`；或 `git clone --recursive` 解析百分比 |
| `tools` | `idf_tools.py install --targets=<芯片>` |
| `pyenv` | `idf_tools.py install-python-env` |
| `drivers` | 列出 COM 口与 USB 晶片 (CP210x / CH340 / CH343 / 内置 USB-JTAG / FT2232)，缺驱动给下载连结 |
| `verify` | 从 IDF 示例建立 `hello_world`，`set-target` + `build` |
| `done` | 总结、导向第一课 |

镜像：`cn` 时设定 `IDF_GITHUB_ASSETS=dl.espressif.cn/github_assets` 等。

## 取得 IDF 环境 (`app/core/idf_env.py`)

```
base_env(version)  = os.environ + IDF_PATH + IDF_TOOLS_PATH + 镜像变数
export_env(version) = base_env + `python idf_tools.py export --format key-value` 的结果
```

- export 结果缓存在 `config.idf.env_cache.<版本>` (只存与 base 不同的变数，PATH 存成 `PATH_PREFIX`)，之后秒取。设定变动时 `invalidate()`。
- `idf_py_cmd(version)` = `[IDF 的 python, idf.py]`。
- `find_toolchain_bin(target, "gdb" / "addr2line" / "nm"…)`：依芯片架构找 `xtensa-esp32s3-elf-*` 或 `riscv32-esp-elf-*`。
- `active_version()` / `installed_versions()` / 版本排序 `version_key()`。

## 项目动作 (`project.start_action`)

| 动作 | 指令 |
|---|---|
| build | `idf.py build` (编译前自动建立存档点；解析 `file:line:col: error:` 送 `build.diag`) |
| flash | `idf.py -p COMx flash` |
| build_flash | `idf.py -p COMx build flash` |
| clean / fullclean | `idf.py clean` / `fullclean` |
| set_target | `idf.py set-target <芯片>` |
| reconfigure | `idf.py reconfigure` |

- 烧录前 `monitor.release(port)` 释放串口，烧完若原本开着会自动重开监视器。
- menuconfig 需要 TTY → 开外部 PowerShell 视窗执行。
- 项目资讯：`.chipforge.json` (模板、标题、芯片、建立时间)；ELF 位置由 `build/project_description.json` 取得。

## ESP-IDF 终端与 VS Code (`app/core/ide.py`)

- `data/activate_idf_<版本>.ps1`：载入该版本 IDF 环境的脚本 (支援 `-e` 参数直接执行指令)。
- 「ESP-IDF 终端」：开 PowerShell 并执行上面的脚本，可以直接打 `idf.py`。可建立桌面 / 开始选单捷径。
- **VS Code ESP-IDF 扩充 (v2.x) 整合**：扩充使用 EIM 格式的 `eim_idf.json` 找 IDF。ChipForge 写 `data/eim_idf.json` (列出已安装版本、路径、启动脚本)，并在使用者设定加上
  - `idf.eimIdfJsonPath` = data/eim_idf.json
  - `idf.currentSetup` = 目前 IDF 路径
- 开项目：产生 `<项目>/<项目>.code-workspace` 并以 workspace 开启；同时产生 `.vscode/` (IntelliSense 用 `compile_commands.json`、tasks.json 呼叫 ChipForge CLI 的 build / flash)。
- 可一键安装 VS Code 扩充 (`code --install-extension espressif.esp-idf-extension`)。

## 更新环境 (`app/core/updater.py`)

- 检查新版 (同主次版本的最新 patch 与最新稳定版)。
- 安装新版到**独立资料夹** (旧版保留可回退)，`switch` 切换、`remove` 移除。
- 更新 ChipForge 自己的套件：`uv pip sync`。
- 清除下载暂存。

## OpenOCD / GDB 设定 (JTAG，`app/core/jtag_debug.py`)

| 介面 | OpenOCD 参数 |
|---|---|
| 内置 USB-JTAG (S3/C3/C6/H2/C5/P4) | `-f board/<芯片>-builtin.cfg` |
| ESP-Prog (FT2232) | ESP32：`-f board/esp32-wrover-kit-3.3v.cfg`；其他：`-f interface/ftdi/esp_ftdi.cfg -f target/<芯片>.cfg` |
| WCH CH347 | `-c "adapter driver ch347" -c "transport select jtag" -f target/<芯片>.cfg -c "adapter speed 15000"` (驱动默认找 1A86:55DD/55DE/55E7，Windows 需 WinUSB) |
| esp-usb-bridge | `-f board/<芯片>-bridge.cfg` (303A:1002) |
| 稳定模式 (任何介面) | 前面加 `-c "set ESP_RTOS none" -c "set ESP_FLASH_SIZE 0"`，后面加 `-c "adapter speed 5000"` (CH347 用 3750) |

另外固定加 `-c "gdb_port 3333" -c "telnet_port 4444" -c "tcl_port disabled"`。OpenOCD 输出出现 "Listening on port 3333" 视为就绪 (12 秒逾时)。

GDB：`<toolchain>-gdb --nx --quiet --interpreter=mi3 <elf>`，依序送 `-gdb-set mi-async on`、`pagination off`、`confirm off`、`-target-select extended-remote :3333`、`monitor reset halt`、`maintenance flush register-cache`，重新设定断点，(可选) `-break-insert -t app_main`，`-exec-continue`。
