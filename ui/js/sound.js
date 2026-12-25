// 音效引擎: 全部用 Web Audio 即时合成 (不需要音档, 没有版权问题), 加上选用的中文语音播报.
import { on } from './bus.js';

export const EVENTS = {
  build_ok: { label: '编译成功', speak: '编译成功', def: true },
  build_fail: { label: '编译失败', speak: '编译失败', def: true },
  flash_ok: { label: '烧录完成', speak: '烧录完成', def: true },
  task_ok: { label: '其他作业完成 (安装、发布…)', speak: '作业完成', def: true },
  task_fail: { label: '其他作业失败', speak: '作业失败', def: true },
  cancel: { label: '作业取消', speak: '', def: false },
  crash: { label: '板子崩溃 (Guru Meditation)', speak: '板子崩溃了', def: true },
  warn: { label: '问题提示 (电压不足、看门狗…)', speak: '', def: true },
  plug: { label: '开发板插入', speak: '开发板已连接', def: true },
  unplug: { label: '开发板拔除', speak: '', def: true },
  connect: { label: '串口监视器连线', speak: '', def: false },
  disconnect: { label: '串口监视器中断', speak: '', def: false },
  ai: { label: 'AI 回覆完成', speak: '', def: true },
  click: { label: '按钮点击', speak: '', def: false },
};

// 每个音 = [频率 Hz, 开始秒, 长度秒, 波形, 音量 0~1, (选用) 滑音结束频率]
const N = { C4: 262, D4: 294, E4: 330, F4: 349, G4: 392, A4: 440, B4: 494, C5: 523, D5: 587, E5: 659, F5: 698, G5: 784, A5: 880, B5: 988, C6: 1047, E6: 1319, G6: 1568 };
export const THEMES = {
  classic: {
    label: '经典',
    build_ok: [[N.C5, 0, 0.12, 'sine', 0.6], [N.E5, 0.09, 0.12, 'sine', 0.6], [N.G5, 0.18, 0.28, 'sine', 0.6]],
    build_fail: [[N.E4, 0, 0.18, 'triangle', 0.7], [N.C4, 0.16, 0.32, 'triangle', 0.7]],
    flash_ok: [[N.G5, 0, 0.1, 'sine', 0.55], [N.C6, 0.09, 0.1, 'sine', 0.55], [N.E6, 0.18, 0.1, 'sine', 0.55], [N.G6, 0.27, 0.35, 'sine', 0.5]],
    task_ok: [[N.E5, 0, 0.1, 'sine', 0.5], [N.A5, 0.1, 0.25, 'sine', 0.5]],
    task_fail: [[N.A4, 0, 0.15, 'triangle', 0.6], [N.F4, 0.15, 0.3, 'triangle', 0.6]],
    cancel: [[N.G4, 0, 0.12, 'sine', 0.4], [N.D4, 0.1, 0.18, 'sine', 0.4]],
    crash: [[880, 0, 0.14, 'square', 0.35], [660, 0.16, 0.14, 'square', 0.35], [880, 0.32, 0.14, 'square', 0.35], [660, 0.48, 0.22, 'square', 0.35]],
    warn: [[N.A5, 0, 0.09, 'triangle', 0.5], [N.A5, 0.14, 0.12, 'triangle', 0.5]],
    plug: [[N.C5, 0, 0.08, 'sine', 0.5], [N.G5, 0.07, 0.16, 'sine', 0.5]],
    unplug: [[N.G5, 0, 0.08, 'sine', 0.45], [N.C5, 0.07, 0.16, 'sine', 0.45]],
    connect: [[N.E5, 0, 0.08, 'sine', 0.35], [N.B5, 0.06, 0.1, 'sine', 0.35]],
    disconnect: [[N.B5, 0, 0.08, 'sine', 0.35], [N.E5, 0.06, 0.1, 'sine', 0.35]],
    ai: [[N.D5, 0, 0.12, 'sine', 0.4], [N.A5, 0.08, 0.12, 'sine', 0.35], [N.D6 || 1175, 0.16, 0.22, 'sine', 0.3]],
    click: [[1800, 0, 0.025, 'sine', 0.25]],
  },
  retro: {
    label: '8-bit 复古',
    build_ok: [[N.C5, 0, 0.08, 'square', 0.3], [N.E5, 0.08, 0.08, 'square', 0.3], [N.G5, 0.16, 0.08, 'square', 0.3], [N.C6, 0.24, 0.25, 'square', 0.3]],
    build_fail: [[400, 0, 0.5, 'square', 0.3, 120]],
    flash_ok: [[N.G5, 0, 0.07, 'square', 0.28], [N.G5, 0.09, 0.07, 'square', 0.28], [N.G5, 0.18, 0.07, 'square', 0.28], [N.E6, 0.27, 0.35, 'square', 0.28]],
    task_ok: [[988, 0, 0.07, 'square', 0.28], [1319, 0.07, 0.2, 'square', 0.28]],
    task_fail: [[300, 0, 0.35, 'sawtooth', 0.25, 100]],
    cancel: [[600, 0, 0.15, 'square', 0.22, 300]],
    crash: [[200, 0, 0.12, 'sawtooth', 0.3], [150, 0.14, 0.12, 'sawtooth', 0.3], [100, 0.28, 0.4, 'sawtooth', 0.3, 50]],
    warn: [[1200, 0, 0.06, 'square', 0.25], [900, 0.1, 0.06, 'square', 0.25]],
    plug: [[600, 0, 0.18, 'square', 0.25, 1400]],
    unplug: [[1400, 0, 0.18, 'square', 0.25, 600]],
    connect: [[1000, 0, 0.05, 'square', 0.2], [1500, 0.06, 0.05, 'square', 0.2]],
    disconnect: [[1500, 0, 0.05, 'square', 0.2], [1000, 0.06, 0.05, 'square', 0.2]],
    ai: [[N.E5, 0, 0.06, 'square', 0.22], [N.G5, 0.06, 0.06, 'square', 0.22], [N.E6, 0.12, 0.06, 'square', 0.22], [N.C6, 0.18, 0.06, 'square', 0.22], [N.D5, 0.24, 0.06, 'square', 0.22], [N.G6, 0.3, 0.12, 'square', 0.22]],
    click: [[2400, 0, 0.02, 'square', 0.12]],
  },
  soft: {
    label: '柔和',
    build_ok: [[N.G4, 0, 0.4, 'sine', 0.45], [N.D5, 0.12, 0.5, 'sine', 0.35]],
    build_fail: [[N.D4, 0, 0.6, 'sine', 0.5]],
    flash_ok: [[N.C5, 0, 0.5, 'sine', 0.35], [N.E5, 0.1, 0.5, 'sine', 0.3], [N.G5, 0.2, 0.6, 'sine', 0.28]],
    task_ok: [[N.A4, 0, 0.45, 'sine', 0.4]],
    task_fail: [[N.F4, 0, 0.5, 'sine', 0.45]],
    cancel: [[N.E4, 0, 0.3, 'sine', 0.3]],
    crash: [[N.C4, 0, 0.35, 'triangle', 0.5], [N.C4, 0.45, 0.35, 'triangle', 0.5]],
    warn: [[N.E5, 0, 0.3, 'sine', 0.35]],
    plug: [[N.C5, 0, 0.3, 'sine', 0.35]],
    unplug: [[N.G4, 0, 0.3, 'sine', 0.3]],
    connect: [[N.E5, 0, 0.2, 'sine', 0.25]],
    disconnect: [[N.B4, 0, 0.2, 'sine', 0.25]],
    ai: [[N.F5, 0, 0.35, 'sine', 0.3]],
    click: [[1200, 0, 0.02, 'sine', 0.15]],
  },
  scifi: {
    label: '科幻',
    build_ok: [[500, 0, 0.35, 'sine', 0.45, 1600], [1600, 0.3, 0.2, 'sine', 0.3]],
    build_fail: [[900, 0, 0.45, 'sawtooth', 0.25, 150]],
    flash_ok: [[300, 0, 0.25, 'sine', 0.4, 1200], [1200, 0.22, 0.12, 'sine', 0.35], [1800, 0.34, 0.25, 'sine', 0.3]],
    task_ok: [[700, 0, 0.25, 'sine', 0.4, 1400]],
    task_fail: [[700, 0, 0.3, 'triangle', 0.4, 250]],
    cancel: [[800, 0, 0.2, 'sine', 0.3, 400]],
    crash: [[1000, 0, 0.25, 'sawtooth', 0.22, 400], [1000, 0.3, 0.25, 'sawtooth', 0.22, 400], [1000, 0.6, 0.35, 'sawtooth', 0.22, 300]],
    warn: [[1400, 0, 0.12, 'sine', 0.35, 900], [1400, 0.16, 0.12, 'sine', 0.35, 900]],
    plug: [[400, 0, 0.22, 'sine', 0.35, 1800]],
    unplug: [[1800, 0, 0.22, 'sine', 0.3, 400]],
    connect: [[1200, 0, 0.1, 'sine', 0.25, 2000]],
    disconnect: [[2000, 0, 0.1, 'sine', 0.25, 1200]],
    ai: [[600, 0, 0.12, 'sine', 0.3, 900], [900, 0.12, 0.12, 'sine', 0.3, 1350], [1350, 0.24, 0.2, 'sine', 0.25, 2000]],
    click: [[3000, 0, 0.015, 'sine', 0.12]],
  },
};

const KEY = 'cf-sound';
const DEFAULTS = { enabled: true, volume: 0.6, theme: 'classic', voice: false, onlyBackground: false, events: Object.fromEntries(Object.entries(EVENTS).map(([k, v]) => [k, v.def])) };

export const sound = {
  prefs: { ...DEFAULTS, ...JSON.parse(localStorage.getItem(KEY) || '{}') },
  ctx: null,
  played: [], // 最近播放的事件 (测试用)

  save() { localStorage.setItem(KEY, JSON.stringify(this.prefs)); },
  set(k, v) { this.prefs[k] = v; this.save(); },
  setEvent(e, v) { this.prefs.events = { ...this.prefs.events, [e]: v }; this.save(); },

  _ctx() {
    if (!this.ctx) {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (!AC) return null;
      this.ctx = new AC();
    }
    if (this.ctx.state === 'suspended') this.ctx.resume();
    return this.ctx;
  },

  // force: 试听用, 忽略开关
  play(event, { force = false, theme } = {}) {
    const p = this.prefs;
    if (!force && (!p.enabled || p.events[event] === false || (p.onlyBackground && document.hasFocus()))) return false;
    const notes = (THEMES[theme || p.theme] || THEMES.classic)[event];
    if (!notes) return false;
    this.played.push(event); if (this.played.length > 50) this.played.shift();
    const ctx = this._ctx();
    if (ctx) {
      const master = ctx.createGain();
      master.gain.value = Math.max(0, Math.min(1, p.volume)) * 0.5;
      master.connect(ctx.destination);
      const t0 = ctx.currentTime + 0.01;
      for (const [f, start, dur, type, vol, slideTo] of notes) {
        const o = ctx.createOscillator(); const g = ctx.createGain();
        o.type = type; o.frequency.setValueAtTime(f, t0 + start);
        if (slideTo) o.frequency.exponentialRampToValueAtTime(slideTo, t0 + start + dur);
        // 包络: 快速起音 + 指数衰减, 避免爆音
        g.gain.setValueAtTime(0.0001, t0 + start);
        g.gain.exponentialRampToValueAtTime(vol, t0 + start + 0.012);
        g.gain.exponentialRampToValueAtTime(0.0001, t0 + start + dur);
        o.connect(g); g.connect(master);
        o.start(t0 + start); o.stop(t0 + start + dur + 0.05);
      }
    }
    if (p.voice && EVENTS[event]?.speak && !force) this.speak(EVENTS[event].speak);
    return true;
  },

  speak(text) {
    if (!('speechSynthesis' in window) || !text) return;
    const u = new SpeechSynthesisUtterance(text);
    const lang = document.documentElement.lang === 'zh-TW' ? 'zh-TW' : 'zh-CN';
    u.lang = lang;
    const v = speechSynthesis.getVoices().find((x) => x.lang.replace('_', '-').startsWith(lang)) || speechSynthesis.getVoices().find((x) => /^zh/i.test(x.lang));
    if (v) u.voice = v;
    u.volume = Math.max(0.1, this.prefs.volume); u.rate = 1.05;
    speechSynthesis.cancel(); speechSynthesis.speak(u);
  },

  voices() { return 'speechSynthesis' in window ? speechSynthesis.getVoices().filter((v) => /^zh/i.test(v.lang)) : []; },
};

// ---------------------------------------------------------------- 把事件接上音效
export function initSounds() {
  // 自动播放规则: 第一次点击 / 按键时解除音讯锁定 (桌面版另以 WebView2 参数关闭此限制)
  const unlock = () => { sound._ctx(); window.removeEventListener('pointerdown', unlock, true); window.removeEventListener('keydown', unlock, true); };
  window.addEventListener('pointerdown', unlock, true);
  window.addEventListener('keydown', unlock, true);
  on('task.end', (t) => {
    const k = t.kind || '';
    if (t.status === 'cancelled') return sound.play('cancel');
    const ok = t.status === 'ok';
    if (k === 'build_flash') return sound.play(ok ? 'flash_ok' : 'build_fail');  // 失败多半出在编译阶段
    if (/flash|production|write-bin|ota/.test(k)) return sound.play(ok ? 'flash_ok' : 'task_fail');
    if (/build|clean|target|reconfigure/.test(k)) return sound.play(ok ? 'build_ok' : 'build_fail');
    sound.play(ok ? 'task_ok' : 'task_fail');
  });
  let lastCrash = 0;
  on('monitor.crash', () => { if (Date.now() - lastCrash > 3000) { lastCrash = Date.now(); sound.play('crash'); } });
  on('coredump.capturing', () => sound.play('crash'));
  let lastWarn = 0;
  const warn = () => { if (Date.now() - lastWarn > 5000) { lastWarn = Date.now(); sound.play('warn'); } };
  on('monitor.hint', warn);
  on('task.hint', warn);
  let wasOpen = false;
  on('monitor.status', (s) => {
    const open = s.state === 'open';
    if (open && !wasOpen) sound.play('connect');
    if (!open && wasOpen && s.state === 'closed') sound.play('disconnect');
    wasOpen = open;
  });
  on('ai.done', () => sound.play('ai'));
  on('ai.error', () => sound.play('task_fail'));
  document.addEventListener('click', (e) => { if (e.target.closest('.btn')) sound.play('click'); }, true);
}

// 串口插拔 (由 app.js 的侦测回圈呼叫)
export function portsChanged(added, removed) {
  if (added.some((p) => p.is_esp)) sound.play('plug');
  else if (removed.length) sound.play('unplug');
}
