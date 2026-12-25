"""任务堆栈分析.

1. 静态扫描: 从项目原始码找出 xTaskCreate* 与 app_main, 取得每个任务的入口函数与配置的堆栈大小
2. 最坏情况估算: 以 GCC -fstack-usage -fcallgraph-info=su 编译, 解析 build 中的 .ci 调用图,
   从任务入口沿调用链找出最深的堆栈路径 (标记递回 / 动态配置 / 函数指针 / 没有资料的库函数)
3. 实测比对: 若板子有 cf_telemetry, 用执行中的「堆栈剩余量」对照
"""

from __future__ import annotations

import re
import time
from pathlib import Path

from . import project

# idf_build_set_property 一次只接受一个值, 所以分两行
FLAG_LINE = ('idf_build_set_property(COMPILE_OPTIONS "-fstack-usage" APPEND)  # ChipForge 堆栈分析\n'
             'idf_build_set_property(COMPILE_OPTIONS "-fcallgraph-info=su" APPEND)  # ChipForge 堆栈分析')
TASK_RE = re.compile(
    r"\b(xTaskCreate(?:PinnedToCore|Static|StaticPinnedToCore)?)\s*\(\s*([A-Za-z_]\w*)\s*,\s*(\"(?:[^\"\\]|\\.)*\"|[^,]+?)\s*,\s*([^,]+?)\s*,",
    re.S,
)
DEFINE_RE = re.compile(r"^\s*#\s*define\s+(\w+)\s+(.+?)\s*(?://.*|/\*.*)?$", re.M)
NODE_RE = re.compile(r'node:\s*\{\s*title:\s*"([^"]+)"\s*label:\s*"([^"]*)"')
EDGE_RE = re.compile(r'edge:\s*\{\s*sourcename:\s*"([^"]+)"\s*targetname:\s*"([^"]+)"')
STACK_RE = re.compile(r"(\d+) bytes \(([\w,]+)\)")

# 没有调用图资料的常用库函数 (newlib / ROM / 预编译库) 的经验估计值 (bytes, Xtensa/RISC-V 大致相同)
LIB_ESTIMATE = {
    "printf": 1600, "vprintf": 1600, "fprintf": 1600, "vfprintf": 1600, "sprintf": 1500, "snprintf": 1500,
    "vsnprintf": 1500, "vsprintf": 1500, "puts": 400, "putchar": 300, "fputs": 400, "scanf": 1200, "sscanf": 1200,
    "esp_log_write": 1700, "esp_log": 1700, "esp_log_writev": 1700, "ets_printf": 400, "esp_rom_printf": 400,
    "malloc": 200, "free": 200, "calloc": 200, "realloc": 250, "heap_caps_malloc": 250, "heap_caps_free": 200,
    "memcpy": 48, "memset": 48, "memcmp": 48, "memmove": 48, "strlen": 32, "strcmp": 32, "strncmp": 32, "strcpy": 32,
    "strncpy": 32, "strchr": 32, "strstr": 64, "atoi": 96, "strtol": 160, "strtof": 400, "atof": 400,
    "vTaskDelay": 300, "xQueueReceive": 400, "xQueueSend": 400, "xQueueGenericSend": 400, "xSemaphoreTake": 400,
    "xQueueSemaphoreTake": 400, "xEventGroupWaitBits": 400, "ulTaskGenericNotifyTake": 300,
    "esp_wifi_connect": 1200, "esp_wifi_start": 1500, "nvs_flash_init": 1800,
}
# ROM / 组语 / 底层的小函数: 依名称前缀给较小的估计值, 避免高估
LIB_PREFIX_ESTIMATE = [
    (("_xtos_", "xthal_", "Cache_", "esp_rom_", "rom_", "ets_", "esp_cpu_", "_xt_", "__atomic", "__sync", "__divdi", "__udivdi",
      "__moddi", "__umoddi", "__ashl", "__lshr", "__ashr", "__mul", "__div", "__aeabi", "__riscv", "__clz", "__ctz", "__popcount",
      "__ieee754", "__adddf", "__subdf", "__muldf", "__divdf", "__addsf", "__subsf", "__mulsf", "__divsf", "__fix", "__float",
      "__extend", "__trunc", "__cmp", "__eq", "__ne", "__lt", "__le", "__gt", "__ge", "__unord", "__errno", "__getreent"), 64),
    (("multi_heap_", "tlsf_"), 160),
    (("itoa", "utoa", "ltoa", "abs", "labs", "isdigit", "isspace", "isalpha", "toupper", "tolower"), 128),
    (("sin", "cos", "tan", "sqrt", "pow", "exp", "log", "floor", "ceil", "fabs", "atan", "round"), 192),
]
UNKNOWN_DEFAULT = 384   # 没有资料也不在上表的函数
CONTEXT_OVERHEAD = 512  # 任务切换 / 中断进入时额外占用 (保守估计)
CONSTS = {"configMINIMAL_STACK_SIZE": 768, "configSTACK_DEPTH_TYPE": 0, "portSTACK_TYPE": 0}


# ---------------------------------------------------------------- 启用 / 状态
def _top_cmake(name: str) -> Path:
    return project.project_dir(name) / "CMakeLists.txt"


def is_enabled(name: str) -> bool:
    return "-fcallgraph-info" in _top_cmake(name).read_text("utf-8")


def enable(name: str, on: bool = True) -> dict:
    cm = _top_cmake(name)
    t = cm.read_text("utf-8")
    if on and "-fcallgraph-info" in t and 'COMPILE_OPTIONS "-fstack-usage" "-fcallgraph' in t:
        t = "\n".join(ln for ln in t.splitlines() if "ChipForge 堆栈分析" not in ln) + "\n"  # 修正旧版写法
    if on and "-fcallgraph-info" not in t:
        m = re.search(r"^include\(\$ENV\{IDF_PATH\}/tools/cmake/project\.cmake\)\s*$", t, re.M)
        if not m:
            raise ValueError("找不到 include(...project.cmake)，无法自动加入编译选项")
        t = t[: m.end()] + "\n" + FLAG_LINE + t[m.end():]
        cm.write_text(t, "utf-8")
    elif not on:
        cm.write_text("\n".join(ln for ln in t.splitlines() if "ChipForge 堆栈分析" not in ln) + "\n", "utf-8")
    return {"ok": True, "enabled": on, "note": "下次编译后即可分析 (第一次会重新编译全部档案)"}


# ---------------------------------------------------------------- 1. 静态扫描任务
def _eval(expr: str, defines: dict[str, str], sdk: dict[str, str], depth: int = 0) -> int | None:
    e = expr.strip().strip("()").strip()
    if depth > 6:
        return None
    for k, v in CONSTS.items():
        e = re.sub(rf"\b{k}\b", str(v), e)
    def repl(m):
        w = m.group(0)
        if w in defines:
            v = _eval(defines[w], defines, sdk, depth + 1)
            return str(v) if v is not None else w
        if w in sdk and sdk[w].lstrip("-").isdigit():
            return sdk[w]
        return w
    e = re.sub(r"[A-Za-z_]\w*", repl, e)
    e = re.sub(r"(\d+)[uUlL]+\b", r"\1", e)
    if not re.fullmatch(r"[\d\s+\-*/()<>]+", e):
        return None
    try:
        return int(eval(e, {"__builtins__": {}}, {}))  # noqa: S307 - 已限制只含数字与运算子
    except Exception:  # noqa: BLE001
        return None


def _sdk(d: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for f in ("sdkconfig.defaults", "sdkconfig"):
        p = d / f
        if p.exists():
            for m in re.finditer(r"^(CONFIG_\w+)=(.*)$", p.read_text("utf-8", errors="replace"), re.M):
                out[m.group(1)] = m.group(2).strip('"')
    return out


def _sources(d: Path) -> list[Path]:
    out = []
    for base in (d / "main", d / "components"):
        if base.exists():
            out += [p for p in base.rglob("*") if p.suffix in (".c", ".cpp", ".cc") and "build" not in p.parts]
    return sorted(out)


def scan_tasks(name: str) -> list[dict]:
    d = project.project_dir(name)
    sdk = _sdk(d)
    tasks = [{
        "name": "main", "entry": "app_main", "file": None, "line": None, "kind": "app_main",
        "stack": int(sdk.get("CONFIG_ESP_MAIN_TASK_STACK_SIZE", "3584") or 3584), "stack_expr": "CONFIG_ESP_MAIN_TASK_STACK_SIZE",
        "priority": None, "fix": "menuconfig → Component config → ESP System Settings → Main task stack size",
    }]
    for f in _sources(d):
        src = f.read_text("utf-8", errors="replace")
        defines = {m.group(1): m.group(2) for m in DEFINE_RE.finditer(src)}
        for m in TASK_RE.finditer(src):
            name_lit = m.group(3).strip()
            stack = _eval(m.group(4), defines, sdk)
            line = src.count("\n", 0, m.start()) + 1
            tasks.append({
                "name": name_lit.strip('"') if name_lit.startswith('"') else name_lit,
                "entry": m.group(2), "file": str(f), "rel": f.relative_to(d).as_posix(), "line": line,
                "kind": m.group(1), "stack": stack, "stack_expr": m.group(4).strip(), "priority": None,
                "fix": f"{f.relative_to(d).as_posix()}:{line} 的 {m.group(1)} 第三个参数",
            })
    return tasks


# ---------------------------------------------------------------- 2. 调用图
class CallGraph:
    def __init__(self):
        self.stack: dict[str, int] = {}
        self.kind: dict[str, str] = {}
        self.loc: dict[str, str] = {}
        self.edges: dict[str, list[str]] = {}
        self.global_name: dict[str, str] = {}  # 函数名 → 节点 id (有定义的)

    def load(self, ci_files: list[Path]) -> None:
        for f in ci_files:
            t = f.read_text("utf-8", errors="replace")
            for nid, label in NODE_RE.findall(t):
                m = STACK_RE.search(label)
                if not m:
                    continue  # 只有宣告 (外部函数)
                self.stack[nid] = int(m.group(1))
                self.kind[nid] = m.group(2)
                parts = label.split("\\n")
                self.loc[nid] = parts[1] if len(parts) > 1 else ""
                fname = nid.split(":")[-1]
                if ":" not in nid or fname not in self.global_name:
                    self.global_name.setdefault(fname, nid)
            for a, b in EDGE_RE.findall(t):
                self.edges.setdefault(a, []).append(b)

    def resolve(self, target: str) -> str | None:
        if target in self.stack:
            return target
        return self.global_name.get(target.split(":")[-1])

    def worst(self, entry: str) -> dict:
        start = self.resolve(entry)
        if not start:
            return {"found": False}
        memo: dict[str, tuple[int, list[str]]] = {}
        flags = {"recursion": set(), "dynamic": set(), "indirect": set(), "unknown": {}}

        def dfs(n: str, onpath: set[str]) -> tuple[int, list[str]]:
            if n in memo:
                return memo[n]
            own = self.stack.get(n, 0)
            if "dynamic" in self.kind.get(n, ""):
                flags["dynamic"].add(n.split(":")[-1])
            best, best_path = 0, []
            onpath.add(n)
            for t in self.edges.get(n, []):
                if t == "__indirect_call":
                    flags["indirect"].add(n.split(":")[-1])
                    continue
                r = self.resolve(t)
                if r is None:
                    fname = t.split(":")[-1]
                    est = _lib_estimate(fname)
                    flags["unknown"][fname] = est
                    cand, cpath = est, [f"{fname} (估计)"]
                elif r in onpath:
                    flags["recursion"].add(r.split(":")[-1])
                    continue
                else:
                    cand, cpath = dfs(r, onpath)
                if cand > best:
                    best, best_path = cand, cpath
            onpath.discard(n)
            res = (own + best, [f"{n.split(':')[-1]} ({own} B)"] + best_path)
            memo[n] = res
            return res

        total, path = dfs(start, set())
        return {"found": True, "bytes": total, "path": path, "recursion": sorted(flags["recursion"]),
                "dynamic": sorted(flags["dynamic"]), "indirect": sorted(flags["indirect"]),
                "unknown": dict(sorted(flags["unknown"].items(), key=lambda x: -x[1])[:8])}


def _lib_estimate(fname: str) -> int:
    if fname in LIB_ESTIMATE:
        return LIB_ESTIMATE[fname]
    for prefixes, v in LIB_PREFIX_ESTIMATE:
        if fname.startswith(prefixes):
            return v
    return UNKNOWN_DEFAULT


def _demangle(names: set[str], target: str) -> dict[str, str]:
    """用工具链的 c++filt 把 C++ 名称还原 (_ZN3nvs... → nvs::...). 失败就原样显示."""
    mangled = sorted(n for n in names if n.startswith("_Z"))
    if not mangled:
        return {}
    try:
        import subprocess

        from . import idf_env
        from .runner import CREATE_NO_WINDOW

        v = idf_env.active_version()
        tool = idf_env.find_toolchain_bin(target, "c++filt", idf_env.export_env(v)) if v else None
        if not tool:
            return {}
        p = subprocess.run([tool], input="\n".join(mangled), capture_output=True, text=True, timeout=20, creationflags=CREATE_NO_WINDOW)
        out = p.stdout.splitlines()
        return {m: d for m, d in zip(mangled, out, strict=False) if d}
    except Exception:  # noqa: BLE001
        return {}


def _pretty(tasks: list[dict], target: str) -> None:
    names: set[str] = set()
    for t in tasks:
        w = t.get("static") or {}
        names |= {x.split(" (")[0] for x in w.get("path", [])} | set(w.get("indirect", [])) | set(w.get("recursion", []))
    dm = _demangle(names, target)
    if not dm:
        return
    def fix(x: str) -> str:
        base, sep, rest = x.partition(" (")
        return dm.get(base, base) + (sep + rest if sep else "")
    for t in tasks:
        w = t.get("static") or {}
        for k in ("path", "indirect", "recursion"):
            if w.get(k):
                w[k] = [fix(x) for x in w[k]]


def _ci_files(d: Path) -> list[Path]:
    b = d / "build"
    return list(b.rglob("*.ci")) if b.exists() else []


# ---------------------------------------------------------------- 3. 综合分析
def analyze(name: str, runtime: dict | None = None) -> dict:
    d = project.project_dir(name)
    tasks = scan_tasks(name)
    ci = _ci_files(d)
    graph = CallGraph()
    if ci:
        graph.load(ci)
    newest_src = max((p.stat().st_mtime for p in _sources(d)), default=0)
    newest_ci = max((p.stat().st_mtime for p in ci), default=0)
    rt_tasks = {t["n"]: t for t in (runtime or {}).get("tasks", [])} if runtime else {}
    for t in tasks:
        w = graph.worst(t["entry"]) if ci else {"found": False}
        t["static"] = w
        need = (w["bytes"] + CONTEXT_OVERHEAD) if w.get("found") else None
        t["need"] = need
        rt = rt_tasks.get(t["name"][:15]) or rt_tasks.get(t["name"])
        t["runtime_free"] = rt["s"] if rt else None
        t["runtime_used"] = (t["stack"] - rt["s"]) if (rt and t["stack"]) else None
        t["verdict"], t["advice"] = _verdict(t)
    _pretty(tasks, project.project_target(d))
    total_alloc = sum(t["stack"] or 0 for t in tasks)
    saving = sum(max(0, (t["stack"] or 0) - (t.get("recommend") or t["stack"] or 0)) for t in tasks)
    return {
        "tasks": tasks, "enabled": is_enabled(name), "has_callgraph": bool(ci),
        "stale": bool(ci) and newest_src > newest_ci, "functions": len(graph.stack),
        "total_alloc": total_alloc, "saving": saving, "overhead": CONTEXT_OVERHEAD, "analyzed": time.time(),
        "has_runtime": bool(rt_tasks),
    }


def _round_up(n: int, step: int = 512) -> int:
    return (n + step - 1) // step * step


def _verdict(t: dict) -> tuple[str, str]:
    alloc, need, w = t["stack"], t["need"], t["static"]
    if alloc is None:
        return "unknown", f"无法从「{t['stack_expr']}」算出堆栈大小，请改用数字或 #define 常数。"
    uncertain = bool(w.get("recursion") or w.get("dynamic") or w.get("indirect"))
    used_rt = t.get("runtime_used")
    if used_rt is not None and t["runtime_free"] is not None and t["runtime_free"] < 256:
        t["recommend"] = _round_up(alloc + 1024)
        return "danger", f"实测只剩 {t['runtime_free']} bytes！建议加大到 {t['recommend']}。"
    if need is None:
        if used_rt is not None:
            return "ok", f"实测用了约 {used_rt} bytes。启用堆栈分析可得到最坏情况估算。"
        return "unknown", "尚未取得调用图。请启用「堆栈分析」后重新编译。"
    worst = max(need, (used_rt or 0) + 256)
    if worst > alloc:
        t["recommend"] = _round_up(worst + 512)
        return "danger", f"最坏情况约需 {worst} bytes，超过配置的 {alloc}，可能堆栈溢出。建议改为 {t['recommend']}。"
    if worst > alloc * 0.85:
        t["recommend"] = _round_up(worst + 768)
        return "warn", f"余量只有 {alloc - worst} bytes，建议加大到 {t['recommend']}。"
    if not uncertain and alloc > worst * 2 and alloc - worst > 2048:
        t["recommend"] = _round_up(worst + 1024)
        return "big", f"配置偏大，可缩小到约 {t['recommend']} bytes，省下 {alloc - t['recommend']} bytes RAM。"
    extra = "（含递回 / 函数指针 / 动态配置，估算可能偏低）" if uncertain else ""
    return "ok", f"安全，余量约 {alloc - worst} bytes。{extra}"
