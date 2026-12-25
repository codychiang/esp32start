import { api } from '../api.js';
import { icon } from '../icons.js';
import { $, $$, esc, toast, copyText, modal, el } from '../ui.js';
import { state } from '../state.js';
import { go } from '../router.js';

const CAT_ICON = { 输入: 'target', 输出: 'bolt', 感测器: 'gauge', 工具: 'chart' };

export default {
  id: 'parts',
  title: '元件库',
  icon: 'package',
  async mount(box) {
    this.box = box; this.cat = '全部';
    box.innerHTML = `<div class="page-head"><div><h1>元件库</h1><p>常用感测器与周边的驱动程序，一键加入项目：自动复制驱动、设定组件依赖与脚位选单。</p></div>
      <div class="actions"><input class="input" id="pt-q" placeholder="搜寻元件…" style="width:200px"></div></div>
      <div class="seg" id="pt-cats" style="margin-bottom:16px"></div><div class="tpl-grid" id="pt-grid"></div>`;
    $('#pt-q', box).oninput = () => this.render();
  },
  async show() {
    this.parts = await api.parts_list();
    this.installed = state.activeProject ? await api.parts_installed(state.activeProject) : [];
    const cats = ['全部', ...new Set(this.parts.map((p) => p.category))];
    $('#pt-cats', this.box).innerHTML = cats.map((c) => `<button data-c="${c}" class="${c === this.cat ? 'on' : ''}">${c}</button>`).join('');
    $$('#pt-cats button', this.box).forEach((b) => (b.onclick = () => { this.cat = b.dataset.c; this.show(); }));
    this.render();
  },
  render() {
    const q = $('#pt-q', this.box).value.trim().toLowerCase();
    const list = this.parts.filter((p) => (this.cat === '全部' || p.category === this.cat) && (!q || (p.title + p.desc + p.interface).toLowerCase().includes(q)));
    $('#pt-grid', this.box).innerHTML = list.map((p) => `<div class="tpl" data-id="${p.id}">
      <div class="row"><span class="ic">${icon(CAT_ICON[p.category] || 'chip')}</span><span class="grow"></span><span class="badge">${esc(p.interface)}</span>
      ${this.installed.includes(p.id) ? `<span class="badge ok">${icon('check', 'sm')} 已加入</span>` : ''}</div>
      <b>${esc(p.title)}</b><p>${esc(p.desc)}</p><div class="muted small">${p.pins.length ? `脚位：${p.pins.map((x) => esc(x[1])).join('、')}` : '不需要脚位'}</div></div>`).join('');
    $$('[data-id]', this.box).forEach((n) => (n.onclick = () => this.detail(this.parts.find((p) => p.id === n.dataset.id))));
  },
  detail(p) {
    const has = this.installed.includes(p.id);
    const body = el(`<div><p style="color:var(--text-2);margin-top:0">${esc(p.desc)}</p>
      <div class="grid c2"><div><b class="small">接线</b><p class="small" style="color:var(--text-2)">${esc(p.hardware)}</p></div>
      <div><b class="small">脚位设定 (menuconfig)</b><p class="small mono" style="color:var(--text-2)">${p.pins.map((x) => `CONFIG_${esc(x[0])}`).join('<br>') || '—'}</p></div></div>
      <b class="small">使用方式</b><div class="prose" style="padding:0;max-width:none"><pre class="codehilite" style="padding:12px 16px"><code>${esc(p.usage)}</code></pre></div>
      ${p.managed ? `<p class="small muted">会自动加入外部组件：${esc(Object.keys(p.managed).join(', '))} (第一次编译时下载)</p>` : ''}
      ${p.sdkconfig ? `<p class="small muted">会写入 sdkconfig.defaults：${esc(p.sdkconfig.join('、'))}</p>` : ''}</div>`);
    const foot = el(`<div class="btn-row" style="width:100%">${has ? `<button class="btn btn-danger" data-rm>${icon('trash', 'sm')}从项目移除</button>` : ''}<span class="grow"></span>
      <button class="btn" data-copy>${icon('copy', 'sm')}复制范例</button>
      <button class="btn btn-primary" data-add ${state.activeProject ? '' : 'disabled'}>${icon('plus', 'sm')}${has ? '重新加入 (更新驱动)' : `加入「${esc(state.activeProject || '未选择项目')}」`}</button></div>`);
    const m = modal({ title: `${icon(CAT_ICON[p.category] || 'chip')} ${esc(p.title)}`, body, footer: foot, size: 'wide' });
    $('[data-copy]', foot).onclick = () => copyText(p.usage);
    const rm = $('[data-rm]', foot);
    if (rm) rm.onclick = async () => { await api.parts_remove(state.activeProject, p.id); toast('已移除', 'ok'); m.close(); this.show(); };
    $('[data-add]', foot).onclick = async () => {
      const r = await api.parts_add(state.activeProject, p.id);
      if (r.ok === false) return toast(r.error, 'err');
      m.close(); this.show();
      const done = el(`<div><p>已加入 <b>${esc(r.title)}</b>，修改了：</p><ul class="small mono">${r.changed.map((c) => `<li>${esc(c)}</li>`).join('')}</ul>
        <p>在 <code>main.c</code> 加入以下程序码 (已复制到剪贴簿)：</p><pre class="logview" style="min-height:0">${esc(r.usage)}</pre>
        <p class="small muted">脚位可在 menuconfig 或「引脚规划」检查。</p></div>`);
      copyText(r.usage);
      const f2 = el(`<div class="btn-row"><button class="btn" data-pins>${icon('board', 'sm')}检查引脚</button><button class="btn btn-primary" data-code>${icon('code', 'sm')}用 VS Code 打开</button></div>`);
      const m2 = modal({ title: `${icon('check')} 元件已加入`, body: done, footer: f2 });
      $('[data-pins]', f2).onclick = () => { m2.close(); go('pins'); };
      $('[data-code]', f2).onclick = () => { m2.close(); api.project_vscode(state.activeProject); };
    };
  },
};
