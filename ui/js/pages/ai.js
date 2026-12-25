import { api } from '../api.js';
import { on } from '../bus.js';
import { icon } from '../icons.js';
import { $, $$, el, esc, toast, confirmBox, fmtTime, copyText } from '../ui.js';
import { state } from '../state.js';

// 其他页面呼叫: askAI({kind, data}, 文字) → 跳到 AI 页并送出
export function askAI(attach, text = '') {
  sessionStorage.setItem('cf-ai-pending', JSON.stringify({ attach, text }));
  location.hash = '#/ai';
}

const QUICK = [
  { icon: 'error', text: '解释最后一次编译错误，并告诉我怎么改', kind: 'last-build' },
  { icon: 'search', text: '帮我检查这个项目的程序与设定有没有潜在问题' },
  { icon: 'mic', text: '我要接 INMP441 麦克风做语音辨识，这个项目要怎么改？' },
  { icon: 'chip', text: '这个项目的 Flash / PSRAM / 分区表设定适合我的板子吗？' },
  { icon: 'bolt', text: '帮我把这个程序改成低功耗 (deep sleep) 版本' },
  { icon: 'book', text: '用简单的方式解释这个项目的 main.c 在做什么' },
];

export default {
  id: 'ai',
  title: 'AI 助手',
  icon: 'sparkles',
  full: true,
  async mount(box) {
    this.box = box;
    this.cid = null; this.streaming = false; this.buf = '';
    box.innerHTML = `<div class="ai">
      <div class="ai-side"><div class="row" style="padding:0 6px 10px"><b class="grow small muted" style="letter-spacing:.06em">对话纪录</b>
        <button class="btn btn-sm btn-primary" id="ai-new">${icon('plus', 'sm')}新对话</button></div><div id="ai-list"></div>
        <div class="ai-foot"><button class="btn btn-sm btn-ghost" id="ai-settings">${icon('key', 'sm')}金钥设定</button></div></div>
      <div class="ai-main"><div class="ai-msgs" id="ai-msgs"></div>
        <div class="ai-input"><div class="ai-ctx muted small" id="ai-ctx"></div>
          <div class="row" style="align-items:flex-end"><textarea class="input grow" id="ai-text" rows="2" placeholder="问任何 ESP32 / ESP-IDF 问题… (Enter 送出，Shift+Enter 换行)"></textarea>
          <button class="btn btn-primary" id="ai-send" style="height:46px">${icon('arrow', 'sm')}送出</button></div></div></div></div>`;
    $('#ai-new', box).onclick = () => this.newChat();
    $('#ai-settings', box).onclick = () => this.settings();
    $('#ai-send', box).onclick = () => (this.streaming ? this.stop() : this.send());
    $('#ai-text', box).onkeydown = (e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); if (!this.streaming) this.send(); } };
    on('ai.delta', (d) => { if (d.id === this.cid) this.onDelta(d.text); });
    on('ai.done', (d) => { if (d.id === this.cid) this.onDone(d); });
    on('ai.error', (d) => { if (d.id === this.cid || !this.cid) this.onError(d); });
    on('build.diag', (d) => { (this.lastDiags ||= []).push(d); });
    on('task.start', (t) => { if (/build/.test(t.kind)) { this.lastDiags = []; this.lastLogFile = t.log_file; } });
    on('task.end', (t) => { if (/build/.test(t.kind)) this.lastBuild = t; });
  },
  async show() {
    this.status = await api.ai_status();
    $('#ai-ctx', this.box).innerHTML = `${icon('folder', 'sm')} 会自动附上项目 <b>${esc(state.activeProject || '(未选择)')}</b> 的程序码与设定 · 模型 ${esc(this.status.model)}`;
    await this.renderList();
    const pending = sessionStorage.getItem('cf-ai-pending');
    if (pending) {
      sessionStorage.removeItem('cf-ai-pending');
      const p = JSON.parse(pending);
      this.newChat();
      this.send(p.text, p.attach);
    } else if (!this.cid) this.newChat();
  },

  async renderList() {
    const list = await api.ai_list();
    const w = $('#ai-list', this.box);
    w.innerHTML = list.length ? list.map((c) => `<div class="ai-item ${c.id === this.cid ? 'on' : ''}" data-id="${c.id}"><div class="ellipsis">${esc(c.title || '对话')}</div>
      <div class="muted small row"><span class="grow">${esc(c.project || '')} · ${fmtTime(c.updated)}</span><button class="btn btn-ghost btn-icon btn-sm" data-del="${c.id}" title="删除">${icon('trash', 'sm')}</button></div></div>`).join('')
      : '<div class="muted small" style="padding:8px">还没有对话</div>';
    $$('[data-id]', w).forEach((n) => (n.onclick = (e) => { if (!e.target.closest('[data-del]')) this.open(n.dataset.id); }));
    $$('[data-del]', w).forEach((b) => (b.onclick = async () => {
      if (await confirmBox('删除对话', '确定删除这个对话？', { danger: true, okText: '删除' })) { await api.ai_delete(b.dataset.del); if (this.cid === b.dataset.del) this.newChat(); this.renderList(); }
    }));
  },

  newChat() {
    this.cid = null;
    const m = $('#ai-msgs', this.box);
    const st = this.status || {};
    m.innerHTML = `<div class="ai-welcome"><div class="ai-logo">${icon('sparkles', 'lg')}</div><h2>ESP32 AI 助手</h2>
      <p class="muted">看不懂的错误、崩溃、接线、程序怎么写，都可以问。我会自动读取你目前项目的程序码与设定。</p>
      ${st.configured ? '' : `<div class="hint warn" style="text-align:left;max-width:560px;margin:14px auto"><span class="warn-t">${icon('key')}</span><div class="grow"><div class="t">尚未设定 Claude API 金钥</div>
        <div class="c">到 console.anthropic.com 建立 API 金钥后贴上即可使用 (用量由你的帐号计费)。</div><button class="btn btn-sm btn-primary" id="ai-setup">设定金钥</button></div></div>`}
      <div class="ai-quick">${QUICK.map((q, i) => `<button class="ai-q" data-q="${i}">${icon(q.icon, 'sm')}<span>${esc(q.text)}</span></button>`).join('')}</div></div>`;
    $$('[data-q]', m).forEach((b) => (b.onclick = () => {
      const q = QUICK[b.dataset.q];
      if (q.kind === 'last-build') return this.explainLastBuild();
      this.send(q.text);
    }));
    const s = $('#ai-setup', m); if (s) s.onclick = () => this.settings();
    $$('.ai-item', this.box).forEach((n) => n.classList.remove('on'));
  },

  async explainLastBuild() {
    if (!this.lastBuild) {
      const h = (await api.history()).find((x) => /build/.test(x.kind) && x.status === 'failed');
      if (!h) return toast('最近没有失败的编译', 'info');
      const log = await api.task_log(h.log_file);
      return this.send('', { kind: 'build', data: { diags: [], log: (log.text || '').split('\n') } });
    }
    const log = this.lastBuild.log_file ? (await api.task_log(this.lastBuild.log_file)).text || '' : '';
    this.send('', { kind: 'build', data: { diags: this.lastDiags || [], log: log.split('\n') } });
  },

  async open(cid) {
    const c = await api.ai_get(cid);
    if (c.ok === false) return toast(c.error, 'err');
    this.cid = cid;
    const m = $('#ai-msgs', this.box);
    m.innerHTML = '';
    for (const d of c.display) this.addMsg(d.role, d.role === 'assistant' ? d.html : esc(d.text), d.attach);
    $$('.ai-item', this.box).forEach((n) => n.classList.toggle('on', n.dataset.id === cid));
    m.scrollTop = m.scrollHeight;
  },

  addMsg(role, html, attach) {
    const m = $('#ai-msgs', this.box);
    $('.ai-welcome', m)?.remove();
    const tag = { build: '编译错误', crash: '崩溃回溯', hint: '问题提示' }[attach];
    const n = el(`<div class="ai-msg ${role}"><div class="ai-av">${role === 'user' ? icon('heart', 'sm') : icon('sparkles', 'sm')}</div>
      <div class="ai-bubble">${tag ? `<span class="badge acc" style="margin-bottom:6px">${icon('alert', 'sm')} 附上${tag}</span>` : ''}<div class="ai-body prose">${html}</div>
      ${role === 'assistant' ? `<div class="ai-tools"><button class="btn btn-ghost btn-sm" data-copy>${icon('copy', 'sm')}复制</button></div>` : ''}</div></div>`);
    m.appendChild(n);
    const c = $('[data-copy]', n); if (c) c.onclick = () => copyText($('.ai-body', n).innerText);
    this.decorate(n);
    m.scrollTop = m.scrollHeight;
    return n;
  },

  decorate(n) {
    $$('.codehilite', n).forEach((pre) => {
      if (pre.querySelector('.copy')) return;
      const b = document.createElement('button'); b.className = 'btn btn-sm copy'; b.innerHTML = icon('copy', 'sm');
      b.onclick = () => copyText(pre.innerText); pre.appendChild(b);
    });
  },

  async send(text, attach) {
    text = text ?? $('#ai-text', this.box).value;
    if (!text.trim() && !attach) return;
    if (!(this.status || {}).configured) { const st = await api.ai_status(); this.status = st; }
    $('#ai-text', this.box).value = '';
    this.addMsg('user', esc(text || { build: '请解释这个编译错误并告诉我怎么改', crash: '板子崩溃了，请帮我找原因', hint: '请解释这个问题' }[attach?.kind] || ''), attach?.kind);
    this.pending = this.addMsg('assistant', '<span class="ai-typing"><i></i><i></i><i></i></span>');
    this.buf = '';
    this.setStreaming(true);
    const r = await api.ai_send(this.cid, text, attach || null);
    if (r.ok === false) return this.onError({ error: r.error });
    this.cid = r.id;
    if (r.skipped?.length) toast(`有 ${r.skipped.length} 个档案太大未附上`, 'warn');
  },

  onDelta(t) {
    this.buf += t;
    const b = $('.ai-body', this.pending);
    b.classList.remove('prose'); b.style.whiteSpace = 'pre-wrap';
    b.textContent = this.buf;
    const m = $('#ai-msgs', this.box);
    if (m.scrollHeight - m.scrollTop - m.clientHeight < 120) m.scrollTop = m.scrollHeight;
  },

  onDone(d) {
    const b = $('.ai-body', this.pending);
    b.classList.add('prose'); b.style.whiteSpace = '';
    b.innerHTML = d.html;
    if (d.usage) $('.ai-tools', this.pending).insertAdjacentHTML('beforeend', `<span class="muted small">输入 ${d.usage.in.toLocaleString()} · 输出 ${d.usage.out.toLocaleString()} tokens${d.usage.cache ? ` · 快取 ${d.usage.cache.toLocaleString()}` : ''}</span>`);
    this.decorate(this.pending);
    this.setStreaming(false);
    this.renderList();
  },

  onError(d) {
    this.setStreaming(false);
    if (this.pending) {
      this.pending.querySelector('.ai-bubble').innerHTML = `<div class="hint" style="margin:0"><span class="err-t">${icon('error')}</span><div class="grow"><div class="t">没有回覆</div><div class="c">${esc(d.error)}</div>
        ${/金钥/.test(d.error) ? `<button class="btn btn-sm btn-primary" data-k>设定金钥</button>` : ''}</div></div>`;
      const k = $('[data-k]', this.pending); if (k) k.onclick = () => this.settings();
    } else toast(d.error, 'err');
  },

  stop() { if (this.cid) api.ai_cancel(this.cid); },

  setStreaming(on_) {
    this.streaming = on_;
    const b = $('#ai-send', this.box);
    b.innerHTML = on_ ? `${icon('stop', 'sm')}停止` : `${icon('arrow', 'sm')}送出`;
    b.classList.toggle('btn-danger', on_); b.classList.toggle('btn-primary', !on_);
  },

  async settings() {
    const { modal } = await import('../ui.js');
    const st = await api.ai_status();
    const body = el(`<div>
      <p class="sub">AI 助手使用 Anthropic 的 Claude (${esc(st.model)})。用量依你的帐号计费。</p>
      <div class="field"><label>Claude API 金钥</label><input class="input mono" id="k" type="password" placeholder="${st.saved_key ? '已保存 (输入新金钥可覆盖)' : 'sk-ant-…'}">
      <div class="help">金钥用 Windows DPAPI 加密保存在本机，只有你目前的 Windows 帐号能解开。也可以改用环境变数 ANTHROPIC_API_KEY。</div></div>
      <div class="small">状态：${st.saved_key ? '<span class="ok-t">已保存金钥</span>' : st.env_key ? '<span class="ok-t">使用环境变数</span>' : '<span class="warn-t">尚未设定</span>'}</div>
      <div class="small muted" style="margin-top:8px">取得金钥：登入 <a href="#" id="kl">console.anthropic.com</a> → API Keys → Create Key。</div></div>`);
    const foot = el(`<div class="btn-row">${st.saved_key ? '<button class="btn btn-danger" data-clr>删除已保存的金钥</button>' : ''}<span class="grow"></span><button class="btn" data-c>关闭</button><button class="btn btn-primary" data-s>储存</button></div>`);
    const m = modal({ title: `${icon('key')} AI 金钥设定`, body, footer: foot });
    $('#kl', body).onclick = (e) => { e.preventDefault(); api.open_url('https://console.anthropic.com/settings/keys'); };
    $('[data-c]', foot).onclick = () => m.close();
    const clr = $('[data-clr]', foot); if (clr) clr.onclick = async () => { this.status = await api.ai_clear_key(); toast('已删除金钥', 'ok'); m.close(); this.newChat(); };
    $('[data-s]', foot).onclick = async () => {
      const k = $('#k', body).value.trim();
      if (!k) return m.close();
      const r = await api.ai_set_key(k);
      if (r.ok === false) return toast(r.error, 'err');
      this.status = r; toast('金钥已加密保存', 'ok'); m.close(); this.newChat();
    };
  },
};
