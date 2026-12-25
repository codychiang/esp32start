import { api, must } from '../api.js';
import { icon } from '../icons.js';
import { $, $$, esc, el, toast, statusIcon, fmtBytes } from '../ui.js';
import { follow, setProgress } from '../tasks.js';
import { go } from '../router.js';
import { refreshIdf, refreshPorts, refreshProjects, refreshBoards, state } from '../state.js';

const DESC = {
  syscheck: '先确认电脑满足 ESP-IDF 的需求：Windows 版本、磁盘空间、路径、长路径支持与网络。',
  select: '选择 ESP-IDF 版本、要开发的芯片与下载来源。',
  download: 'ESP-IDF 原始码约 1.4 GB (含全部子模块)。支持断点续传，中断后再按一次会从断点继续。',
  tools: '安装编译器 (GCC)、CMake、Ninja、OpenOCD、GDB 等工具，放在 ChipForge 资料夹的 .espressif 下。',
  pyenv: '建立 ESP-IDF 专用的 Python 虚拟环境并安装所需套件 (与 ChipForge 自己的环境分开)。',
  drivers: '接上开发板，确认 Windows 有认到串口。',
  verify: '建立 hello_world 示例并完整编译一次，确认整套环境可以正常运作。',
  done: '',
};

export default {
  id: 'wizard',
  title: '安装精灵',
  icon: 'wand',
  async mount(box) {
    this.box = box;
    box.innerHTML = `
      <div class="page-head"><div><h1>ESP-IDF 安装精灵</h1><p>一步一步完成 ESP32 开发环境，全部装在 ChipForge 资料夹内。</p></div>
      <div class="actions"><button class="btn btn-ghost btn-sm" id="wz-reset">${icon('reset', 'sm')}重新开始</button></div></div>
      <div class="wiz"><div class="steps" id="wz-steps"></div><div id="wz-body"></div></div>`;
    $('#wz-reset', box).onclick = async () => { await api.wizard_reset(); this.cur = 'syscheck'; this.refresh(); };
    this.cur = null;
  },
  async show() { await this.refresh(); },

  async refresh() {
    this.st = await api.wizard_state();
    if (!this.cur) this.cur = this.st.steps.find((s) => this.st.status[s.id] !== 'done')?.id || 'done';
    this.renderSteps();
    this.renderBody();
  },

  renderSteps() {
    const wrap = $('#wz-steps', this.box);
    wrap.innerHTML = this.st.steps.map((s, i) => {
      const st = this.st.status[s.id] || '';
      return `<div class="s ${s.id === this.cur ? 'on' : ''} ${st}" data-s="${s.id}"><span class="n">${st === 'done' ? icon('check', 'sm') : st === 'failed' ? '!' : i + 1}</span><span>${s.title}</span></div>`;
    }).join('');
    $$('.s', wrap).forEach((n) => (n.onclick = () => { this.cur = n.dataset.s; this.renderSteps(); this.renderBody(); }));
  },

  next() {
    const ids = this.st.steps.map((s) => s.id);
    this.cur = ids[Math.min(ids.indexOf(this.cur) + 1, ids.length - 1)];
    this.refresh();
  },

  renderBody() {
    const body = $('#wz-body', this.box);
    const step = this.st.steps.find((s) => s.id === this.cur);
    const idx = this.st.steps.indexOf(step) + 1;
    body.innerHTML = `<div class="card"><div class="row"><span class="badge acc">步骤 ${idx} / ${this.st.steps.length}</span></div>
      <h3 style="font-size:19px;margin-top:10px">${step.title}</h3><p class="sub">${DESC[step.id]}</p><div id="wz-c"></div></div>`;
    const c = $('#wz-c', body);
    const fn = { syscheck: this.stepCheck, select: this.stepSelect, download: this.stepTask, tools: this.stepTask, pyenv: this.stepTask, drivers: this.stepDrivers, verify: this.stepTask, done: this.stepDone }[step.id];
    fn.call(this, c, step.id);
  },

  // ---------------------------------------------------------- 1
  async stepCheck(c) {
    c.innerHTML = `<div id="ck-list">${'<div class="skel" style="height:42px;margin:8px 0"></div>'.repeat(5)}</div>
      <div class="btn-row" style="margin-top:16px"><button class="btn" id="ck-re">${icon('refresh', 'sm')}重新检查</button><span class="grow"></span><button class="btn btn-primary" id="ck-next" disabled>下一步 ${icon('arrow', 'sm')}</button></div>`;
    const run = async () => {
      const list = await api.wizard_checks();
      const errors = list.filter((x) => x.status === 'error').length;
      $('#ck-list', c).innerHTML = list.map((x) => `<div class="check-row">${statusIcon(x.status)}<div class="grow"><b>${esc(x.title)}</b><div class="muted small">${esc(x.detail)}</div></div>
        ${x.fix ? (x.fix.type === 'link' ? `<button class="btn btn-sm" data-url="${esc(x.fix.url)}">${esc(x.fix.label)}</button>` : `<button class="btn btn-sm" data-act="${esc(x.fix.action)}">${esc(x.fix.label)}</button>`) : ''}</div>`).join('');
      const net = list.find((x) => x.id === 'network');
      if (net && net.best_mirror) this.bestMirror = net.best_mirror;
      $$('[data-url]', c).forEach((b) => (b.onclick = () => api.open_url(b.dataset.url)));
      $$('[data-act]', c).forEach((b) => (b.onclick = async () => {
        if (b.dataset.act === 'enable_longpaths') { const r = await api.enable_longpaths(); toast(r.ok ? '已启用长路径支持' : '没有完成 (可能取消了系统管理员授权)', r.ok ? 'ok' : 'warn'); run(); }
      }));
      $('#ck-next', c).disabled = errors > 0;
      if (!errors) await api.wizard_mark('syscheck', 'done');
      this.st = await api.wizard_state(); this.renderSteps();
    };
    $('#ck-re', c).onclick = run;
    $('#ck-next', c).onclick = () => this.next();
    run();
  },

  // ---------------------------------------------------------- 2
  async stepSelect(c) {
    c.innerHTML = '<div class="skel" style="height:200px"></div>';
    const v = await api.wizard_versions();
    const st = this.st;
    let version = st.status.select === 'done' ? st.version : v.recommended;
    let targets = [...st.targets];
    let mirror = st.status.select === 'done' ? st.mirror : (this.bestMirror || st.mirror);
    let method = st.method;
    c.innerHTML = `
      <div class="field"><label>ESP-IDF 版本</label><div class="chips" id="sel-v">
        ${v.versions.map((x) => `<div class="chip ${x === version ? 'on' : ''}" data-v="${x}"><b>${x}</b><small>${x === v.recommended ? '⭐ 推荐 (组件相容性最好)' : x === v.latest ? '最新版' : st.installed.includes(x) ? '已安装' : '稳定版'}</small></div>`).join('')}
      </div><div class="help">AI 语音组件 (ESP-SR、ESP-ADF) 对 5.x 支持最成熟，建议选择推荐版本。之后可在「更新环境」安装其他版本并随时切换。${v.online ? '' : ' (离线：显示内建版本清单)'}</div></div>
      <div class="field"><label>要开发的芯片 (可多选)</label><div class="chips" id="sel-t">
        ${Object.entries(st.all_targets).map(([k, t]) => `<div class="chip ${targets.includes(k) ? 'on' : ''}" data-t="${k}"><b>${t.label}</b><small>${t.arch === 'xtensa' ? 'Xtensa' : 'RISC-V'}${k === 'esp32s3' ? ' · AI 语音首选' : ''}</small></div>`).join('')}
      </div><div class="help">每多选一种架构 (Xtensa / RISC-V) 会多下载约 300~500 MB 工具链。</div></div>
      <div class="grid c2">
        <div class="field"><label>下载来源</label><div class="seg" id="sel-m">${Object.entries(st.mirrors).map(([k, l]) => `<button data-m="${k}" class="${k === mirror ? 'on' : ''}">${l}</button>`).join('')}</div>
          <div class="help">${this.bestMirror ? `系统检查测得较快的是「${st.mirrors[this.bestMirror]}」。` : ''}中国大陆建议选乐鑫镜像。</div></div>
        <div class="field"><label>下载方式</label><div class="seg" id="sel-d"><button data-d="zip" class="${method === 'zip' ? 'on' : ''}">发行版 zip (推荐)</button><button data-d="git" class="${method === 'git' ? 'on' : ''}">Git clone</button></div>
          <div class="help">zip 可断点续传且不需要 Git；Git 方式方便日后追踪原始码。</div></div>
      </div>
      <div class="btn-row" style="margin-top:6px"><span class="grow"></span><button class="btn btn-primary" id="sel-save">储存并继续 ${icon('arrow', 'sm')}</button></div>`;
    $$('[data-v]', c).forEach((n) => (n.onclick = () => { version = n.dataset.v; $$('[data-v]', c).forEach((x) => x.classList.toggle('on', x === n)); }));
    $$('[data-t]', c).forEach((n) => (n.onclick = () => {
      const t = n.dataset.t;
      targets = targets.includes(t) ? targets.filter((x) => x !== t) : [...targets, t];
      n.classList.toggle('on', targets.includes(t));
    }));
    $$('[data-m]', c).forEach((n) => (n.onclick = () => { mirror = n.dataset.m; $$('[data-m]', c).forEach((x) => x.classList.toggle('on', x === n)); }));
    $$('[data-d]', c).forEach((n) => (n.onclick = () => { method = n.dataset.d; $$('[data-d]', c).forEach((x) => x.classList.toggle('on', x === n)); }));
    $('#sel-save', c).onclick = async () => {
      if (!targets.length) return toast('至少选择一种芯片', 'warn');
      await must(api.wizard_save(version, targets, mirror, method));
      await refreshBoards();
      this.next();
    };
  },

  // ---------------------------------------------------------- 3/4/5/7
  async stepTask(c, id) {
    const status = this.st.status[id];
    const done = status === 'done';
    const isInstall = ['download', 'tools', 'pyenv'].includes(id);
    const extra = id === 'verify' ? `<p class="small muted">会建立 <code>projects\\hello_world</code> 并以 <b>${esc(this.st.targets[0])}</b> 为目标编译。第一次编译约需 1~3 分钟。</p>` : '';
    c.innerHTML = `${extra}
      <div class="row" style="margin:6px 0 12px">
        ${done ? `<span class="badge ok">${icon('check', 'sm')} 已完成</span>` : status === 'failed' ? '<span class="badge err">上次失败</span>' : ''}
        <span class="grow"></span>
        ${isInstall && !done ? `<button class="btn" id="tk-all">${icon('bolt', 'sm')}一键完成下载 + 工具链 + Python</button>` : ''}
        <button class="btn ${done ? '' : 'btn-primary'}" id="tk-run">${icon(done ? 'refresh' : 'play', 'sm')}${done ? '重新执行' : '开始'}</button>
        ${done ? `<button class="btn btn-primary" id="tk-next">下一步 ${icon('arrow', 'sm')}</button>` : ''}
      </div>
      <div class="progress" id="tk-prog" style="display:none"><i></i></div>
      <div class="row small muted" style="margin:6px 0 10px"><span id="tk-text" class="grow ellipsis"></span><button class="btn btn-sm btn-danger" id="tk-cancel" style="display:none">取消</button></div>
      <div id="tk-hints"></div>
      <div class="logview" id="tk-log" style="height:300px;display:none"></div>
      <div id="tk-after"></div>`;
    const ui = { log: $('#tk-log', c), progress: $('#tk-prog', c), text: $('#tk-text', c), hints: $('#tk-hints', c) };
    const start = async (which) => {
      const r = await api.wizard_run(which);
      if (r.ok === false && !r.task) return toast(r.error, 'err');
      if (r.ok === false && r.task) toast(r.error, 'warn');
      await this.track(r.ok === false ? { ok: true, task: r.task } : r, ui, c);
    };
    $('#tk-run', c).onclick = () => start(id);
    if ($('#tk-all', c)) $('#tk-all', c).onclick = () => start('all');
    if ($('#tk-next', c)) $('#tk-next', c).onclick = () => this.next();
    // 如果有正在执行的安装作业, 接上它
    const running = (await api.tasks_running()) || [];
    const t = running.find((x) => x.kind === `wizard-${id}` || x.kind === 'install' || x.kind.startsWith('wizard-'));
    if (t) this.track({ ok: true, task: t }, ui, c);
  },

  async track(start, ui, c) {
    ui.log.style.display = ''; ui.progress.style.display = '';
    const cancel = $('#tk-cancel', c); cancel.style.display = '';
    cancel.onclick = () => api.task_cancel(start.task.id);
    $$('#tk-run, #tk-all', c).forEach((b) => (b.disabled = true));
    setProgress(ui.progress, null);
    const end = await follow(start, ui);
    cancel.style.display = 'none';
    await refreshIdf();
    if (end.status === 'ok') {
      toast(`${start.task.title} 完成`, 'ok');
      if (this.cur === 'verify') await refreshProjects();
      setTimeout(() => this.next(), 900);
    } else {
      $$('#tk-run, #tk-all', c).forEach((b) => (b.disabled = false));
      this.st = await api.wizard_state(); this.renderSteps();
    }
  },

  // ---------------------------------------------------------- 6
  async stepDrivers(c) {
    c.innerHTML = '<div class="skel" style="height:120px"></div>';
    const r = await api.wizard_drivers();
    await refreshPorts();
    const esp = r.ports.filter((p) => p.is_esp);
    c.innerHTML = `
      ${r.ports.length ? `<table class="tbl"><tr><th>串口</th><th>晶片</th><th>说明</th><th>VID:PID</th><th></th></tr>
        ${r.ports.map((p) => `<tr><td><b>${esc(p.port)}</b></td><td>${p.chip ? `<span class="badge ${p.native_usb ? 'acc' : 'info'}">${esc(p.chip)}</span>` : '<span class="muted">—</span>'}</td>
          <td class="small">${esc(p.chip_desc || p.description)}</td><td class="mono small muted">${p.vid ? `${p.vid}:${p.pid}` : ''}</td>
          <td>${p.is_esp ? `<button class="btn btn-sm" data-use="${esc(p.port)}">设为开发板串口</button>` : ''}</td></tr>`).join('')}</table>`
        : `<div class="empty" style="padding:24px"><h4>没有侦测到串口</h4><p class="small">请用可传资料的 USB 线接上开发板，然后按「重新侦测」。</p></div>`}
      ${r.problems.length ? `<div class="hint" style="margin-top:14px"><span class="err-t">${icon('error')}</span><div class="grow"><div class="t">有装置的驱动程序未正确安装</div>
        ${r.problems.map((p) => `<div class="c">${esc(p.name)} (错误代码 ${p.code})${p.is_jtag_interface ? ' — USB-JTAG 介面，只有 JTAG 除错需要' : ''} ${p.link ? `<a href="#" data-url="${esc(p.link)}">下载驱动</a>` : ''}</div>`).join('')}</div></div>` : ''}
      <div class="card" style="background:var(--bg-2);margin-top:14px"><b>常见 USB 晶片与驱动</b>
        <div class="grid c3 small" style="margin-top:8px">
          <div><b>CP210x</b> (Silicon Labs)<br><a href="#" data-url="${r.links.CP210x}">下载驱动</a></div>
          <div><b>CH340 / CH343 / CH9102</b> (WCH)<br><a href="#" data-url="${r.links.CH340}">CH340</a> · <a href="#" data-url="${r.links.CH343}">CH343/9102</a></div>
          <div><b>ESP32-S3 / C3 / C6 内置 USB</b><br>Windows 10/11 内建，不需驱动</div>
        </div></div>
      <div class="btn-row" style="margin-top:16px"><button class="btn" id="dr-re">${icon('refresh', 'sm')}重新侦测</button><span class="grow"></span>
        <button class="btn btn-ghost" id="dr-skip">我现在没有开发板，先跳过</button>
        <button class="btn btn-primary" id="dr-next" ${esp.length ? '' : 'disabled'}>下一步 ${icon('arrow', 'sm')}</button></div>`;
    $$('[data-url]', c).forEach((a) => (a.onclick = (e) => { e.preventDefault(); api.open_url(a.dataset.url); }));
    $$('[data-use]', c).forEach((b) => (b.onclick = async () => { await api.board_set_port(b.dataset.use); await refreshBoards(); toast(`开发板串口设为 ${b.dataset.use}`, 'ok'); }));
    if (esp.length === 1) { const b = state.boards.find((x) => x.id === state.activeBoard); if (b && !b.port) { await api.board_set_port(esp[0].port); await refreshBoards(); } }
    $('#dr-re', c).onclick = () => this.stepDrivers(c);
    const finish = async () => { await api.wizard_mark('drivers', 'done'); this.next(); };
    $('#dr-skip', c).onclick = finish;
    $('#dr-next', c).onclick = finish;
  },

  // ---------------------------------------------------------- 8
  async stepDone(c) {
    const s = await api.wizard_summary();
    const allDone = ['download', 'tools', 'pyenv', 'verify'].every((k) => this.st.status[k] === 'done') || !!s.version;
    if (allDone) api.wizard_mark('done', 'done');
    c.innerHTML = allDone ? `
      <div class="big-done"><div class="ring">${icon('check')}</div><h2 style="margin:0">开发环境已就绪！</h2><p class="muted">ESP-IDF ${esc(s.version || '')} 安装完成。</p></div>
      <table class="tbl small" style="max-width:640px;margin:10px auto">
        <tr><td class="muted">ESP-IDF</td><td class="mono">${esc(s.idf_path || '')}</td></tr>
        <tr><td class="muted">工具链</td><td class="mono">${esc(s.tools_path)} (${s.size_gb} GB)</td></tr>
        <tr><td class="muted">项目</td><td class="mono">${esc(s.projects)}</td></tr></table>
      <div class="btn-row" style="justify-content:center;margin-top:18px">
        <button class="btn" data-go="learn">${icon('book')}开始第一课</button>
        <button class="btn" data-go="projects">${icon('folder')}打开 hello_world</button>
        <button class="btn btn-primary" id="dn-flash">${icon('bolt')}烧录到开发板并监视</button></div>`
      : `<div class="empty"><h4>还有步骤没完成</h4><p>请回到前面未完成的步骤。</p></div>`;
    $$('[data-go]', c).forEach((b) => (b.onclick = () => go(b.dataset.go)));
    const fb = $('#dn-flash', c);
    if (fb) fb.onclick = async () => {
      await api.project_select('hello_world'); await refreshProjects();
      document.dispatchEvent(new CustomEvent('cf:action', { detail: 'build_flash' }));
    };
  },
};
