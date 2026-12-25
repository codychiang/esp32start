import { api } from '../api.js';
import { on } from '../bus.js';
import { icon, emptyArt } from '../icons.js';
import { $, $$, esc, toast } from '../ui.js';
import { openMonitor, mon } from './monitor.js';
import { go } from '../router.js';

// 简易 radix-2 FFT (实数输入)
function fft(re) {
  const n = re.length; const im = new Float32Array(n);
  for (let i = 1, j = 0; i < n; i++) {
    let bit = n >> 1;
    for (; j & bit; bit >>= 1) j ^= bit;
    j ^= bit;
    if (i < j) { [re[i], re[j]] = [re[j], re[i]]; }
  }
  for (let len = 2; len <= n; len <<= 1) {
    const ang = (-2 * Math.PI) / len; const wr = Math.cos(ang); const wi = Math.sin(ang);
    for (let i = 0; i < n; i += len) {
      let cr = 1, ci = 0;
      for (let k = 0; k < len / 2; k++) {
        const ar = re[i + k], ai = im[i + k];
        const br = re[i + k + len / 2] * cr - im[i + k + len / 2] * ci;
        const bi = re[i + k + len / 2] * ci + im[i + k + len / 2] * cr;
        re[i + k] = ar + br; im[i + k] = ai + bi; re[i + k + len / 2] = ar - br; im[i + k + len / 2] = ai - bi;
        const t = cr * wr - ci * wi; ci = cr * wi + ci * wr; cr = t;
      }
    }
  }
  const mag = new Float32Array(n / 2);
  for (let i = 0; i < n / 2; i++) mag[i] = Math.hypot(re[i], im[i]) / n;
  return mag;
}

export default {
  id: 'audio',
  title: '音频调试',
  icon: 'wave',
  async mount(box) {
    this.box = box;
    this.spec = null;
    box.innerHTML = `
      <div class="page-head"><div><h1>音频调试工具</h1><p>即时显示 I2S 麦克风的波形、音量与频谱，并可录成 WAV。为 AI 语音开发准备。</p></div>
        <div class="actions"><button class="btn" id="au-new">${icon('plus', 'sm')}用 audio_dump 模板建立项目</button></div></div>
      <div class="split">
        <div>
          <div class="card pad0" style="padding:14px">
            <div class="row" style="margin-bottom:10px"><b class="grow">${icon('wave', 'sm')} 波形</b><span class="muted small" id="au-meta">等待资料…</span></div>
            <canvas class="scope" id="au-wave"></canvas>
            <div class="row" style="margin:14px 0 10px"><b class="grow">${icon('chart', 'sm')} 频谱</b><span class="muted small" id="au-peak"></span></div>
            <canvas class="scope" id="au-spec" style="height:180px"></canvas>
          </div>
        </div>
        <div>
          <div class="card">
            <h3>${icon('gauge')}音量</h3>
            <div class="vu" style="margin:12px 0 6px"><i id="au-vu" style="width:0"></i></div>
            <div class="row small"><span class="grow muted">RMS <b id="au-db">— dBFS</b></span><span class="muted">峰值 <b id="au-pk">—</b></span></div>
            <div id="au-clip" class="small err-t" style="margin-top:6px;display:none">${icon('alert', 'sm')} 削波 (clipping)！请降低增益或远离麦克风</div>
            <div class="small muted" style="margin-top:6px">掉包 <b id="au-drop">0</b></div>
            <hr class="sep">
            <div class="btn-row"><button class="btn btn-primary" id="au-mon">${icon('play', 'sm')}开始接收</button><button class="btn" id="au-rec" disabled>${icon('record', 'sm')}录音</button><span id="au-rect" class="small"></span></div>
          </div>
          <div class="card"><h3>${icon('mic')}录音档<span class="grow"></span><button class="btn btn-sm btn-ghost" id="au-refresh">${icon('refresh', 'sm')}</button></h3><div class="list" id="au-list"></div></div>
          <div class="card"><h3>${icon('info')}判读提示</h3><ul class="small" style="padding-left:18px;color:var(--text-2);margin:6px 0 0">
            <li>安静时 RMS 约 -60 ~ -50 dBFS 为正常；高于 -40 表示底噪偏大。</li>
            <li>说话时约 -30 ~ -12 dBFS。一直是 -90 或固定值：检查 WS/SCK/SD 接线与 L/R 脚位。</li>
            <li>频谱在 50/60 Hz 及倍频有尖峰：电源杂讯，麦克风改用独立 3.3V 或加电容。</li>
            <li>ESP-SR 唤醒词建议输入音量在 -30 ~ -20 dBFS。</li></ul></div>
        </div></div>`;
    this.wave = $('#au-wave', box); this.specC = $('#au-spec', box);
    on('audio.frame', (f) => this.onFrame(f));
    document.addEventListener('cf:monitor', () => this.syncBtn());
    $('#au-new', box).onclick = () => go('projects', { new: 1, template: 'audio_dump' });
    $('#au-mon', box).onclick = async () => { if (mon.open) await api.monitor_close(); else await openMonitor(); };
    $('#au-rec', box).onclick = async () => {
      if (this.recording) { const r = await api.audio_record(false); this.recording = false; toast(`已储存 ${r.seconds}s：${r.path}`, 'ok'); this.loadList(); }
      else { await api.audio_record(true); this.recording = true; }
      this.syncBtn();
    };
    $('#au-refresh', box).onclick = () => this.loadList();
    this.loadList();
  },
  show() { this.syncBtn(); this.resize(); },

  resize() {
    for (const c of [this.wave, this.specC]) { c.width = c.clientWidth * devicePixelRatio; c.height = c.clientHeight * devicePixelRatio; }
  },

  syncBtn() {
    const b = $('#au-mon', this.box);
    b.innerHTML = mon.open ? `${icon('stop', 'sm')}停止接收` : `${icon('play', 'sm')}开始接收`;
    b.classList.toggle('btn-primary', !mon.open);
    $('#au-rec', this.box).disabled = !mon.open;
    $('#au-rec', this.box).innerHTML = this.recording ? `${icon('stop', 'sm')}停止录音` : `${icon('record', 'sm')}录音`;
  },

  onFrame(f) {
    if (!this.box.classList.contains('on')) return;
    if (this.wave.width !== this.wave.clientWidth * devicePixelRatio) this.resize();
    const bin = atob(f.pcm); const n = bin.length / 2;
    const s = new Float32Array(n);
    for (let i = 0; i < n; i++) { let v = bin.charCodeAt(2 * i) | (bin.charCodeAt(2 * i + 1) << 8); if (v & 0x8000) v -= 0x10000; s[i] = v / 32768; }
    $('#au-meta', this.box).textContent = `${f.rate} Hz · 16-bit mono`;
    const pct = Math.max(0, Math.min(100, ((f.db + 70) / 70) * 100));
    $('#au-vu', this.box).style.width = `${pct}%`;
    $('#au-db', this.box).textContent = `${f.db.toFixed(1)} dBFS`;
    $('#au-pk', this.box).textContent = f.peak;
    $('#au-drop', this.box).textContent = f.dropped;
    $('#au-clip', this.box).style.display = f.clip ? '' : 'none';
    $('#au-rect', this.box).innerHTML = f.recording ? `<span class="rec-dot"></span> ${f.rec_seconds}s` : '';
    this.drawWave(s);
    if (n >= 512) this.drawSpec(s.slice(n - 1024 > 0 ? n - 1024 : n - 512), f.rate);
  },

  drawWave(s) {
    const c = this.wave; const g = c.getContext('2d'); const w = c.width, h = c.height;
    g.clearRect(0, 0, w, h);
    g.strokeStyle = 'rgba(255,255,255,.07)'; g.lineWidth = 1;
    for (let y = 1; y < 4; y++) { g.beginPath(); g.moveTo(0, (h * y) / 4); g.lineTo(w, (h * y) / 4); g.stroke(); }
    g.strokeStyle = '#ff9a3d'; g.lineWidth = 1.5 * devicePixelRatio; g.beginPath();
    for (let x = 0; x < w; x++) { const v = s[Math.floor((x / w) * s.length)]; const y = h / 2 - v * (h / 2) * 0.95; x ? g.lineTo(x, y) : g.moveTo(x, y); }
    g.stroke();
  },

  drawSpec(s, rate) {
    const n = s.length >= 1024 ? 1024 : 512;
    const re = new Float32Array(n);
    for (let i = 0; i < n; i++) re[i] = s[i] * (0.5 - 0.5 * Math.cos((2 * Math.PI * i) / (n - 1)));
    const mag = fft(re);
    if (!this.spec || this.spec.length !== mag.length) this.spec = new Float32Array(mag.length);
    for (let i = 0; i < mag.length; i++) this.spec[i] = Math.max(mag[i], this.spec[i] * 0.85);
    const c = this.specC; const g = c.getContext('2d'); const w = c.width, h = c.height;
    g.clearRect(0, 0, w, h);
    const grad = g.createLinearGradient(0, h, 0, 0); grad.addColorStop(0, '#ff5f1f'); grad.addColorStop(1, '#ffd08a');
    g.fillStyle = grad;
    const bars = 96; let peakI = 1;
    for (let i = 1; i < this.spec.length; i++) if (this.spec[i] > this.spec[peakI]) peakI = i;
    for (let b = 0; b < bars; b++) {
      const lo = Math.floor(Math.pow(this.spec.length, b / bars)); const hi = Math.max(lo + 1, Math.floor(Math.pow(this.spec.length, (b + 1) / bars)));
      let m = 0; for (let i = lo; i < hi && i < this.spec.length; i++) m = Math.max(m, this.spec[i]);
      const db = 20 * Math.log10(m + 1e-9); const v = Math.max(0, (db + 100) / 100);
      const bw = w / bars; g.fillRect(b * bw + 1, h - v * h, bw - 2, v * h);
    }
    $('#au-peak', this.box).textContent = `主频 ≈ ${Math.round((peakI * rate) / n)} Hz`;
  },

  async loadList() {
    const list = await api.audio_recordings();
    const w = $('#au-list', this.box);
    w.innerHTML = list.length ? list.map((r) => `<div class="item"><div class="grow"><b class="small">${esc(r.name)}</b><div class="muted small">${r.seconds}s</div></div>
      <button class="btn btn-sm btn-ghost" data-play="${esc(r.name)}">${icon('play', 'sm')}</button><button class="btn btn-sm btn-ghost" data-show="${esc(r.path)}">${icon('folder', 'sm')}</button></div>`).join('')
      : `<div class="empty" style="padding:14px">${emptyArt('wave')}<p class="small">尚无录音</p></div>`;
    $$('[data-play]', w).forEach((b) => (b.onclick = async () => {
      const r = await api.audio_read(b.dataset.play);
      if (this.player) this.player.pause();
      this.player = new Audio(`data:audio/wav;base64,${r.b64}`); this.player.play();
    }));
    $$('[data-show]', w).forEach((b) => (b.onclick = () => api.reveal(b.dataset.show)));
  },
};
