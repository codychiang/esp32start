import { api, must } from '../api.js';
import { on } from '../bus.js';
import { icon, emptyArt } from '../icons.js';
import { $, $$, el, esc, toast, modal, confirmBox, fmtBytes, fmtTime, copyText } from '../ui.js';
import { follow } from '../tasks.js';
import { state, refreshProjects, board, subscribe } from '../state.js';
import { go } from '../router.js';

const ACTIONS = ['build', 'flash', 'build_flash', 'clean', 'fullclean', 'set_target', 'reconfigure', 'erase_flash'];
const TPL_ICON = { basic: 'chip', audio: 'mic', network: 'wifi', ai: 'sparkles', ota: 'upload' };

export default {
  id: 'projects',
  title: '项目',
  icon: 'folder',
  full: true,
  async mount(box) {
    this.box = box;
    this.tab = 'build';
    box.innerHTML = `<div class="proj-layout">
      <div class="proj-list"><div class="hd"><b>项目</b><button class="btn btn-sm btn-ghost btn-icon" id="pj-import" title="导入现有的 ESP-IDF 项目资料夹">${icon('upload', 'sm')}</button><button class="btn btn-sm btn-primary" id="pj-new">${icon('plus', 'sm')}新建</button></div><div id="pj-items"></div></div>
      <div class="proj-main" id="pj-main"></div></div>`;
    $('#pj-new', box).onclick = () => this.createDialog();
    $('#pj-import', box).onclick = async () => {
      const r = await api.project_import();
      if (r.cancelled) return;
      if (r.ok === false) return toast(r.error, 'err', '无法导入');
      toast(`已导入为 ${r.name}`, 'ok'); await refreshProjects(); this.renderMain();
    };
    subscribe((w) => { if (w === 'projects') this.renderList(); });
    // 任何来源 (顶部按钮 / 快捷键 / CLI) 启动的编译作业都显示在这里
    on('task.start', (t) => {
      if (!ACTIONS.includes(t.kind)) return;
      this.diags = [];
      this.attach({ ok: true, task: t });
    });
    on('build.diag', (d) => { this.diags.push(d); this.renderDiags(); });
    this.diags = [];
  },
  async show(params) {
    await refreshProjects();
    if (params?.new) this.createDialog(params.template);
    this.renderMain();
  },

  renderList() {
    const items = $('#pj-items', this.box);
    if (!state.projects.length) { items.innerHTML = '<div class="muted small" style="padding:10px">尚无项目</div>'; return; }
    items.innerHTML = state.projects.map((p) => `<div class="proj-item ${p.name === state.activeProject ? 'on' : ''}" data-p="${esc(p.name)}">
      <div class="nm"><span class="dot ${p.built ? 'ok' : ''}"></span><span class="ellipsis">${esc(p.name)}</span></div>
      <div class="mt">${esc(p.target)} · ${p.app_size ? fmtBytes(p.app_size) : '未编译'}</div></div>`).join('');
    $$('[data-p]', items).forEach((n) => (n.onclick = async () => {
      await api.project_select(n.dataset.p); await refreshProjects(); this.renderMain();
    }));
  },

  async renderMain() {
    this.renderList();
    const main = $('#pj-main', this.box);
    const p = state.projects.find((x) => x.name === state.activeProject);
    if (!p) {
      main.innerHTML = `<div class="empty" style="margin-top:8vh">${emptyArt('box')}<h4>选择或新建一个项目</h4>
        <p>从 ChipForge 模板库 (含 AI 语音、OTA、音频) 或 ESP-IDF 官方示例建立。</p>
        <button class="btn btn-primary" id="pj-new2">${icon('plus', 'sm')}新建项目</button></div>`;
      $('#pj-new2', main).onclick = () => this.createDialog();
      return;
    }
    const targets = Object.entries(state.targets);
    main.innerHTML = `
      <div class="page-head" style="margin-bottom:16px"><div><h1 class="row">${esc(p.name)} <span class="badge acc">${esc(p.target)}</span>${p.built ? '<span class="badge ok">已编译</span>' : ''}</h1>
        <p class="mono small">${esc(p.path)}</p></div>
        <div class="actions"><button class="btn btn-sm btn-ghost" id="pj-folder">${icon('folder', 'sm')}资料夹</button><button class="btn btn-sm btn-ghost" id="pj-vscode">${icon('code', 'sm')}VS Code</button>
        <button class="btn btn-sm btn-ghost" id="pj-term">${icon('terminal', 'sm')}IDF 终端</button>
        <button class="btn btn-sm btn-ghost btn-icon" id="pj-dup" title="复制项目">${icon('copy', 'sm')}</button><button class="btn btn-sm btn-ghost btn-icon" id="pj-zip" title="汇出成 zip 分享">${icon('zip', 'sm')}</button>
        <button class="btn btn-sm btn-ghost btn-danger" id="pj-del">${icon('trash', 'sm')}</button></div></div>
      <div class="action-bar">
        <button class="btn btn-primary" data-a="build_flash">${icon('bolt', 'sm')}编译并烧录 <kbd>F5</kbd></button>
        <button class="btn" data-a="build">${icon('hammer', 'sm')}编译 <kbd>Ctrl B</kbd></button>
        <button class="btn" data-a="flash">${icon('download', 'sm')}只烧录</button>
        <span class="tb-sep"></span>
        <button class="btn btn-ghost" data-a="clean">清除</button>
        <button class="btn btn-ghost" data-a="fullclean">完全清除</button>
        <button class="btn btn-ghost" id="pj-menu">${icon('sliders', 'sm')}menuconfig</button>
        <span class="grow"></span>
        <select class="input" id="pj-target" style="width:130px">${targets.map(([k, t]) => `<option value="${k}" ${k === p.target ? 'selected' : ''}>${t.label}</option>`).join('')}</select>
        <button class="btn btn-sm" id="pj-settarget">切换芯片</button>
      </div>
      <div class="tabs" id="pj-tabs">
        <button data-t="build">${icon('terminal', 'sm')}编译输出</button>
        <button data-t="settings">${icon('sliders', 'sm')}常用设置</button>
        <button data-t="size">${icon('chart', 'sm')}固件大小</button>
        <button data-t="ota">${icon('wifi', 'sm')}无线更新 (OTA)</button>
        <button data-t="stack">${icon('layers', 'sm')}任务堆栈</button>
        <button data-t="part">${icon('chart', 'sm')}分区表</button>
        <button data-t="snap">${icon('history', 'sm')}存档点</button>
        <button data-t="release">${icon('package', 'sm')}发布固件</button>
      </div>
      <div id="pj-tab"></div>`;
    $$('[data-a]', main).forEach((b) => (b.onclick = () => this.run(b.dataset.a)));
    $('#pj-settarget', main).onclick = () => this.run('set_target', $('#pj-target', main).value);
    $('#pj-menu', main).onclick = () => must(api.project_menuconfig(p.name));
    $('#pj-term', main).onclick = () => must(api.project_terminal(p.name));
    $('#pj-vscode', main).onclick = () => must(api.project_vscode(p.name));
    $('#pj-folder', main).onclick = () => api.project_folder(p.name);
    $('#pj-dup', main).onclick = async () => { const r = await must(api.project_duplicate(p.name)); toast(`已复制为 ${r.name}`, 'ok'); await refreshProjects(); this.renderMain(); };
    $('#pj-zip', main).onclick = async () => { const r = await must(api.project_export(p.name)); toast('已汇出 (不含 build 档案)', 'ok'); api.reveal(r.path); };
    $('#pj-del', main).onclick = async () => {
      if (await confirmBox('删除项目', `确定要删除 <b>${esc(p.name)}</b>？项目会移到 data\\trash，可手动复原。`, { okText: '删除', danger: true })) {
        await must(api.project_delete(p.name)); await refreshProjects(); this.renderMain();
      }
    };
    $$('#pj-tabs button', main).forEach((b) => (b.onclick = () => { this.tab = b.dataset.t; this.renderTab(); }));
    this.renderTab();
  },

  renderTab() {
    const main = $('#pj-main', this.box);
    $$('#pj-tabs button', main).forEach((b) => b.classList.toggle('on', b.dataset.t === this.tab));
    const c = $('#pj-tab', main);
    const p = state.projects.find((x) => x.name === state.activeProject);
    if (this.tab === 'build') this.tabBuild(c);
    else if (this.tab === 'settings') this.tabSettings(c, p);
    else if (this.tab === 'size') this.tabSize(c, p);
    else if (this.tab === 'ota') this.tabOta(c, p);
    else if (this.tab === 'snap') this.tabSnap(c, p);
    else if (this.tab === 'stack') this.tabStack(c, p);
    else if (this.tab === 'part') this.tabPart(c, p);
    else if (this.tab === 'release') this.tabRelease(c, p);
  },

  tabBuild(c) {
    if (!this.buildUi) {
      this.buildUi = el(`<div>
        <div class="row" style="margin-bottom:8px"><span class="dot" id="bd-dot"></span><b id="bd-title" class="grow">尚未执行</b><span class="muted small" id="bd-text"></span></div>
        <div class="progress" id="bd-prog"><i></i></div>
        <div class="grid" style="grid-template-columns:minmax(0,1fr) 340px;margin-top:12px">
          <div class="logview" id="bd-log" style="height:calc(100vh - 430px);min-height:240px"></div>
          <div style="overflow:auto;max-height:calc(100vh - 430px)"><div id="bd-hints"></div>
            <div class="card" style="padding:12px"><h3 style="font-size:13px">${icon('alert', 'sm')}错误与警告 <span class="badge" id="bd-count">0</span><span class="grow"></span><button class="btn btn-ghost btn-sm" id="bd-ai" style="display:none">${icon('sparkles', 'sm')}AI 解释</button></h3><div class="diag-list" id="bd-diags"><div class="muted small">没有错误</div></div></div></div>
        </div></div>`);
    }
    c.innerHTML = '';
    c.appendChild(this.buildUi);
    this.renderDiags();
  },

  renderDiags() {
    if (!this.buildUi) return;
    const list = $('#bd-diags', this.buildUi);
    $('#bd-count', this.buildUi).textContent = this.diags.length;
    $('#bd-count', this.buildUi).className = `badge ${this.diags.some((d) => d.severity === 'error') ? 'err' : this.diags.length ? 'warn' : ''}`;
    const aiBtn = $('#bd-ai', this.buildUi);
    aiBtn.style.display = this.diags.some((d) => d.severity === 'error') ? '' : 'none';
    aiBtn.onclick = async () => {
      const log = [...$('#bd-log', this.buildUi).children].map((x) => x.textContent);
      const { askAI } = await import('./ai.js');
      askAI({ kind: 'build', data: { diags: this.diags.slice(0, 40), log: log.slice(-150) } });
    };
    if (!this.diags.length) { list.innerHTML = '<div class="muted small">没有错误</div>'; return; }
    list.innerHTML = this.diags.slice(0, 200).map((d, i) => `<div class="d" data-i="${i}"><span class="${d.severity === 'error' ? 'err-t' : 'warn-t'}">${icon(d.severity === 'error' ? 'error' : 'alert', 'sm')}</span>
      <div class="grow"><div>${esc(d.message)}</div><div class="loc">${esc(d.file.split(/[\\/]/).slice(-2).join('/'))}:${d.line}</div></div></div>`).join('');
    $$('[data-i]', list).forEach((n) => (n.onclick = () => { const d = this.diags[n.dataset.i]; must(api.open_file(d.file, d.line)); }));
  },

  async attach(start) {
    if (!this.buildUi) { this.tab = 'build'; if ($('#pj-tab', this.box)) this.renderTab(); else this.tabBuild(document.createElement('div')); }
    const ui = this.buildUi;
    $('#bd-title', ui).textContent = start.task.title;
    $('#bd-dot', ui).className = 'dot run';
    this.renderDiags();
    const end = await follow(start, { log: $('#bd-log', ui), progress: $('#bd-prog', ui), text: $('#bd-text', ui), hints: $('#bd-hints', ui) });
    $('#bd-dot', ui).className = `dot ${end.status === 'ok' ? 'ok' : end.status === 'failed' ? 'err' : 'warn'}`;
    if (end.status !== 'ok' && end.error) $('#bd-text', ui).textContent = end.error;
    await refreshProjects();
    if (this.box.classList.contains('on')) { this.renderList(); }
  },

  async run(action, target) {
    const p = state.activeProject;
    if (!p) return toast('请先选择项目', 'warn');
    if (['flash', 'build_flash', 'erase_flash'].includes(action) && !board().port) return toast('请先在顶部选择开发板串口', 'warn', '尚未选择 COM 口');
    this.tab = 'build'; this.renderTab();
    const r = await api.project_action(p, action, board().port || null, target || null);
    if (r.ok === false) toast(r.error, 'err');
  },

  // ------------------------------------------------------------ 常用设置
  async tabSettings(c, p) {
    c.innerHTML = '<div class="skel" style="height:240px"></div>';
    const s = await api.sdk_read(p.name);
    if (s.ok === false) { c.innerHTML = `<div class="empty">${esc(s.error)}</div>`; return; }
    c.innerHTML = `<div class="card"><p class="sub">这些选项会写入 <code>sdkconfig.defaults</code>，下次编译时自动套用。更多选项请用 menuconfig。${s.has_sdkconfig ? '' : ' (尚未编译过，目前显示默认值)'}</p>
      <div class="grid c2">
        ${Object.entries(s.choices).map(([k, ch]) => `<div class="field"><label>${esc(ch.label)}</label><select class="input" data-c="${k}"><option value="">(维持不变${ch.value ? '' : ' · 默认'})</option>
          ${ch.options.map((o) => `<option ${o === ch.value ? 'selected' : ''}>${esc(o)}</option>`).join('')}</select><div class="help">${esc(ch.help)}</div></div>`).join('')}
      </div><hr class="sep">
      ${Object.entries(s.bools).map(([k, b]) => `<label class="row" style="margin-bottom:12px"><span class="switch"><input type="checkbox" data-b="${k}" ${b.value ? 'checked' : ''}><span></span></span><div><b>${esc(b.label)}</b><div class="muted small">${esc(b.help)}</div></div></label>`).join('')}
      <div class="btn-row" style="margin-top:10px"><span class="grow"></span><button class="btn btn-primary" id="st-save">${icon('check', 'sm')}储存设置</button></div></div>`;
    $('#st-save', c).onclick = async () => {
      const choices = {}; const bools = {};
      $$('[data-c]', c).forEach((x) => { if (x.value) choices[x.dataset.c] = x.value; });
      $$('[data-b]', c).forEach((x) => { bools[x.dataset.b] = x.checked; });
      const r = await must(api.sdk_write(p.name, choices, bools));
      toast(r.note, 'ok', '已储存');
    };
  },

  // ------------------------------------------------------------ 固件大小
  async tabSize(c, p) {
    if (!p.built) { c.innerHTML = `<div class="empty">${emptyArt('chip')}<h4>还没有编译</h4><p>编译后即可分析每个组件占用的 Flash / RAM。</p></div>`; return; }
    c.innerHTML = '<div class="card"><div class="skel" style="height:24px;margin:8px 0"></div>'.repeat(1) + '<div class="skel" style="height:220px"></div></div>';
    const r = await api.project_size(p.name);
    if (r.ok === false) { c.innerHTML = `<div class="hint"><div class="grow"><div class="t">分析失败</div><div class="f">${esc(r.error)}</div></div></div>`; return; }
    const top = r.components.slice(0, 25);
    const max = Math.max(...top.map((x) => x.total), 1);
    c.innerHTML = `<div class="card"><h3>${icon('chart')}组件大小 <span class="grow"></span><span class="muted small">合计 ${fmtBytes(r.total)} · app.bin ${fmtBytes(p.app_size)}</span></h3>
      <p class="sub"><span class="badge acc">Flash</span> <span class="badge info">RAM</span> 前 25 大组件</p>
      <div class="bars">${top.map((x) => `<div class="b"><span class="ellipsis mono small">${esc(x.name)}</span><div class="track"><i class="f" style="width:${(x.flash / max) * 100}%"></i><i class="r" style="width:${(x.ram / max) * 100}%"></i></div><span class="muted small" style="text-align:right">${fmtBytes(x.total)}</span></div>`).join('')}</div></div>`;
  },

  // ------------------------------------------------------------ OTA
  async tabOta(c, p) {
    const cfg = state.config || {};
    const host = (cfg.ota && cfg.ota.host) || '';
    c.innerHTML = `<div class="split"><div class="card">
      <h3>${icon('wifi')}无线 OTA 更新</h3><p class="sub">把编译好的固件透过 Wi-Fi 推送到板子，不用接 USB。需先用 USB 烧录过 <b>ota_ready</b> 系列模板 (或加入同样 /ota 端点的程序)，并使用含两个 OTA 分区的分区表。</p>
      <div class="field"><label>板子 IP</label><div class="row"><input class="input grow" id="ota-host" placeholder="例如 192.168.1.50" value="${esc(host)}"><button class="btn" id="ota-info">${icon('search', 'sm')}检查</button></div>
        <div class="help">板子连上 Wi-Fi 时会在串口印出 <code>CHIPFORGE_IP=…</code>，监视器开着时会自动填入。</div></div>
      <div id="ota-dev"></div>
      <div class="btn-row"><button class="btn btn-ghost" id="ota-build">${icon('hammer', 'sm')}先编译</button><span class="grow"></span><button class="btn btn-primary" id="ota-push" ${p.app_bin ? '' : 'disabled'}>${icon('upload', 'sm')}推送 ${p.app_size ? fmtBytes(p.app_size) : ''}</button></div>
      <div class="progress" id="ota-prog" style="margin-top:14px;display:none"><i></i></div><div class="muted small" id="ota-text" style="margin-top:6px"></div>
      <div class="logview" id="ota-log" style="height:160px;margin-top:10px;display:none"></div></div>
      <div class="card"><h3>${icon('info')}流程</h3><ol class="small" style="padding-left:18px;color:var(--text-2)">
        <li>用模板 <code>ota_ready</code> 新建项目，在 menuconfig → ChipForge OTA 填入 Wi-Fi 名称与密码。</li>
        <li>第一次用 USB「编译并烧录」，打开监视器看到 IP。</li>
        <li>之后修改程序 → 编译 → 这里按「推送」，板子会自动验证并重启到新版本。</li>
        <li>新版本若开机失败，bootloader 会自动退回旧版本 (rollback)。</li></ol></div></div>`;
    const hostEl = $('#ota-host', c);
    const off = on('ota.device', (d) => { if (document.body.contains(hostEl)) hostEl.value = d.host; else off(); });
    $('#ota-info', c).onclick = async () => {
      const r = await api.ota_info(hostEl.value.trim());
      $('#ota-dev', c).innerHTML = r.ok === false || r.error ? `<div class="hint"><div class="grow"><div class="t">连不到板子</div><div class="c">${esc(r.error)}</div></div></div>`
        : `<div class="kv" style="margin-bottom:14px">${Object.entries(r).map(([k, v]) => `<span class="k">${esc(k)}</span><span class="v">${esc(v)}</span>`).join('')}</div>`;
    };
    $('#ota-build', c).onclick = () => this.run('build');
    $('#ota-push', c).onclick = async () => {
      const ui = { progress: $('#ota-prog', c), text: $('#ota-text', c), log: $('#ota-log', c) };
      ui.progress.style.display = ''; ui.log.style.display = '';
      await follow(await api.ota_push(p.name, hostEl.value.trim()), ui);
    };
  },

  // ------------------------------------------------------------ 任务堆栈分析
  async tabStack(c, p) {
    c.innerHTML = '<div class="card"><div class="skel" style="height:200px"></div></div>';
    const r = await api.stack_analyze(p.name);
    if (r.ok === false) { c.innerHTML = `<div class="empty">${esc(r.error)}</div>`; return; }
    const V = { danger: ['err', '可能溢出', 'error'], warn: ['warn', '余量不足', 'alert'], ok: ['ok', '安全', 'check'], big: ['info', '可缩小', 'info'], unknown: ['', '无法判断', 'info'] };
    const counts = Object.fromEntries(Object.keys(V).map((k) => [k, r.tasks.filter((t) => t.verdict === k).length]));
    const fmt = (n) => (n == null ? '—' : `${n.toLocaleString()} B`);
    c.innerHTML = `
      ${!r.enabled || !r.has_callgraph || r.stale ? `<div class="hint warn" style="margin-bottom:14px"><span class="warn-t">${icon('alert')}</span><div class="grow">
        <div class="t">${!r.enabled ? '尚未启用最坏情况分析' : !r.has_callgraph ? '已启用，需要重新编译' : '程序已修改，分析结果可能过时'}</div>
        <div class="c">启用后会以 GCC -fstack-usage / -fcallgraph-info 编译，ChipForge 沿著每个任务的调用链算出最坏情况的堆栈用量。不影响程序执行与大小。</div></div>
        ${!r.enabled ? `<button class="btn btn-primary btn-sm" id="sk-en">启用并编译</button>` : `<button class="btn btn-primary btn-sm" id="sk-build">${icon('hammer', 'sm')}重新编译并分析</button>`}</div>` : ''}
      <div class="grid c4" style="margin-bottom:16px">
        <div class="card"><div class="stat"><div class="ic ${counts.danger ? 'err' : 'ok'}">${icon(counts.danger ? 'error' : 'shield', 'lg')}</div><div><div class="lbl">可能溢出</div><div class="val">${counts.danger}</div></div></div></div>
        <div class="card"><div class="stat"><div class="ic ${counts.warn ? 'warn' : 'ok'}">${icon('alert', 'lg')}</div><div><div class="lbl">余量不足</div><div class="val">${counts.warn}</div></div></div></div>
        <div class="card"><div class="stat"><div class="ic">${icon('layers', 'lg')}</div><div><div class="lbl">任务堆栈总配置</div><div class="val">${fmt(r.total_alloc)}</div></div></div></div>
        <div class="card"><div class="stat"><div class="ic ok">${icon('sparkles', 'lg')}</div><div><div class="lbl">可省下 RAM</div><div class="val">${fmt(r.saving)}</div></div></div></div>
      </div>
      <div class="card pad0"><table class="tbl" style="font-size:13px">
        <tr><th style="padding-left:18px">任务 / 入口函数</th><th>配置</th><th>最坏情况 (静态)</th><th>实测已用</th><th style="width:22%">使用率</th><th>判定</th><th></th></tr>
        ${r.tasks.map((t, i) => {
          const worst = Math.max(t.need || 0, t.runtime_used || 0);
          const pct = t.stack ? Math.min(100, (worst / t.stack) * 100) : 0;
          const v = V[t.verdict] || V.unknown;
          return `<tr data-i="${i}" style="cursor:pointer"><td style="padding-left:18px"><b>${esc(t.name)}</b><div class="muted small mono">${esc(t.entry)}()${t.rel ? ` · ${esc(t.rel)}:${t.line}` : ''}</div></td>
            <td class="mono">${fmt(t.stack)}</td><td class="mono">${t.need ? fmt(t.need) : '—'}</td><td class="mono">${fmt(t.runtime_used)}</td>
            <td><div class="progress" style="height:8px"><i style="width:${pct}%;background:${t.verdict === 'danger' ? 'var(--err)' : t.verdict === 'warn' ? 'var(--warn)' : ''}"></i></div><div class="muted small">${worst ? pct.toFixed(0) + '%' : ''}</div></td>
            <td><span class="badge ${v[0]}">${icon(v[2], 'sm')} ${v[1]}</span></td><td>${icon('chevron', 'sm')}</td></tr>`;
        }).join('')}</table></div>
      <div class="card" id="sk-detail"><div class="muted small">点选任务查看最深的调用路径与建议。</div></div>
      <p class="muted small">最坏情况 = 调用链最深路径的堆栈 + ${r.overhead} bytes (任务切换 / 中断余量)。库函数 (printf 等) 没有编译资料时以经验值估算。${r.has_runtime ? '已套用执行仪表板的实测资料。' : '加入「系统监控」元件并连线后，会同时比对实测值。'}</p>`;
    const en = $('#sk-en', c);
    const rebuild = async () => { const b = await follow(await api.project_action(p.name, 'build', null, null), {}); if (b.status === 'ok') this.tabStack(c, p); };
    if (en) en.onclick = async () => { await must(api.stack_enable(p.name, true)); toast('已启用，开始编译 (第一次会重新编译全部档案)', 'info'); rebuild(); };
    const sb = $('#sk-build', c); if (sb) sb.onclick = rebuild;
    $$('[data-i]', c).forEach((row) => (row.onclick = () => {
      const t = r.tasks[row.dataset.i]; const w = t.static || {};
      $$('[data-i]', c).forEach((x) => x.classList.toggle('on', x === row));
      $('#sk-detail', c).innerHTML = `<h3>${esc(t.name)} <span class="badge">${esc(t.kind)}</span><span class="grow"></span>
        ${t.file ? `<button class="btn btn-sm" id="sk-open">${icon('code', 'sm')}打开 ${esc(t.rel)}:${t.line}</button>` : ''}
        <button class="btn btn-sm" id="sk-ai">${icon('sparkles', 'sm')}AI 建议</button></h3>
        <p><b>${esc(t.advice)}</b></p><p class="muted small">修改位置：${esc(t.fix)}　(目前：<span class="mono">${esc(t.stack_expr)}</span>)</p>
        ${w.found ? `<b class="small">最深调用路径</b><div class="stack-path">${w.path.map((x, k) => `<div style="padding-left:${k * 14}px">${k ? '└ ' : ''}${esc(x)}</div>`).join('')}</div>
          ${w.recursion?.length ? `<div class="small warn-t">${icon('alert', 'sm')} 递回呼叫：${esc(w.recursion.join('、'))} (深度无法静态计算)</div>` : ''}
          ${w.indirect?.length ? `<div class="small warn-t">${icon('alert', 'sm')} 函数指针 / 回呼：${esc(w.indirect.join('、'))} (被呼叫的函数未计入)</div>` : ''}
          ${w.dynamic?.length ? `<div class="small warn-t">${icon('alert', 'sm')} 动态堆栈配置 (VLA / alloca)：${esc(w.dynamic.join('、'))}</div>` : ''}
          ${Object.keys(w.unknown || {}).length ? `<div class="small muted">以经验值估算的库函数：${Object.entries(w.unknown).map(([k, v]) => `${esc(k)} ≈${v}B`).join('、')}</div>` : ''}`
          : '<p class="muted small">没有这个任务的调用图资料 (尚未启用分析或入口函数在预编译的库中)。</p>'}`;
      const o = $('#sk-open', c); if (o) o.onclick = () => api.open_file(t.file, t.line);
      $('#sk-ai', c).onclick = async () => {
        const { askAI } = await import('./ai.js');
        askAI({ kind: 'text', data: {} }, `请帮我检查 FreeRTOS 任务「${t.name}」(入口 ${t.entry}) 的堆栈：配置 ${t.stack} bytes，静态分析最坏情况约 ${t.need || '未知'} bytes，实测已用 ${t.runtime_used ?? '未知'} bytes。最深调用路径：${(w.path || []).join(' → ')}。ChipForge 判定：${t.advice}\n请说明风险、哪个函数吃最多堆栈、怎么降低 (例如大型局部阵列改 static 或 malloc)，以及建议的堆栈大小。`);
      };
    }));
    const firstBad = r.tasks.findIndex((t) => t.verdict === 'danger' || t.verdict === 'warn');
    $$('[data-i]', c)[firstBad >= 0 ? firstBad : 0]?.click();
  },

  // ------------------------------------------------------------ 分区表
  async tabPart(c, p) {
    const r = await api.part_read(p.name);
    if (r.ok === false) { c.innerHTML = `<div class="empty">${esc(r.error)}</div>`; return; }
    this.prow = r.rows.map((x) => [...x]); this.pflash = r.flash_mb;
    const draw = async (validate = false) => {
      const v = validate ? await api.part_validate(p.name, this.prow, this.pflash) : null;
      const info = v || r;
      const total = this.pflash * 1048576;
      const colors = { app: 'var(--accent)', nvs: 'var(--info)', ota: '#a07cff', phy: '#7d889a', spiffs: 'var(--ok)', fat: 'var(--ok)', coredump: 'var(--err)' };
      const bar = `<div class="part-bar"><span style="width:${(0x9000 / total) * 100}%;background:#3a4352" title="bootloader + 分区表"></span>${info.parts.map((x) => `<span style="left:${(x.offset / total) * 100}%;width:${(x.size / total) * 100}%;background:${colors[x.type === 'app' ? 'app' : x.subtype] || 'var(--warn)'}" title="${esc(x.name)} ${(x.size / 1024).toFixed(0)}K"><b>${esc(x.name)}</b></span>`).join('')}</div>`;
      const smallestApp = Math.min(...info.parts.filter((x) => x.type === 'app').map((x) => x.size));
      $('#pt-body', c).innerHTML = `${bar}
        <div class="row small muted" style="margin:6px 0 14px"><span class="grow">已使用 ${(info.used / 1048576).toFixed(2)} MB / ${this.pflash} MB · 剩余 ${(info.free / 1024).toFixed(0)} KB</span>
        ${r.app_size && isFinite(smallestApp) ? `<span class="${r.app_size > smallestApp * 0.9 ? 'warn-t' : ''}">程序 ${(r.app_size / 1024).toFixed(0)} KB，占 app 分区 ${((r.app_size / smallestApp) * 100).toFixed(0)}%</span>` : ''}</div>
        <table class="tbl small part-tbl"><tr><th>名称</th><th>类型</th><th>子类型</th><th>位址 (留空=自动)</th><th>大小</th><th>实际位址</th><th></th></tr>
        ${this.prow.map((row, i) => `<tr><td><input class="input" data-r="${i}" data-c="0" value="${esc(row[0])}"></td>
          <td><select class="input" data-r="${i}" data-c="1">${['app', 'data'].map((o) => `<option ${o === row[1] ? 'selected' : ''}>${o}</option>`).join('')}</select></td>
          <td><select class="input" data-r="${i}" data-c="2">${(row[1] === 'app' ? ['factory', 'ota_0', 'ota_1', 'ota_2', 'test'] : ['nvs', 'ota', 'phy', 'spiffs', 'fat', 'littlefs', 'coredump', 'nvs_keys', 'efuse']).concat(row[2] ? [row[2]] : []).filter((o, k, a) => a.indexOf(o) === k).map((o) => `<option ${o === row[2] ? 'selected' : ''}>${o}</option>`).join('')}</select></td>
          <td><input class="input mono" data-r="${i}" data-c="3" value="${esc(row[3])}" placeholder="自动"></td>
          <td><input class="input mono" data-r="${i}" data-c="4" value="${esc(row[4])}"></td>
          <td class="mono muted">${info.parts[i] ? '0x' + info.parts[i].offset.toString(16) : ''}</td>
          <td><button class="btn btn-ghost btn-icon btn-sm" data-del="${i}">${icon('trash', 'sm')}</button></td></tr>`).join('')}</table>
        <button class="btn btn-sm btn-ghost" id="pt-add" style="margin-top:6px">${icon('plus', 'sm')}新增分区</button>
        <div style="margin-top:12px">${info.issues.length ? info.issues.map((x) => `<div class="small ${x.level === 'error' ? 'err-t' : 'warn-t'}">${icon(x.level === 'error' ? 'error' : 'alert', 'sm')} ${esc(x.msg)}</div>`).join('') : v?.idf_ok ? `<div class="small ok-t">${icon('check', 'sm')} 通过 ESP-IDF 官方验证 (gen_esp32part.py)</div>` : ''}</div>`;
      $$('[data-r]', c).forEach((inp) => (inp.onchange = () => { this.prow[inp.dataset.r][inp.dataset.c] = inp.value.trim(); draw(true); }));
      $$('[data-del]', c).forEach((b) => (b.onclick = () => { this.prow.splice(Number(b.dataset.del), 1); draw(true); }));
      $('#pt-add', c).onclick = () => { this.prow.push(['storage', 'data', 'spiffs', '', '256K', '']); draw(true); };
    };
    c.innerHTML = `<div class="card"><h3>${icon('chart')}分区表 <span class="badge">${esc(r.source)}</span><span class="grow"></span>
      <select class="input" id="pt-flash" style="width:100px">${r.flash_sizes.map((f) => `<option ${parseInt(f, 10) === r.flash_mb ? 'selected' : ''}>${f}</option>`).join('')}</select>
      <select class="input" id="pt-preset" style="width:230px"><option value="">套用方案…</option>${Object.entries(r.presets).map(([k, l]) => `<option value="${k}">${esc(l)}</option>`).join('')}</select>
      <button class="btn btn-primary btn-sm" id="pt-save">${icon('check', 'sm')}储存为 partitions.csv</button></h3>
      <p class="sub">Flash 大小必须与模组一致。储存后会自动改用自订分区表 (CONFIG_PARTITION_TABLE_CUSTOM)，下次编译生效。</p><div id="pt-body"></div></div>
      <div class="card"><h3>${icon('folder')}档案系统 (SPIFFS)<span class="grow"></span>${r.spiffs_image ? '<span class="badge ok">已启用</span>' : `<button class="btn btn-sm" id="fs-en">${icon('plus', 'sm')}启用</button>`}</h3>
      <p class="sub">把项目的 <code>data\\</code> 资料夹 (网页、设定档、音效、图片) 打包进 Flash 的 storage 分区，烧录时一起写入。程序用 fopen("/data/…") 读取。</p><div id="fs-files"></div></div>`;
    $('#pt-flash', c).onchange = (e) => { this.pflash = parseInt(e.target.value, 10); draw(true); };
    $('#pt-preset', c).onchange = async (e) => { if (!e.target.value) return; const pr = await api.part_preset(e.target.value); this.prow = pr.rows; this.pflash = parseInt(pr.flash, 10); $('#pt-flash', c).value = pr.flash; draw(true); };
    $('#pt-save', c).onclick = async () => {
      const res = await api.part_save(p.name, this.prow, this.pflash);
      if (res.ok === false) return toast(res.error, 'err');
      toast('分区表已储存，下次编译生效', 'ok'); this.tabPart(c, p);
    };
    const fsEn = $('#fs-en', c);
    if (fsEn) fsEn.onclick = async () => {
      const res = await api.fs_enable(p.name);
      if (res.ok === false) return toast(res.error, 'warn', '需要 storage 分区');
      copyText(res.usage); toast('已启用。读取档案的范例程序码已复制', 'ok'); this.tabPart(c, p);
    };
    const files = await api.fs_files(p.name);
    $('#fs-files', c).innerHTML = r.spiffs_image ? `<div class="row"><span class="grow small">${files.length} 个档案，共 ${fmtBytes(files.reduce((a, f) => a + f.size, 0))}</span><button class="btn btn-sm" id="fs-open">${icon('folder', 'sm')}打开 data 资料夹</button></div>
      <div class="list">${files.slice(0, 20).map((f) => `<div class="item small"><span class="mono grow">${esc(f.name)}</span><span class="muted">${fmtBytes(f.size)}</span></div>`).join('')}</div>` : '';
    const fo = $('#fs-open', c); if (fo) fo.onclick = () => api.open_path(p.path + '\\data');
    draw(true);
  },

  // ------------------------------------------------------------ 存档点
  async tabSnap(c, p) {
    const list = await api.snap_list(p.name);
    c.innerHTML = `<div class="split"><div class="card"><h3>${icon('history')}存档点<span class="grow"></span>
        <input class="input" id="sn-label" placeholder="存档说明 (选填)" style="width:180px"><button class="btn btn-primary btn-sm" id="sn-new">${icon('plus', 'sm')}立即存档</button></h3>
      <p class="sub">不用会 Git 也能放心改程序：随时存档、比较、还原。编译前也会自动存档 (内容没变就不重复存)。</p>
      <div class="list" id="sn-list">${list.length ? list.map((x) => `<div class="item click" data-id="${esc(x.id)}">
        <span class="dot ${x.auto ? '' : 'ok'}"></span><div class="grow"><b>${esc(x.label)}</b><div class="muted small">${fmtTime(x.created)} · ${x.files} 个档案 · ${fmtBytes(x.size)}</div></div>
        ${x.auto ? '<span class="badge">自动</span>' : ''}</div>`).join('') : '<div class="empty" style="padding:20px"><p class="small">还没有存档点</p></div>'}</div></div>
      <div class="card" id="sn-detail"><div class="muted small">选择左边的存档点，查看与目前程序的差异。</div></div></div>`;
    $('#sn-new', c).onclick = async () => { await must(api.snap_create(p.name, $('#sn-label', c).value.trim())); toast('已存档', 'ok'); this.tabSnap(c, p); };
    $$('#sn-list [data-id]', c).forEach((n) => (n.onclick = async () => {
      $$('#sn-list .item', c).forEach((x) => x.classList.toggle('on', x === n));
      const sid = n.dataset.id; const rec = list.find((x) => x.id === sid);
      const d = await must(api.snap_diff(p.name, sid));
      const row = (f, k, cls) => `<div class="d" data-f="${esc(f)}"><span class="badge ${cls}">${k}</span><span class="mono small grow">${esc(f)}</span></div>`;
      const det = $('#sn-detail', c);
      det.innerHTML = `<h3>${esc(rec.label)}<span class="grow"></span><button class="btn btn-sm" id="sn-ren">${icon('file', 'sm')}改名</button><button class="btn btn-sm btn-danger" id="sn-del">${icon('trash', 'sm')}</button></h3>
        <p class="sub">${fmtTime(rec.created)} · 与目前程序比较</p>
        ${d.same ? `<div class="badge ok">${icon('check', 'sm')} 与目前完全相同</div>` : `<div class="diag-list">${d.modified.map((f) => row(f, '修改', 'warn')).join('')}${d.added.map((f) => row(f, '之后新增', 'info')).join('')}${d.removed.map((f) => row(f, '之后删除', 'err')).join('')}</div>`}
        <pre class="logview" id="sn-fd" style="display:none;max-height:340px;margin-top:10px"></pre>
        <div class="btn-row" style="margin-top:14px"><span class="grow"></span><button class="btn btn-primary" id="sn-restore" ${d.same ? 'disabled' : ''}>${icon('reset', 'sm')}还原到这个存档点</button></div>`;
      $$('[data-f]', det).forEach((x) => (x.onclick = async () => {
        const r = await api.snap_file_diff(p.name, sid, x.dataset.f);
        const pre = $('#sn-fd', det); pre.style.display = '';
        pre.innerHTML = r.binary ? '(二进位档，无法显示差异)' : esc(r.text || '(没有差异)').replace(/^(\+.*)$/gm, '<span class="l-info">$1</span>').replace(/^(-.*)$/gm, '<span class="l-error">$1</span>').replace(/^(@@.*)$/gm, '<span class="l-cmd">$1</span>');
      }));
      $('#sn-restore', det).onclick = async () => {
        if (!(await confirmBox('还原存档点', `把项目还原到「${esc(rec.label)}」？<br>目前的状态会先自动存一份，随时可以再还原回来。`, { okText: '还原' }))) return;
        const r = await must(api.snap_restore(p.name, sid));
        toast(`已还原 ${r.files} 个档案 (原本的状态已备份)`, 'ok'); this.tabSnap(c, p);
      };
      $('#sn-ren', det).onclick = async () => { const { promptBox } = await import('../ui.js'); const v = await promptBox('存档点改名', '名称', rec.label); if (v) { await api.snap_rename(p.name, sid, v); this.tabSnap(c, p); } };
      $('#sn-del', det).onclick = async () => { if (await confirmBox('删除存档点', '确定删除？', { danger: true, okText: '删除' })) { await api.snap_delete(p.name, sid); this.tabSnap(c, p); } };
    }));
  },

  // ------------------------------------------------------------ 发布固件
  async tabRelease(c, p) {
    const list = await api.release_list(p.name);
    c.innerHTML = `<div class="split"><div class="card"><h3>${icon('package')}发布固件</h3>
      <p class="sub">把 bootloader、分区表、程序合并成<b>一个</b>从 0x0 开始的 .bin，附上版本资讯、SHA256 与中文烧录说明，打包成 zip。直接交给客户或工厂。</p>
      <div class="field"><label>更新说明 (会写进说明档)</label><textarea class="input" id="rl-notes" rows="3" placeholder="例如：修正麦克风杂音、新增 OTA 更新"></textarea></div>
      <div class="btn-row"><span class="muted small grow">版本号来自 CMakeLists.txt 的 PROJECT_VER；会先编译以确保是最新的程序。</span><button class="btn btn-primary" id="rl-go">${icon('package', 'sm')}编译并发布</button></div>
      <div class="progress" id="rl-prog" style="display:none;margin-top:12px"><i></i></div><div class="muted small" id="rl-text"></div></div>
      <div class="card"><h3>${icon('history')}已发布</h3><div class="list">${list.length ? list.map((r) => `<div class="item"><div class="grow"><b>v${esc(r.version)}</b> <span class="badge">${esc(r.target)}</span>
        <div class="muted small">${esc(r.built)} · ${fmtBytes(r.merged_size)} · <span class="mono">${esc(r.merged_sha256.slice(0, 12))}</span></div>${r.notes ? `<div class="small">${esc(r.notes)}</div>` : ''}</div>
        <button class="btn btn-sm" data-open="${esc(r.folder)}">${icon('folder', 'sm')}</button><button class="btn btn-sm" data-prod>${icon('layers', 'sm')}量产</button></div>`).join('') : '<div class="muted small">还没有发布过</div>'}</div></div></div>`;
    $$('[data-open]', c).forEach((b) => (b.onclick = () => api.open_path(b.dataset.open)));
    $$('[data-prod]', c).forEach((b) => (b.onclick = () => go('production')));
    $('#rl-go', c).onclick = async () => {
      const ui = { progress: $('#rl-prog', c), text: $('#rl-text', c) };
      ui.progress.style.display = '';
      const b = await follow(await api.project_action(p.name, 'build', null, null), ui);
      if (b.status !== 'ok') return toast('编译失败，无法发布', 'err');
      const r = await follow(await api.release_make(p.name, $('#rl-notes', c).value.trim()), ui);
      if (r.status === 'ok') { toast('固件已发布', 'ok', '发布完成'); this.tabRelease(c, p); if (r.result?.zip) api.reveal(r.result.zip); }
    };
  },

  // ------------------------------------------------------------ 新建项目
  async createDialog(preselect) {
    const tpls = await api.templates();
    let examples = null;  // 第一次切到「官方示例」分页时才载入 (约需数秒)
    let source = preselect ? `template:${preselect}` : (tpls[0] ? `template:${tpls[0].id}` : null);
    const cats = { basic: '基础', audio: '音频', ai: 'AI 语音', network: '网络', ota: 'OTA' };
    const body = el(`<div>
      <div class="tabs"><button class="on" data-k="tpl">${icon('package', 'sm')}ChipForge 模板 (${tpls.length})</button><button data-k="idf">${icon('layers', 'sm')}ESP-IDF 官方示例</button></div>
      <div id="np-tpl"><div class="tpl-grid">${tpls.map((t) => `<div class="tpl ${source === 'template:' + t.id ? 'on' : ''}" data-src="template:${t.id}">
        <div class="row"><span class="ic">${icon(TPL_ICON[t.category] || 'chip')}</span><span class="grow"></span><span class="badge">${cats[t.category] || t.category}</span>${t.level ? `<span class="badge ${t.level === '进阶' ? 'warn' : ''}">${t.level}</span>` : ''}</div>
        <b>${esc(t.title)}</b><p>${esc(t.description)}</p><div class="muted small">${esc((t.targets || []).join(' · '))}</div></div>`).join('')}</div>
        <div id="np-detail" style="margin-top:12px"></div></div>
      <div id="np-idf" style="display:none"><input class="input" id="np-q" placeholder="搜寻示例，例如 i2s、wifi、http、ble…" style="width:100%;margin-bottom:10px">
        <div class="list" id="np-ex" style="max-height:46vh;overflow:auto"></div></div>
      <hr class="sep"><div class="grid c2"><div class="field"><label>项目名称</label><input class="input" id="np-name" placeholder="my_project"><div class="help">英文字母开头，只能用字母、数字、_ 与 -</div></div>
      <div class="field"><label>目标芯片</label><select class="input" id="np-target">${Object.entries(state.targets).map(([k, t]) => `<option value="${k}" ${k === board().target ? 'selected' : ''}>${t.label}</option>`).join('')}</select></div></div></div>`);
    const foot = el(`<div class="btn-row"><button class="btn" data-c>取消</button><button class="btn btn-primary" data-o>${icon('plus', 'sm')}建立项目</button></div>`);
    const m = modal({ title: '新建项目', body, footer: foot, size: 'xl' });
    const nameEl = $('#np-name', body);
    const pick = (src) => {
      source = src;
      $$('[data-src]', body).forEach((x) => x.classList.toggle('on', x.dataset.src === src));
      const base = src.split(':')[1].split('/').pop().replace(/[^A-Za-z0-9_-]/g, '_');
      if (!nameEl.dataset.touched) nameEl.value = /^[A-Za-z]/.test(base) ? base : `p_${base}`;
      const t = tpls.find((x) => `template:${x.id}` === src);
      $('#np-detail', body).innerHTML = t ? `<div class="card" style="background:var(--bg-2)"><div class="grid" style="grid-template-columns:1fr ${t.wiring_svg ? '360px' : ''}">
        <div><b>${esc(t.title)}</b><p class="small" style="color:var(--text-2)">${esc(t.long || t.description)}</p>
        ${t.hardware ? `<div class="small"><b>需要硬件：</b>${esc(t.hardware.join('、'))}</div>` : ''}
        ${t.requirements ? `<div class="small warn-t" style="margin-top:6px">${icon('alert', 'sm')} ${esc(t.requirements)}</div>` : ''}
        ${t.lesson ? `<div class="small" style="margin-top:6px">${icon('book', 'sm')} 对应课程：<a href="#" data-lesson="${t.lesson}">${esc(t.lesson)}</a></div>` : ''}</div>
        ${t.wiring_svg ? `<div style="background:#fff;border-radius:10px;padding:6px">${t.wiring_svg}</div>` : ''}</div></div>` : '';
      $$('[data-lesson]', body).forEach((a) => (a.onclick = (e) => { e.preventDefault(); m.close(); go('learn', { kind: 'tutorial', id: a.dataset.lesson }); }));
      if (t?.targets?.length && !t.targets.includes($('#np-target', body).value)) $('#np-target', body).value = t.targets[0];
    };
    nameEl.oninput = () => (nameEl.dataset.touched = '1');
    $$('.tabs button', body).forEach((b) => (b.onclick = () => {
      $$('.tabs button', body).forEach((x) => x.classList.toggle('on', x === b));
      $('#np-tpl', body).style.display = b.dataset.k === 'tpl' ? '' : 'none';
      $('#np-idf', body).style.display = b.dataset.k === 'idf' ? '' : 'none';
      if (b.dataset.k === 'idf' && examples === null) {
        $('#np-ex', body).innerHTML = '<div class="skel" style="height:40px;margin:6px 0"></div>'.repeat(6);
        api.idf_examples().then((r) => { examples = Array.isArray(r) ? r : []; b.innerHTML = `${icon('layers', 'sm')}ESP-IDF 官方示例 (${examples.length})`; renderEx($('#np-q', body).value); });
      }
    }));
    $$('[data-src]', body).forEach((x) => (x.onclick = () => pick(x.dataset.src)));
    const renderEx = (q = '') => {
      const ql = q.toLowerCase();
      const list = (examples || []).filter((e) => !ql || e.path.toLowerCase().includes(ql) || e.title.toLowerCase().includes(ql)).slice(0, 200);
      $('#np-ex', body).innerHTML = list.length ? list.map((e) => `<div class="item click ${source === 'idf:' + e.path ? 'on' : ''}" data-src="idf:${esc(e.path)}"><span class="badge">${esc(e.category)}</span><div class="grow"><b>${esc(e.title)}</b><div class="mono small muted">${esc(e.path)}</div></div><span class="muted small">${esc(e.targets)}</span></div>`).join('')
        : `<div class="empty">${examples?.length === 0 ? '安装 ESP-IDF 后才能浏览官方示例' : '没有符合的示例'}</div>`;
      $$('#np-ex [data-src]', body).forEach((x) => (x.onclick = () => pick(x.dataset.src)));
    };
    $('#np-q', body).oninput = (e) => { if (examples) renderEx(e.target.value); };
    if (source) pick(source);
    $('[data-c]', foot).onclick = () => m.close();
    $('[data-o]', foot).onclick = async () => {
      if (!source) return toast('请选择模板或示例', 'warn');
      const r = await api.project_create(nameEl.value.trim(), source, $('#np-target', body).value);
      if (r.ok === false) return toast(r.error, 'err');
      m.close(); toast(`项目 ${r.name} 已建立`, 'ok');
      await refreshProjects(); go('projects'); this.renderMain();
    };
  },
};
