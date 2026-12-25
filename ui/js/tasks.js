// 作业 (Task) 追踪: 日志串流、进度、提示卡片, 以及底部全局作业列
import { on } from './bus.js';
import { api } from './api.js';
import { $, el, esc, toast, fmtDur } from './ui.js';
import { icon } from './icons.js';

const MAX_LINES = 4000;

export function appendLog(view, { line, level = 'out', transient = false }) {
  if (!view) return;
  const atBottom = view.scrollHeight - view.scrollTop - view.clientHeight < 40;
  const last = view.lastElementChild;
  if (last && last.dataset.tr === '1') last.remove();
  const d = document.createElement('div');
  d.textContent = line.replace(/\x1b\[[0-9;]*[A-Za-z]/g, '');
  d.className = transient ? 'l-tr' : `l-${level}`;
  if (transient) d.dataset.tr = '1';
  view.appendChild(d);
  while (view.childElementCount > MAX_LINES) view.firstElementChild.remove();
  if (atBottom) view.scrollTop = view.scrollHeight;
}

export function hintCard(h) {
  const n = el(`<div class="hint ${h.severity === 'warn' ? 'warn' : ''}">
    <span class="${h.severity === 'warn' ? 'warn-t' : 'err-t'}">${icon(h.severity === 'warn' ? 'alert' : 'error')}</span>
    <div class="grow"><div class="row"><div class="t grow">${esc(h.title)}</div><button class="btn btn-ghost btn-sm ai-btn" title="请 AI 依你的项目详细解释">${icon('sparkles', 'sm')}AI 解释</button></div>
    <div class="c">${esc(h.cause)}</div><div class="f">${esc(h.fix)}</div>${h.line ? `<div class="ln">${esc(h.line)}</div>` : ''}</div></div>`);
  n.querySelector('.ai-btn').onclick = () => {
    sessionStorage.setItem('cf-ai-pending', JSON.stringify({ attach: { kind: 'hint', data: h }, text: '' }));
    location.hash = '#/ai';
  };
  return n;
}

/**
 * 追踪一个作业. start = api 回传 {ok, task}. opts: {log, progress, text, hints, onDiag, onEnd}
 * 回传 Promise<task.end 资料>
 */
export function follow(start, opts = {}) {
  if (!start || start.ok === false) {
    toast(start?.error || '无法启动作业', 'err');
    return Promise.resolve({ status: 'failed', error: start?.error });
  }
  const id = start.task.id;
  const offs = [];
  if (opts.log) opts.log.innerHTML = '';
  if (opts.hints) opts.hints.innerHTML = '';
  setProgress(opts.progress, null);
  return new Promise((resolve) => {
    offs.push(on('task.log', (d) => { if (d.id === id) appendLog(opts.log, d); }));
    offs.push(on('task.progress', (d) => {
      if (d.id !== id) return;
      setProgress(opts.progress, d.pct);
      if (opts.text && d.text) opts.text.textContent = d.text;
    }));
    offs.push(on('task.hint', (d) => { if (d.id === id && opts.hints) opts.hints.prepend(hintCard(d)); }));
    offs.push(on('build.diag', (d) => { if (d.id === id && opts.onDiag) opts.onDiag(d); }));
    offs.push(on('task.end', (d) => {
      if (d.id !== id) return;
      offs.forEach((f) => f());
      if (d.status === 'ok') setProgress(opts.progress, 100);
      opts.onEnd && opts.onEnd(d);
      resolve(d);
    }));
  });
}

export function setProgress(bar, pct) {
  if (!bar) return;
  const i = bar.querySelector('i');
  if (pct == null) { bar.classList.add('indet'); i.style.width = ''; }
  else { bar.classList.remove('indet'); i.style.width = `${Math.max(0, Math.min(100, pct))}%`; }
}

// ---------------------------------------------------------------- 全局作业列
export function initTaskbar() {
  const bar = $('#taskbar');
  const log = $('#task-log');
  const hints = $('#task-hints');
  let current = null;
  let hideTimer = null;
  $('#task-toggle').onclick = () => bar.classList.toggle('open');
  $('#task-close').innerHTML = icon('x', 'sm');
  $('#task-close').onclick = () => { bar.classList.remove('has', 'open'); };
  $('#task-cancel').onclick = async () => { if (current) await api.task_cancel(current); };

  on('task.start', (t) => {
    current = t.id;
    clearTimeout(hideTimer);
    bar.classList.add('has');
    $('#task-title').textContent = t.title;
    $('#task-text').textContent = '';
    $('#task-dot').className = 'dot run';
    $('#task-cancel').disabled = false;
    log.innerHTML = ''; hints.innerHTML = '';
    setProgress($('#task-progress'), null);
  });
  on('task.log', (d) => { if (d.id === current) appendLog(log, d); });
  on('task.progress', (d) => {
    if (d.id !== current) return;
    setProgress($('#task-progress'), d.pct);
    if (d.text) $('#task-text').textContent = d.text;
  });
  on('task.hint', (d) => {
    if (d.id !== current) return;
    hints.prepend(hintCard(d));
    bar.classList.add('open');
  });
  on('task.end', (d) => {
    if (d.id !== current) return;
    $('#task-cancel').disabled = true;
    const dur = d.ended && d.started ? fmtDur(d.ended - d.started) : '';
    if (d.status === 'ok') {
      $('#task-dot').className = 'dot ok';
      setProgress($('#task-progress'), 100);
      $('#task-text').textContent = `完成 · ${dur}`;
      toast(`${d.title} 完成 (${dur})`, 'ok');
      if (!bar.classList.contains('open')) hideTimer = setTimeout(() => bar.classList.remove('has'), 6000);
    } else if (d.status === 'cancelled') {
      $('#task-dot').className = 'dot warn';
      $('#task-text').textContent = '已取消';
    } else {
      $('#task-dot').className = 'dot err';
      $('#task-text').textContent = d.error || '失败';
      toast(d.error || '作业失败', 'err', d.title);
      bar.classList.add('open');
    }
  });
}
