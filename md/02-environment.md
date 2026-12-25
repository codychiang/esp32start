# 02 自管 Python 环境与启动

## 档案

| 档案 | 作用 |
|---|---|
| `start.bat` | 使用者双击启动。没有 `.venv` 就先跑 `bootstrap.ps1`，再用 `.venv\Scripts\pythonw.exe -m app` 开程序 |
| `bootstrap.ps1` | 下载 uv → 用 uv 安装 Python 3.12 到 `tools\python` → 建 `.venv` → `uv pip sync requirements.lock` |
| `requirements.in` | 直接相依 (pywebview、pyserial、pygdbmi、markdown、packaging、psutil、esptool；开发用 pytest、ruff、anthropic、pyinstaller) |
| `requirements.lock` | `uv pip compile` 锁定的完整版本 |
| `pyproject.toml` | 版本号、ruff 与 pytest 设定 |

## bootstrap.ps1 流程

1. `tools\uv\uv.exe` 不存在 → 从 GitHub 下载 uv 的 Windows zip 解压。
2. 环境变数：`UV_PYTHON_INSTALL_DIR=tools\python`、`UV_CACHE_DIR=.cache\uv` (全部留在资料夹内)。
3. `uv venv --python 3.12 .venv`
4. `uv pip sync requirements.lock --python .venv`
5. 失败时显示中文说明并暂停。

## 硬性规则 (曾经出错)

- **`start.bat` 必须是纯 ASCII + CRLF**。中文 Windows 的 cmd 用 CP950/936 读 .bat，UTF-8 中文或 LF 换行会让整个脚本坏掉。`.gitattributes` 强制 `*.bat eol=crlf`。
- `.ps1` 存成 **UTF-8 with BOM** (Windows PowerShell 5.1 才不会把中文读成乱码)。
- 不要依赖系统安装的 Python (使用者有 3.14，pythonnet 不稳)。
- 修改启动流程后，要**用真正的进入点验证** (双击 / 从 cmd 执行 `start.bat`)，不能只在开发环境试。

## 版本号

`app/__init__.py` 的 `__version__` 与 `pyproject.toml` 同步 (目前 1.1.0)。`CHANGELOG.md` 最上面的段落会在新版本第一次启动时显示 (「新功能」视窗)。

## 开发指令

```powershell
.venv\Scripts\python.exe -m app --debug        # 开发者工具 + 详细日志
.venv\Scripts\python.exe -m app.devserver      # 浏览器开 http://127.0.0.1:8770/
.venv\Scripts\ruff.exe check app tests tools
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe tools\gen_md.py      # 更新 md/ 的自动产生文件
```
