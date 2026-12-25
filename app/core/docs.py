"""教学课程与使用说明书: Markdown → HTML (程序内显示), 并可导出为静态网站."""

from __future__ import annotations

import html
import json
import re
import shutil
import time
from pathlib import Path

import markdown
from pygments.formatters import HtmlFormatter

from .. import APP_NAME, APP_TAGLINE, __version__, paths

KINDS = {"tutorial": paths.TUTORIALS_DIR, "manual": paths.MANUAL_DIR}
KIND_TITLE = {"tutorial": "教学课程", "manual": "使用说明书"}
TEMPLATE_TOKEN = re.compile(r"\[\[template:([\w\-]+)\]\]")
TAG_RE = re.compile(r"<[^>]+>")


def _md() -> markdown.Markdown:
    return markdown.Markdown(
        extensions=["fenced_code", "tables", "toc", "admonition", "attr_list", "codehilite", "sane_lists", "md_in_html"],
        extension_configs={"codehilite": {"guess_lang": False, "css_class": "codehilite"}, "toc": {"permalink": False}},
    )


def _docs(kind: str) -> list[Path]:
    d = KINDS[kind]
    return sorted(d.glob("*.md")) if d.exists() else []


def _title(text: str, fallback: str) -> str:
    m = re.search(r"^#\s+(.+)$", text, re.M)
    return m.group(1).strip() if m else fallback


def _summary(text: str) -> str:
    m = re.search(r"^>\s*(.+)$", text, re.M)
    return m.group(1).strip() if m else ""


def list_docs(kind: str) -> list[dict]:
    out = []
    for f in _docs(kind):
        t = f.read_text("utf-8")
        out.append({"id": f.stem, "title": _title(t, f.stem), "summary": _summary(t), "templates": TEMPLATE_TOKEN.findall(t)})
    return out


def render(kind: str, doc_id: str, for_site: bool = False) -> dict:
    files = _docs(kind)
    ids = [f.stem for f in files]
    if doc_id not in ids:
        raise ValueError("文件不存在")
    i = ids.index(doc_id)
    text = files[i].read_text("utf-8")

    def tpl(m):
        tid = m.group(1)
        if for_site:
            return f'<div class="cf-template"><b>📦 ChipForge 模板：</b><code>{tid}</code> — 在 ChipForge「项目 → 新建项目」中选择此模板即可直接使用。</div>'
        return f'<div class="cf-template" data-template="{tid}"><span>📦 本课对应模板 <code>{tid}</code></span><button class="btn btn-primary btn-sm" data-action="create-from-template" data-template="{tid}">用此模板新建项目</button></div>'

    text = TEMPLATE_TOKEN.sub(tpl, text)
    md = _md()
    body = md.convert(text)
    if not for_site:
        body = body.replace('src="img/', f'src="cf-doc-img/{kind}/')
    return {
        "id": doc_id,
        "kind": kind,
        "title": _title(text, doc_id),
        "html": body,
        "toc": md.toc_tokens if hasattr(md, "toc_tokens") else [],
        "prev": ids[i - 1] if i > 0 else None,
        "next": ids[i + 1] if i + 1 < len(ids) else None,
        "index": i + 1,
        "count": len(ids),
    }


def image_data_url(kind: str, name: str) -> str | None:
    import base64
    import mimetypes

    f = (KINDS[kind] / "img" / Path(name).name)
    if not f.exists():
        return None
    mime = mimetypes.guess_type(f.name)[0] or "image/png"
    return f"data:{mime};base64," + base64.b64encode(f.read_bytes()).decode()


def code_css() -> str:
    dark = HtmlFormatter(style="github-dark").get_style_defs("[data-theme=dark] .codehilite")
    light = HtmlFormatter(style="default").get_style_defs("[data-theme=light] .codehilite")
    return dark + "\n" + light


# ------------------------------------------------------------------ 静态网站
SITE_CSS = """
:root{--bg:#0f1218;--panel:#161b23;--text:#e6e9ef;--muted:#9aa4b2;--line:#252c38;--accent:#ff7a1a;--accent2:#ffb347;--code:#0b0e13}
[data-theme=light]{--bg:#f7f8fa;--panel:#fff;--text:#1d2330;--muted:#5d6878;--line:#e3e6eb;--accent:#e8600a;--accent2:#ff9a3d;--code:#f3f4f6}
*{box-sizing:border-box}html,body{margin:0;background:var(--bg);color:var(--text);font:15px/1.75 "Segoe UI","Microsoft YaHei UI","PingFang SC",system-ui,sans-serif}
a{color:var(--accent)}header{position:sticky;top:0;z-index:5;display:flex;align-items:center;gap:14px;padding:12px 24px;background:var(--panel);border-bottom:1px solid var(--line)}
header .brand{display:flex;align-items:center;gap:10px;font-weight:700;font-size:17px;color:var(--text);text-decoration:none}header .brand small{font-weight:400;color:var(--muted);font-size:13px}
header nav{display:flex;gap:4px;margin-left:16px}header nav a{padding:6px 12px;border-radius:8px;text-decoration:none;color:var(--muted)}header nav a.on,header nav a:hover{background:color-mix(in srgb,var(--accent) 14%,transparent);color:var(--text)}
header input{margin-left:auto;width:240px;padding:7px 12px;border-radius:8px;border:1px solid var(--line);background:var(--bg);color:var(--text)}
#theme{border:1px solid var(--line);background:none;color:var(--text);border-radius:8px;padding:6px 10px;cursor:pointer}
.layout{display:grid;grid-template-columns:270px minmax(0,1fr);max-width:1240px;margin:0 auto}
aside{position:sticky;top:57px;height:calc(100vh - 57px);overflow:auto;padding:22px 14px;border-right:1px solid var(--line)}
aside h4{margin:12px 10px 6px;font-size:12px;letter-spacing:.08em;text-transform:uppercase;color:var(--muted)}
aside a{display:block;padding:6px 10px;border-radius:7px;color:var(--text);text-decoration:none;font-size:14px}aside a.on{background:color-mix(in srgb,var(--accent) 16%,transparent);color:var(--accent)}aside a:hover{background:var(--panel)}
main{padding:34px 48px 80px;min-width:0}main h1{font-size:30px;line-height:1.3;margin:0 0 8px}main h2{margin-top:2em;padding-bottom:6px;border-bottom:1px solid var(--line)}
main blockquote{margin:0 0 20px;padding:2px 16px;border-left:3px solid var(--accent);color:var(--muted);background:var(--panel);border-radius:0 8px 8px 0}
main code{font-family:"Cascadia Code",Consolas,monospace;font-size:.9em;background:var(--code);padding:1px 5px;border-radius:5px}
.codehilite{background:var(--code)!important;border:1px solid var(--line);border-radius:10px;padding:2px 16px;overflow:auto}.codehilite code{background:none;padding:0}
table{border-collapse:collapse;width:100%;margin:16px 0}th,td{border:1px solid var(--line);padding:7px 10px;text-align:left}th{background:var(--panel)}
.admonition{border:1px solid var(--line);border-left:4px solid var(--accent);border-radius:8px;padding:4px 16px;margin:16px 0;background:var(--panel)}.admonition-title{font-weight:700;margin:8px 0 0}
.admonition.warning{border-left-color:#e5a50a}.admonition.danger{border-left-color:#e5484d}.admonition.tip{border-left-color:#30a46c}
.cf-template{display:flex;gap:10px;align-items:center;padding:12px 16px;border:1px dashed var(--accent);border-radius:10px;background:color-mix(in srgb,var(--accent) 7%,transparent);margin:18px 0}
img,svg{max-width:100%}.pager{display:flex;justify-content:space-between;margin-top:56px;gap:12px}.pager a{flex:1;padding:14px 18px;border:1px solid var(--line);border-radius:10px;text-decoration:none;color:var(--text)}.pager a small{display:block;color:var(--muted)}.pager a.next{text-align:right}
.hero{padding:60px 0 20px}.hero h1{font-size:40px}.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:14px;margin-top:24px}
.card{display:block;padding:18px;border:1px solid var(--line);border-radius:12px;background:var(--panel);text-decoration:none;color:var(--text)}.card:hover{border-color:var(--accent)}.card small{color:var(--muted)}
#results{position:absolute;right:24px;top:52px;width:360px;max-height:60vh;overflow:auto;background:var(--panel);border:1px solid var(--line);border-radius:10px;display:none;box-shadow:0 12px 40px rgba(0,0,0,.35)}#results a{display:block;padding:10px 14px;text-decoration:none;color:var(--text);border-bottom:1px solid var(--line)}#results a small{color:var(--muted);display:block}
footer{padding:30px 48px;color:var(--muted);font-size:13px;border-top:1px solid var(--line);text-align:center}
@media(max-width:860px){.layout{grid-template-columns:1fr}aside{display:none}main{padding:24px 18px}}
@media print{header,aside,.pager,footer{display:none}.layout{display:block}main{padding:0}}
"""

SITE_JS = r"""
(function(){const t=localStorage.getItem('cf-theme')||'dark';document.documentElement.dataset.theme=t;
document.getElementById('theme').onclick=()=>{const n=document.documentElement.dataset.theme==='dark'?'light':'dark';document.documentElement.dataset.theme=n;localStorage.setItem('cf-theme',n)};
const q=document.getElementById('q'),r=document.getElementById('results');let idx=null;
q.addEventListener('input',async()=>{if(!idx){idx=window.CF_SEARCH||[]}const s=q.value.trim().toLowerCase();if(!s){r.style.display='none';return}
const hits=idx.filter(d=>d.t.toLowerCase().includes(s)||d.b.toLowerCase().includes(s)).slice(0,12);
r.innerHTML=hits.map(h=>{const i=h.b.toLowerCase().indexOf(s);const snip=i>=0?h.b.slice(Math.max(0,i-30),i+60):h.b.slice(0,80);return `<a href="${ROOT}${h.u}">${h.t}<small>${snip.replace(/</g,'&lt;')}</small></a>`}).join('')||'<a>没有结果</a>';r.style.display='block'});
document.addEventListener('click',e=>{if(!r.contains(e.target)&&e.target!==q)r.style.display='none'})})();
"""


def _page(title: str, body: str, nav_html: str, kind: str | None, root: str) -> str:
    def on(k):
        return "on" if k == kind else ""

    return f"""<!DOCTYPE html>
<html lang="zh-CN" data-theme="dark"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(title)} · {APP_NAME}</title><link rel="stylesheet" href="{root}assets/site.css"><link rel="icon" href="{root}assets/logo.svg"></head>
<body><header><a class="brand" href="{root}index.html"><img src="{root}assets/logo.svg" width="28" height="28" alt="">{APP_NAME}<small>{APP_TAGLINE}</small></a>
<nav><a class="{on('tutorial')}" href="{root}tutorials/index.html">教学课程</a><a class="{on('manual')}" href="{root}manual/index.html">使用说明书</a></nav>
<input id="q" placeholder="搜寻…  " autocomplete="off"><button id="theme" title="切换主题">◐</button><div id="results"></div></header>
<div class="layout"><aside>{nav_html}</aside><main>{body}</main></div>
<footer>{APP_NAME} v{__version__} · 产生于 {time.strftime('%Y-%m-%d')} · ESP32 是 Espressif Systems 的商标，本工具为独立开发，与 Espressif 无关。</footer>
<script>const ROOT="{root}";</script><script src="{root}assets/search.js"></script><script src="{root}assets/site.js"></script></body></html>"""


def _nav(current_kind: str | None, current_id: str | None, root: str) -> str:
    parts = []
    for kind, label in KIND_TITLE.items():
        folder = "tutorials" if kind == "tutorial" else "manual"
        parts.append(f"<h4>{label}</h4>")
        for i, d in enumerate(list_docs(kind), 1):
            cls = "on" if (kind == current_kind and d["id"] == current_id) else ""
            num = f"{i}. " if kind == "tutorial" else ""
            parts.append(f'<a class="{cls}" href="{root}{folder}/{d["id"]}.html">{num}{html.escape(d["title"])}</a>')
    return "\n".join(parts)


def export_site(out_dir: Path | None = None) -> dict:
    out = out_dir or paths.DOCS_DIR
    if out.exists():
        shutil.rmtree(out)
    (out / "assets").mkdir(parents=True)
    (out / "assets" / "site.css").write_text(SITE_CSS + "\n" + code_css(), "utf-8")
    (out / "assets" / "site.js").write_text(SITE_JS, "utf-8")
    logo = paths.UI_DIR / "assets" / "logo.svg"
    if logo.exists():
        shutil.copy(logo, out / "assets" / "logo.svg")
    search = []
    count = 0
    for kind in KINDS:
        folder = "tutorials" if kind == "tutorial" else "manual"
        (out / folder).mkdir()
        img = KINDS[kind] / "img"
        if img.exists():
            shutil.copytree(img, out / folder / "img")
        docs = list_docs(kind)
        cards = "".join(f'<a class="card" href="{d["id"]}.html"><b>{i}. {html.escape(d["title"])}</b><br><small>{html.escape(d["summary"])}</small></a>' for i, d in enumerate(docs, 1))
        (out / folder / "index.html").write_text(_page(KIND_TITLE[kind], f"<h1>{KIND_TITLE[kind]}</h1><div class='cards'>{cards}</div>", _nav(kind, None, "../"), kind, "../"), "utf-8")
        for d in docs:
            r = render(kind, d["id"], for_site=True)
            pager = '<div class="pager">'
            if r["prev"]:
                pager += f'<a href="{r["prev"]}.html"><small>← 上一篇</small>{html.escape(_title_of(kind, r["prev"]))}</a>'
            if r["next"]:
                pager += f'<a class="next" href="{r["next"]}.html"><small>下一篇 →</small>{html.escape(_title_of(kind, r["next"]))}</a>'
            pager += "</div>"
            (out / folder / f"{d['id']}.html").write_text(_page(r["title"], r["html"] + pager, _nav(kind, d["id"], "../"), kind, "../"), "utf-8")
            plain = re.sub(r"\s+", " ", TAG_RE.sub(" ", r["html"]))
            search.append({"t": r["title"], "u": f"{folder}/{d['id']}.html", "b": html.unescape(plain)[:4000]})
            count += 1
    (out / "assets" / "search.js").write_text("window.CF_SEARCH=" + json.dumps(search, ensure_ascii=False) + ";", "utf-8")
    tut = list_docs("tutorial")
    man = list_docs("manual")
    home = f"""<div class="hero"><h1>{APP_NAME} 文件中心</h1><p style="color:var(--muted);font-size:17px">{APP_TAGLINE} — 从安装开发环境、点亮第一颗 LED，到做出会听会说的 AI 语音装置。</p></div>
<h2>教学课程</h2><div class="cards">{''.join(f'<a class="card" href="tutorials/{d["id"]}.html"><b>{i}. {html.escape(d["title"])}</b><br><small>{html.escape(d["summary"])}</small></a>' for i, d in enumerate(tut, 1))}</div>
<h2>使用说明书</h2><div class="cards">{''.join(f'<a class="card" href="manual/{d["id"]}.html"><b>{html.escape(d["title"])}</b><br><small>{html.escape(d["summary"])}</small></a>' for d in man)}</div>"""
    (out / "index.html").write_text(_page("文件中心", home, _nav(None, None, ""), None, ""), "utf-8")
    # 说明书单页版 (方便打印成 PDF)
    body = "".join(f"<section style='page-break-after:always'>{render('manual', d['id'], for_site=True)['html']}</section>" for d in man)
    (out / "manual" / "print.html").write_text(_page("使用说明书 (打印版)", body.replace('src="img/', 'src="img/'), "", "manual", "../"), "utf-8")
    return {"ok": True, "path": str(out / "index.html"), "pages": count}


def _title_of(kind: str, doc_id: str) -> str:
    f = KINDS[kind] / f"{doc_id}.md"
    return _title(f.read_text("utf-8"), doc_id)
