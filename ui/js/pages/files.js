import { api } from '../api.js';
import { icon, emptyArt } from '../icons.js';
import { $, $$, el, esc, toast, confirmBox, promptBox, modal, fmtBytes } from '../ui.js';
import { follow } from '../tasks.js';
import { state } from '../state.js';
import { mon, openMonitor } from './monitor.js';
import { go } from '../router.js';
import { createHexView, b64ToBytes } from '../hexview.js';

const TEXT_EXT = /\.(txt|json|csv|log|ini|cfg|conf|html?|css|js|md|xml|yaml|yml)$/i;

export default {
  id: 'files',
  title: '档案管理',
  icon: 'folder',
  async mount(box) {
    this.box = box; this.dir = '/data';
    box.innerHTML = `<div class="page-head"><div><h1>档案管理</h1><p>程序执行中，直接管理板子 SPIFFS 档案系统里的档案：上传、下载、预览、编辑、删除。</p></div>
      <div class="actions"><button class="btn" id="fm-new">${icon('file', 'sm')}新增文字档</button><button class="btn" id="fm-up">${icon('upload', 'sm')}上传</button><button class="btn btn-primary" id="fm-re">${icon('refresh', 'sm')}重新整理</button></div></div>
      <div id="fm-body"></div>`;
    $('#fm-re', box).onclick = () => this.refresh();
    $('#fm-up', box).onclick = async () => { const r = await api.fs_upload(this.dir); if (r.cancelled) return; if (r.ok === false) return toast(r.error, 'err'); await follow(r, {}); this.refresh(); };
    $('#fm-new', box).onclick = async () => {
      const n = await promptBox('新增文字档', '档名', 'config.json'); if (!n) return;
      this.edit(`${this.dir}/${n}`, '');
    };
    // 拖放上传
    box.addEventListener('dragover', (e) => { e.preventDefault(); box.classList.add('drop'); });
    box.addEventListener('dragleave', (e) => { if (e.target === box) box.classList.remove('drop'); });
    box.addEventListener('drop', async (e) => {
      e.preventDefault(); box.classList.remove('drop');
      for (const f of e.dataTransfer.files) {
        if (f.size > 1024 * 1024) { toast(`${f.name} 超过 1 MB，请用「上传」按钮`, 'warn'); continue; }
        const buf = new Uint8Array(await f.arrayBuffer()); let s = '';
        for (let i = 0; i < buf.length; i += 0x8000) s += String.fromCharCode(...buf.subarray(i, i + 0x8000));
        toast(`上传 ${f.name}…`, 'info');
        const r = await api.fs_write_b64(`${this.dir}/${f.name}`, btoa(s));
        if (r.ok === false) { toast(r.error, 'err'); break; }
      }
      this.refresh();
    });
  },
  show() { this.refresh(); },

  async refresh() {
    const c = $('#fm-body', this.box);
    const st = await api.monitor_status();  // 以后端为准
    if (!st.open && !mon.open) return this.notConnected(c);
    c.innerHTML = '<div class="card"><div class="skel" style="height:160px"></div></div>';
    const [info, list] = await Promise.all([api.fs_info(), api.fs_ls(this.dir)]);
    if (info.ok === false || list.ok === false) return this.notConnected(c, (info.ok === false ? info : list).error);
    const pct = info.total ? (info.used / info.total) * 100 : 0;
    c.innerHTML = `<div class="card"><div class="row"><div class="stat grow"><div class="ic ok">${icon('folder', 'lg')}</div><div><div class="lbl">${esc(info.fs?.toUpperCase())} · ${esc(info.base)}</div>
      <div class="val">${fmtBytes(info.used)} / ${fmtBytes(info.total)}</div><div class="muted small">剩余 ${fmtBytes(info.total - info.used)} · 板子可用内存 ${fmtBytes(info.heap)}</div></div></div>
      <div style="width:40%"><div class="progress" style="height:10px"><i style="width:${pct}%;${pct > 90 ? 'background:var(--err)' : ''}"></i></div><div class="muted small" style="text-align:right">${pct.toFixed(0)}%</div></div></div></div>
      <div class="card pad0"><table class="tbl"><tr><th style="padding-left:18px">名称</th><th>大小</th><th style="text-align:right;padding-right:18px">操作</th></tr>
      ${list.length ? list.map((f, i) => `<tr><td style="padding-left:18px">${icon(f.dir ? 'folder' : 'file', 'sm')} <b>${esc(f.name)}</b></td><td class="muted">${f.dir ? '' : fmtBytes(f.size)}</td>
        <td style="text-align:right;padding-right:18px;white-space:nowrap"><button class="btn btn-sm btn-ghost" data-v="${i}">${icon('search', 'sm')}${TEXT_EXT.test(f.name) ? '检视 / 编辑' : '检视'}</button>
        <button class="btn btn-sm btn-ghost" data-d="${i}">${icon('download', 'sm')}下载</button><button class="btn btn-sm btn-ghost" data-r="${i}">改名</button>
        <button class="btn btn-sm btn-ghost btn-danger" data-x="${i}">${icon('trash', 'sm')}</button></td></tr>`).join('')
        : `<tr><td colspan="3"><div class="empty" style="padding:24px">${emptyArt('box')}<h4>没有档案</h4><p class="small">按「上传」或直接把档案拖进这个视窗。</p></div></td></tr>`}</table></div>
      <p class="muted small">档案会透过串口传输 (约 5~10 KB/s)。SPIFFS 没有真正的资料夹，档名可以包含 / 。</p>`;
    const F = (b, k) => `${this.dir}/${list[b.dataset[k]].name}`;
    $$('[data-v]', c).forEach((b) => (b.onclick = () => this.view(F(b, 'v'))));
    $$('[data-d]', c).forEach((b) => (b.onclick = async () => { const r = await follow(await api.fs_download(F(b, 'd')), {}); if (r.status === 'ok' && r.result?.file) api.reveal(r.result.file); }));
    $$('[data-r]', c).forEach((b) => (b.onclick = async () => {
      const old = list[b.dataset.r].name; const n = await promptBox('改名', '新的档名', old); if (!n || n === old) return;
      const r = await api.fs_mv(`${this.dir}/${old}`, `${this.dir}/${n}`); if (r.ok === false) toast(r.error, 'err'); this.refresh();
    }));
    $$('[data-x]', c).forEach((b) => (b.onclick = async () => {
      if (!(await confirmBox('删除档案', `删除板子上的 <b>${esc(list[b.dataset.x].name)}</b>？`, { danger: true, okText: '删除' }))) return;
      const r = await api.fs_rm(F(b, 'x')); if (r.ok === false) toast(r.error, 'err'); this.refresh();
    }));
  },

  notConnected(c, err) {
    c.innerHTML = `<div class="card"><div class="empty">${emptyArt('box')}<h4>${err ? '板子没有回应' : '尚未连线'}</h4>
      <p class="small">${err ? esc(err) : '档案管理透过串口监视器与板子沟通。'}</p>
      <ol class="small" style="text-align:left;max-width:560px;margin:10px auto;color:var(--text-2)">
        <li>分区表需要 <code>storage</code> 分区 (项目 → 分区表 → 套用「OTA 双分区 + 档案系统」)</li>
        <li>元件库加入「档案管理服务」，并在 <code>app_main</code> 呼叫 <code>cf_fileshell_start();</code></li>
        <li>编译烧录后连线监视器，回到这里按「重新整理」</li></ol>
      <div class="btn-row" style="justify-content:center"><button class="btn" id="fm-part">${icon('package', 'sm')}加入「档案管理服务」到 ${esc(state.activeProject || '目前项目')}</button>
      <button class="btn btn-primary" id="fm-conn">${icon('play', 'sm')}连线监视器</button></div></div></div>`;
    $('#fm-conn', c).onclick = async () => { if (mon.open || (await openMonitor())) setTimeout(() => this.refresh(), 1500); };
    $('#fm-part', c).onclick = async () => {
      if (!state.activeProject) return go('projects');
      const r = await api.parts_add(state.activeProject, 'fileshell');
      if (r.ok === false) return toast(r.error, 'err');
      navigator.clipboard?.writeText('cf_fileshell_start();');
      toast('已加入。cf_fileshell_start(); 已复制，贴到 app_main 后按 F5', 'ok', '档案管理服务');
    };
  },

  async view(path) {
    const r = await api.fs_preview(path);
    if (r.ok === false) return toast(r.error, 'err');
    if (!r.binary) return this.edit(path, r.text, r.truncated);
    const hv = createHexView({ height: 420, name: path.split('/').pop() });
    hv.load(b64ToBytes(r.b64), 0, path);
    modal({ title: `${icon('file')} ${esc(path)}`, body: hv.el, size: 'wide' });
  },

  edit(path, text, truncated) {
    const body = el(`<div>${truncated ? '<div class="small warn-t" style="margin-bottom:6px">档案超过 32 KB，只显示前面部分，不能编辑。</div>' : ''}<textarea class="input mono" style="width:100%;height:56vh;font-size:13px">${esc(text)}</textarea></div>`);
    const foot = el(`<div class="btn-row"><span class="muted small grow" data-n></span><button class="btn" data-c>关闭</button><button class="btn btn-primary" data-s ${truncated ? 'disabled' : ''}>${icon('upload', 'sm')}存到板子</button></div>`);
    const m = modal({ title: `${icon('file')} ${esc(path)}`, body, footer: foot, size: 'wide' });
    const ta = $('textarea', body);
    const count = () => { $('[data-n]', foot).textContent = `${new TextEncoder().encode(ta.value).length.toLocaleString()} bytes`; };
    ta.oninput = count; count();
    if (/\.json$/i.test(path)) ta.addEventListener('blur', () => { try { JSON.parse(ta.value || '{}'); } catch (e) { toast(`JSON 格式错误：${e.message}`, 'warn'); } });
    $('[data-c]', foot).onclick = () => m.close();
    $('[data-s]', foot).onclick = async () => {
      const r = await api.fs_write_text(path, ta.value);
      if (r.ok === false) return toast(r.error, 'err');
      toast('已存到板子', 'ok'); m.close(); this.refresh();
    };
  },
};
