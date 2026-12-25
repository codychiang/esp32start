import { api } from '../api.js';
import { on } from '../bus.js';
import { icon } from '../icons.js';
import { $, $$, el, esc, toast, fmtBytes, confirmBox } from '../ui.js';
import { hintCard } from '../tasks.js';
import { state, board, refreshBoards, subscribe } from '../state.js';
import { go } from '../router.js';

const BAUDS = [9600, 57600, 74880, 115200, 230400, 460800, 921600, 1500000, 2000000];

export const mon = { open: false, port: null };
// 连线状态在模组载入时就开始追踪 (不论监视器页面有没有打开过), 其他页面才能正确判断
// 当机进入 GDB Stub (固件选了「当机时进入 GDB Stub」) → 提示用 GDB 连上
let stubAsked = 0;
on('monitor.gdbstub', async () => {
  if (Date.now() - stubAsked < 5000) return;
  stubAsked = Date.now();
  if (await confirmBox('程序停在 GDB Stub', '板子当机后停在 GDB Stub，正在等待除错器。要用 GDB 连上检查调用堆栈与变数吗？<br>(结束除错后程序会继续 / 依当机处理重启)', { okText: '开始检查' })) {
    go('debug', { iface: 'gdbstub', autostart: 1 });
  }
});

on('monitor.status', (s) => {
  mon.open = !!s.open || s.state === 'reconnecting';
  mon.port = s.port;
  document.dispatchEvent(new CustomEvent('cf:monitor', { detail: mon }));
});

export async function openMonitor(port, baud) {
  port = port || board().port;
  if (!port) { toast('请先在顶部选择开发板串口', 'warn'); return false; }
  const r = await api.monitor_open(port, baud || Number(state.config?.monitor?.baud) || 115200);
  if (r.ok === false) {
    toast(r.hint ? r.hint.fix : r.error, 'err', r.hint ? r.hint.title : '无法打开串口');
    return false;
  }
  return true;
}

export async function toggleMonitor() {
  if (mon.open) await api.monitor_close();
  else if (await openMonitor()) go('monitor');
}

export default {
  id: 'monitor',
  title: '串口监视器',
  icon: 'terminal',
  full: true,
  async mount(box) {
    this.box = box;
    this.ts = false; this.atLineStart = true; this.paused = false; this.pauseBuf = [];
    this.history = JSON.parse(localStorage.getItem('cf-send-history') || '[]'); this.hIdx = -1;
    box.innerHTML = `<div class="mon">
      <div class="mon-main">
        <div class="mon-toolbar">
          <select class="input" id="mn-port" style="width:170px"></select>
          <select class="input" id="mn-baud" style="width:100px">${BAUDS.map((b) => `<option>${b}</option>`).join('')}</select>
          <button class="btn btn-primary" id="mn-conn">${icon('play', 'sm')}连线</button>
          <span class="tb-sep"></span>
          <button class="btn btn-ghost btn-sm" id="mn-reset" title="透过 RTS 重置开发板 (EN)">${icon('reset', 'sm')}重置</button>
          <button class="btn btn-ghost btn-sm" id="mn-boot" title="进入下载模式 (IO0 + EN)">${icon('download', 'sm')}</button>
          <span class="grow"></span>
          <input class="input" id="mn-hl" placeholder="反白关键字" style="width:110px">
          <button class="btn btn-ghost btn-sm" id="mn-plotbtn" title="串口绘图器：把输出中的数字画成曲线">${icon('chart', 'sm')}绘图</button>
          <button class="btn btn-ghost btn-sm" id="mn-ts" title="时间戳">${icon('clock', 'sm')}</button>
          <button class="btn btn-ghost btn-sm" id="mn-pause" title="暂停显示">${icon('pause', 'sm')}</button>
          <button class="btn btn-ghost btn-sm" id="mn-log" title="同时存到档案">${icon('file', 'sm')}存档</button>
          <button class="btn btn-ghost btn-sm" id="mn-clear" title="清除 (Ctrl+L)">${icon('trash', 'sm')}</button>
        </div>
        <div class="term-wrap"><div id="mn-term" style="height:100%"></div><div class="overlay" id="mn-ov"><div>${icon('terminal', 'lg')}<p>选择串口后按「连线」<br><span class="small">烧录完成后会自动打开</span></p></div></div></div>
        <div class="plot-wrap" id="mn-plotw" style="display:none">
          <div class="row small"><span id="mn-legend" class="grow plot-legend"><span class="muted">等待数值… 例如 printf("temp=%.1f hum=%d\n", t, h);</span></span>
            <label class="muted">保留</label><select class="input" id="mn-pwin" style="width:90px;height:28px"><option>100</option><option selected>300</option><option>1000</option></select>
            <button class="btn btn-ghost btn-sm" id="mn-ppause">${icon('pause', 'sm')}</button><button class="btn btn-ghost btn-sm" id="mn-pclear">${icon('trash', 'sm')}</button>
            <button class="btn btn-ghost btn-sm" id="mn-pcsv">${icon('download', 'sm')}CSV</button></div>
          <canvas id="mn-plot"></canvas></div>
        <div class="mon-send">
          <input class="input grow mono" id="mn-input" placeholder="输入要送出的文字，Enter 送出 (↑↓ 历史)">
          <select class="input" id="mn-eol" style="width:96px"><option value="crlf">CR+LF</option><option value="lf">LF</option><option value="cr">CR</option><option value="none">无</option></select>
          <button class="btn" id="mn-send">${icon('arrow', 'sm')}送出</button>
        </div>
      </div>
      <div class="mon-side">
        <div class="row"><span class="dot" id="mn-dot"></span><b id="mn-state" class="grow">未连线</b><span class="muted small" id="mn-bytes"></span></div>
        <div id="mn-elf" class="small" style="margin:8px 0"></div>
        <h5 class="muted small" style="margin:16px 0 8px;text-transform:uppercase;letter-spacing:.06em">崩溃回溯</h5>
        <div id="mn-crash"><div class="muted small">板子崩溃 (Guru Meditation / abort) 时，这里会自动显示出错的函数与行号。</div></div>
        <h5 class="muted small" style="margin:16px 0 8px;text-transform:uppercase;letter-spacing:.06em">Core dump</h5>
        <div id="mn-core"><div class="muted small">启用 Core dump (常用设置) 后，崩溃时会自动截取并解析每个任务当下的状态。</div></div>
        <h5 class="muted small" style="margin:16px 0 8px;text-transform:uppercase;letter-spacing:.06em">问题提示</h5>
        <div id="mn-hints"><div class="muted small">侦测到常见错误 (电压不足、看门狗、PSRAM…) 时会提示原因与解法。</div></div>
      </div></div>`;

    // xterm
    const T = window.Terminal;
    this.term = new T({
      convertEol: true, scrollback: 20000, cursorBlink: false, disableStdin: true, fontSize: 13,
      fontFamily: '"Cascadia Code", "Cascadia Mono", Consolas, "Microsoft YaHei UI", monospace',
      theme: { background: '#0b0e13', foreground: '#d5dae3', cursor: '#0b0e13', selectionBackground: 'rgba(255,122,26,.35)',
        black: '#1b2130', red: '#ff6b6b', green: '#4cd18f', yellow: '#f5c86a', blue: '#6cb6ff', magenta: '#d08cff', cyan: '#5fd7e6', white: '#d5dae3' },
    });
    this.fit = new window.FitAddon.FitAddon();
    this.term.loadAddon(this.fit);
    this.term.open($('#mn-term', box));
    new ResizeObserver(() => { try { this.fit.fit(); } catch (e) { /* hidden */ } }).observe($('#mn-term', box));

    // 事件
    on('monitor.data', (txt) => { this.write(txt); if (this.plotOn) this.plotFeed(txt); });
    this.series = new Map(); this.rows = []; this.plotBuf = ''; this.sample = 0;
    $('#mn-plotbtn', box).onclick = (e) => {
      this.plotOn = !this.plotOn; e.currentTarget.classList.toggle('btn-primary', this.plotOn);
      $('#mn-plotw', box).style.display = this.plotOn ? '' : 'none';
      setTimeout(() => { try { this.fit.fit(); } catch (x) { /* */ } this.plotDraw(); }, 30);
    };
    $('#mn-ppause', box).onclick = (e) => { this.plotPaused = !this.plotPaused; e.currentTarget.classList.toggle('btn-primary', this.plotPaused); };
    $('#mn-pclear', box).onclick = () => { this.series.clear(); this.rows = []; this.sample = 0; this.plotDraw(); };
    $('#mn-pcsv', box).onclick = async () => {
      if (!this.rows.length) return toast('还没有资料', 'warn');
      const names = [...this.series.keys()];
      const csv = ['sample,time,' + names.join(','), ...this.rows.map((r) => [r.i, r.t, ...names.map((n) => r.v[n] ?? '')].join(','))].join('\n');
      const res = await api.save_export(`plot-${new Date().toISOString().replace(/[:.]/g, '-')}.csv`, csv);
      if (res.path) { toast('已汇出 CSV', 'ok'); api.reveal(res.path); }
    };
    on('monitor.status', (s) => this.setStatus(s));
    on('monitor.crash', (c) => this.addCrash(c));
    on('monitor.hint', (h) => { const w = $('#mn-hints', box); if (w.querySelector('.muted')) w.innerHTML = ''; w.prepend(hintCard(h)); });
    on('monitor.elf', (e) => {
      $('#mn-elf', box).innerHTML = e.match ? `<span class="badge ok">${icon('check', 'sm')} 板上固件与项目 ELF 相符</span>`
        : `<span class="badge warn">${icon('alert', 'sm')} 板上固件与当前项目不同</span><div class="muted small" style="margin-top:4px">回溯解码可能不准确。请重新烧录当前项目。</div>`;
    });
    on('coredump.capturing', () => { $('#mn-core', box).innerHTML = `<div class="small warn-t">${icon('download', 'sm')} 正在截取 Core dump…</div>`; });
    on('coredump.captured', (d) => { $('#mn-core', box).innerHTML = `<div class="small">${icon('check', 'sm')} 已截取 ${esc(d.file.split(/[\\/]/).pop())}，解析中…</div>`; });
    on('coredump.report', (d) => this.showCore(d));
    on('monitor.autostart', async (d) => { if (await openMonitor(d.port)) go('monitor'); });

    // 控制
    $('#mn-conn', box).onclick = async () => { if (mon.open) await api.monitor_close(); else await openMonitor($('#mn-port', box).value, Number($('#mn-baud', box).value)); };
    $('#mn-port', box).onchange = async (e) => { await api.board_set_port(e.target.value); await refreshBoards(); };
    $('#mn-baud', box).onchange = (e) => api.set_config('monitor.baud', Number(e.target.value));
    $('#mn-reset', box).onclick = () => api.monitor_reset(false);
    $('#mn-boot', box).onclick = () => api.monitor_reset(true);
    $('#mn-clear', box).onclick = () => this.term.clear();
    $('#mn-ts', box).onclick = (e) => { this.ts = !this.ts; e.currentTarget.classList.toggle('btn-primary', this.ts); };
    $('#mn-pause', box).onclick = (e) => {
      this.paused = !this.paused; e.currentTarget.classList.toggle('btn-primary', this.paused);
      if (!this.paused) { this.pauseBuf.forEach((t) => this.write(t)); this.pauseBuf = []; }
    };
    $('#mn-log', box).onclick = async (e) => {
      const on_ = !e.currentTarget.classList.contains('btn-primary');
      const r = await api.monitor_logging(on_);
      e.currentTarget.classList.toggle('btn-primary', on_);
      if (r.file) toast(on_ ? `开始存档：${r.file}` : `已存档：${r.file}`, 'ok');
    };
    const input = $('#mn-input', box);
    const send = async () => {
      const v = input.value;
      if (!mon.open) return toast('尚未连线', 'warn');
      await api.monitor_write(v, $('#mn-eol', box).value);
      if (v && this.history[0] !== v) { this.history.unshift(v); this.history = this.history.slice(0, 50); localStorage.setItem('cf-send-history', JSON.stringify(this.history)); }
      this.hIdx = -1; input.value = '';
    };
    $('#mn-send', box).onclick = send;
    input.onkeydown = (e) => {
      if (e.key === 'Enter') send();
      else if (e.key === 'ArrowUp') { this.hIdx = Math.min(this.hIdx + 1, this.history.length - 1); input.value = this.history[this.hIdx] || ''; e.preventDefault(); }
      else if (e.key === 'ArrowDown') { this.hIdx = Math.max(this.hIdx - 1, -1); input.value = this.history[this.hIdx] || ''; e.preventDefault(); }
    };
    subscribe((w) => { if (w === 'ports' || w === 'boards') this.renderPorts(); });
    this.renderPorts();
    const st = await api.monitor_status();
    this.setStatus({ ...st, state: st.open ? 'open' : 'closed' });
  },
  show() { setTimeout(() => { try { this.fit.fit(); } catch (e) { /* */ } }, 30); this.renderPorts(); $('#mn-baud', this.box).value = String(state.config?.monitor?.baud || 115200); },

  renderPorts() {
    const sel = $('#mn-port', this.box);
    const cur = board().port;
    const ports = state.ports.length ? state.ports : (cur ? [{ port: cur, description: '(未侦测到)' }] : []);
    sel.innerHTML = ports.length ? ports.map((p) => `<option value="${esc(p.port)}" ${p.port === cur ? 'selected' : ''}>${esc(p.port)} ${p.chip ? '· ' + esc(p.chip) : ''}</option>`).join('') : '<option value="">没有串口</option>';
  },

  write(txt) {
    if (this.paused) { this.pauseBuf.push(txt); if (this.pauseBuf.length > 5000) this.pauseBuf.shift(); return; }
    if (this.ts) {
      let out = '';
      for (const ch of txt.split(/(\n)/)) {
        if (ch === '\n') { out += ch; this.atLineStart = true; continue; }
        if (!ch) continue;
        if (this.atLineStart) { const d = new Date(); out += `\x1b[90m${d.toTimeString().slice(0, 8)}.${String(d.getMilliseconds()).padStart(3, '0')}\x1b[0m `; this.atLineStart = false; }
        out += ch;
      }
      txt = out;
    }
    const hl = $('#mn-hl', this.box).value.trim();
    if (hl) txt = txt.split(hl).join(`\x1b[30;43m${hl}\x1b[0m`);
    this.term.write(txt);
  },

  // ---------------------------------------------------------------- 串口绘图器
  plotFeed(txt) {
    this.plotBuf += txt;
    const lines = this.plotBuf.split('\n');
    this.plotBuf = lines.pop().slice(-2000);
    const COLORS = ['#ff9a3d', '#4ea1ff', '#30c27b', '#f0524f', '#d08cff', '#f0b429', '#5fd7e6', '#e6e9ef'];
    let changed = false;
    for (let line of lines) {
      line = line.replace(/\x1b\[[0-9;]*[A-Za-z]/g, '').replace(/^[IWEDV] \(\d+\) [\w\-.]+: /, '').trim();
      if (!line || line.startsWith('CFAU')) continue;
      const vals = {};
      const re = /([A-Za-z_\u4e00-\u9fff][\w.\-\u4e00-\u9fff]*)\s*[:=]\s*(-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)/g;
      let m; while ((m = re.exec(line))) vals[m[1]] = parseFloat(m[2]);
      if (!Object.keys(vals).length && /^-?\d+(\.\d+)?([\s,;\t]+-?\d+(\.\d+)?)*$/.test(line)) {
        line.split(/[\s,;\t]+/).forEach((x, i) => { vals[`值${i + 1}`] = parseFloat(x); });
      }
      const keys = Object.keys(vals);
      if (!keys.length) continue;
      this.sample++;
      for (const k of keys.slice(0, 8)) {
        if (!this.series.has(k)) { if (this.series.size >= 8) continue; this.series.set(k, { data: [], color: COLORS[this.series.size % COLORS.length] }); }
        const s = this.series.get(k);
        s.data.push([this.sample, vals[k]]);
        if (s.data.length > 5000) s.data.shift();
      }
      this.rows.push({ i: this.sample, t: new Date().toISOString(), v: vals });
      if (this.rows.length > 20000) this.rows.shift();
      changed = true;
    }
    if (changed && !this.plotPaused && !this.drawPending) { this.drawPending = true; requestAnimationFrame(() => { this.drawPending = false; this.plotDraw(); }); }
  },

  plotDraw() {
    const c = $('#mn-plot', this.box);
    if (!c || !this.plotOn) return;
    const W = c.clientWidth * devicePixelRatio, H = c.clientHeight * devicePixelRatio;
    if (c.width !== W || c.height !== H) { c.width = W; c.height = H; }
    const g = c.getContext('2d'); g.clearRect(0, 0, W, H);
    const win = Number($('#mn-pwin', this.box).value);
    const x1 = this.sample, x0 = Math.max(0, x1 - win);
    let lo = Infinity, hi = -Infinity;
    for (const s of this.series.values()) for (const [x, y] of s.data) if (x >= x0) { lo = Math.min(lo, y); hi = Math.max(hi, y); }
    const legend = $('#mn-legend', this.box);
    if (!isFinite(lo)) { return; }
    if (lo === hi) { lo -= 1; hi += 1; }
    const pad = (hi - lo) * 0.08; lo -= pad; hi += pad;
    const L = 52 * devicePixelRatio, R = 8 * devicePixelRatio, T = 8 * devicePixelRatio, B = 18 * devicePixelRatio;
    const sx = (x) => L + ((x - x0) / Math.max(1, x1 - x0)) * (W - L - R);
    const sy = (y) => T + (1 - (y - lo) / (hi - lo)) * (H - T - B);
    g.font = `${11 * devicePixelRatio}px Consolas, monospace`; g.fillStyle = '#7d889a'; g.strokeStyle = 'rgba(255,255,255,.07)'; g.lineWidth = 1;
    for (let i = 0; i <= 4; i++) {
      const y = lo + ((hi - lo) * i) / 4; const py = sy(y);
      g.beginPath(); g.moveTo(L, py); g.lineTo(W - R, py); g.stroke();
      g.fillText(Math.abs(y) >= 1000 || Number.isInteger(y) ? y.toFixed(0) : y.toFixed(2), 4 * devicePixelRatio, py + 4 * devicePixelRatio);
    }
    for (const s of this.series.values()) {
      g.strokeStyle = s.color; g.lineWidth = 1.6 * devicePixelRatio; g.beginPath();
      let first = true;
      for (const [x, y] of s.data) { if (x < x0) continue; const px = sx(x), py = sy(y); first ? g.moveTo(px, py) : g.lineTo(px, py); first = false; }
      g.stroke();
    }
    legend.innerHTML = [...this.series.entries()].map(([k, s]) => `<span><i style="background:${s.color}"></i>${esc(k)} <b>${s.data.length ? +s.data[s.data.length - 1][1].toFixed(3) : ''}</b></span>`).join('');
  },

  setStatus(s) {
    mon.open = !!s.open || s.state === 'reconnecting';
    mon.port = s.port;
    const box = this.box;
    const stateText = { open: `已连线 ${s.port} @ ${s.baud}`, closed: '未连线', reconnecting: '重新连线中…' }[s.state] || s.state;
    $('#mn-state', box).textContent = s.message && s.state !== 'open' ? s.message : stateText;
    $('#mn-dot', box).className = `dot ${s.state === 'open' ? 'ok' : s.state === 'reconnecting' ? 'warn' : ''}`;
    $('#mn-bytes', box).textContent = s.bytes_in ? fmtBytes(s.bytes_in) : '';
    $('#mn-conn', box).innerHTML = mon.open ? `${icon('stop', 'sm')}中断` : `${icon('play', 'sm')}连线`;
    $('#mn-conn', box).classList.toggle('btn-primary', !mon.open);
    $('#mn-ov', box).style.display = mon.open || this.term.buffer.active.length > 1 ? 'none' : '';
    document.dispatchEvent(new CustomEvent('cf:monitor', { detail: mon }));
    if (s.state === 'open' && s.message) this.term.write(`\r\n\x1b[32m— ${s.message} —\x1b[0m\r\n`);
    if (s.state === 'reconnecting') this.term.write(`\r\n\x1b[33m— ${s.message} —\x1b[0m\r\n`);
  },

  showCore(d) {
    const w = $('#mn-core', this.box);
    w.innerHTML = `<div class="crash" style="border-left-color:var(--warn)"><div class="row"><div class="tt grow">Core dump 报告</div>
      <button class="btn btn-ghost btn-sm" data-v>查看</button><button class="btn btn-ghost btn-sm" data-ai>${icon('sparkles', 'sm')}AI</button></div>
      <div class="muted small">${esc((d.text.match(/Crashed task[^\n]*/) || d.text.match(/EXCCAUSE[^\n]*/) || [''])[0])}</div></div>`;
    $('[data-v]', w).onclick = async () => {
      const { modal } = await import('../ui.js');
      modal({ title: 'Core dump 报告', size: 'wide', body: `<pre class="logview" style="max-height:70vh">${esc(d.text)}</pre>` });
    };
    $('[data-ai]', w).onclick = async () => {
      const { askAI } = await import('./ai.js');
      askAI({ kind: 'text', data: {} }, '这是我的 ESP32 崩溃后的 core dump 解析报告，请找出崩溃原因、出错的任务与程序位置，并告诉我怎么修：\n```\n' + d.text.slice(0, 60000) + '\n```');
    };
    toast('Core dump 已解析完成', 'warn', '板子崩溃了');
  },

  addCrash(c) {
    const w = $('#mn-crash', this.box);
    if (w.querySelector('.muted')) w.innerHTML = '';
    const frames = c.frames || [];
    const card = el(`<div class="crash"><div class="row"><div class="tt grow">${esc(c.title)}</div><button class="btn btn-ghost btn-sm" data-ai>${icon('sparkles', 'sm')}AI</button></div>
      <div class="muted small" style="margin:4px 0 8px">${new Date().toLocaleTimeString()} · ${c.addrs.length} 个位址</div>
      ${c.error ? `<div class="warn-t small">${esc(c.error)}</div>` : ''}
      ${frames.map((f, i) => `<div class="fr ${f.user ? 'user' : ''}" data-i="${i}"><span class="fn">${f.inlined ? '↳ ' : ''}${esc(f.func)}</span><span class="loc">${f.file ? esc(f.file.split('/').slice(-3).join('/')) + ':' + (f.line || '?') : esc(f.addr)}</span></div>`).join('')}</div>`);
    $$('[data-i]', card).forEach((n) => (n.onclick = () => { const f = frames[n.dataset.i]; if (f.file) api.open_file(f.file, f.line || 1); }));
    card.querySelector('[data-ai]').onclick = async () => {
      const buf = this.term.buffer.active; const lines = [];
      for (let i = Math.max(0, buf.length - 80); i < buf.length; i++) lines.push(buf.getLine(i)?.translateToString(true) || '');
      const { askAI } = await import('./ai.js');
      askAI({ kind: 'crash', data: { title: c.title, frames, log: lines } });
    };
    w.prepend(card);
    const first = frames.find((f) => f.user && f.file);
    toast(first ? `${first.func} @ ${first.file.split('/').pop()}:${first.line}` : c.title, 'err', '板子崩溃了');
  },
};
