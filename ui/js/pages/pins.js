import { api } from '../api.js';
import { icon } from '../icons.js';
import { $, $$, esc } from '../ui.js';
import { state } from '../state.js';
import { askAI } from './ai.js';

const TAG_LABEL = {
  strap: ['开机脚位', 'warn'], flash: ['Flash', 'err'], psram_oct: ['Octal PSRAM', 'err'], psram_quad: ['PSRAM', 'err'],
  usb: ['USB', 'info'], jtag: ['JTAG', 'info'], uart0: ['UART0', 'info'], input_only: ['只能输入', 'warn'],
  adc1: ['ADC1', 'ok'], adc2: ['ADC2', ''], touch: ['触控', ''], dac: ['DAC', 'ok'], led: ['板载灯', 'acc'],
};

export default {
  id: 'pins',
  title: '引脚规划',
  icon: 'board',
  async mount(box) {
    this.box = box;
    this.target = null;
    box.innerHTML = `<div class="page-head"><div><h1>引脚规划器</h1><p>看清楚每个 GPIO 能不能用，并自动检查项目设定的脚位有没有冲突。</p></div>
      <div class="actions"><select class="input" id="pn-chip" style="width:150px"></select><button class="btn" id="pn-ai">${icon('sparkles', 'sm')}请 AI 帮我规划</button></div></div>
      <div id="pn-body"></div>`;
    $('#pn-chip', box).onchange = (e) => { this.target = e.target.value; this.render(); };
    $('#pn-ai', box).onclick = () => askAI({ kind: 'text', data: {} }, `请根据这个项目目前的 GPIO 设定与芯片 (${this.data?.label})，帮我检查脚位规划，并建议一组安全的脚位配置 (避开开机脚位、Flash/PSRAM、USB)。若要改，告诉我 menuconfig 或 sdkconfig 要改哪些项目。`);
  },
  show() { this.target = null; this.render(); },

  async render() {
    const r = await api.pins_analyze(state.activeProject, this.target);
    if (r.ok === false) { $('#pn-body', this.box).innerHTML = `<div class="empty">${esc(r.error)}</div>`; return; }
    this.data = r;
    $('#pn-chip', this.box).innerHTML = Object.entries(r.chips).map(([k, v]) => `<option value="${k}" ${k === r.target ? 'selected' : ''}>${v}</option>`).join('');
    const errs = r.issues.filter((i) => i.level === 'error').length;
    const warns = r.issues.filter((i) => i.level === 'warn').length;
    const ctx = r.context;
    $('#pn-body', this.box).innerHTML = `
      <div class="grid c4" style="margin-bottom:16px">
        <div class="card"><div class="stat"><div class="ic ${errs ? 'err' : 'ok'}">${icon(errs ? 'error' : 'check', 'lg')}</div><div><div class="lbl">冲突</div><div class="val">${errs}</div></div></div></div>
        <div class="card"><div class="stat"><div class="ic ${warns ? 'warn' : 'ok'}">${icon('alert', 'lg')}</div><div><div class="lbl">需注意</div><div class="val">${warns}</div></div></div></div>
        <div class="card"><div class="stat"><div class="ic">${icon('target', 'lg')}</div><div><div class="lbl">项目使用的脚位</div><div class="val">${r.assignments.length}</div></div></div></div>
        <div class="card"><div class="stat"><div class="ic">${icon('chip', 'lg')}</div><div><div class="lbl">${esc(r.label)}</div><div class="val small" style="font-size:13px">${ctx.octal_psram ? 'Octal PSRAM' : ctx.psram ? 'PSRAM' : '无 PSRAM'} · ${ctx.wifi ? 'Wi-Fi' : '无 Wi-Fi'} · 主控台 ${ctx.console_usb ? 'USB' : 'UART'}</div></div></div></div>
      </div>
      <div class="split">
        <div class="card"><h3>${icon('board')}GPIO 一览 <span class="grow"></span>
          <span class="pin-legend"><i class="free"></i>可用 <i class="caution"></i>注意 <i class="reserved"></i>保留 <i class="used"></i>项目使用</span></h3>
          <div class="pin-grid">${r.pins.map((p) => `<div class="pin ${p.level} ${p.users.length ? 'used' : ''} ${p.users.length > 1 ? 'dup' : ''}" data-g="${p.gpio}" title="${esc(Object.values(p.tags).join(' / '))}">
            <b>${p.gpio}</b><span>${esc(p.users[0] || Object.keys(p.tags).map((t) => (TAG_LABEL[t] || [t])[0]).slice(0, 2).join(' · ') || '')}</span></div>`).join('')}</div>
          <div id="pn-detail" class="pin-detail muted small">点一个脚位看详细资讯</div></div>
        <div>
          <div class="card"><h3>${icon('alert')}检查结果</h3>
            ${r.issues.length ? r.issues.map((i) => `<div class="hint ${i.level === 'error' ? '' : 'warn'}" style="${i.level === 'info' ? 'border-left-color:var(--info)' : ''}"><span class="${i.level === 'error' ? 'err-t' : i.level === 'warn' ? 'warn-t' : 'muted'}">${icon(i.level === 'error' ? 'error' : i.level === 'warn' ? 'alert' : 'info')}</span><div class="grow small">${esc(i.msg)}</div></div>`).join('')
              : `<div class="empty" style="padding:16px">${icon('check')}<p class="small">${r.assignments.length ? '没有发现冲突 👍' : '这个项目的设定里没有找到 GPIO 设定'}</p></div>`}</div>
          <div class="card"><h3>${icon('target')}项目使用的脚位</h3>
            ${r.assignments.length ? `<table class="tbl small">${r.assignments.map((a) => `<tr><td><b>GPIO${a.gpio}</b></td><td>${esc(a.label)}</td><td class="mono muted" style="word-break:break-all;font-size:11px">${esc(a.key)}</td></tr>`).join('')}</table>` : '<p class="muted small">没有找到。脚位通常在 menuconfig 的项目选单设定 (例如 CONFIG_CF_MIC_SCK_GPIO)。</p>'}</div>
          <div class="card"><h3>${icon('check')}推荐的空闲脚位</h3><div class="chips">${r.recommended.map((g) => `<span class="badge ok">GPIO${g}</span>`).join('')}</div>
            <p class="muted small" style="margin-top:8px">不是开机脚位、不被 Flash/PSRAM/USB/主控台占用，也没有被项目使用。</p></div>
        </div></div>`;
    $$('[data-g]', this.box).forEach((n) => (n.onclick = () => {
      $$('.pin.sel', this.box).forEach((x) => x.classList.remove('sel')); n.classList.add('sel');
      const p = r.pins.find((x) => x.gpio === Number(n.dataset.g));
      $('#pn-detail', this.box).innerHTML = `<b style="font-size:15px;color:var(--text)">GPIO${p.gpio}</b> ${p.users.length ? `<span class="badge acc">${esc(p.users.join('、'))}</span>` : ''}
        <span class="badge ${p.level === 'free' ? 'ok' : p.level === 'caution' ? 'warn' : 'err'}">${{ free: '可自由使用', caution: '使用前请注意', reserved: '不可使用' }[p.level]}</span>
        <div style="margin-top:8px">${Object.entries(p.tags).map(([k, v]) => `<div><span class="badge ${(TAG_LABEL[k] || [])[1] || ''}">${(TAG_LABEL[k] || [k])[0]}</span> ${esc(v)}</div>`).join('') || '一般用途 GPIO，没有特别限制。'}</div>`;
    }));
  },
};
