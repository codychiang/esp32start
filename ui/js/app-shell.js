// 外壳功能: 主题、语言 (简→繁)、新手导览、新功能、命令面板、崩溃画面
import { api } from './api.js';
import { icon } from './icons.js';
import { $, $$, el, esc, modal } from './ui.js';
import { state } from './state.js';
import { go, pageList } from './router.js';

// ---------------------------------------------------------------- 主题
export function applyTheme(t) {
  document.documentElement.dataset.theme = t;
  localStorage.setItem('cf-theme', t);
  const b = $('#theme-btn');
  if (b) b.innerHTML = icon(t === 'dark' ? 'sun' : 'moon', 'sm');
}

// ---------------------------------------------------------------- 语言 (简体 → 繁体 即时转换)
let s2t = null;
let observer = null;
const ATTRS = ['placeholder', 'title'];

function convert(str) {
  if (!s2t || !str) return str;
  let out = '';
  for (const ch of str) out += s2t[ch] || ch;
  // 常见词汇修正
  return out.replace(/軟件/g, '軟體').replace(/項目/g, '專案').replace(/串口/g, '序列埠').replace(/默認/g, '預設').replace(/信息/g, '資訊').replace(/程序/g, '程式').replace(/視頻/g, '影片').replace(/網絡/g, '網路').replace(/內存/g, '記憶體').replace(/硬盤/g, '硬碟').replace(/調試/g, '除錯').replace(/鏈接/g, '連結').replace(/設置/g, '設定').replace(/打開/g, '開啟').replace(/質量/g, '品質').replace(/菜單/g, '選單').replace(/屏幕/g, '螢幕').replace(/數據/g, '資料').replace(/模塊/g, '模組').replace(/線程/g, '執行緒').replace(/緩存/g, '快取').replace(/編譯器/g, '編譯器');
}

function walk(node) {
  if (node.nodeType === 3) {
    const v = convert(node.nodeValue);
    if (v !== node.nodeValue) node.nodeValue = v;
    return;
  }
  if (node.nodeType !== 1) return;
  const tag = node.tagName;
  if (tag === 'SCRIPT' || tag === 'STYLE' || tag === 'CODE' || tag === 'PRE' || node.classList?.contains('xterm') || node.classList?.contains('logview') || node.isContentEditable) return;
  for (const a of ATTRS) if (node.hasAttribute?.(a)) { const v = convert(node.getAttribute(a)); if (v !== node.getAttribute(a)) node.setAttribute(a, v); }
  if ((tag === 'INPUT' || tag === 'TEXTAREA') && node.type !== 'text') return;
  for (const c of node.childNodes) walk(c);
}

export async function applyLanguage(lang) {
  document.documentElement.lang = lang;
  if (lang === 'zh-TW') {
    if (!s2t) s2t = await (await fetch('js/s2t.json')).json();
    walk(document.body);
    if (!observer) {
      observer = new MutationObserver((muts) => {
        if (document.documentElement.lang !== 'zh-TW') return;
        for (const m of muts) {
          if (m.type === 'characterData') walk(m.target);
          else m.addedNodes.forEach(walk);
        }
      });
      observer.observe(document.body, { childList: true, subtree: true, characterData: true });
    }
  } else if (observer) {
    observer.disconnect(); observer = null;
    location.reload();
  }
}

// ---------------------------------------------------------------- 新手导览
const SLIDES = [
  { art: 'logo', title: '欢迎使用 ChipForge', text: 'ChipForge 是你的 ESP32 开发工作台：安装环境、编译烧录、监视、除错、学习，全部在一个视窗完成。' },
  { art: 'wand', title: '安装精灵', text: '一步一步安装 ESP-IDF 与工具链。全部放在 ChipForge 资料夹内，不改系统设定，随时可以移除。' },
  { art: 'bolt', title: '一键编译烧录', text: '在顶部选好开发板串口与项目，按 F5 就会编译、烧录、并自动打开串口监视器。' },
  { art: 'bug', title: '除错不再头痛', text: '板子崩溃时自动解码出错的文件与行号；常见错误会提示原因与解法；还有 JTAG 断点除错与环境诊断。' },
  { art: 'book', title: '从零学到 AI 语音', text: '内建 10 堂课：从点亮 LED、Wi-Fi，到 I2S 麦克风、ESP-SR 唤醒词与云端 AI 语音助手。' },
];

export function showOnboarding() {
  let i = 0;
  const body = el('<div class="onb"></div>');
  const foot = el(`<div class="btn-row" style="width:100%"><button class="btn btn-ghost" data-skip>略过</button><span class="grow"></span><button class="btn" data-prev>上一步</button><button class="btn btn-primary" data-next>下一步</button></div>`);
  const m = modal({ title: null, body, footer: foot, onClose: () => api.set_config('onboarded', true).then(() => api.set_config('last_seen_version', state.info.version)) });
  const render = () => {
    const s = SLIDES[i];
    const art = s.art === 'logo' ? '<img src="assets/logo.svg" width="110" height="110" alt="">' : `<div style="width:110px;height:110px;border-radius:30px;display:grid;place-items:center;background:var(--accent-soft);color:var(--accent)">${icon(s.art).replace('class="i ', 'style="width:56px;height:56px" class="i ')}</div>`;
    body.innerHTML = `<div class="art">${art}</div><h2>${s.title}</h2><p>${s.text}</p><div class="dots">${SLIDES.map((_, k) => `<i class="${k === i ? 'on' : ''}"></i>`).join('')}</div>`;
    $('[data-prev]', foot).style.visibility = i ? 'visible' : 'hidden';
    $('[data-next]', foot).textContent = i === SLIDES.length - 1 ? (state.idf.active ? '开始使用' : '开始安装 ESP-IDF') : '下一步';
  };
  $('[data-skip]', foot).onclick = () => m.close();
  $('[data-prev]', foot).onclick = () => { i = Math.max(0, i - 1); render(); };
  $('[data-next]', foot).onclick = () => {
    if (i < SLIDES.length - 1) { i += 1; render(); return; }
    m.close(); if (!state.idf.active) go('wizard');
  };
  render();
}

export async function showWhatsNew() {
  const r = await api.changelog();
  modal({ title: `${icon('sparkles')} ChipForge v${esc(state.info.version)} 新功能`, size: 'wide', body: `<div class="prose" style="padding:0;font-size:14px">${r.html}</div>`, onClose: () => api.set_config('last_seen_version', state.info.version) });
}

// ---------------------------------------------------------------- 命令面板
export const commands = [];
export function addCommand(c) { commands.push(c); }

export function openPalette() {
  if ($('.palette')) return;
  const list = [
    ...pageList().map((p) => ({ title: `前往：${p.title}`, icon: p.icon, run: () => go(p.id) })),
    ...commands,
  ];
  const box = el(`<div><input placeholder="输入指令或页面名称…"><div class="res"></div></div>`);
  const m = modal({ title: null, body: box, size: 'palette' });
  m.el.classList.add('palette'); m.body.style.padding = '0';
  const inp = $('input', box); const res = $('.res', box);
  let sel = 0; let shown = list;
  const render = () => {
    const q = inp.value.trim().toLowerCase();
    shown = list.filter((c) => !q || c.title.toLowerCase().includes(q));
    sel = Math.min(sel, Math.max(0, shown.length - 1));
    res.innerHTML = shown.map((c, k) => `<div class="${k === sel ? 'on' : ''}" data-k="${k}">${icon(c.icon || 'arrow', 'sm')}<span>${esc(c.title)}</span>${c.key ? `<kbd>${c.key}</kbd>` : ''}</div>`).join('') || '<div class="muted">没有符合的指令</div>';
    $$('[data-k]', res).forEach((d) => (d.onclick = () => { m.close(); shown[d.dataset.k].run(); }));
  };
  inp.oninput = () => { sel = 0; render(); };
  inp.onkeydown = (e) => {
    if (e.key === 'ArrowDown') { sel = Math.min(sel + 1, shown.length - 1); render(); e.preventDefault(); }
    else if (e.key === 'ArrowUp') { sel = Math.max(sel - 1, 0); render(); e.preventDefault(); }
    else if (e.key === 'Enter' && shown[sel]) { m.close(); shown[sel].run(); }
  };
  render();
  setTimeout(() => inp.focus(), 30);
}

// ---------------------------------------------------------------- 崩溃画面
export function showCrash(d) {
  const foot = el(`<div class="btn-row"><button class="btn" data-c>继续使用</button><button class="btn btn-primary" data-r>${icon('zip', 'sm')}打包诊断报告</button></div>`);
  const m = modal({ title: null, footer: foot, body: `<div class="crash-screen"><div class="ring">${icon('alert', 'lg')}</div><h2 style="margin:0 0 6px">发生了未预期的错误</h2>
    <p class="muted">ChipForge 已把错误记录在 logs\\crash.log。大多数情况可以继续使用；若持续发生，请打包诊断报告。</p><div class="logview" style="text-align:left;min-height:0;margin-top:10px">${esc(d.message)}<br><span class="faint">(${esc(d.where)})</span></div></div>` });
  $('[data-c]', foot).onclick = () => m.close();
  $('[data-r]', foot).onclick = async () => { const r = await api.diag_report(); api.reveal(r.path); m.close(); };
}
