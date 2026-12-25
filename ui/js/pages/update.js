import { api, must } from '../api.js';
import { icon } from '../icons.js';
import { $, $$, esc, toast, confirmBox, fmtTime } from '../ui.js';
import { follow } from '../tasks.js';
import { refreshIdf } from '../state.js';

export default {
  id: 'update',
  title: '更新环境',
  icon: 'download',
  async mount(box) {
    this.box = box;
    box.innerHTML = `<div class="page-head"><div><h1>更新开发环境</h1><p>一键安装新版 ESP-IDF。旧版本会保留，可随时切回 (回退)。</p></div>
      <div class="actions"><button class="btn" id="up-re">${icon('refresh', 'sm')}检查更新</button></div></div><div id="up-body"></div>`;
    $('#up-re', box).onclick = () => this.render();
  },
  show() { this.render(); },

  async render() {
    const c = $('#up-body', this.box);
    c.innerHTML = '<div class="card"><div class="skel" style="height:120px"></div></div>';
    const r = await api.update_check();
    if (r.ok === false) { c.innerHTML = `<div class="hint"><div class="grow">${esc(r.error)}</div></div>`; return; }
    const sug = r.suggestion;
    c.innerHTML = `
      ${sug && sug.kind === 'patch' ? `<div class="card" style="border-color:var(--accent);background:linear-gradient(135deg,var(--accent-soft),transparent 60%)"><div class="row">
        <div class="stat grow"><div class="ic">${icon('sparkles', 'lg')}</div><div><div class="lbl">有修正版可用</div><div class="val">${esc(r.active)} → ${esc(sug.version)}</div><div class="muted small">${esc(sug.note)}</div></div></div>
        <button class="btn btn-primary btn-lg" data-install="${esc(sug.version)}">${icon('download')}一键更新</button></div></div>`
        : sug ? `<div class="card"><div class="row"><div class="stat grow"><div class="ic ok">${icon('check', 'lg')}</div><div><div class="val">目前版本 ${esc(r.active)} 是该系列最新修正版</div>
        <div class="muted small">另有${sug.kind === 'major' ? '大' : '新'}版本 ${esc(sug.version)} 可安装。${sug.kind === 'major' ? '大版本可能有 API 变动，ESP-SR 等组件不一定已支持，建议先另外安装测试，旧版本会保留。' : esc(sug.note)}</div></div></div>
        <button class="btn" data-install="${esc(sug.version)}">${icon('download', 'sm')}安装 ${esc(sug.version)}</button></div></div>`
        : r.active ? `<div class="card"><div class="stat"><div class="ic ok">${icon('check', 'lg')}</div><div><div class="val">已是最新版本</div><div class="muted small">使用中：ESP-IDF ${esc(r.active)}${r.online ? '' : ' (离线，无法检查)'}</div></div></div></div>` : ''}
      <div class="grid c2" style="margin-top:16px">
        <div class="card"><h3>${icon('layers')}已安装版本</h3><div class="list">
          ${r.installed.length ? r.installed.map((v) => `<div class="item"><span class="dot ${v.version === r.active ? 'ok' : ''}"></span>
            <div class="grow"><b>${esc(v.version)}</b> ${v.version === r.active ? '<span class="badge ok">使用中</span>' : ''}<div class="muted small mono ellipsis">${esc(v.path)}</div>
            <div class="muted small">${(v.targets || []).join(', ')} ${v.installed_at ? '· ' + fmtTime(v.installed_at) : ''}</div></div>
            ${v.version !== r.active ? `<button class="btn btn-sm" data-switch="${esc(v.version)}">切换</button><button class="btn btn-sm btn-ghost btn-danger" data-rm="${esc(v.version)}">${icon('trash', 'sm')}</button>` : ''}</div>`).join('') : '<div class="muted">尚未安装</div>'}
        </div></div>
        <div class="card"><h3>${icon('download')}可安装版本</h3><div class="list">
          ${r.available.map((v) => `<div class="item"><b class="grow">${esc(v)}</b>${v === r.recommended ? '<span class="badge acc">推荐</span>' : ''}${v === r.latest ? '<span class="badge info">最新</span>' : ''}
            ${r.installed.some((x) => x.version === v) ? '<span class="badge ok">已安装</span>' : `<button class="btn btn-sm" data-install="${esc(v)}">安装</button>`}</div>`).join('')}
        </div></div></div>
      <div class="card" id="up-task" style="display:none;margin-top:16px"><h3 id="up-title"></h3><div class="progress" id="up-prog"><i></i></div><div class="muted small" id="up-text" style="margin:6px 0"></div><div id="up-hints"></div><div class="logview" id="up-log" style="height:240px"></div></div>
      <div class="grid c2" style="margin-top:16px">
        <div class="card"><h3>${icon('package')}ChipForge 自己的套件</h3><p class="sub">更新 pywebview、pyserial、esptool 等 (在 ChipForge 专用的 .venv 中)。</p><button class="btn" id="up-pkg">${icon('refresh', 'sm')}更新套件</button></div>
        <div class="card"><h3>${icon('trash')}清理下载暂存</h3><p class="sub">删除 .cache\\downloads 中已解压的 ESP-IDF zip (每个约 1.4 GB)。</p><button class="btn" id="up-clean">清理</button></div></div>`;
    const runTask = async (start) => {
      if (start.ok === false && !start.task) return toast(start.error, 'err');
      $('#up-task', c).style.display = '';
      $('#up-title', c).textContent = start.task.title;
      $('#up-task', c).scrollIntoView({ behavior: 'smooth' });
      await follow(start, { log: $('#up-log', c), progress: $('#up-prog', c), text: $('#up-text', c), hints: $('#up-hints', c) });
      await refreshIdf();
    };
    $$('[data-install]', c).forEach((b) => (b.onclick = async () => {
      if (!(await confirmBox('安装 ESP-IDF', `下载并安装 <b>${esc(b.dataset.install)}</b> (约 1.4 GB + 工具链)。完成后会设为使用中版本，旧版本保留。`, { okText: '开始安装' }))) return;
      await runTask(await api.update_install(b.dataset.install, true)); this.render();
    }));
    $$('[data-switch]', c).forEach((b) => (b.onclick = async () => { await must(api.update_switch(b.dataset.switch)); toast(`已切换到 ${b.dataset.switch}，建议对项目执行「完全清除」后再编译`, 'ok'); await refreshIdf(); this.render(); }));
    $$('[data-rm]', c).forEach((b) => (b.onclick = async () => {
      if (!(await confirmBox('移除版本', `确定移除 ESP-IDF <b>${esc(b.dataset.rm)}</b>？`, { danger: true, okText: '移除' }))) return;
      await runTask(await api.update_remove(b.dataset.rm)); this.render();
    }));
    $('#up-pkg', c).onclick = async () => runTask(await api.update_packages());
    $('#up-clean', c).onclick = async () => { const x = await api.clean_downloads(); toast(`已释放 ${x.freed_mb} MB`, 'ok'); };
  },
};
