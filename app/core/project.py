"""项目管理: 列表、新建 (模板 / IDF 示例)、编译、烧录、清除、menuconfig、VS Code."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

from .. import paths
from ..config import config
from ..events import bus
from . import idf_env
from .runner import Task, TaskFailed, tasks

META = ".chipforge.json"
NAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_\-]{0,40}$")
COMPILE_RE = re.compile(
    r"^(?P<file>(?:[A-Za-z]:)?[^:\n]+?):(?P<line>\d+):(?:(?P<col>\d+):)?\s*(?P<sev>fatal error|error|warning|note):\s*(?P<msg>.*)$"
)
NINJA_RE = re.compile(r"^\[(\d+)/(\d+)\]")
PCT_RE = re.compile(r"(\d{1,3}(?:\.\d+)?)\s?%")


# ---------------------------------------------------------------- 查询
def project_dir(name: str) -> Path:
    if not NAME_RE.match(name or ""):
        raise ValueError("项目名称只能用英文字母、数字、底线与减号，且以字母开头")
    return paths.PROJECTS_DIR / name


def read_meta(d: Path) -> dict:
    try:
        return json.loads((d / META).read_text("utf-8"))
    except (OSError, ValueError):
        return {}


def write_meta(d: Path, **kw) -> None:
    m = read_meta(d)
    m.update(kw)
    (d / META).write_text(json.dumps(m, ensure_ascii=False, indent=2), "utf-8")


def sdkconfig_target(d: Path) -> str | None:
    f = d / "sdkconfig"
    if f.exists():
        m = re.search(r'^CONFIG_IDF_TARGET="(\w+)"', f.read_text("utf-8", errors="replace"), re.M)
        if m:
            return m.group(1)
    return None


def project_target(d: Path) -> str:
    return sdkconfig_target(d) or read_meta(d).get("target") or config.active_board().get("target", "esp32s3")


def elf_path(d: Path) -> Path | None:
    desc = d / "build" / "project_description.json"
    try:
        j = json.loads(desc.read_text("utf-8"))
        p = Path(j["build_dir"]) / j["app_elf"]
        return p if p.exists() else None
    except (OSError, ValueError, KeyError):
        hits = list((d / "build").glob("*.elf"))
        return hits[0] if hits else None


def list_projects() -> list[dict]:
    paths.PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    out = []
    for d in sorted(paths.PROJECTS_DIR.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
        if (d / "CMakeLists.txt").exists():
            out.append(project_info(d.name))
    return out


def project_info(name: str) -> dict:
    d = project_dir(name)
    meta = read_meta(d)
    elf = elf_path(d)
    bins = list((d / "build").glob("*.bin")) if (d / "build").exists() else []
    app_bin = next((b for b in bins if b.stem == (elf.stem if elf else "")), None)
    return {
        "name": name,
        "path": str(d),
        "target": project_target(d),
        "template": meta.get("template"),
        "title": meta.get("title") or name,
        "created": meta.get("created"),
        "built": bool(elf),
        "elf": str(elf) if elf else None,
        "app_bin": str(app_bin) if app_bin else None,
        "app_size": app_bin.stat().st_size if app_bin else None,
        "modified": d.stat().st_mtime,
        "has_vscode": (d / ".vscode").exists(),
    }


# ---------------------------------------------------------------- 模板
def list_templates() -> list[dict]:
    out = []
    if paths.TEMPLATES_DIR.exists():
        for d in sorted(paths.TEMPLATES_DIR.iterdir()):
            f = d / "template.json"
            if f.exists():
                try:
                    t = json.loads(f.read_text("utf-8"))
                except ValueError:
                    continue
                t["id"] = d.name
                wiring = d / "wiring.svg"
                t["wiring_svg"] = wiring.read_text("utf-8") if wiring.exists() else None
                out.append(t)
    out.sort(key=lambda t: (t.get("order", 99), t["id"]))
    return out


_examples_cache: dict[str, list] = {}


def list_idf_examples(version: str | None = None) -> list[dict]:
    version = version or idf_env.active_version()
    if not version:
        return []
    if version in _examples_cache:
        return _examples_cache[version]
    root = idf_env.idf_path(version) / "examples"
    out = []
    for cm in root.rglob("CMakeLists.txt"):
        d = cm.parent
        if (d / "main").is_dir() and "project(" in cm.read_text("utf-8", errors="ignore"):
            rel = d.relative_to(root).as_posix()
            readme = d / "README.md"
            title = rel.split("/")[-1]
            summary = ""
            if readme.exists():
                txt = readme.read_text("utf-8", errors="ignore")
                m = re.search(r"^#\s+(.+)$", txt, re.M)
                if m:
                    title = m.group(1).strip()
                m2 = re.search(r"^\|\s*Supported Targets\s*\|(.+)$", txt, re.M)
                summary = m2.group(1).replace("|", " ").strip() if m2 else ""
            out.append({"path": rel, "title": title, "targets": summary, "category": rel.split("/")[0]})
    out.sort(key=lambda x: x["path"])
    _examples_cache[version] = out
    return out


def create_project(name: str, source: str, target: str | None = None) -> dict:
    """source = 'template:<id>' 或 'idf:<examples 相对路径>'."""
    d = project_dir(name)
    if d.exists():
        raise ValueError(f"项目 {name} 已存在")
    target = target or config.active_board().get("target", "esp32s3")
    kind, _, ref = source.partition(":")
    ignore = shutil.ignore_patterns("build", "sdkconfig", "sdkconfig.old", "managed_components", "dependencies.lock", "template.json", "wiring.svg")
    if kind == "template":
        src = paths.TEMPLATES_DIR / ref
        if not (src / "template.json").exists():
            raise ValueError("模板不存在")
        shutil.copytree(src, d, ignore=ignore)
        title = json.loads((src / "template.json").read_text("utf-8")).get("title", name)
        _rename_project(d, name)
    elif kind == "idf":
        version = idf_env.active_version()
        if not version:
            raise ValueError("尚未安装 ESP-IDF")
        src = (idf_env.idf_path(version) / "examples" / ref).resolve()
        if not str(src).startswith(str((idf_env.idf_path(version) / "examples").resolve())) or not src.is_dir():
            raise ValueError("示例不存在")
        shutil.copytree(src, d, ignore=ignore)
        title = ref
        _fix_example_cmake(d, version)
    else:
        raise ValueError("未知来源")
    write_meta(d, template=source, title=title, target=target, created=time.time())
    generate_vscode(name)
    config.set("active_project", name)
    return project_info(name)


def _rename_project(d: Path, name: str) -> None:
    cm = d / "CMakeLists.txt"
    t = cm.read_text("utf-8")
    t = re.sub(r"project\(\s*[\w\-]+\s*\)", f"project({name})", t, count=1)
    cm.write_text(t, "utf-8")


def _fix_example_cmake(d: Path, version: str) -> None:
    """IDF 示例常用相对路径引用 examples/common_components; 复制出来后改为绝对路径."""
    cm = d / "CMakeLists.txt"
    t = cm.read_text("utf-8")
    t = t.replace("$ENV{IDF_PATH}", idf_env.idf_path(version).as_posix())
    cm.write_text(t, "utf-8")


def delete_project(name: str) -> None:
    d = project_dir(name)
    trash = paths.DATA_DIR / "trash"
    trash.mkdir(parents=True, exist_ok=True)
    shutil.move(str(d), str(trash / f"{name}-{int(time.time())}"))
    if config.get("active_project") == name:
        config.set("active_project", None)


# ---------------------------------------------------------------- idf.py 作业
def _idf_env_for(d: Path) -> tuple[list[str], dict]:
    version = idf_env.active_version()
    if not version:
        raise TaskFailed("尚未安装 ESP-IDF，请先完成安装精灵。")
    cmd, env = idf_env.idf_py_cmd(version)
    if not (d / "sdkconfig").exists():
        env["IDF_TARGET"] = project_target(d)
    return cmd, env


def parse_compile_line(line: str) -> dict | None:
    m = COMPILE_RE.match(line.strip())
    if not m or m.group("sev") == "note":
        return None
    f = m.group("file").strip()
    if f.startswith(("In file included", "  ")) or len(f) > 400:
        return None
    return {
        "file": f,
        "line": int(m.group("line")),
        "col": int(m.group("col") or 1),
        "severity": "error" if "error" in m.group("sev") else "warning",
        "message": m.group("msg").strip(),
    }


def _run_idf(task: Task, d: Path, args: list[str], stage: str) -> None:
    cmd, env = _idf_env_for(d)
    seen: set[tuple] = set()

    def on_line(line: str, transient: bool) -> None:
        m = NINJA_RE.match(line)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            task.progress(a * 100 / max(b, 1), f"{stage} {a}/{b}")
            return
        if "Writing at 0x" in line or "Wrote " in line:
            pm = PCT_RE.search(line)
            if pm:
                task.progress(float(pm.group(1)), f"烧录中 {pm.group(1)}%")
            return
        diag = parse_compile_line(line)
        if diag:
            key = (diag["file"], diag["line"], diag["message"])
            if key not in seen:
                seen.add(key)
                bus.emit("build.diag", {"id": task.id, **diag})

    task.run(cmd + ["-C", str(d)] + args, cwd=d, env=env, on_line=on_line)


def _board_port(port: str | None) -> str:
    port = port or config.active_board().get("port")
    if not port:
        raise TaskFailed("尚未选择 COM 口，请在顶部选择开发板连接的串口。")
    return port


def start_action(name: str, action: str, port: str | None = None, target: str | None = None) -> dict:
    from .serial_monitor import monitor

    d = project_dir(name)
    config.set("active_project", name)
    titles = {
        "build": "编译",
        "flash": "烧录",
        "build_flash": "编译并烧录",
        "clean": "清除",
        "fullclean": "完全清除",
        "set_target": "切换目标芯片",
        "reconfigure": "重新设定",
        "erase_flash": "擦除 Flash",
    }
    if action not in titles:
        return {"ok": False, "error": "未知动作"}

    def job(task: Task):
        t0 = time.time()
        if action in ("build", "build_flash"):
            from . import snapshots

            snap = snapshots.auto_before_build(name)
            if snap:
                task.info(f"📦 已自动存档 ({snap['files']} 个档案) — 可在「存档点」还原")
        if action == "build":
            _run_idf(task, d, ["build"], "编译")
        elif action in ("flash", "build_flash", "erase_flash"):
            p = _board_port(port)
            reopen = monitor.release(p)
            baud = str(config.get("flash_baud", 921600))
            if action == "erase_flash":
                _run_idf(task, d, ["-p", p, "erase-flash"], "擦除")
            else:
                if action == "build_flash":
                    _run_idf(task, d, ["build"], "编译")
                _run_idf(task, d, ["-p", p, "-b", baud, "flash"], "烧录")
            if action != "erase_flash" and (reopen or config.get("monitor.auto_open_after_flash")):
                time.sleep(0.4)
                bus.emit("monitor.autostart", {"port": p, "project": name})
        elif action == "clean":
            _run_idf(task, d, ["clean"], "清除")
        elif action == "fullclean":
            _run_idf(task, d, ["fullclean"], "完全清除")
        elif action == "set_target":
            if not target or target not in idf_env.TARGETS:
                raise TaskFailed("目标芯片不正确")
            _run_idf(task, d, ["set-target", target], "切换目标")
            write_meta(d, target=target)
        elif action == "reconfigure":
            _run_idf(task, d, ["reconfigure"], "重新设定")
        task.progress(100, f"{titles[action]}完成，用时 {time.time() - t0:.1f} 秒")
        return project_info(name)

    return tasks.start(action, f"{titles[action]} · {name}", job, group="idf")


def size_report(name: str) -> dict:
    """解析 idf.py size-components 的 json2 输出."""
    d = project_dir(name)
    version = idf_env.active_version()
    if not version:
        raise ValueError("尚未安装 ESP-IDF")
    if not elf_path(d):
        raise ValueError("请先编译项目")
    cmd, env = idf_env.idf_py_cmd(version)
    out_file = d / "build" / "chipforge_size.json"
    p = subprocess.run(
        cmd + ["-C", str(d), "size-components", "--format", "json2", "--output-file", str(out_file)],
        env=env, capture_output=True, creationflags=0x08000000 if os.name == "nt" else 0, timeout=180,
    )
    if p.returncode != 0 or not out_file.exists():
        raise ValueError("size-components 失败:\n" + (p.stdout + p.stderr).decode("utf-8", "replace")[-1500:])
    raw = json.loads(out_file.read_text("utf-8"))
    return normalize_size(raw)


def normalize_size(raw) -> dict:
    """把 esp-idf-size 的 json2 (或旧版 json) 转成统一格式."""
    comps = []
    if isinstance(raw, dict) and "layout" in raw:  # 某些版本: {"version":..., "layout": [...]}
        raw = {c.get("name"): c for c in raw.get("layout", [])}
    items = raw.items() if isinstance(raw, dict) else []
    for name, info in items:
        if not isinstance(info, dict):
            continue
        flash = ram = 0
        total = info.get("size") or info.get("total") or 0
        for mt_name, mt in (info.get("memory_types") or {}).items():
            sz = mt.get("size", 0) if isinstance(mt, dict) else 0
            n = mt_name.lower()
            if "flash" in n:
                flash += sz
            elif "ram" in n or "iram" in n or "dram" in n:
                ram += sz
        if not info.get("memory_types"):
            flash = info.get("flash_text", 0) + info.get("flash_rodata", 0)
            ram = info.get("dram_data", 0) + info.get("dram_bss", 0) + info.get("iram", 0)
            total = total or flash + ram
        nm = str(name)
        nm = nm[3:] if nm.startswith("lib") else nm
        nm = nm[:-2] if nm.endswith(".a") else nm
        comps.append({"name": nm, "total": total, "flash": flash, "ram": ram})
    comps.sort(key=lambda c: c["total"], reverse=True)
    return {"components": comps, "total": sum(c["total"] for c in comps)}


# ---------------------------------------------------------------- 外部工具
def _new_console(args: list[str], cwd: Path, env: dict) -> None:
    subprocess.Popen(args, cwd=str(cwd), env=env, creationflags=subprocess.CREATE_NEW_CONSOLE)


def open_terminal(name: str | None = None, command: str | None = None) -> None:
    """开一个已载入 ESP-IDF 环境的 PowerShell 终端 (与桌面捷径相同的启动脚本)."""
    from . import ide

    ide.open_terminal(project_dir(name) if name else None, command)


def open_menuconfig(name: str) -> None:
    open_terminal(name, "idf.py menuconfig")


def open_in_vscode(name: str, file: str | None = None, line: int | None = None) -> bool:
    code = shutil.which("code") or _find_vscode()
    if not code:
        return False
    ws = workspace_file(name)
    if not ws.exists():
        generate_vscode(name)
    args = [code, str(ws)]  # 以工作区 (.code-workspace) 方式打开
    if file:
        args += ["-g", f"{file}:{line or 1}"]
    subprocess.Popen(args, creationflags=0x08000000)
    return True


def open_file_at(file: str, line: int = 1) -> bool:
    code = shutil.which("code") or _find_vscode()
    if code:
        subprocess.Popen([code, "-g", f"{file}:{line}"], creationflags=0x08000000)
        return True
    os.startfile(file)  # type: ignore[attr-defined]
    return True


def _find_vscode() -> str | None:
    for base in (os.environ.get("LOCALAPPDATA", ""), os.environ.get("ProgramFiles", "")):
        for sub in ("Programs/Microsoft VS Code/bin/code.cmd", "Microsoft VS Code/bin/code.cmd"):
            p = Path(base) / sub
            if p.exists():
                return str(p)
    return None


def generate_vscode(name: str) -> None:
    d = project_dir(name)
    vs = d / ".vscode"
    vs.mkdir(exist_ok=True)
    target = project_target(d)
    version = idf_env.active_version()
    compiler = ""
    if version:
        try:
            env = idf_env.export_env(version)
            compiler = idf_env.find_toolchain_bin(target, "gcc", env) or ""
        except Exception:  # noqa: BLE001
            pass
    props = {
        "configurations": [
            {
                "name": "ESP-IDF",
                "compilerPath": compiler.replace("\\", "/"),
                "compileCommands": "${workspaceFolder}/build/compile_commands.json",
                "intelliSenseMode": "gcc-x64",
                "cStandard": "gnu17",
                "cppStandard": "gnu++20",
            }
        ],
        "version": 4,
    }
    (vs / "c_cpp_properties.json").write_text(json.dumps(props, indent=2), "utf-8")
    cli = [c.replace("\\", "/") for c in paths.cli_cmd()]
    root = paths.ROOT.as_posix()
    tasks_json = {
        "version": "2.0.0",
        "tasks": [
            {
                "label": f"ChipForge: {label}",
                "type": "process",
                "command": cli[0],
                "args": [*cli[1:], act, name],
                "options": {"cwd": root},
                "group": {"kind": "build", "isDefault": act == "build"} if act == "build" else "build",
                "problemMatcher": ["$gcc"],
            }
            for label, act in (("编译", "build"), ("编译并烧录", "build_flash"), ("烧录", "flash"), ("清除", "clean"))
        ],
    }
    (vs / "tasks.json").write_text(json.dumps(tasks_json, ensure_ascii=False, indent=2), "utf-8")
    # settings.json: 保留使用者原有设定, 只更新 ChipForge 管理的键
    from . import ide

    sf = vs / "settings.json"
    try:
        settings = json.loads(sf.read_text("utf-8")) if sf.exists() else {}
    except ValueError:
        settings = {}
    settings.update({"C_Cpp.default.compileCommands": "${workspaceFolder}/build/compile_commands.json", "files.associations": {"*.h": "c"}})
    settings.update(ide.vscode_settings(d, target))
    sf.write_text(json.dumps(settings, ensure_ascii=False, indent=2), "utf-8")
    ext = {"recommendations": [ide.EXTENSION_ID, "ms-vscode.cpptools"]}
    (vs / "extensions.json").write_text(json.dumps(ext, indent=2), "utf-8")
    write_workspace(name, settings, ext)


def workspace_file(name: str) -> Path:
    return project_dir(name) / f"{name}.code-workspace"


def write_workspace(name: str, settings: dict, ext: dict) -> Path:
    """<项目>.code-workspace: 用 VS Code 工作区方式打开项目 (双击即可).
    保留使用者自己加的设定与资料夹, 只更新 ChipForge 管理的键."""
    f = workspace_file(name)
    try:
        ws = json.loads(f.read_text("utf-8")) if f.exists() else {}
    except ValueError:
        ws = {}
    target = project_target(project_dir(name))
    label = f"{name} ({idf_env.TARGETS.get(target, {}).get('label', target)})"
    folders = [x for x in ws.get("folders", []) if x.get("path") not in (".", "./")]
    ws["folders"] = [{"path": ".", "name": label}, *folders]
    ws.setdefault("settings", {}).update(settings)
    ws["settings"]["window.title"] = f"{label} — ChipForge"
    ws["extensions"] = ext
    f.write_text(json.dumps(ws, ensure_ascii=False, indent=2), "utf-8")
    return f


# ---------------------------------------------------------------- 导入 / 复制 / 汇出
_COPY_IGNORE = shutil.ignore_patterns("build", "build_*", "managed_components", "sdkconfig.old", ".git", "release", "__pycache__")


def _unique_name(base: str) -> str:
    base = re.sub(r"[^A-Za-z0-9_\-]", "_", base) or "project"
    if not base[0].isalpha():
        base = "p_" + base
    base = base[:36]
    name, n = base, 2
    while (paths.PROJECTS_DIR / name).exists():
        name, n = f"{base}_{n}", n + 1
    return name


def import_project(folder: str, name: str | None = None) -> dict:
    src = Path(folder)
    cm = src / "CMakeLists.txt"
    if not cm.exists() or "project(" not in cm.read_text("utf-8", errors="ignore"):
        raise ValueError("这不是 ESP-IDF 项目 (找不到含 project() 的 CMakeLists.txt)")
    if not str(src).isascii() or " " in str(src.resolve()):
        pass  # 来源路径可含中文, 复制后的路径是纯英文
    name = name or _unique_name(src.name)
    d = project_dir(name)
    if d.exists():
        raise ValueError(f"项目 {name} 已存在")
    shutil.copytree(src, d, ignore=_COPY_IGNORE)
    target = sdkconfig_target(d) or config.active_board().get("target", "esp32s3")
    write_meta(d, template=f"导入自 {src}", title=name, target=target, created=time.time())
    generate_vscode(name)
    config.set("active_project", name)
    return project_info(name)


def duplicate_project(name: str, new_name: str | None = None) -> dict:
    src = project_dir(name)
    new = new_name or _unique_name(f"{name}_copy")
    d = project_dir(new)
    if d.exists():
        raise ValueError(f"项目 {new} 已存在")
    shutil.copytree(src, d, ignore=_COPY_IGNORE)
    (d / f"{name}.code-workspace").unlink(missing_ok=True)
    write_meta(d, title=new, created=time.time())
    generate_vscode(new)
    config.set("active_project", new)
    return project_info(new)


def export_project(name: str) -> str:
    import zipfile

    d = project_dir(name)
    out = paths.ROOT / "exports"
    out.mkdir(exist_ok=True)
    z = out / time.strftime(f"{name}-%Y%m%d-%H%M%S.zip")
    skip = {"build", "managed_components", ".git", "release", "__pycache__"}
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in d.rglob("*"):
            rel = f.relative_to(d)
            if f.is_file() and not (set(rel.parts) & skip) and not rel.parts[0].startswith("build") and f.name != "sdkconfig.old":
                zf.write(f, f"{name}/{rel.as_posix()}")
    return str(z)
