// 健康监看：事件时间轴、重开机循环、log 统计、触发条件、长时间测试报告
import { api } from '../api.js';
import { on } from '../bus.js';
import { icon, emptyArt } from '../icons.js';
import { $, $$, esc, toast, modal, fmtBytes, fmtDur } from '../ui.js';
import { openMonitor, mon } from './monitor.js';
import { setBadge } from '../router.js';

const KIND = {
  boot: ['开机', 'info'], crash: ['当机', 'err'], wdt: ['看门狗', 'err'], brownout: ['掉电', 'err'], bootloop: ['重开机循环', 'err'],
  wifi_up: ['Wi-Fi 连线', 'ok'], wifi_ip: ['取得 IP', 'ok'], wifi_down: ['Wi-Fi 断线', 'warn'], mem: ['内存', 'warn'], error: ['错误 log', 'warn'], trigger: ['触发', 'info'],
};
const BOOT_BAD = (e) => e.kind === 'boot' && !['power', 'tool', 'sleep'].includes(e.sub);
const ACTIONS = { toast: '跳出通知', sound: '音效', pause: '暂停监视器画面', snapshot: '保存前后 70 行 log' };

export default {
  id: 'health',
  title: '健康监看',
  icon: 'heart',
  async mount(box) {
    this.box = box;
    this.events = []; this.stats = null; this.filter = 'all';
    box.innerHTML = `<div class="page-head"><div><h1>健康监看</h1><p>自动从串口输出抓出重开机原因、当机、看门狗、掉电、Wi-Fi 断线与错误 log，侦测重开机循环；可设定触发条件，长时间测试后汇出报告。</p></div>
      <div class="actions"><button class="btn" id="hl-clear">${icon('trash', 'sm')}清除统计</button><button class="btn" id="hl-report">${icon('file', 'sm')}汇出报告</button><button class="btn btn-primary" id="hl-conn"></button></div></div>
      <div class="grid c4" id="hl-cards"></div>
      <div class="split" style="margin-top:16px">
        <div class="card"><h3>${icon('history')}事件时间轴<span class="grow"></span><span class="seg" id="hl-filter">
          <button data-f="all" class="on">全部</button><button data-f="bad">异常</button><button data-f="wifi">网络</button><button data-f="error">错误</button></span></h3><div id="hl-events" style="max-height:440px;overflow:auto"></div></div>
        <div class="card"><h3>${icon('chart')}Log 统计 (依 TAG)<span class="grow"></span><span class="small muted" id="hl-levels"></span></h3><div id="hl-tags" style="max-height:440px;overflow:auto"></div></div>
      </div>
      <div class="card" style="margin-top:16px"><h3>${icon('target')}触发条件<span class="grow"></span><button class="btn btn-sm" id="hl-addt">${icon('plus', 'sm')}新增</button></h3>
        <p class="small muted" style="margin:0 0 8px">输出中出现指定文字时提醒你，例如 <code>ESP_ERR_TIMEOUT</code>、<code>温度过高</code>。适合长时间测试时抓偶发问题。</p><div id="hl-trig"></div></div>`;
    $('#hl-conn', box).onclick = async () => { if (mon.open) await api.monitor_close(); else await openMonitor(); this.syncBtn(); };
    $('#hl-clear', box).onclick = async () => { await api.health_reset(); this.events = []; this.renderEvents(); };
    $('#hl-report', box).onclick = async () => { const r = await api.health_report(); if (r.ok === false) return toast(r.error, 'err'); toast('报告已汇出', 'ok'); api.open_path(r.path); };
    $$('#hl-filter button', box).forEach((b) => (b.onclick = () => { this.filter = b.dataset.f; $$('#hl-filter button', box).forEach((x) => x.classList.toggle('on', x === b)); this.renderEvents(); }));
    $('#hl-addt', box).onclick = () => this.editTrigger();
    on('health.event', (e) => { this.events.push(e); if (this.events.length > 500) this.events.shift(); if (this.box.classList.contains('on')) { this.renderEvents(); this.renderStats(); } });
    on('health.stats', (s) => { this.stats = s; if (this.box.classList.contains('on')) this.renderStats(); });
    document.addEventListener('cf:monitor', () => this.syncBtn());
    const snap = await api.health_snapshot();
    this.events = snap.events || []; this.stats = snap.stats;
    this.triggers = await api.health_triggers();
  },
  show() { setBadge('health', ''); this.syncBtn(); this.renderStats(); this.renderEvents(); this.renderTriggers(); },
  syncBtn() { const b = $('#hl-conn', this.box); if (b) b.innerHTML = mon.open ? `${icon('stop', 'sm')}中断监视器` : `${icon('play', 'sm')}连线监视器`; },

  renderStats() {
    const s = this.stats;
    if (!s) return;
    const c = s.counts || {};
    const bad = this.events.filter(BOOT_BAD).length;
    const card = (label, val, cls, sub = '') => `<div class="card"><div class="muted small">${label}</div><div class="v ${cls}" style="font-size:26px;font-weight:700">${val}</div><div class="muted small">${sub}</div></div>`;
    const n = (k) => c[k] || 0;
    $('#hl-cards', this.box).innerHTML = [
      card('监看时间', fmtDur(s.uptime), '', `${(s.lines || 0).toLocaleString()} 行输出`),
      card('当机', n('crash'), n('crash') ? 'err-t' : 'ok-t', s.last_boot_reason ? `上次开机：${esc(s.last_boot_reason)}` : ''),
      card('异常重开机', bad, bad ? 'err-t' : 'ok-t', n('bootloop') ? `<span class="err-t">重开机循环 ${n('bootloop')} 次</span>` : '看门狗、当机后重启等'),
      card('看门狗 / 掉电', `${n('wdt')} / ${n('brownout')}`, n('wdt') + n('brownout') ? 'err-t' : 'ok-t', n('brownout') ? '掉电：检查供电与 USB 线' : ''),
      card('Wi-Fi 断线', n('wifi_down'), n('wifi_down') ? 'warn-t' : '', `连线 ${n('wifi_up')} 次`),
      card('错误 log', (s.levels?.E || 0).toLocaleString(), s.levels?.E ? 'warn-t' : '', `警告 ${(s.levels?.W || 0).toLocaleString()}`),
      card('最低可用内存', s.heap_min ? fmtBytes(s.heap_min) : '—', '', s.heap_min ? `目前 ${fmtBytes(s.heap_last || 0)}` : '加入「系统监控」元件才有'),
      card('触发条件', n('trigger'), n('trigger') ? 'warn-t' : '', `${(this.triggers || []).filter((t) => t.enabled !== false).length} 条启用中`),
    ].join('');
    const lv = s.levels || {};
    $('#hl-levels', this.box).textContent = `E ${lv.E || 0} · W ${lv.W || 0} · I ${lv.I || 0} · D ${(lv.D || 0) + (lv.V || 0)}`;
    const tags = s.tags || [];
    $('#hl-tags', this.box).innerHTML = tags.length ? `<table class="tbl"><tr><th>TAG</th><th>E</th><th>W</th><th>I</th><th>D/V</th></tr>${tags.map((t) => `<tr style="cursor:pointer" data-tag="${esc(t.tag)}">
      <td class="mono">${esc(t.tag)}</td><td class="${t.E ? 'err-t' : 'muted'}">${t.E}</td><td class="${t.W ? 'warn-t' : 'muted'}">${t.W}</td><td class="muted">${t.I}</td><td class="muted">${t.D}</td></tr>`).join('')}</table>`
      : '<div class="muted small">还没有 ESP_LOG 格式的输出 (例如 <code>I (123) wifi: ...</code>)</div>';
    $$('#hl-tags [data-tag]', this.box).forEach((r) => (r.onclick = () => this.showTag(r.dataset.tag)));
  },

  renderEvents() {
    const el = $('#hl-events', this.box);
    if (!el) return;
    const f = this.filter;
    const list = this.events.filter((e) => f === 'all' || (f === 'bad' && (['crash', 'wdt', 'brownout', 'bootloop', 'mem'].includes(e.kind) || BOOT_BAD(e)))
      || (f === 'wifi' && e.kind.startsWith('wifi')) || (f === 'error' && (e.kind === 'error' || e.kind === 'trigger'))).slice(-300).reverse();
    if (!list.length) {
      el.innerHTML = `<div class="empty" style="padding:30px 0">${emptyArt('heart')}<h4>还没有事件</h4><p class="small">连线监视器后，开机、当机、Wi-Fi 等事件会自动出现在这里。</p></div>`;
      return;
    }
    el.innerHTML = list.map((e) => {
      const [label, cls] = KIND[e.kind] || [e.kind, ''];
      const k = e.kind === 'boot' && BOOT_BAD(e) ? 'err' : cls;
      return `<div class="check-row" title="${esc(e.line)}"><span class="dot ${k}"></span><div class="grow" style="min-width:0"><b>${esc(e.title)}</b> <span class="badge ${k === 'err' ? 'err' : k === 'warn' ? 'warn' : ''}">${label}</span>
        <div class="muted small mono" style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(e.detail || e.line)}</div></div><span class="muted small">${new Date(e.t * 1000).toLocaleTimeString()}</span></div>`;
    }).join('');
  },

  async showTag(tag) {
    const lines = await api.health_lines(tag, null);
    modal({ title: `TAG：${esc(tag)} (最近 ${lines.length} 行)`, size: 'wide', body: `<div class="logview" style="max-height:60vh">${lines.map((l) => `<div class="${/^E /.test(l) ? 'l-error' : /^W /.test(l) ? 'l-warn' : ''}">${esc(l)}</div>`).join('') || '<span class="muted">没有资料</span>'}</div>` });
  },

  renderTriggers() {
    const el = $('#hl-trig', this.box);
    const ts = this.triggers || [];
    el.innerHTML = ts.length ? ts.map((t, i) => `<div class="check-row"><label class="check"><input type="checkbox" data-en="${i}" ${t.enabled !== false ? 'checked' : ''}></label>
      <div class="grow"><b>${esc(t.name || t.pattern)}</b> <span class="mono small muted">${t.regex ? '/' + esc(t.pattern) + '/' : '「' + esc(t.pattern) + '」'}</span>
      <div class="muted small">${(t.actions || []).map((a) => ACTIONS[a] || a).join('、')}</div></div>
      <button class="btn btn-sm btn-ghost" data-ed="${i}">编辑</button><button class="btn btn-sm btn-ghost" data-del="${i}">${icon('trash', 'sm')}</button></div>`).join('')
      : '<div class="muted small">尚未设定。</div>';
    $$('[data-en]', el).forEach((c) => (c.onchange = () => { ts[c.dataset.en].enabled = c.checked; this.saveTriggers(); }));
    $$('[data-ed]', el).forEach((b) => (b.onclick = () => this.editTrigger(+b.dataset.ed)));
    $$('[data-del]', el).forEach((b) => (b.onclick = () => { ts.splice(+b.dataset.del, 1); this.saveTriggers(); }));
  },
  async saveTriggers() {
    const r = await api.health_triggers_save(this.triggers);
    if (r.ok === false) { toast(r.error, 'err', '触发条件格式错误'); return false; }
    this.triggers = r; this.renderTriggers(); this.renderStats();
    return true;
  },
  editTrigger(idx = null) {
    const t = idx == null ? { name: '', pattern: '', regex: false, case: false, enabled: true, actions: ['toast', 'sound', 'snapshot'] } : { ...this.triggers[idx] };
    const m = modal({
      title: idx == null ? '新增触发条件' : '编辑触发条件',
      body: `<div class="field"><label>名称</label><input class="input" id="tg-name" value="${esc(t.name || '')}" placeholder="例如：感测器逾时"></div>
        <div class="field"><label>要找的文字</label><input class="input mono" id="tg-pat" value="${esc(t.pattern || '')}" placeholder="例如 ESP_ERR_TIMEOUT"></div>
        <div class="row" style="gap:16px"><label class="check small"><input type="checkbox" id="tg-re" ${t.regex ? 'checked' : ''}>正规表示式</label><label class="check small"><input type="checkbox" id="tg-case" ${t.case ? 'checked' : ''}>区分大小写</label></div>
        <div class="field" style="margin-top:12px"><label>触发时</label>${Object.entries(ACTIONS).map(([k, v]) => `<label class="check small" style="margin-right:14px"><input type="checkbox" data-act="${k}" ${(t.actions || []).includes(k) ? 'checked' : ''}>${v}</label>`).join('')}
        <div class="help">保存的 log 在 ChipForge 资料夹的 logs/triggers。</div></div>`,
      footer: `<div class="btn-row"><span class="grow"></span><button class="btn" data-c>取消</button><button class="btn btn-primary" data-s>保存</button></div>`,
    });
    const b = m.el || document.querySelector('.modal-bg:last-child');
    $('[data-c]', b).onclick = () => m.close();
    $('[data-s]', b).onclick = async () => {
      const pat = $('#tg-pat', b).value;
      if (!pat.trim()) return toast('请输入要找的文字', 'warn');
      const nt = { ...t, id: t.id || Math.random().toString(36).slice(2, 8), name: $('#tg-name', b).value.trim(), pattern: pat, regex: $('#tg-re', b).checked, case: $('#tg-case', b).checked,
        actions: $$('[data-act]', b).filter((c) => c.checked).map((c) => c.dataset.act) };
      const prev = [...this.triggers];
      if (idx == null) this.triggers.push(nt); else this.triggers[idx] = nt;
      if (await this.saveTriggers()) m.close(); else this.triggers = prev;
    };
  },
};
