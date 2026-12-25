// 页面路由: 每个页面第一次进入时建立 DOM, 之后保留 (监视器、作业日志不会因切换页面消失)
import { $ } from './ui.js';
import { icon } from './icons.js';

const pages = new Map();
const mounted = new Map();
let current = null;
const listeners = new Set();

export function register(page) { pages.set(page.id, page); }
export function onRoute(fn) { listeners.add(fn); }
export function currentPage() { return current; }

export function buildNav(groups) {
  const nav = $('#nav');
  nav.innerHTML = '';
  for (const g of groups) {
    if (g.title) nav.insertAdjacentHTML('beforeend', `<h6>${g.title}</h6>`);
    for (const id of g.items) {
      const p = pages.get(id);
      if (!p) continue;
      nav.insertAdjacentHTML('beforeend', `<a href="#/${id}" data-page="${id}">${icon(p.icon)}<span>${p.title}</span><span class="badge" data-badge="${id}" style="display:none"></span></a>`);
    }
  }
}

export function setBadge(id, text, kind = 'acc') {
  const b = document.querySelector(`[data-badge="${id}"]`);
  if (!b) return;
  if (!text) { b.style.display = 'none'; return; }
  b.className = `badge ${kind}`; b.textContent = text; b.style.display = '';
}

export function go(id, params = {}) {
  const q = new URLSearchParams(params).toString();
  location.hash = `#/${id}${q ? '?' + q : ''}`;
}

async function route() {
  const [path, qs] = (location.hash.replace(/^#\//, '') || 'home').split('?');
  const id = pages.has(path) ? path : 'home';
  const params = Object.fromEntries(new URLSearchParams(qs || ''));
  const page = pages.get(id);
  const main = $('#main');
  // 换页时关闭所有对话视窗 (等同按 Esc), 避免盖在新页面上
  document.querySelectorAll('.modal-bg').forEach((m) => m.dispatchEvent(new MouseEvent('mousedown', { bubbles: true })));
  document.querySelectorAll('.modal-bg').forEach((m) => m.remove());
  if (!mounted.has(id)) {
    const box = document.createElement('div');
    box.className = `page ${page.full ? 'full' : ''}`;
    box.dataset.page = id;
    main.appendChild(box);
    mounted.set(id, box);
    try { await page.mount(box, params); } catch (e) { console.error(e); box.innerHTML = `<div class="empty">页面载入失败：${e.message}</div>`; }
  }
  for (const [pid, box] of mounted) box.classList.toggle('on', pid === id);
  document.querySelectorAll('#nav a').forEach((a) => a.classList.toggle('on', a.dataset.page === id));
  const prev = current;
  current = id;
  if (prev && prev !== id) pages.get(prev)?.hide?.();
  page.show?.(params);
  listeners.forEach((fn) => fn(id));
}

export function start() {
  window.addEventListener('hashchange', route);
  route();
}

export function pageList() { return [...pages.values()]; }
