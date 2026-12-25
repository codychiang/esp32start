# 安装精灵

> 每一步做什么、装到哪里、失败怎么办。

## 步骤说明

| 步骤 | 内容 | 产出位置 |
|---|---|---|
| 1 系统检查 | Windows、磁盘、Git、长路径、路径、网路测速 | — |
| 2 版本与芯片 | 选 ESP-IDF 版本、芯片、下载来源、下载方式 | `data\config.json` |
| 3 下载 | 下载发行版 zip (可续传) 或 git clone | `esp-idf\<版本>` |
| 4 工具链 | `idf_tools.py install` 编译器、CMake、Ninja、OpenOCD、GDB | `.espressif\tools` |
| 5 Python 环境 | `idf_tools.py install-python-env` | `.espressif\python_env` |
| 6 USB 驱动 | 列出串口、侦测驱动问题 | — |
| 7 验证 | 建立并编译 hello_world | `projects\hello_world` |
| 8 完成 | 摘要、开始第一课 | — |

每个步骤的状态都会储存。关掉 ChipForge 再打开，会从未完成的步骤继续。步骤 3~5 可以用「一键完成」连续执行。

## 下载方式

- **发行版 zip (推荐)**：官方发布的完整原始码包 (含子模组)，支持断点续传，不需要 Git。
- **Git clone**：方便追踪原始码变动，但大陆地区可能较慢。

## 下载来源

| 来源 | ESP-IDF | 工具链 | Python 套件 | 组件仓库 |
|---|---|---|---|---|
| 国际 | GitHub | GitHub | PyPI | components.espressif.com |
| 中国大陆 | dl.espressif.cn | dl.espressif.cn | 阿里云 PyPI 镜像 | 乐鑫国内档案镜像 |

## 失败处理

失败的步骤会显示红色，作业日志中会有问题提示卡片。修正后按「重新执行」即可，已完成的部分不会重做 (例如已下载的 zip 不会重新下载)。

精灵右上角「重新开始」只会清除步骤状态，不会删除已安装的档案。
