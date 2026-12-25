import { api } from '../api.js';
import { on } from '../bus.js';
import { icon, emptyArt } from '../icons.js';
import { $, esc, toast, fmtBytes } from '../ui.js';
import { state } from '../state.js';
import { openMonitor, mon } from './monitor.js';
import { askAI } from './ai.js';

const STATE = ['执行中', '就绪', '阻塞', '暂停', '已删除'];

export default {
  id: 'runtime',
  title: '执行仪表板',
  icon: 'gauge',
  async mount(box) {
    this.box = box;
    this.hist = [];
    box.innerHTML = `<div class="page-head"><div><h1>执行仪表板</h1><p>即时观察板子的内存、PSRAM、每个任务的 CPU 使用率与堆栈余量，自动侦测内存泄漏。</p></div>
      <div class="actions"><button class="btn" id="rt-ai">${icon('sparkles', 'sm')}请 AI 分析</button><button class="btn btn-primary" id="rt-conn">${icon('play', 'sm')}连线</button></div></div><div id="rt-body"></div>`;
    $('#rt-conn', box).onclick = async () => { if (mon.open) await api.monitor_close(); else await openMonitor(); this.syncBtn(); };
    $('#rt-ai', box).onclick = () => {
      if (!this.last) return toast('还没有收到资料', 'warn');
      const l = this.last;
      askAI({ kind: 'text', data: {} }, `这是我的 ESP32 目前的执行状态，请帮我找出内存泄漏、堆栈太小或 CPU 占用过高的任务，并建议怎么调整：\n可用内存 ${l.heap} bytes (最低 ${l.heap_min})，内部 ${l.heap_int}，PSRAM ${l.psram}，最大连续区块 ${l.largest}。\n${this.leakText || ''}\n任务：\n${(l.tasks || []).map((t) => `- ${t.n}: 优先级 ${t.p}, CPU ${t.cpu}%, 堆栈剩余 ${t.s} bytes, 状态 ${STATE[t.st] || t.st}`).join('\n')}`);
    };
    on('telemetry', (d) => this.onData(d));
    document.addEventListener('cf:monitor', () => this.syncBtn());
  },
  async show() {
    this.syncBtn();
    if (!this.last) { const l = await api.telemetry_last(); if (l && l.heap) this.onData(l); else this.renderEmpty(); }
  },
  syncBtn() {
    const b = $('#rt-conn', this.box);
    b.innerHTML = mon.open ? `${icon('stop', 'sm')}中断` : `${icon('play', 'sm')}连线`;
  },
  renderEmpty() {
    $('#rt-body', this.box).innerHTML = `<div class="card"><div class="empty">${emptyArt('chip')}<h4>等待板子回报资料</h4>
      <p>在项目加入「系统监控」元件，并在 app_main 最前面加一行 <code>cf_telemetry_start(1000);</code>，编译烧录后按「连线」。</p>
      <button class="btn btn-primary" id="rt-add">${icon('plus', 'sm')}把「系统监控」加入 ${esc(state.activeProject || '目前项目')}</button></div></div>`;
    $('#rt-add', this.box).onclick = async () => {
      if (!state.activeProject) return toast('请先选择项目', 'warn');
      const r = await api.parts_add(state.activeProject, 'telemetry');
      if (r.ok === false) return toast(r.error, 'err');
      navigator.clipboard?.writeText('cf_telemetry_start(1000);');
      toast('已加入。程序码 cf_telemetry_start(1000); 已复制，贴到 app_main 后按 F5', 'ok', '系统监控已加入');
    };
  },
  onData(d) {
    this.last = d;
    this.hist.push({ t: d.t || Date.now() / 1000, heap: d.heap, psram: d.psram, int: d.heap_int });
    if (this.hist.length > 900) this.hist.shift();
    if (!this.box.classList.contains('on')) return;
    if (!$('#rt-cards', this.box)) this.renderShell();
    this.render();
  },
  renderShell() {
    $('#rt-body', this.box).innerHTML = `<div class="grid c4" id="rt-cards"></div>
      <div class="split" style="margin-top:16px"><div class="card"><h3>${icon('chart')}可用内存趋势<span class="grow"></span><span class="small muted" id="rt-leak"></span></h3><canvas id="rt-chart" style="width:100%;height:220px;display:block"></canvas></div>
      <div class="card"><h3>${icon('gauge')}CPU 使用率</h3><div id="rt-cpu"></div></div></div>
      <div class="card" style="margin-top:16px"><h3>${icon('layers')}任务</h3><div id="rt-tasks"></div></div>`;
  },
  render() {
    const d = this.last;
    const up = Math.floor(d.up / 1000);
    const card = (ic, kind, lbl, val, sub) => `<div class="card"><div class="stat"><div class="ic ${kind}">${icon(ic, 'lg')}</div><div><div class="lbl">${lbl}</div><div class="val">${val}</div><div class="muted small">${sub}</div></div></div></div>`;
    const lowHeap = d.heap_min < 20000;
    $('#rt-cards', this.box).innerHTML =
      card('clock', 'ok', '执行时间', `${Math.floor(up / 3600)}:${String(Math.floor(up / 60) % 60).padStart(2, '0')}:${String(up % 60).padStart(2, '0')}`, '自上次开机') +
      card('layers', lowHeap ? 'warn' : 'ok', '可用内存', fmtBytes(d.heap), `历史最低 ${fmtBytes(d.heap_min)}${lowHeap ? ' ⚠' : ''}`) +
      card('chip', '', '内部 RAM', fmtBytes(d.heap_int), `最大连续区块 ${fmtBytes(d.largest)}`) +
      card('package', '', 'PSRAM', d.psram ? fmtBytes(d.psram) : '无', d.psram ? '外部内存可用' : '未启用或没有 PSRAM');
    // 内存泄漏侦测: 最近 2 分钟的线性回归斜率
    const recent = this.hist.filter((h) => h.t > this.hist[this.hist.length - 1].t - 120);
    this.leakText = '';
    if (recent.length > 20) {
      const n = recent.length, mx = recent.reduce((a, h) => a + h.t, 0) / n, my = recent.reduce((a, h) => a + h.heap, 0) / n;
      const slope = recent.reduce((a, h) => a + (h.t - mx) * (h.heap - my), 0) / recent.reduce((a, h) => a + (h.t - mx) ** 2, 0);
      const perMin = slope * 60;
      const el_ = $('#rt-leak', this.box);
      if (perMin < -200) { this.leakText = `疑似内存泄漏：每分钟减少约 ${Math.round(-perMin)} bytes`; el_.innerHTML = `<span class="err-t">${icon('alert', 'sm')} ${this.leakText}</span>`; }
      else el_.innerHTML = `<span class="ok-t">${icon('check', 'sm')} 内存稳定</span>`;
    }
    this.drawChart();
    const tasks = (d.tasks || []).slice().sort((a, b) => b.cpu - a.cpu);
    const idle = tasks.filter((t) => /^IDLE/.test(t.n)).reduce((a, t) => a + t.cpu, 0);
    $('#rt-cpu', this.box).innerHTML = d.tasks ? `<div class="val" style="font-size:28px">${Math.max(0, 100 - idle).toFixed(1)}%</div><div class="muted small">总使用率 (${d.cores} 核心平均)</div>
      <div class="vu" style="margin:12px 0"><i style="width:${Math.max(0, 100 - idle)}%"></i></div>
      ${tasks.filter((t) => !/^IDLE/.test(t.n)).slice(0, 5).map((t) => `<div class="row small"><span class="grow">${esc(t.n)}</span><b>${t.cpu.toFixed(1)}%</b></div>`).join('')}`
      : '<p class="muted small">韧体没有开启 FreeRTOS 执行统计。重新加入「系统监控」元件后完全清除再编译。</p>';
    $('#rt-tasks', this.box).innerHTML = d.tasks ? `<table class="tbl small"><tr><th>任务</th><th>状态</th><th>优先级</th><th>核心</th><th style="width:30%">CPU</th><th>堆栈剩余</th></tr>
      ${tasks.map((t) => `<tr><td><b>${esc(t.n)}</b></td><td class="muted">${STATE[t.st] || t.st}</td><td>${t.p}</td><td class="muted">${t.c < 0 || t.c > 1 ? '任意' : t.c}</td>
        <td><div class="row"><div class="progress grow"><i style="width:${Math.min(100, t.cpu)}%"></i></div><span style="width:44px;text-align:right">${t.cpu.toFixed(1)}%</span></div></td>
        <td class="${t.s < 512 ? 'err-t' : t.s < 1024 ? 'warn-t' : ''}">${t.s.toLocaleString()} B${t.s < 512 ? ' ⚠ 快溢出了' : ''}</td></tr>`).join('')}</table>` : '';
  },
  drawChart() {
    const c = $('#rt-chart', this.box);
    if (!c) return;
    const W = c.clientWidth * devicePixelRatio, H = c.clientHeight * devicePixelRatio;
    c.width = W; c.height = H;
    const g = c.getContext('2d');
    const pts = this.hist;
    if (pts.length < 2) return;
    const vals = pts.map((p) => p.heap);
    let lo = Math.min(...vals), hi = Math.max(...vals);
    if (hi - lo < 1000) { lo -= 500; hi += 500; }
    const L = 60 * devicePixelRatio, B = 16 * devicePixelRatio;
    const sx = (i) => L + (i / (pts.length - 1)) * (W - L - 8);
    const sy = (v) => 8 + (1 - (v - lo) / (hi - lo)) * (H - B - 8);
    g.font = `${11 * devicePixelRatio}px Consolas`; g.fillStyle = '#7d889a'; g.strokeStyle = 'rgba(128,128,128,.15)';
    for (let i = 0; i <= 3; i++) { const v = lo + ((hi - lo) * i) / 3; g.beginPath(); g.moveTo(L, sy(v)); g.lineTo(W, sy(v)); g.stroke(); g.fillText(fmtBytes(Math.round(v)), 2, sy(v) + 4); }
    const grad = g.createLinearGradient(0, 0, 0, H); grad.addColorStop(0, 'rgba(255,122,26,.35)'); grad.addColorStop(1, 'rgba(255,122,26,0)');
    g.beginPath(); pts.forEach((p, i) => (i ? g.lineTo(sx(i), sy(p.heap)) : g.moveTo(sx(i), sy(p.heap))));
    g.strokeStyle = '#ff9a3d'; g.lineWidth = 2 * devicePixelRatio; g.stroke();
    g.lineTo(sx(pts.length - 1), H - B); g.lineTo(sx(0), H - B); g.fillStyle = grad; g.fill();
  },
};
