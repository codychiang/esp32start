"""产生 md/ 中「自动产生」的参考文件 (直接从程序码萃取，不会与程序码脱节).

用法:  .venv\\Scripts\\python.exe tools\\gen_md.py
产生:  md/90-api.md  md/91-events.md  md/92-config.md  md/93-pages.md  md/94-templates-parts.md  md/95-files.md
手写的设计文件 (00~19) 不会被改动.
"""

from __future__ import annotations

import ast
import json
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MD = ROOT / "md"
HEADER = "<!-- 本档由 tools/gen_md.py 自动产生，请勿手动修改 -->\n\n"


def rel(p: Path) -> str:
    return p.relative_to(ROOT).as_posix()


def write(name: str, text: str) -> None:
    (MD / name).write_text(HEADER + text.rstrip() + "\n", encoding="utf-8")
    print("wrote", f"md/{name}")


# ---------------------------------------------------------------- API
def gen_api() -> None:
    src = (ROOT / "app" / "api.py").read_text("utf-8")
    lines = src.splitlines()
    tree = ast.parse(src)
    api = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Api")
    sections: dict[int, str] = {}
    for i, ln in enumerate(lines, 1):
        m = re.match(r"\s*# =+ (.+)$", ln)
        if m:
            sections[i] = m.group(1).strip()
    out = ["# JavaScript API 一览 (`window.pywebview.api.*`)", "",
           "前端用 `api.<名称>(...)` 呼叫 (见 `ui/js/api.js`)。除了少数例外，每个方法都包在 `@safe` 里：",
           "发生例外时回传 `{ok: false, error: \"讯息\"}`，不会让 JS 的 promise 被 reject。", "",
           f"共 {sum(1 for n in api.body if isinstance(n, ast.FunctionDef) and not n.name.startswith('_'))} 个方法。", ""]
    cur = None
    for n in api.body:
        if not isinstance(n, ast.FunctionDef) or n.name.startswith("_"):
            continue
        sec = None
        for ln in sorted(sections):
            if ln < n.lineno:
                sec = sections[ln]
        if sec != cur:
            cur = sec
            out += ["", f"## {sec or '一般'}", "", "| 方法 | 参数 | 说明 |", "|---|---|---|"]
        args = []
        a = n.args
        defaults = [None] * (len(a.args) - len(a.defaults)) + list(a.defaults)
        for arg, d in zip(a.args, defaults, strict=True):
            if arg.arg == "self":
                continue
            t = ast.unparse(arg.annotation) if arg.annotation else ""
            s = arg.arg + (f": {t}" if t else "") + (f" = {ast.unparse(d)}" if d is not None else "")
            args.append(s)
        doc = (ast.get_docstring(n) or "").split("\n")[0]
        if not doc:
            # 没有说明时，列出它转交的核心函式 (方便对照 app/core)
            calls = []
            for x in ast.walk(n):
                if isinstance(x, ast.Call):
                    name = ast.unparse(x.func)
                    if "." in name and not name.startswith(("self.", "str.", "json.", "Path", "time.", "os.", "dict.", "list.")) and name not in calls:
                        calls.append(name)
            doc = "→ " + ", ".join(f"`{c}`" for c in calls[:3]) if calls else ""
        out.append(f"| `{n.name}` | {', '.join(f'`{x}`' for x in args) or '—'} | {doc} |")
    write("90-api.md", "\n".join(out))


# ---------------------------------------------------------------- 事件
def gen_events() -> None:
    emits: dict[str, set[str]] = defaultdict(set)
    for f in (ROOT / "app").rglob("*.py"):
        for m in re.finditer(r"bus\.emit\(\s*[\"']([\w.:-]+)[\"']", f.read_text("utf-8")):
            emits[m.group(1)].add(rel(f))
    listens: dict[str, set[str]] = defaultdict(set)
    for f in (ROOT / "ui" / "js").rglob("*.js"):
        for m in re.finditer(r"\bon\(\s*'([\w.:*-]+)'", f.read_text("utf-8")):
            listens[m.group(1)].add(rel(f))
    out = ["# 事件一览 (Python → JavaScript)", "",
           "Python 呼叫 `bus.emit(类型, 资料)` (`app/events.py`)，事件每 40 ms 批次送到网页，",
           "前端用 `on(类型, fn)` 监听 (`ui/js/bus.js`)。", "",
           "| 事件 | 送出 (Python) | 监听 (JS) |", "|---|---|---|"]
    for ev in sorted(set(emits) | set(listens)):
        if ev == "*":
            continue
        out.append(f"| `{ev}` | {'<br>'.join(sorted(emits.get(ev, []))) or '—'} | {'<br>'.join(sorted(listens.get(ev, []))) or '—'} |")
    write("91-events.md", "\n".join(out))


# ---------------------------------------------------------------- 设定
def gen_config() -> None:
    sys.path.insert(0, str(ROOT))
    from app.config import DEFAULTS  # noqa: PLC0415

    used: dict[str, set[str]] = defaultdict(set)
    for f in (ROOT / "app").rglob("*.py"):
        for m in re.finditer(r"config\.(?:get|set)\(\s*f?[\"']([\w.{}\-]+)[\"']", f.read_text("utf-8")):
            used[m.group(1)].add(rel(f))
    out = ["# 设定档 data/config.json", "",
           "`app/config.py` 的 `Config` 负责读写：执行绪安全、写入时先写暂存档再改名 (原子写入)，",
           "读取时与 DEFAULTS 深度合并。键用点号表示层级，例如 `config.get(\"monitor.baud\")`。", "",
           "## 默认值 (DEFAULTS)", "", "```json", json.dumps(DEFAULTS, ensure_ascii=False, indent=2), "```", "",
           "## 程序码中用到的键", "", "| 键 | 使用的档案 |", "|---|---|"]
    for k in sorted(used):
        out.append(f"| `{k}` | {', '.join(sorted(used[k]))} |")
    write("92-config.md", "\n".join(out))


# ---------------------------------------------------------------- 页面
def gen_pages() -> None:
    app_js = (ROOT / "ui" / "js" / "app.js").read_text("utf-8")
    groups = re.findall(r"\{ title: '([^']*)', items: \[([^\]]*)\] \}", app_js)
    pages = {}
    for f in sorted((ROOT / "ui" / "js" / "pages").glob("*.js")):
        s = f.read_text("utf-8")
        for m in re.finditer(r"id: '([\w-]+)',\s*title: '([^']+)',\s*icon: '([\w-]+)'", s):
            first = s.split("\n", 1)[0]
            pages[m.group(1)] = (m.group(2), m.group(3), rel(f), first[3:].strip() if first.startswith("//") else "")
        for m in re.finditer(r"makeDocsPage\('[\w-]+', '([\w-]+)', '([^']+)', '([\w-]+)'\)", s):
            pages[m.group(1)] = (m.group(2), m.group(3), rel(f), "Markdown 文件页 (教学 / 说明书共用)")
    out = ["# 介面页面一览", "", "每个页面是一个物件 `{id, title, icon, mount(box, params), show(params), hide()}`，",
           "在 `ui/js/app.js` 用 `register()` 注册，`buildNav()` 决定左侧选单的分组与顺序。", "", "## 左侧选单", ""]
    for title, items in groups:
        ids = re.findall(r"'([\w-]+)'", items)
        out.append(f"- **{title or '(无标题)'}**：" + "、".join(f"{pages.get(i, ('?',))[0]} (`{i}`)" for i in ids))
    out += ["", "## 页面", "", "| id | 标题 | 图示 | 档案 | 说明 |", "|---|---|---|---|---|"]
    for pid, (t, ic, f, d) in pages.items():
        out.append(f"| `{pid}` | {t} | `{ic}` | `{f}` | {d} |")
    write("93-pages.md", "\n".join(out))


# ---------------------------------------------------------------- 模板与元件
def gen_templates_parts() -> None:
    out = ["# 项目模板与元件库", "", "## 项目模板 (templates/)", "",
           "每个模板是完整的 ESP-IDF 项目，加上 `template.json` (说明) 与可选的 `wiring.svg` (接线图)。",
           "建立项目时整个资料夹被复制，`project()` 名称会改成项目名称。", ""]
    for f in sorted((ROOT / "templates").glob("*/template.json")):
        t = json.loads(f.read_text("utf-8"))
        files = sorted(rel(x) for x in f.parent.rglob("*") if x.is_file())
        out += [f"### `{f.parent.name}` — {t.get('title')}", "", t.get("long") or t.get("description", ""), "",
                f"- 分类 / 难度：{t.get('category')} / {t.get('level')}",
                f"- 芯片：{', '.join(t.get('targets', []))}",
                f"- 硬件：{'、'.join(t.get('hardware', []))}",
                f"- 对应课程：{t.get('lesson', '—')}",
                f"- 档案：{', '.join(f'`{x}`' for x in files)}", ""]
    out += ["## 元件库 (parts/)", "",
            "每个元件 = `part.json` (说明与安装资讯) + `component/` (ESP-IDF 组件，加入项目时复制到 `components/cf_<名称>`)。", ""]
    for f in sorted((ROOT / "parts").glob("*/part.json")):
        p = json.loads(f.read_text("utf-8"))
        files = sorted(rel(x) for x in (f.parent / "component").rglob("*") if x.is_file())
        out += [f"### `{f.parent.name}` — {p.get('title')}", "", p.get("desc", ""), "",
                f"- 分类 / 介面：{p.get('category')} / {p.get('interface')}",
                f"- 硬件：{p.get('hardware')}",
                f"- 依赖组件：{', '.join(p.get('requires', [])) or '—'}",
                f"- 写入 sdkconfig.defaults：{', '.join(f'`{x}`' for x in p.get('sdkconfig', [])) or '—'}",
                f"- 档案：{', '.join(f'`{x}`' for x in files)}", "", "```c", p.get("usage", "").rstrip(), "```", ""]
    write("94-templates-parts.md", "\n".join(out))


# ---------------------------------------------------------------- 档案清单
def _describe(p: Path) -> str:
    try:
        s = p.read_text("utf-8")
    except (UnicodeDecodeError, OSError):
        return "(二进位)"
    if p.suffix == ".py":
        try:
            return (ast.get_docstring(ast.parse(s)) or "").split("\n")[0]
        except SyntaxError:
            return ""
    first = s.lstrip().split("\n", 1)[0]
    if p.suffix in (".js", ".css") and first.startswith(("//", "/*")):
        return first.strip("/* ").strip()
    if p.suffix == ".md":
        return first.lstrip("# ").strip()
    if p.suffix in (".ps1", ".bat", ".iss", ".spec", ".toml", ".in") and first.startswith(("#", "REM", ";", "@")):
        return first.lstrip("#;@REM ").strip()[:100]
    if p.suffix in (".c", ".h") and first.startswith(("/*", "//", "#")):
        return first.strip("/* ").strip()[:100]
    if p.name in ("template.json", "part.json"):
        return json.loads(s).get("title", "")
    return ""


def gen_files() -> None:
    files = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8").stdout.split()
    by_dir: dict[str, list[str]] = defaultdict(list)
    for f in files:
        top = f.split("/")[0] if "/" in f else "(根目录)"
        by_dir[top].append(f)
    out = ["# 档案清单", "", f"版本控制中的档案共 {len(files)} 个 (不含 .venv、esp-idf、.espressif、data、projects 等执行期资料夹)。", ""]
    for d in sorted(by_dir):
        out += [f"## {d}", "", "| 档案 | 行数 | 说明 |", "|---|---|---|"]
        for f in sorted(by_dir[d]):
            p = ROOT / f
            try:
                n = len(p.read_text("utf-8").splitlines())
            except (UnicodeDecodeError, OSError):
                n = "—"
            out.append(f"| `{f}` | {n} | {_describe(p).replace('|', '/')} |")
        out.append("")
    write("95-files.md", "\n".join(out))


if __name__ == "__main__":
    MD.mkdir(exist_ok=True)
    gen_api()
    gen_events()
    gen_config()
    gen_pages()
    gen_templates_parts()
    gen_files()
