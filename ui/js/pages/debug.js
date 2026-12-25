import { api } from '../api.js';
import { on } from '../bus.js';
import { icon, emptyArt } from '../icons.js';
import { $, $$, esc, toast } from '../ui.js';
import { appendLog } from '../tasks.js';
import { state, board } from '../state.js';

export default {
  id: 'debug',
  title: 'JTAG 除错',
  icon: 'bug',
  full: true,
  async mount(box) {
    this.box = box;
    this.file = null; this.curLine = null; this.bps = new Set(); this.dbgState = 'idle';
    box.innerHTML = `<div class="dbg">
      <div class="dbg-toolbar">
        <select class="input" id="dg-iface" style="width:300px"></select>
        <label class="check small"><input type="checkbox" id="dg-main" checked>停在 app_main</label>
        <label class="check small" title="关闭 FreeRTOS 任务感知与 flash 软件断点、降低 JTAG 速度。连线常断、单步卡住时打开。"><input type="checkbox" id="dg-safe">稳定模式</label>
        <button class="btn btn-primary" id="dg-start">${icon('play', 'sm')}开始除错</button>
        <span class="tb-sep"></span>
        <button class="btn btn-sm" data-c="continue" title="继续 (F8)">${icon('play', 'sm')}继续</button>
        <button class="btn btn-sm" data-c="pause" title="暂停">${icon('pause', 'sm')}</button>
        <button class="btn btn-sm" data-c="next" title="单步跳过 (F10)">${icon('step', 'sm')}跳过</button>
        <button class="btn btn-sm" data-c="step" title="单步进入 (F11)">${icon('stepin', 'sm')}进入</button>
        <button class="btn btn-sm" data-c="finish" title="跳出 (Shift+F11)">${icon('stepout', 'sm')}跳出</button>
        <button class="btn btn-sm" data-c="reset" title="重置并暂停">${icon('reset', 'sm')}</button>
        <span class="grow"></span><span class="dot" id="dg-dot"></span><b id="dg-state">未启动</b>
      </div>
      <div class="src" id="dg-src"><div class="empty" style="margin-top:8vh">${emptyArt('bug')}<h4>JTAG 断点除错</h4>
        <p class="small">ESP32-S3 / C3 / C6 只要一条 USB 线就能用内置 USB-JTAG。<br>建议先在「项目 → 常用设置」把编译最佳化改为 <b>Debug (-Og)</b> 并重新烧录。</p></div></div>
      <div class="dbg-side">
        <div id="dg-note" class="small"></div>
        <h5>源文件</h5><select class="input" id="dg-files" style="width:100%"></select>
        <h5>调用堆栈</h5><div id="dg-stack" class="muted small">—</div>
        <h5>局部变数</h5><div id="dg-locals" class="kv"><span class="muted">—</span></div>
        <h5>监看运算式 <span class="muted small" style="font-weight:400">每次停下自动更新</span></h5>
        <div class="row"><input class="input grow mono" id="dg-wexpr" placeholder="例如 g_count、cfg.rate"><button class="btn btn-sm" id="dg-wadd" title="加入监看">${icon('plus', 'sm')}</button></div>
        <div id="dg-watches" class="small" style="margin-top:6px"></div>
        <h5>资料断点 <span class="muted small" style="font-weight:400">谁改了这个变数？(最多 2 个)</span></h5>
        <div id="dg-wps" class="small muted">在监看运算式旁按 ${icon('target', 'sm')} 设定</div>
        <h5>求值</h5><div class="row"><input class="input grow mono" id="dg-expr" placeholder="例如 count * 2"><button class="btn btn-sm" id="dg-eval">=</button></div><div id="dg-evalr" class="mono small" style="margin-top:6px"></div>
        <h5>断点</h5><div id="dg-bps" class="small muted">点源码左侧的空白处设定断点</div>
      </div>
      <div class="dbg-log"><div class="logview" id="dg-log"></div></div></div>`;

    $('#dg-start', box).onclick = () => this.toggle();
    $$('[data-c]', box).forEach((b) => (b.onclick = () => this.control(b.dataset.c)));
    $('#dg-files', box).onchange = (e) => this.openFile(e.target.value);
    const ev = async () => { const r = await api.jtag_eval($('#dg-expr', box).value); $('#dg-evalr', box).innerHTML = r.ok ? `<span class="ok-t">${esc(r.value)}</span>` : `<span class="err-t">${esc(r.error)}</span>`; };
    $('#dg-eval', box).onclick = ev;
    $('#dg-expr', box).onkeydown = (e) => { if (e.key === 'Enter') ev(); };
    box.tabIndex = -1;
    document.addEventListener('keydown', (e) => {
      if (!box.classList.contains('on') || this.dbgState === 'idle') return;
      const k = { F8: 'continue', F10: 'next', F11: e.shiftKey ? 'finish' : 'step' }[e.key];
      if (k) { e.preventDefault(); this.control(k); }
    });

    on('jtag.log', (d) => appendLog($('#dg-log', box), { line: `[${d.src}] ${d.line}`, level: d.src === 'gdb' ? 'info' : 'out' }));
    on('jtag.state', (s) => this.setState(s));
    on('jtag.stack', (fr) => this.renderStack(fr));
    on('jtag.locals', (vs) => this.renderLocals(vs));
    on('jtag.source', (s) => { this.curLine = s.line; if (s.text != null) this.renderSource(s.file, s.text); else this.markLine(); });
    on('jtag.breakpoints', (bps) => this.renderBps(bps));
    on('jtag.watchpoints', (wps) => this.renderWps(wps));
    this.watches = JSON.parse(localStorage.getItem('cf.watches') || '[]');
    const addW = () => { const v = $('#dg-wexpr', box).value.trim(); if (!v || this.watches.includes(v)) return; this.watches.push(v); $('#dg-wexpr', box).value = ''; this.saveWatches(); this.refreshWatches(); };
    $('#dg-wadd', box).onclick = addW;
    $('#dg-wexpr', box).onkeydown = (e) => { if (e.key === 'Enter') addW(); };
    this.renderWatches({});
    const st = await api.jtag_status();
    $('#dg-iface', box).innerHTML = Object.entries(st.interfaces).map(([k, v]) => `<option value="${k}" ${k === (board().jtag || 'builtin') ? 'selected' : ''}>${esc(v)}</option>`).join('');
    this.notes = st.notes || {};
    $('#dg-safe', box).checked = localStorage.getItem('cf.jtagSafe') === '1';
    $('#dg-safe', box).onchange = (e) => localStorage.setItem('cf.jtagSafe', e.target.checked ? '1' : '0');
    $('#dg-iface', box).onchange = () => this.renderNote();
    this.renderNote();
    this.setState({ state: st.state });
  },
  async show(params = {}) {
    const p = state.activeProject;
    if (!p) return;
    if (params.iface && $('#dg-iface', this.box)) {
      $('#dg-iface', this.box).value = params.iface; this.renderNote();
      if (params.autostart && this.dbgState === 'idle') setTimeout(() => this.toggle(), 50);
    }
    const files = await api.jtag_sources(p);
    const sel = $('#dg-files', this.box);
    sel.innerHTML = (files || []).map((f) => `<option value="${esc(f)}">${esc(f.split('/').slice(-2).join('/'))}</option>`).join('');
    if (!this.file && files?.length) { const main = files.find((f) => /main\.(c|cpp)$/.test(f)) || files[0]; sel.value = main; this.openFile(main); }
  },

  saveWatches() { localStorage.setItem('cf.watches', JSON.stringify(this.watches)); },
  async refreshWatches() {
    if (this.dbgState !== 'stopped') return this.renderWatches({});
    const vals = {};
    for (const w of this.watches) vals[w] = await api.jtag_eval(w);
    this.renderWatches(vals);
  },
  renderWatches(vals) {
    const el = $('#dg-watches', this.box);
    if (!el) return;
    el.innerHTML = this.watches.length ? this.watches.map((w, i) => {
      const r = vals[w];
      const v = !r ? '<span class="muted">—</span>' : r.ok ? `<span class="ok-t">${esc(r.value)}</span>` : `<span class="err-t">${esc(r.error || '?')}</span>`;
      const changed = r && r.ok && this.lastVals && this.lastVals[w] !== undefined && this.lastVals[w] !== r.value;
      return `<div class="row" style="gap:6px;padding:3px 0"><span class="mono grow" style="min-width:0;overflow:hidden;text-overflow:ellipsis" title="${esc(w)}">${esc(w)}</span>
        <span class="mono" style="${changed ? 'background:var(--warn-soft);border-radius:4px;padding:0 4px' : ''}">${v}</span>
        <button class="btn btn-ghost btn-icon btn-sm" data-wp="${i}" title="设为资料断点 (被写入时停下)">${icon('target', 'sm')}</button>
        <button class="btn btn-ghost btn-icon btn-sm" data-wd="${i}" title="移除">${icon('x', 'sm')}</button></div>`;
    }).join('') : '<span class="muted">加入变数后，每次断点或单步都会显示最新值，有变化的会标黄色。</span>';
    if (Object.keys(vals).length) this.lastVals = Object.fromEntries(Object.entries(vals).filter(([, r]) => r.ok).map(([k, r]) => [k, r.value]));
    $$('[data-wd]', el).forEach((b) => (b.onclick = () => { this.watches.splice(+b.dataset.wd, 1); this.saveWatches(); this.renderWatches(vals); }));
    $$('[data-wp]', el).forEach((b) => (b.onclick = async () => {
      const r = await api.jtag_watch_add(this.watches[+b.dataset.wp], 'write');
      if (r.ok === false) toast(r.error, 'warn', '无法设定资料断点'); else toast('程序继续执行后，变数被写入时会自动停下', 'ok', '已设定资料断点');
    }));
  },
  renderWps(wps) {
    const el = $('#dg-wps', this.box);
    if (!el) return;
    el.classList.toggle('muted', !wps.length);
    el.innerHTML = wps.length ? wps.map((w) => `<div class="row" style="gap:6px;padding:3px 0">${icon('target', 'sm')}<span class="mono grow">${esc(w.expr)}</span><span class="muted">${{ write: '写入', read: '读取', access: '存取' }[w.mode]}</span>
      <button class="btn btn-ghost btn-icon btn-sm" data-wpd="${esc(w.number)}">${icon('x', 'sm')}</button></div>`).join('') : `在监看运算式旁按 ${icon('target', 'sm')} 设定`;
    $$('[data-wpd]', el).forEach((b) => (b.onclick = () => api.jtag_watch_delete(b.dataset.wpd)));
  },

  renderNote() {
    const el = $('#dg-note', this.box);
    if (!el) return;
    const ns = (this.notes || {})[$('#dg-iface', this.box).value] || [];
    el.innerHTML = ns.length ? '<h5>接线与注意</h5>' + ns.map((n) => `<div class="hint ${/eFuse/.test(n) ? 'warn' : 'info'}" style="margin-top:6px">${esc(n)}</div>`).join('') : '';
  },

  async toggle() {
    if (this.dbgState !== 'idle') { await api.jtag_stop(); return; }
    const p = state.activeProject;
    if (!p) return toast('请先选择项目', 'warn');
    $('#dg-log', this.box).innerHTML = '';
    $('#dg-start', this.box).disabled = true;
    const r = await api.jtag_start(p, $('#dg-iface', this.box).value, $('#dg-main', this.box).checked, $('#dg-safe', this.box).checked);
    $('#dg-start', this.box).disabled = false;
    if (r.ok === false) toast(r.error, 'err', '无法启动除错', 9000);
    else if (r.note) toast(r.note, 'ok');
  },

  async control(c) {
    if (this.dbgState === 'idle') return;
    const r = await api.jtag_control(c);
    if (r.ok === false) toast(r.error || '指令失败', 'warn');
  },

  setState(s) {
    this.dbgState = s.state;
    const text = { idle: '未启动', starting: '启动中…', running: '执行中', stopped: `已暂停${s.reason ? ` (${{ 'breakpoint-hit': '断点', 'end-stepping-range': '单步', 'function-finished': '跳出', 'signal-received': '中断', reset: '重置', 'watchpoint-trigger': '资料断点', 'read-watchpoint-trigger': '资料断点 (读)', 'access-watchpoint-trigger': '资料断点' }[s.reason] || s.reason})` : ''}` }[s.state] || s.state;
    $('#dg-state', this.box).textContent = text;
    $('#dg-dot', this.box).className = `dot ${s.state === 'running' ? 'run' : s.state === 'stopped' ? 'warn' : s.state === 'starting' ? 'run' : ''}`;
    $('#dg-start', this.box).innerHTML = s.state === 'idle' ? `${icon('play', 'sm')}开始除错` : `${icon('stop', 'sm')}停止除错`;
    $('#dg-start', this.box).classList.toggle('btn-primary', s.state === 'idle');
    $$('[data-c]', this.box).forEach((b) => (b.disabled = s.state === 'idle' || s.state === 'starting' || (s.state === 'running' && b.dataset.c !== 'pause' && b.dataset.c !== 'reset')));
    if (s.state !== 'stopped') { this.curLine = null; this.markLine(); }
    if (s.frame && s.frame.file && s.frame.file !== this.file) this.openFile(s.frame.file);
    if (s.state === 'stopped') setTimeout(() => this.refreshWatches(), 150);
    if (s.watch && s.watch.expr) toast(s.watch.old != null ? `${s.watch.old} → ${s.watch.new}` : (s.watch.value ?? ''), 'warn', `资料断点：${s.watch.expr}`, 8000);
    if (s.state === 'idle') this.renderWps([]);
  },

  async openFile(f) {
    const r = await api.jtag_read_source(f);
    if (r.text == null) { $('#dg-src', this.box).innerHTML = `<div class="empty">无法显示 ${esc(f)}</div>`; return; }
    this.renderSource(f, r.text);
  },

  renderSource(file, text) {
    this.file = file;
    const src = $('#dg-src', this.box);
    const lines = text.split('\n');
    src.innerHTML = lines.map((l, i) => `<div class="ln ${this.bps.has(`${file}:${i + 1}`) ? 'bp' : ''}" data-l="${i + 1}"><span class="g"></span><span class="n">${i + 1}</span><span>${esc(l) || ' '}</span></div>`).join('');
    src.onclick = async (e) => {
      const g = e.target.closest('.g'); if (!g) return;
      const ln = Number(g.parentElement.dataset.l);
      const r = await api.jtag_toggle_bp(file, ln);
      if (r.ok === false) return toast(r.error || '无法设定断点', 'warn');
      this.renderBps(r.breakpoints);
    };
    this.markLine();
    const sel = $('#dg-files', this.box);
    if ([...sel.options].some((o) => o.value === file)) sel.value = file;
  },

  markLine() {
    const src = $('#dg-src', this.box);
    $$('.ln.cur', src).forEach((n) => n.classList.remove('cur'));
    if (this.curLine) {
      const n = src.querySelector(`[data-l="${this.curLine}"]`);
      if (n) { n.classList.add('cur'); n.scrollIntoView({ block: 'center' }); }
    }
  },

  renderBps(bps) {
    this.bps = new Set((bps || []).map((b) => `${b.file}:${b.line}`));
    $$('#dg-src .ln', this.box).forEach((n) => n.classList.toggle('bp', this.bps.has(`${this.file}:${n.dataset.l}`)));
    $('#dg-bps', this.box).innerHTML = bps?.length ? bps.map((b) => `<div class="frame-i" data-f="${esc(b.file)}" data-l="${b.line}">● ${esc(b.file.split('/').pop())}:${b.line}</div>`).join('') : '点源码左侧的空白处设定断点';
    $$('#dg-bps [data-f]', this.box).forEach((n) => (n.onclick = async () => { await this.openFile(n.dataset.f); this.curLine = null; const el_ = $(`#dg-src [data-l="${n.dataset.l}"]`, this.box); el_?.scrollIntoView({ block: 'center' }); }));
  },

  renderStack(frames) {
    const w = $('#dg-stack', this.box);
    w.className = '';
    w.innerHTML = frames.map((f, i) => `<div class="frame-i ${i === 0 ? 'on' : ''}" data-i="${i}"><b>${esc(f.func)}</b> <span class="muted">${f.file ? esc(f.file.split('/').pop()) + ':' + f.line : esc(f.addr || '')}</span></div>`).join('') || '<span class="muted small">—</span>';
    $$('[data-i]', w).forEach((n) => (n.onclick = async () => {
      $$('.frame-i', w).forEach((x) => x.classList.toggle('on', x === n));
      const f = frames[n.dataset.i];
      const r = await api.jtag_select_frame(f.level);
      this.renderLocals(r.locals || []);
      if (f.file) { await this.openFile(f.file); this.curLine = f.line; this.markLine(); }
    }));
  },

  renderLocals(vs) {
    $('#dg-locals', this.box).innerHTML = vs.length ? vs.map((v) => `<span class="k">${esc(v.name)}</span><span class="v" title="${esc(v.type || '')}">${esc(v.value)}</span>`).join('') : '<span class="muted">没有局部变数</span>';
  },
};
