# 发行与更新 (进阶)

> 打包安装程序、程序码签章、设定自我更新。给想把 ChipForge 发给别人的你。

## 版本号

版本号在 `app\__init__.py` 的 `__version__`，采用语义化版本 `主.次.修`。更新内容写在 `CHANGELOG.md`，使用者升级后第一次启动会看到「新功能」对话框。

## 一键发行

```powershell
powershell -ExecutionPolicy Bypass -File build_release.ps1
```

会依序：

1. 执行 `ruff` 检查与 `pytest` 单元测试
2. 导出教学 / 说明书静态网站到 `docs\`
3. 产生应用程序图示 (`ui\assets\chipforge.ico`)
4. PyInstaller 打包 → 组装 `dist\ChipForge\` (exe + 资源) → 冒烟测试
5. 绿色版 zip → `dist\ChipForge-<版本>-win64.zip`
6. 若有安装 [Inno Setup 6](https://jrsoftware.org/isinfo.php)，编译安装程序 → `dist\ChipForge-Setup-<版本>.exe`
7. 产生 `dist\update.json` (含 SHA256)

ChipForge 以 **PyInstaller** 打包成 Windows 程序 (`packaging\chipforge.spec`)：

| 档案 | 说明 |
|---|---|
| `ChipForge.exe` | 主程序 (视窗，没有主控台) |
| `ChipForgeCLI.exe` | 命令列：`ChipForgeCLI.exe build <项目>`、`diag`、`voice-server`，以及内部用来执行 esptool |
| `_internal\` | 打包的 Python 3.12 与所有套件 (两个 exe 共用) |
| `ui\ templates\ parts\ tutorials\ manual\ docs\` | 资源，放在 exe 旁边方便修改与自我更新 |
| `tools\uv\uv.exe` | 安装 ESP-IDF 时用来下载 Python 3.12 (执行 idf_tools.py 需要) |

安装档约 53 MB，不包含 ESP-IDF (由安装精灵下载)。发行脚本会先对 `ChipForgeCLI.exe` 做冒烟测试 (执行内建的 esptool)，失败就停止。

## 程序码签章

未签章的 exe 会被 SmartScreen 警告「Windows 已保护您的电脑」。若有程序码签章凭证 (.pfx)：

```powershell
signtool sign /fd SHA256 /f mycert.pfx /p <密码> /tr http://timestamp.digicert.com /td SHA256 dist\ChipForge-Setup-1.0.0.exe
```

或在 `installer\chipforge.iss` 的 `[Setup]` 加入 `SignTool=` 设定，让 Inno Setup 编译时自动签章。

## 自我更新

1. 把 `dist\` 中的安装程序 (或 zip) 与 `update.json` 上传到网站或 GitHub Releases。
2. `update.json` 格式：

```json
{
  "version": "1.0.1",
  "url": "https://example.com/ChipForge-Setup-1.0.1.exe",
  "sha256": "…",
  "notes": "修正 xxx\n新增 yyy",
  "published": "2026-12-25"
}
```

3. 在 设定 → 更新资讯来源 填入 update.json 的网址 (也可以是本机路径，方便测试)。
4. 「检查更新」→ 下载 → 验证 SHA256 → 执行安装程序 (exe) 或解压覆盖后重启 (zip)。

## 授权机制

若要商业发行，在 `app\license.py` 实作 `status()` 与 `activate()`。介面的「关于」已会显示 `edition`，其他模组不需修改。
