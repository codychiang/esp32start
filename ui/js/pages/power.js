import { icon } from '../icons.js';
import { $, $$, esc } from '../ui.js';
import { askAI } from './ai.js';

// ESP32-S3 各模式的参考电流 (典型值, 实际依板子、稳压器、周边而定)
const MODES = {
  wifi_tx: { label: 'Wi-Fi 传输中', ma: 120 },
  wifi_on: { label: 'Wi-Fi 连线 (平均)', ma: 85 },
  cpu240: { label: 'CPU 240MHz 运算 (无 Wi-Fi)', ma: 45 },
  cpu80: { label: 'CPU 80MHz 运算', ma: 22 },
  ble: { label: 'BLE 广播 / 连线 (平均)', ma: 30 },
  audio: { label: '麦克风 + 喇叭播放', ma: 160 },
  light: { label: 'Light sleep', ma: 0.24 },
  deep: { label: 'Deep sleep (只有 RTC)', ma: 0.008 },
};
const BOARD_EXTRA = { none: ['裸模组 / 自制低功耗板', 0], ldo: ['开发板 (LDO 稳压器 + LED)', 4], usb: ['开发板 + USB 转串口晶片', 12] };

export default {
  id: 'power',
  title: '功耗计算器',
  icon: 'bolt',
  async mount(box) {
    this.box = box;
    box.innerHTML = `<div class="page-head"><div><h1>功耗与电池寿命计算器</h1><p>规划电池供电的产品：醒来做事 → 进入睡眠，估算平均电流与电池能撑多久。</p></div>
      <div class="actions"><button class="btn" id="pw-ai">${icon('sparkles', 'sm')}请 AI 帮我省电</button></div></div>
      <div class="split"><div class="card">
        <div class="grid c2">
          <div class="field"><label>电池容量 (mAh)</label><input class="input" id="pw-cap" type="number" value="2000"><div class="help">18650 约 2500~3400、AA×2 约 2000、CR2032 约 220</div></div>
          <div class="field"><label>可用比例 (%)</label><input class="input" id="pw-eff" type="number" value="80"><div class="help">稳压效率、低温、电池老化的折损</div></div>
          <div class="field"><label>板子</label><select class="input" id="pw-board">${Object.entries(BOARD_EXTRA).map(([k, v]) => `<option value="${k}">${v[0]}</option>`).join('')}</select><div class="help">开发板的稳压器与 LED 会一直耗电</div></div>
          <div class="field"><label>每隔多久醒来一次</label><div class="row"><input class="input grow" id="pw-period" type="number" value="300"><select class="input" id="pw-unit" style="width:90px"><option value="1">秒</option><option value="60">分钟</option><option value="3600">小时</option></select></div></div>
        </div>
        <b class="small">醒来后做的事</b>
        <div id="pw-steps"></div>
        <button class="btn btn-sm btn-ghost" id="pw-add">${icon('plus', 'sm')}加一个步骤</button>
        <div class="field" style="margin-top:12px"><label>其余时间</label><select class="input" id="pw-sleep"><option value="deep">Deep sleep</option><option value="light">Light sleep</option><option value="cpu80">不睡 (CPU 80MHz 闲置)</option></select></div>
      </div>
      <div><div class="card" id="pw-result"></div>
        <div class="card"><h3>${icon('info')}省电重点</h3><ul class="small" style="padding-left:18px;color:var(--text-2);margin:6px 0 0">
          <li>Wi-Fi 连线是最大的耗电来源：连线时间每少 1 秒，电池就多撑很多。固定 IP + 保存 BSSID/频道可把连线缩到 &lt; 1 秒。</li>
          <li>开发板的 USB 转串口晶片与电源 LED 可能吃掉 10 mA 以上，做产品请用裸模组。</li>
          <li>Deep sleep 醒来等于重新开机，资料要放 RTC 内存 (RTC_DATA_ATTR) 或 NVS。</li>
          <li>表中电流为典型参考值，请以电流表实测为准。</li></ul></div></div></div>`;
    this.steps = [{ mode: 'wifi_on', sec: 3 }, { mode: 'cpu240', sec: 0.5 }];
    $('#pw-add', box).onclick = () => { this.steps.push({ mode: 'cpu80', sec: 1 }); this.renderSteps(); };
    $$('input,select', box).forEach((x) => (x.oninput = () => this.calc()));
    $('#pw-ai', box).onclick = () => askAI({ kind: 'text', data: {} }, `我在做电池供电的 ESP32 产品，规划如下：\n${this.summary}\n请帮我检查哪里最耗电，并给出具体的 ESP-IDF 省电做法 (程序与 sdkconfig)。`);
    this.renderSteps();
  },
  renderSteps() {
    const w = $('#pw-steps', this.box);
    w.innerHTML = this.steps.map((s, i) => `<div class="row" style="margin:6px 0"><select class="input grow" data-m="${i}">${Object.entries(MODES).filter(([k]) => !['deep', 'light'].includes(k)).map(([k, m]) => `<option value="${k}" ${k === s.mode ? 'selected' : ''}>${m.label} (~${m.ma} mA)</option>`).join('')}</select>
      <input class="input" type="number" step="0.1" data-s="${i}" value="${s.sec}" style="width:80px"><span class="small muted">秒</span>
      <button class="btn btn-ghost btn-icon btn-sm" data-d="${i}">${icon('trash', 'sm')}</button></div>`).join('');
    $$('[data-m]', w).forEach((x) => (x.onchange = () => { this.steps[x.dataset.m].mode = x.value; this.calc(); }));
    $$('[data-s]', w).forEach((x) => (x.oninput = () => { this.steps[x.dataset.s].sec = Number(x.value) || 0; this.calc(); }));
    $$('[data-d]', w).forEach((x) => (x.onclick = () => { this.steps.splice(x.dataset.d, 1); this.renderSteps(); }));
    this.calc();
  },
  calc() {
    const b = this.box;
    const cap = Number($('#pw-cap', b).value) * Number($('#pw-eff', b).value) / 100;
    const period = Number($('#pw-period', b).value) * Number($('#pw-unit', b).value);
    const extra = BOARD_EXTRA[$('#pw-board', b).value][1];
    const sleep = MODES[$('#pw-sleep', b).value];
    const active = this.steps.reduce((a, s) => a + s.sec, 0);
    const activeCharge = this.steps.reduce((a, s) => a + MODES[s.mode].ma * s.sec, 0);
    const sleepSec = Math.max(0, period - active);
    const avg = period > 0 ? (activeCharge + sleep.ma * sleepSec) / period + extra : 0;
    const hours = avg > 0 ? cap / avg : 0;
    const days = hours / 24;
    const share = period > 0 ? [
      ...this.steps.map((s) => [MODES[s.mode].label, (MODES[s.mode].ma * s.sec) / period]),
      [sleep.label, (sleep.ma * sleepSec) / period], ['板子额外耗电', extra],
    ].filter((x) => x[1] > 0) : [];
    const max = Math.max(...share.map((x) => x[1]), 1e-9);
    const life = days >= 365 ? `${(days / 365).toFixed(1)} 年` : days >= 1 ? `${days.toFixed(1)} 天` : `${hours.toFixed(1)} 小时`;
    this.summary = `电池 ${$('#pw-cap', b).value} mAh、每 ${period} 秒醒来一次，醒来后：${this.steps.map((s) => `${MODES[s.mode].label} ${s.sec}s`).join('、')}，其余 ${sleep.label}，板子：${BOARD_EXTRA[$('#pw-board', b).value][0]}。估算平均电流 ${avg.toFixed(3)} mA，电池寿命 ${life}。`;
    $('#pw-result', b).innerHTML = `<h3>${icon('bolt')}估算结果</h3>
      <div class="stat" style="margin:10px 0"><div class="ic ${days > 180 ? 'ok' : days > 14 ? 'warn' : 'err'}">${icon('gauge', 'lg')}</div><div><div class="lbl">电池可用</div><div class="val" style="font-size:28px">${life}</div><div class="muted small">平均电流 ${avg < 1 ? (avg * 1000).toFixed(0) + ' µA' : avg.toFixed(2) + ' mA'}</div></div></div>
      <b class="small">耗电来源</b>${share.map(([k, v]) => `<div class="bars"><div class="b"><span class="ellipsis small">${esc(k)}</span><div class="track"><i class="f" style="width:${(v / max) * 100}%"></i></div><span class="small muted" style="text-align:right">${((v / avg) * 100).toFixed(0)}%</span></div></div>`).join('')}`;
  },
};
