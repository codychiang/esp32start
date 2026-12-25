"""AI 助手 (Claude): 解释编译错误 / 崩溃 / 警告, 以及针对目前项目的问答.

- 模型 claude-opus-5-6, 串流回覆, effort=medium (思考深度由模型自行决定)
- 已启用 server-side fallbacks="default": 遇到安全分类器拒绝时自动改由备援模型回答
- 金钥: 设定中保存的金钥 (Windows DPAPI 加密, 只有目前的 Windows 帐号能解开);
        未保存时使用 SDK 默认的认证 (ANTHROPIC_API_KEY 环境变数或 ant auth login)
- 对话以「完整回覆内容」(含 thinking 区块) 原样保存与回传, 历史只会附加不会修改
"""

from __future__ import annotations

import base64
import ctypes
import json
import os
import re
import threading
import time
import uuid
from ctypes import wintypes
from pathlib import Path

import markdown

from .. import paths
from ..config import config
from ..events import bus
from . import idf_env, project

MODEL = "claude-opus-5-6"
MAX_CONTEXT_BYTES = 150_000
CONV_DIR = paths.DATA_DIR / "ai"

SYSTEM_PROMPT = """你是 ChipForge 内建的 ESP32 / ESP-IDF 开发助手，使用者多半是正在学习嵌入式开发的创客或小型团队工程师。

回答原则：
- 先给结论，再说明原因，最后给可以直接照做的修正步骤或程序码。
- 程序码以 ESP-IDF v5.x 的 C API 为准 (例如 driver/i2s_std.h、esp_driver_* 组件)；不要给 Arduino 写法，除非使用者要求。
- 提到修改时，指出文件与行号 (例如 main/main.c:42)，并给出修改后的完整片段。
- 需要改 CMakeLists.txt 的 PRIV_REQUIRES 或 sdkconfig 选项时，明确写出要加的内容。
- 与硬件有关的问题 (接线、电源、开机脚位、PSRAM) 要主动提醒。
- 不确定时直说，并告诉使用者要提供什么资讯 (例如完整日志、接线方式)。
- 回答精简，使用 Markdown；程序码区块标注语言。"""

LANG_HINT = {"zh-CN": "请用简体中文回答。", "zh-TW": "請用繁體中文 (台灣用語) 回答。"}


# ---------------------------------------------------------------- 金钥 (DPAPI)
class _Blob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _dpapi(data: bytes, encrypt: bool) -> bytes:
    crypt32, kernel32 = ctypes.windll.crypt32, ctypes.windll.kernel32
    buf = ctypes.create_string_buffer(data, len(data))
    src = _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    out = _Blob()
    fn = crypt32.CryptProtectData if encrypt else crypt32.CryptUnprotectData
    if not fn(ctypes.byref(src), None, None, None, None, 0, ctypes.byref(out)):
        raise OSError("DPAPI 失败")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        kernel32.LocalFree(out.pbData)


def set_key(key: str) -> None:
    key = key.strip()
    if not key:
        raise ValueError("金钥是空的")
    config.set("ai.key_enc", base64.b64encode(_dpapi(key.encode(), True)).decode())


def clear_key() -> None:
    config.set("ai.key_enc", None)


def _saved_key() -> str | None:
    enc = config.get("ai.key_enc")
    if not enc:
        return None
    try:
        return _dpapi(base64.b64decode(enc), False).decode()
    except OSError:
        return None


def status() -> dict:
    saved = bool(_saved_key())
    env = bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"))
    return {"model": MODEL, "saved_key": saved, "env_key": env, "configured": saved or env,
            "source": "saved" if saved else "env" if env else "sdk-default"}


def _client():
    import anthropic

    key = _saved_key()
    return anthropic.Anthropic(api_key=key) if key else anthropic.Anthropic()


def _friendly_error(e: Exception) -> str:
    import anthropic

    if isinstance(e, anthropic.AuthenticationError):
        return "API 金钥无效或未设定。请到「AI 助手 → 设定」贴上金钥。"
    if isinstance(e, anthropic.PermissionDeniedError):
        return "这个金钥没有使用此模型的权限。"
    if isinstance(e, anthropic.RateLimitError):
        return "请求太频繁或额度用完，请稍后再试。"
    if isinstance(e, anthropic.BadRequestError):
        return f"请求被拒绝：{e.message}"
    if isinstance(e, anthropic.APIStatusError):
        return f"服务暂时有问题 (HTTP {e.status_code})，请稍后再试。"
    if isinstance(e, anthropic.APIConnectionError):
        return "连不上 Claude API，请检查网路或代理设定。"
    msg = str(e)
    if "authentication" in msg.lower() or "api_key" in msg.lower():
        return "尚未设定 API 金钥。请到「AI 助手 → 设定」贴上金钥。"
    return f"{type(e).__name__}: {msg}"


# ---------------------------------------------------------------- 项目背景资料
def project_context(name: str | None) -> tuple[str, list[str]]:
    """回传 (背景文字, 因为太大而没有附上的档案)."""
    if not name:
        return "(使用者目前没有选择项目)", []
    try:
        d = project.project_dir(name)
    except ValueError:
        return "(项目不存在)", []
    info = project.project_info(name)
    parts = [f"项目名称：{name}", f"目标芯片：{info['target']}", f"ESP-IDF 版本：{idf_env.active_version()}",
             f"开发板串口：{config.active_board().get('port') or '未设定'}"]
    files = []
    for pat in ("CMakeLists.txt", "main/CMakeLists.txt", "main/idf_component.yml", "sdkconfig.defaults", "partitions.csv",
                "main/Kconfig.projbuild", "main/*.c", "main/*.h", "main/*.cpp", "components/*/*.c", "components/*/*.h"):
        files += sorted(d.glob(pat))
    used, skipped = 0, []
    for f in dict.fromkeys(files):
        try:
            txt = f.read_text("utf-8", errors="replace")
        except OSError:
            continue
        rel = f.relative_to(d).as_posix()
        if used + len(txt) > MAX_CONTEXT_BYTES:
            skipped.append(rel)
            continue
        used += len(txt)
        parts.append(f"\n<file path=\"{rel}\">\n{txt}\n</file>")
    if skipped:
        parts.append(f"\n(以下档案因内容太多未附上：{', '.join(skipped)})")
    sdk = d / "sdkconfig"
    if sdk.exists():
        keep = [ln for ln in sdk.read_text("utf-8", errors="replace").splitlines()
                if re.match(r"CONFIG_(IDF_TARGET|SPIRAM|ESPTOOLPY_FLASHSIZE_|PARTITION_TABLE_|ESP_CONSOLE_|ESP_DEFAULT_CPU_FREQ|LOG_DEFAULT_LEVEL_|COMPILER_OPTIMIZATION_|CF_)", ln) and ln.endswith(("=y", '"')) or re.match(r"CONFIG_CF_\w+=", ln)]
        parts.append("\n<sdkconfig 重点>\n" + "\n".join(keep[:120]) + "\n</sdkconfig 重点>")
    return "\n".join(parts), skipped


def build_attachment(kind: str, data: dict) -> str:
    """把错误 / 崩溃 / 提示整理成给 AI 看的文字."""
    if kind == "build":
        diags = data.get("diags") or []
        lines = [f"- {x.get('severity')}: {x.get('file')}:{x.get('line')}: {x.get('message')}" for x in diags[:40]]
        log = "\n".join((data.get("log") or [])[-150:])
        return "编译失败。错误清单：\n" + ("\n".join(lines) or "(没有解析到)") + f"\n\n编译日志最后部分：\n```\n{log}\n```"
    if kind == "crash":
        frames = data.get("frames") or []
        out = [f"板子崩溃：{data.get('title')}", "回溯解码："]
        for f in frames:
            out.append(f"- {f.get('func')} @ {f.get('file')}:{f.get('line')}")
        user = next((f for f in frames if f.get("user") and f.get("file")), None)
        if user:
            try:
                src = Path(user["file"]).read_text("utf-8", errors="replace").splitlines()
                ln = int(user["line"] or 1)
                lo, hi = max(0, ln - 15), min(len(src), ln + 10)
                snippet = "\n".join(f"{i + 1:>4}{'>' if i + 1 == ln else ' '} {src[i]}" for i in range(lo, hi))
                out.append(f"\n出错位置附近的原始码 ({user['file']}):\n```c\n{snippet}\n```")
            except (OSError, ValueError):
                pass
        if data.get("log"):
            out.append("\n串口输出：\n```\n" + "\n".join(data["log"][-60:]) + "\n```")
        return "\n".join(out)
    if kind == "hint":
        return f"ChipForge 侦测到这个问题：{data.get('title')}\n原始讯息：{data.get('line')}\n知识库说明：{data.get('cause')}\n建议：{data.get('fix')}\n请依照我的项目具体说明原因与修正方式。"
    return str(data.get("text") or "")


# ---------------------------------------------------------------- 对话
def _conv_file(cid: str) -> Path:
    return CONV_DIR / f"{re.sub(r'[^A-Za-z0-9_-]', '', cid)}.json"


def list_conversations() -> list[dict]:
    CONV_DIR.mkdir(parents=True, exist_ok=True)
    out = []
    for f in sorted(CONV_DIR.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)[:100]:
        try:
            c = json.loads(f.read_text("utf-8"))
            out.append({"id": c["id"], "title": c.get("title"), "project": c.get("project"), "updated": c.get("updated"), "turns": len(c.get("display", []))})
        except (OSError, ValueError, KeyError):
            continue
    return out


def get_conversation(cid: str) -> dict:
    c = json.loads(_conv_file(cid).read_text("utf-8"))
    return {"id": c["id"], "title": c.get("title"), "project": c.get("project"), "display": c.get("display", [])}


def delete_conversation(cid: str) -> None:
    _conv_file(cid).unlink(missing_ok=True)


def render_md(text: str) -> str:
    return markdown.markdown(text, extensions=["fenced_code", "tables", "sane_lists", "codehilite"],
                             extension_configs={"codehilite": {"guess_lang": False, "css_class": "codehilite"}})


_cancel: dict[str, threading.Event] = {}


def cancel(cid: str) -> None:
    ev = _cancel.get(cid)
    if ev:
        ev.set()


def send(cid: str | None, text: str, attach: dict | None = None) -> dict:
    """送出一则讯息; 回覆以事件串流: ai.delta / ai.done / ai.error."""
    CONV_DIR.mkdir(parents=True, exist_ok=True)
    name = config.get("active_project")
    if cid and _conv_file(cid).exists():
        conv = json.loads(_conv_file(cid).read_text("utf-8"))
    else:
        cid = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]
        ctx, skipped = project_context(name)
        conv = {"id": cid, "project": name, "created": time.time(), "title": (text or (attach or {}).get("kind", "对话"))[:40],
                "context": ctx, "skipped": skipped, "messages": [], "display": []}
    user_text = text.strip()
    if attach:
        user_text = (build_attachment(attach.get("kind", ""), attach.get("data") or {}) + ("\n\n" + user_text if user_text else "")).strip()
    if not user_text:
        raise ValueError("讯息是空的")
    content = []
    if not conv["messages"]:  # 第一则讯息附上项目背景 (之后的回合沿用, 可被快取)
        content.append({"type": "text", "text": "<项目背景>\n" + conv["context"] + "\n</项目背景>"})
    content.append({"type": "text", "text": user_text})
    conv["messages"].append({"role": "user", "content": content})
    conv["display"].append({"role": "user", "text": text.strip() or user_text, "attach": (attach or {}).get("kind"), "time": time.time()})
    conv["updated"] = time.time()
    _conv_file(cid).write_text(json.dumps(conv, ensure_ascii=False), "utf-8")
    ev = threading.Event()
    _cancel[cid] = ev
    threading.Thread(target=_run, args=(conv, ev), name="ai-stream", daemon=True).start()
    return {"ok": True, "id": cid, "skipped": conv.get("skipped", [])}


def _run(conv: dict, ev: threading.Event) -> None:
    cid = conv["id"]
    system = SYSTEM_PROMPT + "\n" + LANG_HINT.get(config.get("language", "zh-CN"), LANG_HINT["zh-CN"])
    text_parts: list[str] = []
    try:
        client = _client()
        with client.beta.messages.stream(
            model=MODEL,
            max_tokens=16000,
            system=system,
            messages=conv["messages"],
            output_config={"effort": "medium"},
            cache_control={"type": "ephemeral"},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        ) as stream:
            for delta in stream.text_stream:
                if ev.is_set():
                    break
                text_parts.append(delta)
                bus.emit("ai.delta", {"id": cid, "text": delta})
            if ev.is_set():
                final = None
            else:
                final = stream.get_final_message()
        reply = "".join(text_parts)
        if final is None:
            reply += "\n\n*(已停止)*"
            # 中途停止: 只保存已显示的文字, 不把不完整的回覆送回 API
            conv["messages"].append({"role": "assistant", "content": [{"type": "text", "text": reply or "(已停止)"}]})
        else:
            if final.stop_reason == "refusal":
                reply = (reply + "\n\n" if reply else "") + "*这个问题无法回答，请换个方式描述，或只问技术细节。*"
            elif final.stop_reason == "max_tokens":
                reply += "\n\n*(回覆太长被截断，可以请我「继续」)*"
            # 完整回覆 (含 thinking / fallback 区块) 原样保存, 下一回合原样送回
            conv["messages"].append({"role": "assistant", "content": [b.to_dict() for b in final.content]})
        usage = getattr(final, "usage", None)
        conv["display"].append({"role": "assistant", "text": reply, "time": time.time()})
        conv["updated"] = time.time()
        _conv_file(cid).write_text(json.dumps(conv, ensure_ascii=False), "utf-8")
        bus.emit("ai.done", {"id": cid, "html": render_md(reply), "text": reply,
                             "model": getattr(final, "model", MODEL),
                             "usage": {"in": getattr(usage, "input_tokens", 0), "out": getattr(usage, "output_tokens", 0),
                                       "cache": getattr(usage, "cache_read_input_tokens", 0)} if usage else None})
    except Exception as e:  # noqa: BLE001 - 所有错误都转成使用者看得懂的讯息
        # 失败的这一回合从历史移除, 让使用者可以直接重送
        if conv["messages"] and conv["messages"][-1]["role"] == "user":
            conv["messages"].pop()
            if conv["display"] and conv["display"][-1]["role"] == "user":
                conv["display"].pop()
        if conv["messages"]:
            _conv_file(cid).write_text(json.dumps(conv, ensure_ascii=False), "utf-8")
        else:
            _conv_file(cid).unlink(missing_ok=True)
        bus.emit("ai.error", {"id": cid, "error": _friendly_error(e)})
    finally:
        _cancel.pop(cid, None)
