# ChipForge 项目纪录 (md/)

这个资料夹是 ChipForge 的**完整设计纪录**：需求、架构、每个功能的规格、通讯协定、建置与发行流程、踩过的坑，以及开发历程。
目标是：**只看这些文件，就能把整个程序重新做出来**，或让新的开发者 / AI 快速接手。

使用者手册在 `manual/`，教学课程在 `tutorials/`；这里是给**开发者**看的。

## 怎么读

| 顺序 | 文件 | 内容 |
|---|---|---|
| 1 | [00-product.md](00-product.md) | 产品定位、需求来源、完整功能清单 |
| 2 | [01-architecture.md](01-architecture.md) | 程序架构：行程、执行绪、Python ↔ JS 桥接、作业系统、设定、路径 |
| 3 | [02-environment.md](02-environment.md) | 自管 Python 环境 (uv + 3.12)、启动脚本、相依套件 |
| 4 | [03-idf-integration.md](03-idf-integration.md) | ESP-IDF 安装、环境变数、编译烧录、VS Code / 终端整合、OpenOCD |
| 5 | [04-features.md](04-features.md) | 每个功能的规格 (监视器、除错、健康监看、即时变数、网络工具…) |
| 6 | [05-protocols.md](05-protocols.md) | 板子 ↔ 电脑的串口协定 (CFTM / CFFS / CFAU / CFRD / CFWR) 与其他协定 |
| 7 | [06-frontend.md](06-frontend.md) | 介面架构、页面生命周期、设计变量、元件惯例 |
| 8 | [07-firmware.md](07-firmware.md) | 项目模板与元件库的格式与写法 |
| 9 | [08-build-release.md](08-build-release.md) | 测试、打包 (PyInstaller)、安装程序 (Inno Setup)、发行 |
| 10 | [09-testing.md](09-testing.md) | 验证方法 (单元测试、devserver + 无头浏览器、模拟板子、实际编译) |
| 11 | [10-pitfalls.md](10-pitfalls.md) | 踩过的坑与规则 (一定要读) |
| 12 | [11-history.md](11-history.md) | 开发历程：使用者需求与每次决策 |
| 13 | [12-rebuild-guide.md](12-rebuild-guide.md) | **从零重建的步骤** |
| 附录 | [13-original-plan.md](13-original-plan.md) | 专案开始时的规划原文 |

## 自动产生的参考 (直接从程序码萃取)

执行 `.venv\Scripts\python.exe tools\gen_md.py` 会重新产生下列文件，程序码改了之后请重跑：

| 文件 | 内容 |
|---|---|
| [90-api.md](90-api.md) | 所有 JS 可呼叫的 Python API (方法、参数、对应的核心函式) |
| [91-events.md](91-events.md) | 所有 Python → JS 事件，以及谁送出、谁监听 |
| [92-config.md](92-config.md) | `data/config.json` 的默认值与所有用到的键 |
| [93-pages.md](93-pages.md) | 介面页面与左侧选单 |
| [94-templates-parts.md](94-templates-parts.md) | 项目模板与元件库的完整清单 |
| [95-files.md](95-files.md) | 版本控制中每个档案的用途与行数 |

## 维护规则

- 新增功能：在 `04-features.md` 加一节规格；有新协定写进 `05-protocols.md`；踩到坑写进 `10-pitfalls.md`；在 `11-history.md` 记一笔。
- 改了 API、事件、设定键、页面、模板或元件：重跑 `tools/gen_md.py`。
- 这些文件与程序码一起 commit。
