import { api } from '../api.js';
import { icon, emptyArt } from '../icons.js';
import { $, esc, fmtTime, fmtDur, fmtBytes, toast } from '../ui.js';
import { follow } from '../tasks.js';
import { go } from '../router.js';
import { on } from '../bus.js';
import { state, refreshProjects } from '../state.js';

export default {
  id: 'home',
  title: '首页',
  icon: 'home',
  async mount(box) {
    this.box = box;
    on('task.end', () => { if (box.classList.contains('on')) this.render(); });
  },
  show() { this.render(); },
  async render() {
    const box = this.box;
    const d = await api.dashboard();
    if (!d || d.ok === false) return;
    const idfOk = !!d.idf.active;
    const espPorts = d.ports.filter((p) => p.is_esp);
    const boardPort = d.board.port;
    const portOk = boardPort && d.ports.some((p) => p.port === boardPort);
    const last = d.history[0];
    const hour = new Date().getHours();
    const greet = hour < 6 ? '夜深了' : hour < 12 ? '早安' : hour < 18 ? '午安' : '晚安';

    box.innerHTML = `
      <div class="page-head"><div><h1>${greet}，准备好开发了吗？</h1><p>ChipForge 帮你管理 ESP-IDF、编译烧录、监视与除错。</p></div>
        <div class="actions"><button class="btn" data-go="learn">${icon('book')}教学课程</button>
        <button class="btn btn-primary" data-go="projects">${icon('plus')}新建项目</button></div></div>

      ${idfOk ? '' : `
      <div class="card" style="background:linear-gradient(135deg,var(--accent-soft),transparent 60%);border-color:var(--accent)">
        <div class="row" style="gap:20px;align-items:center">
          <div style="width:110px">${emptyArt('chip')}</div>
          <div class="grow"><h3 style="font-size:18px">第一步：安装 ESP-IDF 开发环境</h3>
          <p class="sub" style="margin:4px 0 0">安装精灵会带你一步一步完成：系统检查 → 下载 ESP-IDF → 安装工具链 → Python 环境 → USB 驱动 → 编译测试。全部装在 ChipForge 资料夹内，不会弄乱系统。</p></div>
          <button class="btn btn-primary btn-lg" data-go="wizard">${icon('wand')}开始安装</button>
        </div></div>`}

      <div class="grid c4" style="margin-top:16px">
        ${stat(idfOk ? 'ok' : 'warn', 'layers', 'ESP-IDF', idfOk ? esc(d.idf.active) : '未安装', idfOk ? `${d.idf.installed.length} 个版本已安装` : '前往安装精灵', 'update')}
        ${stat(portOk ? 'ok' : espPorts.length ? 'warn' : '', 'board', esc(d.board.name), portOk ? esc(boardPort) : (espPorts.length ? '请选择串口' : '未连接'), `${(state.targets[d.board.target] || {}).label || d.board.target}${espPorts.length ? ` · 侦测到 ${espPorts.length} 个 ESP 装置` : ''}`, 'settings')}
        ${stat(d.active_project ? 'ok' : '', 'folder', '当前项目', esc(d.active_project || '尚未选择'), `${d.projects.length} 个项目`, 'projects')}
        ${stat(last ? (last.status === 'ok' ? 'ok' : last.status === 'failed' ? 'err' : 'warn') : '', 'history', '最近作业', last ? esc(last.title.split(' · ')[0]) : '—', last ? `${last.status === 'ok' ? '成功' : last.status === 'failed' ? '失败' : '已取消'} · ${fmtTime(last.started)}` : '还没有执行过作业', 'diagnostics')}
      </div>

      ${idfOk ? `<div class="card" style="margin-top:16px" id="h-ide"><h3>${icon('terminal')}ESP-IDF 开发环境<span class="grow"></span><span class="muted small">ESP-IDF ${esc(d.idf.active)}</span></h3>
        <div class="grid c3" style="margin-top:10px">
          <div><b>ESP-IDF 终端</b><div class="muted small" style="margin:2px 0 10px">已载入环境的 PowerShell，可直接打 <code>idf.py</code></div>
            <div class="btn-row"><button class="btn btn-sm btn-primary" id="h-term">${icon('terminal', 'sm')}打开终端</button><span id="h-sc-idf"></span></div></div>
          <div><b>VS Code + ESP-IDF 扩充套件</b><div class="muted small" style="margin:2px 0 10px" id="h-ext-desc">检查中…</div>
            <div class="btn-row" id="h-ext-btns"></div></div>
          <div><b>ChipForge 捷径</b><div class="muted small" style="margin:2px 0 10px">在桌面与开始菜单建立 ChipForge 主程序捷径</div>
            <div class="btn-row"><span id="h-sc-app"></span></div></div>
        </div></div>` : ''}

      <div class="grid c2" style="margin-top:16px">
        <div class="card">
          <h3>${icon('folder')}最近项目<span class="grow"></span><button class="btn btn-sm btn-ghost" data-go="projects">全部 ${icon('chevron', 'sm')}</button></h3>
          <div class="list" id="h-projects">
            ${d.projects.length ? d.projects.map((p) => `
              <div class="item click" data-proj="${esc(p.name)}">
                <span class="badge ${p.built ? 'ok' : ''}">${esc(p.target)}</span>
                <div class="grow"><b>${esc(p.name)}</b><div class="muted small ellipsis">${esc(p.template || '')}</div></div>
                <span class="muted small">${p.app_size ? fmtBytes(p.app_size) : '未编译'}</span>
              </div>`).join('') : `<div class="empty" style="padding:20px">${emptyArt('box')}<h4>还没有项目</h4><p class="small">从模板库建立第一个项目吧</p></div>`}
          </div>
        </div>
        <div class="card">
          <h3>${icon('history')}操作历史<span class="grow"></span><button class="btn btn-sm btn-ghost" id="h-all">全部 ${icon('chevron', 'sm')}</button></h3>
          <div class="list">
            ${d.history.length ? d.history.map((h) => `
              <div class="item click" data-log="${esc(h.log_file)}">
                <span class="dot ${h.status === 'ok' ? 'ok' : h.status === 'failed' ? 'err' : 'warn'}"></span>
                <div class="grow ellipsis">${esc(h.title)}</div>
                <span class="muted small">${fmtDur(h.duration)}</span>
                <span class="muted small" style="width:86px;text-align:right">${fmtTime(h.started)}</span>
              </div>`).join('') : '<div class="empty" style="padding:20px"><p class="small">尚无纪录</p></div>'}
          </div>
        </div>
      </div>

      <div class="grid c3" style="margin-top:16px">
        ${tip('mic', 'AI 语音入门', '从 I2S 麦克风录音、播放，到 ESP-SR 唤醒词与云端语音助手。', 'learn')}
        ${tip('wave', '音频示波器', '即时看到麦克风波形、音量与频谱，快速排查接线与噪音。', 'audio')}
        ${tip('bug', '崩溃自动解码', '板子 Guru Meditation 时，监视器自动显示出错的文件与行号。', 'monitor')}
      </div>`;

    box.querySelectorAll('[data-go]').forEach((b) => (b.onclick = () => go(b.dataset.go)));
    box.querySelectorAll('[data-proj]').forEach((b) => (b.onclick = async () => {
      await api.project_select(b.dataset.proj); await refreshProjects(); go('projects');
    }));
    box.querySelectorAll('[data-log]').forEach((b) => (b.onclick = () => showLog(b.dataset.log)));
    $('#h-all', box).onclick = () => go('diagnostics', { tab: 'history' });
    if (idfOk) this.renderIde();
  },

  async renderIde() {
    const box = this.box;
    $('#h-term', box).onclick = async () => { const r = await api.ide_terminal(state.activeProject || null); if (r.ok === false) toast(r.error, 'err'); };
    const st = await api.ide_status();
    if (!st || st.ok === false || !$('#h-ide', box)) return;
    const sc = st.shortcuts || {};
    shortcutBtn($('#h-sc-idf', box), ['idf_terminal'], sc.idf, '建立桌面捷径');
    shortcutBtn($('#h-sc-app', box), ['chipforge'], sc.app, '建立 ChipForge 捷径');
    const desc = $('#h-ext-desc', box); const btns = $('#h-ext-btns', box);
    if (!st.vscode) {
      desc.innerHTML = '没有找到 VS Code';
      btns.innerHTML = `<button class="btn btn-sm">${icon('external', 'sm')}下载 VS Code</button>`;
      btns.querySelector('button').onclick = () => api.open_url('https://code.visualstudio.com/');
    } else if (!st.extension) {
      desc.innerHTML = '尚未安装 ESP-IDF 扩充套件 (安装后直接使用 ChipForge 装好的 ESP-IDF，不会重复下载)';
      btns.innerHTML = `<button class="btn btn-sm btn-primary">${icon('download', 'sm')}安装扩充套件</button>`;
      btns.querySelector('button').onclick = async () => { await follow(await api.ide_install_extension(), {}); this.renderIde(); };
    } else {
      desc.innerHTML = `扩充套件 v${esc(st.extension)} · 已连接 ChipForge 的 ESP-IDF`;
      btns.innerHTML = `<button class="btn btn-sm btn-primary">${icon('code', 'sm')}用 VS Code 打开目前项目</button>`;
      btns.querySelector('button').onclick = async () => {
        if (!state.activeProject) return toast('请先选择项目', 'warn');
        const r = await api.project_vscode(state.activeProject); if (r.ok === false) toast(r.error, 'err');
      };
    }
  },
};

async function shortcutBtn(el_, kinds, has, label) {
  el_.innerHTML = has ? `<span class="badge ok">${icon('check', 'sm')} 桌面捷径已建立</span>` : `<button class="btn btn-sm">${icon('plus', 'sm')}${label}</button>`;
  const b = el_.querySelector('button');
  if (b) b.onclick = async () => {
    const r = await api.ide_shortcuts(kinds);
    if (r.ok === false) return toast(r.error, 'err');
    toast('已建立桌面与开始菜单捷径', 'ok');
    shortcutBtn(el_, kinds, true, label);
  };
}

function stat(kind, ic, label, val, sub, target) {
  return `<div class="card click" style="cursor:pointer" onclick="location.hash='#/${target}'"><div class="stat">
    <div class="ic ${kind}">${icon(ic, 'lg')}</div>
    <div class="grow" style="min-width:0"><div class="lbl">${label}</div><div class="val ellipsis">${val}</div><div class="muted small ellipsis">${sub}</div></div></div></div>`;
}

function tip(ic, title, text, target) {
  return `<div class="card" style="cursor:pointer" onclick="location.hash='#/${target}'"><div class="stat"><div class="ic">${icon(ic)}</div>
    <div><b>${title}</b><div class="muted small" style="margin-top:2px">${text}</div></div></div></div>`;
}

export async function showLog(file) {
  const { modal } = await import('../ui.js');
  const r = await api.task_log(file);
  const m = modal({ title: '作业日志', size: 'wide', body: `<div class="logview" style="max-height:65vh">${esc(r.text || r.error || '')}</div>` });
  const v = m.body.querySelector('.logview');
  v.scrollTop = v.scrollHeight;
}
