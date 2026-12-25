import { api } from '../api.js';
import { on } from '../bus.js';
import { icon } from '../icons.js';
import { $, $$, esc, toast, confirmBox, fmtBytes, fmtTime } from '../ui.js';
import { follow } from '../tasks.js';
import { board } from '../state.js';

export default {
  id: 'toolbox',
  title: '芯片工具箱',
  icon: 'chip',
  async mount(box) {
    this.box = box;
    box.innerHTML = `<div class="page-head"><div><h1>芯片工具箱</h1><p>读取芯片资讯、擦除、备份 / 还原整片 Flash、烧录现成固件 (esptool)。</p></div></div>
      <div class="split"><div>
        <div class="card"><h3>${icon('chip')}芯片资讯<span class="grow"></span><button class="btn btn-sm btn-primary" id="tb-read">${icon('search', 'sm')}读取</button></h3>
          <div id="tb-info" class="muted small">按「读取」侦测接在 <b id="tb-port"></b> 的芯片型号、MAC、Flash 与 PSRAM 大小。</div></div>
        <div class="card"><h3>${icon('download')}烧录 .bin 档</h3><p class="sub">例如别人提供的整合固件 (merged .bin 写到 0x0)，或单独的 app (通常写到 0x10000)。</p>
          <div class="row"><input class="input grow mono" id="tb-file" placeholder="选择 .bin 档" readonly><button class="btn" id="tb-pick">${icon('folder', 'sm')}选择</button></div>
          <div class="row" style="margin-top:10px"><label class="small muted">位址</label><input class="input mono" id="tb-off" value="0x0" style="width:120px">
            <label class="check small"><input type="checkbox" id="tb-erase">先擦除整片</label><span class="grow"></span><button class="btn btn-primary" id="tb-write">${icon('bolt', 'sm')}烧录</button></div></div>
        <div class="card"><h3>${icon('shield')}备份与擦除</h3>
          <div class="btn-row"><button class="btn" id="tb-backup">${icon('download', 'sm')}备份整片 Flash</button><button class="btn btn-danger" id="tb-erase-all">${icon('trash', 'sm')}擦除整片 Flash</button></div>
          <div class="list" id="tb-backups" style="margin-top:10px"></div></div>
        <div class="card"><h3>${icon('bug')}Core dump</h3><p class="sub">项目启用「Core dump 存到 Flash」后，板子崩溃的完整现场会保存在 Flash。在这里读出并解析 (需要与板上程序相同的 ELF)。</p>
          <button class="btn" id="tb-core">${icon('download', 'sm')}从 Flash 读取并解析</button></div>
        <div class="card" id="tb-task" style="display:none"><h3 id="tb-ttitle"></h3><div class="progress" id="tb-prog"><i></i></div><div class="muted small" id="tb-text" style="margin:6px 0"></div><div id="tb-hints"></div><div class="logview" id="tb-log" style="height:220px"></div></div>
      </div>
      <div><div class="card"><h3>${icon('info')}看懂模组型号</h3><table class="tbl small"><tr><th>型号后缀</th><th>Flash</th><th>PSRAM</th></tr>
        <tr><td><code>N8</code></td><td>8 MB</td><td>无</td></tr><tr><td><code>N16</code></td><td>16 MB</td><td>无</td></tr>
        <tr><td><code>N8R2</code></td><td>8 MB</td><td>2 MB Quad</td></tr><tr><td><code>N8R8</code></td><td>8 MB</td><td>8 MB Octal</td></tr><tr><td><code>N16R8</code></td><td>16 MB</td><td>8 MB Octal</td></tr></table>
        <p class="small muted">AI 语音 (ESP-SR) 建议 ESP32-S3 <b>N16R8</b>：16 MB Flash 放模型，8 MB PSRAM 放音频缓冲。</p></div>
        <div class="card"><h3>${icon('alert')}无法连线？</h3><p class="small" style="color:var(--text-2)">按住板子的 <b>BOOT</b> 键，按一下 <b>RST/EN</b>，放开 BOOT，再执行操作。ESP32-S3 请接标示 USB (非 UART) 的那个口试试。</p></div></div></div>`;
    on('toolbox.chip', (i) => this.renderInfo(i));
    $('#tb-read', box).onclick = () => this.task(api.toolbox_chip(board().port));
    $('#tb-pick', box).onclick = async () => { const r = await api.pick_file('bin'); if (r.file) $('#tb-file', box).value = r.file; };
    $('#tb-write', box).onclick = async () => {
      const f = $('#tb-file', box).value; if (!f) return toast('请先选择 .bin 档', 'warn');
      if (!(await confirmBox('烧录固件', `把 <code>${esc(f.split(/[\\/]/).pop())}</code> 写入 ${esc($('#tb-off', box).value)}？`, { okText: '烧录' }))) return;
      this.task(api.toolbox_write(board().port, f, $('#tb-off', box).value, $('#tb-erase', box).checked));
    };
    $('#tb-backup', box).onclick = async () => { await this.task(api.toolbox_backup(board().port)); this.loadBackups(); };
    $('#tb-erase-all', box).onclick = async () => {
      if (await confirmBox('擦除整片 Flash', '板子上的程序、Wi-Fi 设定 (NVS) 等资料都会被清除，无法复原。建议先备份。', { danger: true, okText: '擦除' })) this.task(api.toolbox_erase(board().port));
    };
    $('#tb-core', box).onclick = async () => {
      const { state: st } = await import('../state.js');
      if (!st.activeProject) return toast('请先选择项目', 'warn');
      const r = await this.task(api.coredump_flash(st.activeProject));
      if (r && r.status === 'ok') { const lst = await api.coredump_list(); if (lst[0]?.report) { const t = await api.coredump_report(lst[0].report); const { modal } = await import('../ui.js'); modal({ title: 'Core dump 报告', size: 'wide', body: `<pre class="logview" style="max-height:70vh">${esc(t.text)}</pre>` }); } }
    };
    this.loadBackups();
  },
  show() { $('#tb-port', this.box).textContent = board().port || '(未选择)'; },

  async task(p) {
    if (!board().port) return toast('请先在顶部选择串口', 'warn');
    const start = await p;
    if (start.ok === false && !start.task) return toast(start.error, 'err');
    const b = this.box;
    $('#tb-task', b).style.display = ''; $('#tb-ttitle', b).textContent = start.task.title;
    return follow(start, { log: $('#tb-log', b), progress: $('#tb-prog', b), text: $('#tb-text', b), hints: $('#tb-hints', b) });
  },

  renderInfo(i) {
    const rows = [['芯片', i.chip], ['特性', i.features], ['晶振', i.crystal], ['MAC', i.mac], ['Flash', i.flash_size || i.embedded_flash], ['PSRAM', i.psram], ['Flash 厂商/型号', i.manufacturer ? `${i.manufacturer} / ${i.flash_id}` : null], ['USB 模式', i.usb_mode]];
    $('#tb-info', this.box).className = '';
    $('#tb-info', this.box).innerHTML = `<table class="tbl small">${rows.filter((r) => r[1]).map(([k, v]) => `<tr><td class="muted" style="width:130px">${k}</td><td class="mono">${esc(v)}</td></tr>`).join('')}</table>`;
  },

  async loadBackups() {
    const list = await api.toolbox_backups();
    const w = $('#tb-backups', this.box);
    w.innerHTML = list.map((f) => `<div class="item"><div class="grow"><b class="small">${esc(f.name)}</b><div class="muted small">${fmtBytes(f.size)} · ${fmtTime(f.mtime)}</div></div>
      <button class="btn btn-sm" data-restore="${esc(f.path)}">还原</button><button class="btn btn-sm btn-ghost" data-show="${esc(f.path)}">${icon('folder', 'sm')}</button></div>`).join('');
    $$('[data-restore]', w).forEach((b) => (b.onclick = async () => {
      if (await confirmBox('还原备份', '把整片 Flash 还原为这个备份？', { okText: '还原', danger: true })) this.task(api.toolbox_write(board().port, b.dataset.restore, '0x0', false));
    }));
    $$('[data-show]', w).forEach((b) => (b.onclick = () => api.reveal(b.dataset.show)));
  },
};
