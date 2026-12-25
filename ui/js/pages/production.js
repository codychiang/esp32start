import { api } from '../api.js';
import { on } from '../bus.js';
import { icon } from '../icons.js';
import { $, $$, esc, toast, confirmBox, fmtBytes } from '../ui.js';
import { state, refreshPorts } from '../state.js';
import { follow } from '../tasks.js';

export default {
  id: 'production',
  title: '量产烧录站',
  icon: 'layers',
  async mount(box) {
    this.box = box;
    this.sel = new Set();
    box.innerHTML = `<div class="page-head"><div><h1>量产烧录站</h1><p>同时接多块板子，一键全部烧录，并自动纪录每块板子的 MAC。</p></div>
      <div class="actions"><button class="btn" id="pr-refresh">${icon('refresh', 'sm')}重新侦测</button><button class="btn" id="pr-csv">${icon('file', 'sm')}打开纪录表</button></div></div>
      <div class="split"><div>
        <div class="card"><h3>${icon('package')}1. 选择固件</h3>
          <div class="row"><select class="input grow" id="pr-rel"></select><button class="btn" id="pr-pick">${icon('folder', 'sm')}其他 .bin</button></div>
          <div class="muted small" id="pr-relinfo" style="margin-top:6px"></div></div>
        <div class="card"><h3>${icon('usb')}2. 选择串口 <span class="grow"></span><button class="btn btn-sm btn-ghost" id="pr-all">全选 ESP 装置</button></h3><div class="prod-ports" id="pr-ports"></div></div>
        <div class="card"><h3>${icon('bolt')}3. 开始</h3>
          <div class="row wrap"><label class="check"><input type="checkbox" id="pr-erase">先擦除整片 Flash (清除 Wi-Fi 等旧资料)</label>
            <label class="small muted">速度</label><select class="input" id="pr-baud" style="width:110px"><option>460800</option><option selected>921600</option><option>1500000</option></select>
            <span class="grow"></span><button class="btn btn-primary btn-lg" id="pr-go">${icon('bolt')}全部烧录</button></div></div>
      </div><div>
        <div class="card"><h3>${icon('chart')}今日统计</h3><div class="grid c2"><div class="stat"><div class="ic ok">${icon('check', 'lg')}</div><div><div class="lbl">成功</div><div class="val" id="pr-ok">0</div></div></div>
          <div class="stat"><div class="ic err">${icon('error', 'lg')}</div><div><div class="lbl">本次失败</div><div class="val" id="pr-fail">0</div></div></div></div></div>
        <div class="card"><h3>${icon('history')}最近纪录</h3><div id="pr-log" style="max-height:420px;overflow:auto"></div></div>
      </div></div>`;
    $('#pr-refresh', box).onclick = async () => { await refreshPorts(); this.renderPorts(); };
    $('#pr-all', box).onclick = () => { state.ports.filter((p) => p.is_esp).forEach((p) => this.sel.add(p.port)); this.renderPorts(); };
    $('#pr-pick', box).onclick = async () => { const r = await api.pick_file('bin'); if (r.file) { this.custom = r.file; this.renderReleases(); } };
    $('#pr-csv', box).onclick = async () => { const r = await api.prod_records(); api.reveal(r.file); };
    $('#pr-go', box).onclick = () => this.go();
    on('prod.port', (p) => this.updatePort(p));
  },
  async show() { await refreshPorts(); this.renderPorts(); this.renderReleases(); this.renderLog(); },

  async renderReleases() {
    const sel = $('#pr-rel', this.box);
    const opts = [];
    for (const p of state.projects) {
      const rs = await api.release_list(p.name);
      for (const r of (Array.isArray(rs) ? rs : [])) opts.push({ path: `${r.folder}\\${r.merged_bin}`, label: `${r.project} v${r.version} · ${r.target} · ${r.built}`, r });
    }
    if (this.custom) opts.unshift({ path: this.custom, label: `自订：${this.custom.split(/[\\/]/).pop()}` });
    this.opts = opts;
    sel.innerHTML = opts.length ? opts.map((o, i) => `<option value="${i}">${esc(o.label)}</option>`).join('') : '<option value="">(还没有发布的固件 — 请到「项目 → 发布固件」产生，或选其他 .bin)</option>';
    const info = () => { const o = opts[sel.value]; $('#pr-relinfo', this.box).innerHTML = o?.r ? `合并固件 ${fmtBytes(o.r.merged_size)} · SHA256 <span class="mono">${esc(o.r.merged_sha256.slice(0, 16))}…</span> · 写入 0x0` : o ? '自订 .bin，会写入位址 0x0 (请确认是合并固件)' : ''; };
    sel.onchange = info; info();
  },

  renderPorts() {
    const w = $('#pr-ports', this.box);
    if (!state.ports.length) { w.innerHTML = '<div class="muted small">没有侦测到串口，接上板子后按「重新侦测」。可以用 USB Hub 同时接多块。</div>'; return; }
    w.innerHTML = state.ports.map((p) => `<label class="prod-port ${this.sel.has(p.port) ? 'on' : ''}" data-p="${esc(p.port)}"><input type="checkbox" ${this.sel.has(p.port) ? 'checked' : ''}>
      <div class="grow"><b>${esc(p.port)}</b> <span class="muted small">${esc(p.chip || p.description)}</span>
      <div class="progress" style="margin-top:6px"><i style="width:0"></i></div><div class="small muted" data-s>待命</div></div></label>`).join('');
    $$('[data-p]', w).forEach((n) => (n.querySelector('input').onchange = (e) => { e.target.checked ? this.sel.add(n.dataset.p) : this.sel.delete(n.dataset.p); n.classList.toggle('on', e.target.checked); }));
  },

  updatePort(p) {
    const n = $(`[data-p="${CSS.escape(p.port)}"]`, this.box);
    if (!n) return;
    n.querySelector('.progress i').style.width = `${p.pct || 0}%`;
    const txt = { waiting: '等待中…', flashing: `烧录中 ${Math.round(p.pct || 0)}%`, ok: '✔ 完成', fail: `✖ ${p.error || '失败'}` }[p.status] || p.status;
    n.querySelector('[data-s]').innerHTML = `${esc(txt)}${p.mac ? ` · MAC <span class="mono">${esc(p.mac)}</span>` : ''}`;
    n.querySelector('[data-s]').className = `small ${p.status === 'ok' ? 'ok-t' : p.status === 'fail' ? 'err-t' : 'muted'}`;
  },

  async go() {
    const o = this.opts?.[$('#pr-rel', this.box).value];
    if (!o) return toast('请先选择固件', 'warn');
    const ports = [...this.sel];
    if (!ports.length) return toast('请勾选要烧录的串口', 'warn');
    if (!(await confirmBox('开始量产烧录', `把 <b>${esc(o.label)}</b> 烧录到 ${ports.length} 块板子：${esc(ports.join('、'))}${$('#pr-erase', this.box).checked ? '<br>会先擦除整片 Flash。' : ''}`, { okText: '开始' }))) return;
    const r = await api.prod_start(ports, o.path, $('#pr-erase', this.box).checked, Number($('#pr-baud', this.box).value));
    const end = await follow(r, {});
    this.renderLog();
    toast(end.status === 'ok' ? `${ports.length} 块全部完成` : end.error || '部分失败', end.status === 'ok' ? 'ok' : 'warn');
  },

  async renderLog() {
    const r = await api.prod_records();
    $('#pr-ok', this.box).textContent = r.today_ok;
    $('#pr-fail', this.box).textContent = r.counter.fail;
    $('#pr-log', this.box).innerHTML = r.rows.length ? `<table class="tbl small"><tr><th>时间</th><th>串口</th><th>MAC</th><th>结果</th></tr>${r.rows.slice(0, 100).map((x) => `<tr><td class="muted">${esc(x[0].slice(11))}</td><td>${esc(x[1])}</td><td class="mono">${esc(x[2] || '—')}</td><td class="${x[6] === '成功' ? 'ok-t' : 'err-t'}">${esc(x[6])}</td></tr>`).join('')}</table>` : '<div class="muted small">今天还没有纪录</div>';
  },
};
