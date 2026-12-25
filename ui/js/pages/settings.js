import { api, must } from '../api.js';
import { icon } from '../icons.js';
import { $, $$, esc, toast, confirmBox, modal, el } from '../ui.js';
import { state, refreshBoards, refreshConfig, setConfig, notify } from '../state.js';
import { applyTheme, applyLanguage, showOnboarding, showWhatsNew } from '../app-shell.js';
import { follow } from '../tasks.js';
import { sound, EVENTS, THEMES } from '../sound.js';

export default {
  id: 'settings',
  title: '设定',
  icon: 'settings',
  async mount(box) { this.box = box; },
  async show() { await refreshConfig(); await refreshBoards(); this.render(); },

  render() {
    const cfg = state.config;
    const info = state.info;
    const box = this.box;
    box.innerHTML = `<div class="page-head"><div><h1>设定</h1><p>介面、下载来源、开发板与更新。</p></div></div>
      <div class="grid c2">
        <div class="card"><h3>${icon('sun')}介面</h3>
          <div class="field"><label>主题</label><div class="seg" id="st-theme"><button data-v="dark">深色</button><button data-v="light">浅色</button></div></div>
          <div class="field"><label>语言</label><div class="seg" id="st-lang"><button data-v="zh-CN">简体中文</button><button data-v="zh-TW">繁體中文</button></div><div class="help">介面文字即时转换；教学内容与说明书同步转换。</div></div>
          <button class="btn btn-sm btn-ghost" id="st-onb">${icon('sparkles', 'sm')}重新播放新手导览</button></div>
        <div class="card"><h3>${icon('globe')}下载来源</h3>
          <div class="field"><label>ESP-IDF、工具链与 Python 套件</label><div class="seg" id="st-mirror"><button data-v="global">国际 (GitHub)</button><button data-v="cn">中国大陆 (乐鑫镜像)</button></div>
          <div class="help">中国大陆镜像会同时设定 IDF_GITHUB_ASSETS、PyPI 与组件仓库镜像。</div></div>
          <div class="field"><label>烧录速度 (baud)</label><select class="input" id="st-fbaud">${[115200, 460800, 921600, 1500000, 2000000].map((b) => `<option ${b === (cfg.flash_baud || 921600) ? 'selected' : ''}>${b}</option>`).join('')}</select><div class="help">烧录不稳定时降为 460800。</div></div></div>
        <div class="card" style="grid-column:1 / -1"><h3>${icon('speaker')}音效<span class="grow"></span>
            <label class="row small"><span class="switch"><input type="checkbox" id="sd-on" ${sound.prefs.enabled ? 'checked' : ''}><span></span></span>启用音效</label></h3>
          <div class="grid c3" style="margin-top:10px">
            <div class="field"><label>音效主题</label><div class="seg" id="sd-theme">${Object.entries(THEMES).map(([k, t]) => `<button data-v="${k}">${t.label}</button>`).join('')}</div></div>
            <div class="field"><label>音量 <span class="muted" id="sd-vol-v">${Math.round(sound.prefs.volume * 100)}%</span></label><input type="range" id="sd-vol" min="0" max="1" step="0.05" value="${sound.prefs.volume}" style="accent-color:var(--accent)"></div>
            <div class="field"><label>其他</label>
              <label class="check small"><input type="checkbox" id="sd-voice" ${sound.prefs.voice ? 'checked' : ''}>语音播报 (念出「编译成功」「板子崩溃了」)</label>
              <label class="check small"><input type="checkbox" id="sd-bg" ${sound.prefs.onlyBackground ? 'checked' : ''}>只在 ChipForge 位于背景时播放</label></div>
          </div>
          <div class="sd-grid">${Object.entries(EVENTS).map(([k, e]) => `<div class="sd-item"><label class="check grow small"><input type="checkbox" data-ev="${k}" ${sound.prefs.events[k] !== false ? 'checked' : ''}>${e.label}</label>
            <button class="btn btn-ghost btn-icon btn-sm" data-try="${k}" title="试听">${icon('play', 'sm')}</button></div>`).join('')}</div>
          <p class="muted small" id="sd-voices" style="margin:8px 0 0"></p></div>
        <div class="card"><h3>${icon('terminal')}串口监视器</h3>
          <label class="row" style="margin-bottom:12px"><span class="switch"><input type="checkbox" id="st-auto" ${cfg.monitor.auto_open_after_flash ? 'checked' : ''}><span></span></span><div><b>烧录后自动打开监视器</b></div></label>
          <label class="row"><span class="switch"><input type="checkbox" id="st-bt" ${cfg.monitor.decode_backtrace ? 'checked' : ''}><span></span></span><div><b>自动解码崩溃回溯</b><div class="muted small">使用当前项目的 ELF 与 addr2line</div></div></label></div>
        <div class="card"><h3>${icon('board')}开发板<span class="grow"></span><button class="btn btn-sm" id="st-addb">${icon('plus', 'sm')}新增</button></h3><div class="list" id="st-boards"></div></div>
        <div class="card"><h3>${icon('refresh')}ChipForge 更新</h3>
          <div class="field"><label>更新资讯来源 (update.json)</label><input class="input mono" id="st-murl" value="${esc(cfg.update.manifest_url || '')}" placeholder="https://…/update.json 或本机路径"><div class="help">留空则不检查。格式见说明书「发行与更新」。</div></div>
          <div class="btn-row"><button class="btn" id="st-check">${icon('search', 'sm')}检查更新</button><span class="muted small" id="st-uinfo"></span></div></div>
        <div class="card"><h3>${icon('heart')}关于 ChipForge</h3>
          <div class="row" style="gap:14px"><img src="assets/logo.svg" width="56" height="56" alt=""><div><b style="font-size:17px">${esc(info.name)}</b> <span class="badge acc">v${esc(info.version)}</span><div class="muted small">${esc(info.tagline)} · 建置 ${esc(info.build_date)} · ${esc(info.license.edition)} 版</div><div class="muted small mono">${esc(info.root)}</div></div></div>
          <div class="btn-row" style="margin-top:14px"><button class="btn btn-sm" id="st-new">${icon('sparkles', 'sm')}新功能</button><button class="btn btn-sm" id="st-lic">${icon('file', 'sm')}开源授权</button><button class="btn btn-sm" id="st-data">${icon('folder', 'sm')}资料夹</button></div>
          <p class="muted small" style="margin-top:12px">ESP32、ESP-IDF 为 Espressif Systems 的商标。ChipForge 为独立开发的工具，与 Espressif 无关。</p></div>
      </div>`;
    const seg = (id, value, fn) => {
      $$(`#${id} button`, box).forEach((b) => { b.classList.toggle('on', b.dataset.v === value); b.onclick = async () => { $$(`#${id} button`, box).forEach((x) => x.classList.toggle('on', x === b)); await fn(b.dataset.v); }; });
    };
    seg('st-theme', document.documentElement.dataset.theme, async (v) => { applyTheme(v); await setConfig('theme', v); });
    seg('st-lang', cfg.language, async (v) => { await setConfig('language', v); applyLanguage(v); });
    seg('st-mirror', cfg.mirror, async (v) => { await setConfig('mirror', v); toast('下载来源已更新', 'ok'); });
    $('#st-fbaud', box).onchange = (e) => setConfig('flash_baud', Number(e.target.value));
    $('#st-auto', box).onchange = (e) => setConfig('monitor.auto_open_after_flash', e.target.checked);
    $('#st-bt', box).onchange = (e) => setConfig('monitor.decode_backtrace', e.target.checked);
    $('#st-murl', box).onchange = (e) => setConfig('update.manifest_url', e.target.value.trim());
    $('#st-onb', box).onclick = () => showOnboarding();
    seg('sd-theme', sound.prefs.theme, (v) => { sound.set('theme', v); sound.play('build_ok', { force: true }); });
    $('#sd-on', box).onchange = (e) => { sound.set('enabled', e.target.checked); if (e.target.checked) sound.play('task_ok', { force: true }); };
    $('#sd-vol', box).oninput = (e) => { sound.set('volume', Number(e.target.value)); $('#sd-vol-v', box).textContent = `${Math.round(sound.prefs.volume * 100)}%`; };
    $('#sd-vol', box).onchange = () => sound.play('click', { force: true });
    $('#sd-voice', box).onchange = (e) => { sound.set('voice', e.target.checked); if (e.target.checked) sound.speak('编译成功'); };
    $('#sd-bg', box).onchange = (e) => sound.set('onlyBackground', e.target.checked);
    $$('[data-ev]', box).forEach((c) => (c.onchange = () => sound.setEvent(c.dataset.ev, c.checked)));
    $$('[data-try]', box).forEach((b) => (b.onclick = (e) => { e.stopPropagation(); sound.play(b.dataset.try, { force: true }); }));
    const showVoices = () => { const v = sound.voices(); $('#sd-voices', box).textContent = v.length ? `语音播报使用：${v[0].name}` : '这台电脑没有中文语音，语音播报可能无法使用 (Windows 设定 → 时间与语言 → 语音 → 新增中文语音)。'; };
    showVoices(); if ('speechSynthesis' in window) speechSynthesis.onvoiceschanged = showVoices;
    $('#st-new', box).onclick = () => showWhatsNew();
    $('#st-data', box).onclick = () => api.open_path(info.root);
    $('#st-lic', box).onclick = async () => { const r = await api.licenses(); modal({ title: '开源第三方授权', size: 'wide', body: `<pre class="logview" style="max-height:65vh">${esc(r.text)}</pre>` }); };
    $('#st-check', box).onclick = async () => {
      const r = await api.selfupdate_check();
      const out = $('#st-uinfo', box);
      if (!r.configured) { out.textContent = '尚未设定更新来源'; return; }
      if (r.ok === false) { out.innerHTML = `<span class="err-t">${esc(r.error)}</span>`; return; }
      if (!r.update) { out.innerHTML = `<span class="ok-t">已是最新版本 (v${esc(r.current)})</span>`; return; }
      if (await confirmBox(`有新版本 v${r.latest}`, `<div class="prose" style="padding:0;font-size:14px">${esc(r.notes).replace(/\n/g, '<br>')}</div>`, { okText: '下载并更新' })) {
        const res = await follow(await api.selfupdate_apply(), {});
        if (res.status === 'ok') setTimeout(() => api.quit(), 1200);
      }
    };
    this.renderBoards();
    $('#st-addb', box).onclick = () => this.editBoard({ name: '新开发板', target: 'esp32s3', port: '', baud: 115200, jtag: 'builtin' });
  },

  renderBoards() {
    const w = $('#st-boards', this.box);
    w.innerHTML = state.boards.map((b) => `<div class="item"><span class="dot ${b.id === state.activeBoard ? 'ok' : ''}"></span>
      <div class="grow"><b>${esc(b.name)}</b> ${b.id === state.activeBoard ? '<span class="badge ok">使用中</span>' : ''}<div class="muted small">${esc((state.targets[b.target] || {}).label || b.target)} · ${esc(b.port || '未设串口')} · JTAG: ${({ builtin: '内置', 'esp-prog': 'ESP-Prog', ch347: 'CH347', bridge: 'esp-usb-bridge' })[b.jtag] || b.jtag}</div></div>
      ${b.id !== state.activeBoard ? `<button class="btn btn-sm" data-use="${b.id}">使用</button>` : ''}<button class="btn btn-sm btn-ghost" data-edit="${b.id}">编辑</button>
      ${state.boards.length > 1 ? `<button class="btn btn-sm btn-ghost btn-danger" data-del="${b.id}">${icon('trash', 'sm')}</button>` : ''}</div>`).join('');
    $$('[data-use]', w).forEach((b) => (b.onclick = async () => { await api.board_select(b.dataset.use); await refreshBoards(); this.renderBoards(); }));
    $$('[data-edit]', w).forEach((b) => (b.onclick = () => this.editBoard(state.boards.find((x) => x.id === b.dataset.edit))));
    $$('[data-del]', w).forEach((b) => (b.onclick = async () => { if (await confirmBox('删除开发板', '确定删除这个开发板设定？', { danger: true, okText: '删除' })) { await must(api.board_delete(b.dataset.del)); await refreshBoards(); this.renderBoards(); } }));
  },

  editBoard(b) {
    const body = el(`<div><div class="field"><label>名称</label><input class="input" id="eb-name" value="${esc(b.name)}"></div>
      <div class="grid c2"><div class="field"><label>芯片</label><select class="input" id="eb-target">${Object.entries(state.targets).map(([k, t]) => `<option value="${k}" ${k === b.target ? 'selected' : ''}>${t.label}</option>`).join('')}</select></div>
      <div class="field"><label>串口</label><select class="input" id="eb-port"><option value="">(未设定)</option>${state.ports.map((p) => `<option ${p.port === b.port ? 'selected' : ''}>${esc(p.port)}</option>`).join('')}${b.port && !state.ports.some((p) => p.port === b.port) ? `<option selected>${esc(b.port)}</option>` : ''}</select></div></div>
      <div class="field"><label>JTAG 介面</label><select class="input" id="eb-jtag"><option value="builtin" ${b.jtag === 'builtin' ? 'selected' : ''}>芯片内置 USB-JTAG</option><option value="esp-prog" ${b.jtag === 'esp-prog' ? 'selected' : ''}>ESP-Prog / FT2232</option><option value="ch347" ${b.jtag === 'ch347' ? 'selected' : ''}>WCH CH347</option><option value="bridge" ${b.jtag === 'bridge' ? 'selected' : ''}>ESP32-S2/S3 当除错器 (esp-usb-bridge)</option></select></div></div>`);
    const foot = el(`<div class="btn-row"><button class="btn" data-c>取消</button><button class="btn btn-primary" data-o>储存</button></div>`);
    const m = modal({ title: b.id ? '编辑开发板' : '新增开发板', body, footer: foot });
    $('[data-c]', foot).onclick = () => m.close();
    $('[data-o]', foot).onclick = async () => {
      await must(api.board_save({ ...b, name: $('#eb-name', body).value.trim() || '开发板', target: $('#eb-target', body).value, port: $('#eb-port', body).value, jtag: $('#eb-jtag', body).value }));
      m.close(); await refreshBoards(); notify('boards'); this.renderBoards();
    };
  },
};
