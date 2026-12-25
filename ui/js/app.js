// ChipForge 前端进入点
import { api, ready } from './api.js';
import { on } from './bus.js';
import { icon } from './icons.js';
import { $, esc, toast } from './ui.js';
import { register, buildNav, start, go, setBadge, currentPage, onRoute } from './router.js';
import { state, subscribe, board, refreshConfig, refreshBoards, refreshPorts, refreshProjects, refreshIdf } from './state.js';
import { initTaskbar } from './tasks.js';
import { initSounds, portsChanged, sound } from './sound.js';
import { applyTheme, applyLanguage, showOnboarding, showWhatsNew, openPalette, addCommand, showCrash } from './app-shell.js';

import home from './pages/home.js';
import wizard from './pages/wizard.js';
import projects from './pages/projects.js';
import monitor, { toggleMonitor, mon } from './pages/monitor.js';
import audio from './pages/audio.js';
import debug from './pages/debug.js';
import diagnostics from './pages/diagnostics.js';
import update from './pages/update.js';
import toolbox from './pages/toolbox.js';
import settings from './pages/settings.js';
import { learnPage, manualPage } from './pages/learn.js';
import aiPage from './pages/ai.js';
import pinsPage from './pages/pins.js';
import productionPage from './pages/production.js';
import partsPage from './pages/parts.js';
import runtimePage from './pages/runtime.js';
import powerPage from './pages/power.js';
import devicePage from './pages/device.js';
import filesPage from './pages/files.js';
import convertPage from './pages/convert.js';
import healthPage from './pages/health.js';
import netPage from './pages/net.js';

[home, wizard, projects, aiPage, partsPage, monitor, runtimePage, devicePage, filesPage, healthPage, netPage, audio, debug, pinsPage, powerPage, toolbox, convertPage, diagnostics, productionPage, update, learnPage, manualPage, settings].forEach(register);

async function runAction(action) {
  if (!state.activeProject) { toast('请先在顶部选择项目', 'warn'); go('projects'); return; }
  if (['flash', 'build_flash'].includes(action) && !board().port) { toast('请先在顶部选择开发板串口', 'warn', '尚未选择 COM 口'); return; }
  if (currentPage() !== 'projects') go('projects');
  const r = await api.project_action(state.activeProject, action, board().port || null, null);
  if (r.ok === false) toast(r.error, 'err');
}

function renderTopbar() {
  const bsel = $('#tb-board');
  bsel.innerHTML = state.boards.map((b) => `<option value="${b.id}" ${b.id === state.activeBoard ? 'selected' : ''}>${esc(b.name)} · ${esc((state.targets[b.target] || {}).label || b.target)}</option>`).join('');
  const psel = $('#tb-port');
  const cur = board().port;
  const opts = state.ports.map((p) => `<option value="${esc(p.port)}" ${p.port === cur ? 'selected' : ''}>${esc(p.port)}${p.chip ? ' · ' + esc(p.chip) : ''}</option>`);
  if (cur && !state.ports.some((p) => p.port === cur)) opts.unshift(`<option value="${esc(cur)}" selected>${esc(cur)} (未连接)</option>`);
  psel.innerHTML = `<option value="">选择串口…</option>${opts.join('')}`;
  const connected = cur && state.ports.some((p) => p.port === cur);
  $('#port-dot').className = `dot ${connected ? 'ok' : state.ports.some((p) => p.is_esp) ? 'warn' : ''}`;
  const prj = $('#tb-project');
  prj.innerHTML = state.projects.length ? state.projects.map((p) => `<option ${p.name === state.activeProject ? 'selected' : ''}>${esc(p.name)}</option>`).join('') : '<option value="">(尚无项目)</option>';
  if (!state.activeProject && state.projects.length) prj.insertAdjacentHTML('afterbegin', '<option value="" selected>选择项目…</option>');
  const idf = state.idf;
  $('#idf-dot').className = `dot ${idf.active ? 'ok' : 'warn'}`;
  $('#idf-label').textContent = idf.active ? `ESP-IDF ${idf.active}` : 'ESP-IDF 未安装';
  setBadge('wizard', idf.active ? '' : '开始', 'acc');
}

function bindTopbar() {
  $('#tb-board-ic').innerHTML = icon('board', 'sm');
  $('#tb-proj-ic').innerHTML = icon('folder', 'sm');
  $('#tb-port-refresh').innerHTML = icon('refresh', 'sm');
  $('#tb-palette-ic').innerHTML = icon('command', 'sm');
  $('#tb-build').innerHTML = `${icon('hammer', 'sm')}编译`;
  $('#tb-flash').innerHTML = `${icon('bolt', 'sm')}编译并烧录`;
  const syncMon = () => { $('#tb-monitor').innerHTML = `${icon('terminal', 'sm')}${mon.open ? '监视中' : '监视器'}`; $('#tb-monitor').classList.toggle('btn-primary', false); $('#tb-monitor').style.borderColor = mon.open ? 'var(--ok)' : ''; };
  syncMon();
  document.addEventListener('cf:monitor', syncMon);
  $('#tb-board').onchange = async (e) => { await api.board_select(e.target.value); await refreshBoards(); };
  $('#tb-port').onchange = async (e) => { await api.board_set_port(e.target.value); await refreshBoards(); };
  $('#tb-port-refresh').onclick = async () => { await refreshPorts(); toast(`侦测到 ${state.ports.length} 个串口`, 'info'); };
  $('#tb-project').onchange = async (e) => { if (!e.target.value) return; await api.project_select(e.target.value); await refreshProjects(); };
  $('#tb-build').onclick = () => runAction('build');
  $('#tb-flash').onclick = () => runAction('build_flash');
  $('#tb-monitor').onclick = () => toggleMonitor();
  $('#tb-palette').onclick = () => openPalette();
  $('#theme-btn').onclick = async () => { const t = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark'; applyTheme(t); await api.set_config('theme', t); };
  document.addEventListener('cf:action', (e) => runAction(e.detail));
  // 编译中停用按钮
  on('task.start', (t) => { if (t.kind.match(/build|flash|clean|target|install|wizard/)) ['#tb-build', '#tb-flash'].forEach((s) => ($(s).disabled = true)); });
  on('task.end', () => { ['#tb-build', '#tb-flash'].forEach((s) => ($(s).disabled = false)); refreshProjects(); });
}

function bindShortcuts() {
  document.addEventListener('keydown', (e) => {
    const k = e.key.toLowerCase();
    if (e.key === 'F5') { e.preventDefault(); runAction('build_flash'); }
    else if (e.ctrlKey && k === 'b') { e.preventDefault(); runAction('build'); }
    else if (e.ctrlKey && k === 'm') { e.preventDefault(); toggleMonitor(); }
    else if (e.ctrlKey && k === 'k') { e.preventDefault(); openPalette(); }
    else if (e.ctrlKey && k === 'l' && currentPage() === 'monitor') { e.preventDefault(); monitor.term.clear(); }
    else if (e.ctrlKey && e.key === ',') { e.preventDefault(); go('settings'); }
    else if (e.ctrlKey && k === 'i') { e.preventDefault(); go('ai'); }
    else if (e.key === '?' && !/INPUT|TEXTAREA|SELECT/.test(document.activeElement?.tagName || '')) { e.preventDefault(); showShortcuts(); }
  });
  addCommand({ title: '编译并烧录', icon: 'bolt', key: 'F5', run: () => runAction('build_flash') });
  addCommand({ title: '编译', icon: 'hammer', key: 'Ctrl B', run: () => runAction('build') });
  addCommand({ title: '只烧录', icon: 'download', run: () => runAction('flash') });
  addCommand({ title: '完全清除项目', icon: 'trash', run: () => runAction('fullclean') });
  addCommand({ title: '打开 / 关闭串口监视器', icon: 'terminal', key: 'Ctrl M', run: () => toggleMonitor() });
  addCommand({ title: '新建项目', icon: 'plus', run: () => go('projects', { new: 1 }) });
  addCommand({ title: '打开 ESP-IDF 终端 (PowerShell)', icon: 'terminal', run: () => api.ide_terminal(state.activeProject || null) });
  addCommand({ title: '建立 ESP-IDF 终端桌面捷径', icon: 'plus', run: async () => { const r = await api.ide_shortcuts(['idf_terminal']); toast(r.ok === false ? r.error : '已建立桌面与开始菜单捷径', r.ok === false ? 'err' : 'ok'); } });
  addCommand({ title: '安装 VS Code ESP-IDF 扩充套件', icon: 'code', run: () => api.ide_install_extension() });
  addCommand({ title: 'menuconfig', icon: 'sliders', run: () => state.activeProject && api.project_menuconfig(state.activeProject) });
  addCommand({ title: '用 VS Code 打开项目', icon: 'code', run: () => state.activeProject && api.project_vscode(state.activeProject) });
  addCommand({ title: '重置开发板', icon: 'reset', run: () => api.monitor_reset(false) });
  addCommand({ title: '切换深色 / 浅色主题', icon: 'moon', run: () => $('#theme-btn').click() });
  addCommand({ title: '导出教学网站', icon: 'globe', run: async () => { const r = await api.docs_export(); toast(`已导出 ${r.pages} 页`, 'ok'); api.open_path(r.path); } });
  addCommand({ title: '打包诊断报告', icon: 'zip', run: async () => { const r = await api.diag_report(); api.reveal(r.path); } });
  addCommand({ title: '新手导览', icon: 'sparkles', run: () => showOnboarding() });
  addCommand({ title: '快捷键说明', icon: 'command', key: '?', run: () => showShortcuts() });
  addCommand({ title: '音效：开启 / 静音', icon: 'speaker', run: () => { sound.set('enabled', !sound.prefs.enabled); toast(sound.prefs.enabled ? '音效已开启' : '已静音', 'info'); if (sound.prefs.enabled) sound.play('task_ok', { force: true }); } });
  addCommand({ title: '音效设定', icon: 'speaker', run: () => go('settings') });
  addCommand({ title: '功耗与电池寿命计算器', icon: 'bolt', run: () => go('power') });
  addCommand({ title: '设备检视器：读取板子的分区表', icon: 'layers', run: () => go('device', { tab: 'parts' }) });
  addCommand({ title: '设备检视器：Flash 十六进位检视', icon: 'file', run: () => go('device', { tab: 'flash' }) });
  addCommand({ title: '设备检视器：读取 NVS 设定 (Wi-Fi 帐密等)', icon: 'key', run: () => go('device', { tab: 'nvs' }) });
  addCommand({ title: '设备检视器：读取 eFuse (MAC / 芯片资讯)', icon: 'shield', run: () => go('device', { tab: 'efuse' }) });
  addCommand({ title: '设备检视器：读取暂存器', icon: 'sliders', run: () => go('device', { tab: 'regs' }) });
  addCommand({ title: '设备检视器：读取内存', icon: 'chip', run: () => go('device', { tab: 'mem' }) });
  addCommand({ title: '档案管理：板子上的档案', icon: 'folder', run: () => go('files') });
  addCommand({ title: '导入现有的 ESP-IDF 项目', icon: 'upload', run: async () => { const r = await api.project_import(); if (r.ok !== false && !r.cancelled) { await refreshProjects(); go('projects'); } } });
  addCommand({ title: '网络工具 / MQTT 测试服务器', icon: 'globe', run: () => go('net') });
  addCommand({ title: '健康监看 / 汇出测试报告', icon: 'heart', run: () => go('health') });
  addCommand({ title: '板子改造精灵 (DAPLink → 开发板)', icon: 'board', run: () => go('convert') });
  addCommand({ title: '问 AI 助手', icon: 'sparkles', key: 'Ctrl I', run: () => go('ai') });
  addCommand({ title: '立即存档 (存档点)', icon: 'history', run: async () => { if (!state.activeProject) return; const r = await api.snap_create(state.activeProject, ''); toast(r.ok === false ? r.error : '已存档', r.ok === false ? 'err' : 'ok'); } });
  addCommand({ title: '发布固件', icon: 'package', run: () => go('projects') });
  addCommand({ title: '检查引脚冲突', icon: 'board', run: () => go('pins') });
  addCommand({ title: '量产烧录站', icon: 'layers', run: () => go('production') });
  addCommand({ title: '元件库：加入感测器 / 周边驱动', icon: 'package', run: () => go('parts') });
  addCommand({ title: '执行仪表板 (内存 / CPU / 任务)', icon: 'gauge', run: () => go('runtime') });
  addCommand({ title: '从 Flash 读取 Core dump', icon: 'bug', run: () => state.activeProject && api.coredump_flash(state.activeProject) });
}

function showShortcuts() {
  const rows = [['F5', '编译并烧录'], ['Ctrl + B', '编译'], ['Ctrl + M', '打开 / 关闭串口监视器'], ['Ctrl + K', '命令面板 (所有功能)'], ['Ctrl + I', 'AI 助手'],
    ['Ctrl + L', '清除监视器'], ['Ctrl + ,', '设定'], ['F8 / F10 / F11', 'JTAG：继续 / 跳过 / 进入'], ['Shift + F11', 'JTAG：跳出'], ['?', '显示这个说明']];
  import('./ui.js').then(({ modal }) => modal({ title: `${icon('command')} 快捷键`, body: `<table class="tbl">${rows.map(([k, v]) => `<tr><td style="width:150px"><kbd>${k}</kbd></td><td>${v}</td></tr>`).join('')}</table>` }));
}

async function boot() {
  await ready;
  state.info = await api.app_info();
  await refreshConfig();
  applyTheme(state.config.theme || 'dark');
  buildNav([
    { title: '', items: ['home', 'wizard', 'projects', 'parts', 'ai'] },
    { title: '监视与除错', items: ['monitor', 'runtime', 'health', 'net', 'device', 'files', 'audio', 'debug', 'pins', 'toolbox', 'convert', 'diagnostics'] },
    { title: '设计与出货', items: ['power', 'production'] },
    { title: '环境', items: ['update'] },
    { title: '学习', items: ['learn', 'manual'] },
    { title: '', items: ['settings'] },
  ]);
  initTaskbar();
  initSounds();
  initHealthAlerts();
  bindTopbar();
  bindShortcuts();
  subscribe(() => renderTopbar());
  await Promise.all([refreshBoards(), refreshPorts(), refreshProjects(), refreshIdf()]);
  renderTopbar();
  start();
  if (state.config.language === 'zh-TW') await applyLanguage('zh-TW');
  on('app.crash', showCrash);
  // 串口热插拔侦测
  let lastPorts = state.ports.map((p) => p.port).join();
  setInterval(async () => {
    const ps = await refreshPorts();
    const now = ps.map((p) => p.port).join();
    if (now !== lastPorts) {
      const before = lastPorts ? lastPorts.split(',') : [];
      const added = ps.filter((p) => !before.includes(p.port));
      const removed = before.filter((x) => x && !ps.some((p) => p.port === x));
      if (added.length && added[0].is_esp) toast(`侦测到 ${added[0].port} (${added[0].chip})`, 'info', '开发板已连接');
      else if (removed.length) toast(`${removed.join('、')} 已拔除`, 'info');
      portsChanged(added, removed);
      lastPorts = now;
    }
  }, 2500);
  setTimeout(() => $('#splash').classList.add('hide'), 350);
  if (state.info.first_run) setTimeout(showOnboarding, 700);
  else if (state.info.show_whats_new) setTimeout(showWhatsNew, 700);
}

boot().catch((e) => { console.error(e); $('#splash').classList.add('hide'); toast(e.message, 'err', '启动失败'); });

// 健康监看的全域提醒 (不论在哪一页)
function initHealthAlerts() {
  let unseen = 0;
  const bump = () => { if (currentPage() !== 'health') setBadge('health', String(++unseen), 'err'); };
  onRoute((id) => { if (id === 'health') unseen = 0; });
  on('health.alert', (e) => {
    if (e.kind === 'crash') { bump(); return; } // 当机已由监视器解码面板与音效处理
    sound.play('warn');
    toast(e.detail || e.line, 'err', e.title);
    bump();
  });
  on('health.trigger', (d) => {
    const a = d.actions || [];
    if (a.includes('sound')) sound.play('warn');
    if (a.includes('toast')) toast(d.line, 'warn', `触发：${d.trigger.name || d.trigger.pattern}`, 6000);
    if (a.includes('pause') && !monitor.paused) document.querySelector('#mn-pause')?.click();
    bump();
  });
  on('health.snapshot', (d) => toast(`已保存 ${d.file.split(/[\\/]/).pop()}`, 'info', '触发条件 log'));
}

