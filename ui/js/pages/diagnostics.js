import { api, must } from '../api.js';
import { icon } from '../icons.js';
import { $, $$, esc, toast, statusIcon, fmtTime, fmtDur, confirmBox } from '../ui.js';
import { follow } from '../tasks.js';
import { go } from '../router.js';
import { showLog } from './home.js';

export default {
  id: 'diagnostics',
  title: '环境诊断',
  icon: 'stethoscope',
  async mount(box) {
    this.box = box;
    this.tab = 'checks';
    box.innerHTML = `
      <div class="page-head"><div><h1>环境诊断</h1><p>一键检查 ESP-IDF、工具链、Python、串口与驱动，并提供修复。</p></div>
        <div class="actions"><button class="btn" id="dx-report">${icon('zip', 'sm')}打包诊断报告</button><button class="btn btn-primary" id="dx-run">${icon('refresh', 'sm')}重新诊断</button></div></div>
      <div class="tabs"><button data-t="checks">${icon('stethoscope', 'sm')}检查清单</button><button data-t="history">${icon('history', 'sm')}操作历史</button><button data-t="kb">${icon('book', 'sm')}错误知识库</button></div>
      <div id="dx-body"></div>`;
    $$('.tabs button', box).forEach((b) => (b.onclick = () => { this.tab = b.dataset.t; this.render(); }));
    $('#dx-run', box).onclick = () => { this.tab = 'checks'; this.render(true); };
    $('#dx-report', box).onclick = async () => {
      const r = await must(api.diag_report());
      toast('报告已建立 (已移除使用者名称)', 'ok');
      api.reveal(r.path);
    };
  },
  show(params) { if (params?.tab) this.tab = params.tab; this.render(!this.loaded); },

  async render(rerun = false) {
    $$('.tabs button', this.box).forEach((b) => b.classList.toggle('on', b.dataset.t === this.tab));
    const c = $('#dx-body', this.box);
    if (this.tab === 'checks') {
      if (rerun || !this.results) {
        c.innerHTML = `<div class="card">${'<div class="skel" style="height:40px;margin:10px 0"></div>'.repeat(8)}<p class="muted small">正在检查工具链与 Python 环境，约需 10~30 秒…</p></div>`;
        this.results = await api.diag_run();
        this.loaded = true;
      }
      const groups = {};
      for (const x of this.results) (groups[x.group] ||= []).push(x);
      const errs = this.results.filter((x) => x.status === 'error').length;
      const warns = this.results.filter((x) => x.status === 'warn').length;
      c.innerHTML = `<div class="card" style="margin-bottom:16px"><div class="stat"><div class="ic ${errs ? 'err' : warns ? 'warn' : 'ok'}">${icon(errs ? 'error' : warns ? 'alert' : 'shield', 'lg')}</div>
        <div><div class="val">${errs ? `${errs} 个问题需要处理` : warns ? `一切正常，有 ${warns} 个提醒` : '一切正常 🎉'}</div><div class="muted small">共 ${this.results.length} 项检查</div></div></div></div>
        ${Object.entries(groups).map(([g, items]) => `<div class="card"><h3>${esc(g)}</h3>${items.map((x, i) => `<div class="check-row">${statusIcon(x.status)}
          <div class="grow" style="min-width:0"><b>${esc(x.title)}</b><div class="muted small" style="word-break:break-all">${esc(x.detail)}</div></div>
          ${x.fix ? `<button class="btn btn-sm ${x.status === 'error' ? 'btn-primary' : ''}" data-g="${esc(g)}" data-i="${i}">${esc(x.fix.label)}</button>` : ''}</div>`).join('')}</div>`).join('')}`;
      $$('[data-i]', c).forEach((b) => (b.onclick = async () => {
        const x = groups[b.dataset.g][b.dataset.i];
        const f = x.fix;
        if (f.type === 'link') return api.open_url(f.url);
        if (f.type === 'goto') return go(f.page);
        if (f.type === 'kill') {
          if (!(await confirmBox('结束程序', `确定结束这些占用串口的程序？(PID ${f.pids.join(', ')})`, { danger: true, okText: '结束' }))) return;
          await api.diag_kill(f.pids); return this.render(true);
        }
        const r = await api.diag_fix(f.action);
        if (r.task) { b.disabled = true; await follow(r, {}); this.render(true); }
        else { toast(r.ok ? '已修复' : (r.error || '修复失败'), r.ok ? 'ok' : 'err'); this.render(true); }
      }));
    } else if (this.tab === 'history') {
      const h = await api.history();
      c.innerHTML = `<div class="card pad0"><table class="tbl"><tr><th style="padding-left:18px">作业</th><th>结果</th><th>用时</th><th>时间</th><th></th></tr>
        ${h.map((x) => `<tr><td style="padding-left:18px"><b>${esc(x.title)}</b>${x.error ? `<div class="err-t small">${esc(x.error)}</div>` : ''}</td>
        <td><span class="badge ${x.status === 'ok' ? 'ok' : x.status === 'failed' ? 'err' : 'warn'}">${{ ok: '成功', failed: '失败', cancelled: '取消' }[x.status] || x.status}</span></td>
        <td class="small muted">${fmtDur(x.duration)}</td><td class="small muted">${fmtTime(x.started)}</td><td><button class="btn btn-sm btn-ghost" data-log="${esc(x.log_file)}">日志</button></td></tr>`).join('') || '<tr><td colspan="5" class="empty">尚无纪录</td></tr>'}</table></div>`;
      $$('[data-log]', c).forEach((b) => (b.onclick = () => showLog(b.dataset.log)));
    } else {
      const kb = await api.error_kb();
      c.innerHTML = `<input class="input" id="kb-q" placeholder="搜寻错误讯息或关键字…" style="width:100%;margin-bottom:14px"><div id="kb-list"></div>`;
      const render = (q = '') => {
        const ql = q.toLowerCase();
        $('#kb-list', c).innerHTML = kb.filter((k) => !ql || (k.title + k.cause + k.fix + k.pattern).toLowerCase().includes(ql))
          .map((k) => `<div class="hint ${k.severity === 'warn' ? 'warn' : ''}"><div class="grow"><div class="t">${esc(k.title)}</div><div class="c">${esc(k.cause)}</div><div class="f">${esc(k.fix)}</div><div class="ln">匹配：${esc(k.pattern)}</div></div></div>`).join('');
      };
      $('#kb-q', c).oninput = (e) => render(e.target.value);
      render();
    }
  },
};
