// 十六进位检视器: 虚拟卷动 (只画看得到的列)、跳到位址、搜寻 (hex / 文字)、选取位元组看数值、汇出
import { icon } from './icons.js';
import { $, el, esc, toast } from './ui.js';

const ROW_H = 20;
const hex2 = (n) => n.toString(16).padStart(2, '0');
const hex8 = (n) => n.toString(16).padStart(8, '0').toUpperCase();

export function b64ToBytes(b64) {
  const bin = atob(b64); const u = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) u[i] = bin.charCodeAt(i);
  return u;
}

function detect(d, base) {
  const out = [];
  if (d[0] === 0xe9) out.push(`ESP 程序映像 (bootloader / app)，${d[1]} 个区段`);
  if (d[0] === 0xaa && d[1] === 0x50) out.push('ESP 分区表');
  if (d.length >= 32 && d[0] === 0xfc && d[1] === 0xff && d[2] === 0xff && d[3] === 0xff) out.push('可能是 NVS 分区 (page header)');
  let ff = 0; for (let i = 0; i < Math.min(d.length, 4096); i++) if (d[i] === 0xff) ff++;
  if (ff === Math.min(d.length, 4096)) out.push('开头 4 KB 全是 0xFF (已擦除 / 空白)');
  const s = new TextDecoder().decode(d.slice(0, 256));
  if (/esp-idf|ESP-IDF|v\d+\.\d+/.test(s)) out.push('含 ESP-IDF 版本字串');
  if (base === 0x8000 && !out.length) out.push('位址 0x8000 通常是分区表');
  return out;
}

export function createHexView({ height = 460, name = 'dump' } = {}) {
  const root = el(`<div class="hexv">
    <div class="hexv-bar row wrap">
      <span class="small muted" data-info></span><span class="grow"></span>
      <input class="input mono" data-goto placeholder="跳到位址 0x…" style="width:140px">
      <input class="input" data-q placeholder="搜寻：de ad be ef 或 文字" style="width:220px">
      <button class="btn btn-sm" data-find>${icon('search', 'sm')}找下一个</button>
      <button class="btn btn-sm btn-ghost" data-save title="存成 .bin">${icon('download', 'sm')}汇出</button>
    </div>
    <div class="hexv-detect small"></div>
    <div class="hexv-body" style="height:${height}px"><div class="hexv-sp"></div><div class="hexv-rows"></div></div>
    <div class="hexv-sel small mono muted">点选位元组查看数值</div></div>`);
  const body = $('.hexv-body', root); const rowsEl = $('.hexv-rows', root); const sp = $('.hexv-sp', root);
  let data = new Uint8Array(0); let base = 0; let sel = -1; let matchLen = 0; let lastFind = -1;

  const render = () => {
    const n = Math.ceil(data.length / 16);
    sp.style.height = `${n * ROW_H}px`;
    const first = Math.max(0, Math.floor(body.scrollTop / ROW_H) - 2);
    const last = Math.min(n, first + Math.ceil(body.clientHeight / ROW_H) + 4);
    let html = '';
    for (let r = first; r < last; r++) {
      const off = r * 16;
      let hx = '', asc = '';
      for (let i = 0; i < 16; i++) {
        const p = off + i;
        if (p >= data.length) { hx += '<i>  </i>'; continue; }
        const b = data[p];
        const cls = (p === sel ? 's ' : '') + (p >= lastFind && p < lastFind + matchLen ? 'm ' : '') + (b === 0 ? 'z' : b === 0xff ? 'f' : '');
        hx += `<i class="${cls}" data-p="${p}">${hex2(b)}</i>${i === 7 ? '<b></b>' : ''}`;
        asc += `<i class="${cls}" data-p="${p}">${b >= 32 && b < 127 ? esc(String.fromCharCode(b)) : '.'}</i>`;
      }
      html += `<div class="hexv-row" style="top:${r * ROW_H}px"><span class="a">${hex8(base + off)}</span><span class="h">${hx}</span><span class="t">${asc}</span></div>`;
    }
    rowsEl.innerHTML = html;
  };

  const showSel = () => {
    if (sel < 0) return;
    const dv = new DataView(data.buffer, data.byteOffset, data.byteLength);
    const g = (fn, n) => (sel + n <= data.length ? fn() : '—');
    $('.hexv-sel', root).innerHTML = `位址 <b>0x${hex8(base + sel)}</b> (偏移 ${sel.toLocaleString()}) · u8 ${data[sel]} · i8 ${dv.getInt8(sel)} · u16 ${g(() => dv.getUint16(sel, true), 2)} · u32 ${g(() => dv.getUint32(sel, true), 4)} · i32 ${g(() => dv.getInt32(sel, true), 4)} · float ${g(() => +dv.getFloat32(sel, true).toPrecision(7), 4)} <span class="faint">(little endian)</span>`;
  };

  body.addEventListener('scroll', () => requestAnimationFrame(render));
  // 放在对话视窗 / 隐藏分页时, 一开始高度是 0; 尺寸改变时重画
  new ResizeObserver(() => requestAnimationFrame(render)).observe(body);
  rowsEl.addEventListener('click', (e) => { const p = e.target.closest('[data-p]'); if (!p) return; sel = Number(p.dataset.p); render(); showSel(); });
  const scrollTo = (p) => { body.scrollTop = Math.max(0, Math.floor(p / 16) * ROW_H - body.clientHeight / 3); render(); };
  $('[data-goto]', root).onkeydown = (e) => {
    if (e.key !== 'Enter') return;
    const v = e.target.value.trim(); const a = v.startsWith('0x') || /[a-f]/i.test(v) ? parseInt(v, 16) : parseInt(v, 10);
    if (Number.isNaN(a)) return toast('位址格式不正确', 'warn');
    const p = a >= base && a < base + data.length ? a - base : a;
    if (p < 0 || p >= data.length) return toast(`超出范围 (0x${hex8(base)} ~ 0x${hex8(base + data.length - 1)})`, 'warn');
    sel = p; scrollTo(p); showSel();
  };
  const find = () => {
    const q = $('[data-q]', root).value.trim(); if (!q) return;
    let pat;
    if (/^([0-9a-f]{2}\s*)+$/i.test(q)) pat = q.replace(/\s+/g, '').match(/../g).map((x) => parseInt(x, 16));
    else pat = [...new TextEncoder().encode(q)];
    const start = lastFind + 1;
    for (let k = 0; k < 2; k++) {
      const from = k ? 0 : start; const to = k ? start : data.length;
      outer: for (let i = from; i <= Math.min(to, data.length - pat.length); i++) {
        for (let j = 0; j < pat.length; j++) if (data[i + j] !== pat[j]) continue outer;
        lastFind = i; matchLen = pat.length; sel = i; scrollTo(i); showSel();
        if (k) toast('已从头开始搜寻', 'info');
        return;
      }
    }
    toast('找不到', 'warn');
  };
  $('[data-find]', root).onclick = find;
  $('[data-q]', root).onkeydown = (e) => { if (e.key === 'Enter') find(); };
  $('[data-save]', root).onclick = async () => {
    const { api } = await import('./api.js');
    let s = ''; for (let i = 0; i < data.length; i += 0x8000) s += String.fromCharCode(...data.subarray(i, i + 0x8000));
    const r = await api.save_bytes(`${name}-0x${hex8(base)}.bin`, btoa(s));
    if (r.path) { toast('已汇出', 'ok'); api.reveal(r.path); }
  };

  return {
    el: root,
    load(bytes, baseAddr = 0, label = '') {
      data = bytes; base = baseAddr; sel = -1; lastFind = -1; matchLen = 0; body.scrollTop = 0;
      $('[data-info]', root).innerHTML = `${esc(label)} <b>0x${hex8(base)}</b> ~ <b>0x${hex8(base + Math.max(0, data.length - 1))}</b> · ${data.length.toLocaleString()} bytes`;
      const d = detect(data, base);
      $('.hexv-detect', root).innerHTML = d.map((x) => `<span class="badge info">${icon('info', 'sm')} ${esc(x)}</span>`).join(' ');
      $('.hexv-sel', root).textContent = '点选位元组查看数值';
      render();
    },
  };
}
