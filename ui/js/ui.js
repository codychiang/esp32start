// 通用介面元件: DOM helper、toast、modal、confirm、格式化
import { icon } from './icons.js';

export const $ = (sel, root = document) => root.querySelector(sel);
export const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

export function esc(s) {
  return String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

// html`...` 产生 DocumentFragment 的第一个元素
export function el(html) {
  const t = document.createElement('template');
  t.innerHTML = html.trim();
  return t.content.firstElementChild;
}

export function fmtBytes(n) {
  if (n == null) return '—';
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  if (n < 1024 ** 3) return `${(n / 1024 / 1024).toFixed(1)} MB`;
  return `${(n / 1024 ** 3).toFixed(2)} GB`;
}

export function fmtTime(ts) {
  if (!ts) return '—';
  const d = new Date(ts * 1000);
  const now = new Date();
  const sameDay = d.toDateString() === now.toDateString();
  const hm = d.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' });
  return sameDay ? `今天 ${hm}` : `${d.getMonth() + 1}/${d.getDate()} ${hm}`;
}

export function fmtDur(s) {
  if (s == null) return '—';
  if (s < 60) return `${s.toFixed(1)} 秒`;
  return `${Math.floor(s / 60)} 分 ${Math.round(s % 60)} 秒`;
}

// ---------------------------------------------------------------- Toast
export function toast(msg, kind = 'info', title = null, ms = 4200) {
  const ic = { ok: 'check', err: 'error', warn: 'alert', info: 'info' }[kind] || 'info';
  const t = el(`<div class="toast ${kind}"><span class="ti">${icon(ic)}</span><div class="grow">${title ? `<b>${esc(title)}</b>` : ''}<span>${esc(msg)}</span></div></div>`);
  document.getElementById('toasts').appendChild(t);
  const close = () => { t.classList.add('out'); setTimeout(() => t.remove(), 260); };
  t.onclick = close;
  setTimeout(close, kind === 'err' ? ms * 1.8 : ms);
}

// ---------------------------------------------------------------- Modal
export function modal({ title = '', body = '', footer = null, size = '', onClose = null, closable = true } = {}) {
  const bg = el(`<div class="modal-bg"><div class="modal ${size}">
    ${title !== null ? `<header><h2>${title}</h2>${closable ? `<button class="btn btn-ghost btn-icon btn-sm" data-x>${icon('x')}</button>` : ''}</header>` : ''}
    <div class="body"></div><footer></footer></div></div>`);
  const m = bg.firstElementChild;
  const bodyEl = $('.body', m);
  if (typeof body === 'string') bodyEl.innerHTML = body; else if (body) bodyEl.appendChild(body);
  const foot = $('footer', m);
  if (footer === null) foot.remove();
  else if (typeof footer === 'string') foot.innerHTML = footer;
  else foot.appendChild(footer);
  const close = (v) => { bg.remove(); document.removeEventListener('keydown', onKey); onClose && onClose(v); };
  const onKey = (e) => { if (e.key === 'Escape' && closable) close(); };
  document.addEventListener('keydown', onKey);
  if (closable) {
    bg.addEventListener('mousedown', (e) => { if (e.target === bg) close(); });
    const x = $('[data-x]', m); if (x) x.onclick = () => close();
  }
  document.body.appendChild(bg);
  return { el: m, body: bodyEl, footer: foot, close };
}

export function confirmBox(title, message, { okText = '确定', danger = false } = {}) {
  return new Promise((resolve) => {
    let result = false;
    const f = el(`<div class="btn-row"><button class="btn" data-c>取消</button><button class="btn ${danger ? 'btn-danger' : 'btn-primary'}" data-o>${esc(okText)}</button></div>`);
    const m = modal({ title: esc(title), body: `<p style="margin:4px 0 8px;color:var(--text-2)">${message}</p>`, footer: f, onClose: () => resolve(result) });
    $('[data-c]', f).onclick = () => m.close();
    $('[data-o]', f).onclick = () => { result = true; m.close(); };
    setTimeout(() => $('[data-o]', f).focus(), 50);
  });
}

export function promptBox(title, label, value = '', { placeholder = '', okText = '确定' } = {}) {
  return new Promise((resolve) => {
    let result = null;
    const body = el(`<div class="field"><label>${esc(label)}</label><input class="input" value="${esc(value)}" placeholder="${esc(placeholder)}"></div>`);
    const f = el(`<div class="btn-row"><button class="btn" data-c>取消</button><button class="btn btn-primary" data-o>${esc(okText)}</button></div>`);
    const m = modal({ title: esc(title), body, footer: f, onClose: () => resolve(result) });
    const inp = $('input', body);
    const ok = () => { result = inp.value.trim(); m.close(); };
    $('[data-c]', f).onclick = () => m.close();
    $('[data-o]', f).onclick = ok;
    inp.onkeydown = (e) => { if (e.key === 'Enter') ok(); };
    setTimeout(() => { inp.focus(); inp.select(); }, 50);
  });
}

export function statusIcon(status) {
  const map = { ok: ['ok', 'check'], warn: ['warn', 'alert'], error: ['error', 'error'], running: ['run', 'refresh'] };
  const [c, i] = map[status] || ['run', 'clock'];
  return `<span class="st ${c}">${icon(i, 'sm')}</span>`;
}

export function copyText(t) {
  navigator.clipboard?.writeText(t).then(() => toast('已复制到剪贴簿', 'ok'));
}

// 把 ANSI 色码去掉
export const stripAnsi = (s) => s.replace(/\x1b\[[0-9;]*[A-Za-z]/g, '');
