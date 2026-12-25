// 网络工具：MQTT 测试服务器、TCP/UDP 收发、HTTP 请求测试
import { api } from '../api.js';
import { on } from '../bus.js';
import { icon } from '../icons.js';
import { $, $$, esc, toast, copyText } from '../ui.js';
import { state, refreshConfig } from '../state.js';

const MAX_ROWS = 500;
const fmtT = (t) => new Date(t * 1000).toLocaleTimeString([], { hour12: false }) + '.' + String(Math.floor((t % 1) * 1000)).padStart(3, '0');

export default {
  id: 'net',
  title: '网络工具',
  icon: 'globe',
  async mount(box) {
    this.box = box;
    this.tab = 'mqtt';
    this.msgs = []; this.netRows = []; this.mqttFilter = '';
    box.innerHTML = `<div class="page-head"><div><h1>网络工具</h1><p>测试板子的网络功能：内建 MQTT 测试服务器 (板子直接连到这台电脑)、TCP / UDP 收发、HTTP 请求。全部在本机执行，不需要网络上的服务。</p></div></div>
      <div class="tabs" id="nt-tabs"><button data-t="mqtt" class="on">${icon('radio', 'sm')}MQTT 测试服务器</button><button data-t="sock">${icon('terminal', 'sm')}TCP / UDP</button><button data-t="http">${icon('globe', 'sm')}HTTP 请求</button></div>
      <div id="nt-mqtt"></div><div id="nt-sock" style="display:none"></div><div id="nt-http" style="display:none"></div>`;
    $$('#nt-tabs button', box).forEach((b) => (b.onclick = () => {
      this.tab = b.dataset.t;
      $$('#nt-tabs button', box).forEach((x) => x.classList.toggle('on', x === b));
      ['mqtt', 'sock', 'http'].forEach((t) => ($(`#nt-${t}`, box).style.display = t === this.tab ? '' : 'none'));
    }));
    this.mountMqtt(); this.mountSock(); this.mountHttp();
    on('mqtt.status', (s) => this.renderMqttStatus(s));
    on('mqtt.msg', (m) => {
      if (this.mq) { this.mq.count += 1; const b = $('#mq-badge', this.box); if (b && this.mq.running) b.textContent = `执行中 · 已转送 ${this.mq.count} 则`; }
      this.msgs.push(m); if (this.msgs.length > MAX_ROWS) this.msgs.shift(); this.queueMsgs(); });
    on('mqtt.log', (l) => { this.msgs.push({ ...l, sys: true }); this.queueMsgs(); });
    on('net.rx', (r) => { this.netRows.push(r); if (this.netRows.length > MAX_ROWS) this.netRows.shift(); this.queueSock(); });
    on('net.state', (s) => this.syncSock(s));
    this.renderMqttStatus(await api.mqtt_status());
  },
  boardHost() { return (state.config && (state.config['ota.host'] || state.config.ota?.host)) || ''; },

  // ------------------------------------------------------------ MQTT
  mountMqtt() {
    const c = $('#nt-mqtt', this.box);
    c.innerHTML = `<div class="split">
      <div class="card"><h3>${icon('radio')}服务器<span class="grow"></span><span class="badge" id="mq-badge">已停止</span></h3>
        <div class="row"><label class="small muted">连接埠</label><input class="input mono" id="mq-port" value="1883" style="width:90px"><button class="btn btn-primary" id="mq-btn">${icon('play', 'sm')}启动</button></div>
        <div id="mq-info" class="small" style="margin-top:12px"></div>
        <h5 style="margin-top:14px">已连线的装置</h5><div id="mq-clients" class="small muted">—</div>
        <h5 style="margin-top:14px">发布讯息到板子</h5>
        <input class="input mono" id="mq-topic" placeholder="主题，例如 esp32/cmd" style="width:100%">
        <textarea class="input mono" id="mq-payload" rows="3" placeholder='内容，例如 {"led":1}' style="width:100%;margin-top:6px"></textarea>
        <div class="row" style="margin-top:6px"><label class="check small"><input type="checkbox" id="mq-retain">保留讯息 (retain)</label><span class="grow"></span><button class="btn" id="mq-pub">${icon('upload', 'sm')}发布</button></div>
      </div>
      <div class="card"><h3>${icon('history')}讯息<span class="grow"></span><input class="input mono" id="mq-filter" placeholder="过滤主题 (可用 + #)" style="width:180px;height:30px"><button class="btn btn-ghost btn-sm" id="mq-clear">${icon('trash', 'sm')}</button></h3>
        <div id="mq-msgs" class="logview" style="height:430px;min-height:0"></div></div></div>
      <div class="card" style="margin-top:16px"><h3>${icon('code')}板子端程式码 (ESP-IDF esp-mqtt)<span class="grow"></span><button class="btn btn-sm" id="mq-copy">${icon('copy', 'sm')}复制</button></h3><pre class="code" id="mq-code" style="margin:0"></pre></div>`;
    $('#mq-btn', c).onclick = async () => {
      const st = await api.mqtt_status();
      if (st.running) await api.mqtt_stop();
      else { const r = await api.mqtt_start(+$('#mq-port', c).value || 1883); if (r.ok === false) toast(r.error, 'err'); }
      this.renderMqttStatus(await api.mqtt_status());
    };
    $('#mq-pub', c).onclick = async () => {
      const r = await api.mqtt_publish($('#mq-topic', c).value.trim(), $('#mq-payload', c).value, $('#mq-retain', c).checked);
      if (r.ok === false) toast(r.error, 'warn'); else toast(`已发布，送达 ${r.to} 个订阅者`, r.to ? 'ok' : 'info');
    };
    $('#mq-filter', c).oninput = (e) => { this.mqttFilter = e.target.value.trim(); this.renderMsgs(); };
    $('#mq-clear', c).onclick = () => { this.msgs = []; this.renderMsgs(); };
    $('#mq-copy', c).onclick = () => { copyText($('#mq-code', c).textContent); toast('已复制', 'ok'); };
  },
  renderMqttStatus(s) {
    const c = $('#nt-mqtt', this.box);
    if (!c || !s) return;
    this.mq = s;
    $('#mq-badge', c).className = `badge ${s.running ? 'ok' : ''}`; $('#mq-badge', c).textContent = s.running ? `执行中 · 已转送 ${s.count} 则` : '已停止';
    $('#mq-btn', c).innerHTML = s.running ? `${icon('stop', 'sm')}停止` : `${icon('play', 'sm')}启动`;
    $('#mq-btn', c).classList.toggle('btn-primary', !s.running);
    $('#mq-port', c).disabled = s.running;
    if (s.running) $('#mq-port', c).value = s.port;
    const ip = (s.ips[0] || {}).ip || '电脑的 IP';
    $('#mq-info', c).innerHTML = s.running ? `板子连到：${s.ips.map((x) => `<code>mqtt://${esc(x.ip)}:${s.port}</code> <span class="muted">(${esc(x.iface)})</span>`).join('<br>') || '<span class="warn-t">找不到区域网络 IP</span>'}
      <div class="muted" style="margin-top:6px">板子与电脑要在同一个网络。第一次启动时 Windows 防火墙可能会询问，请允许「私人网络」。</div>` : '<span class="muted">启动后，板子用 esp-mqtt 连到这台电脑即可测试，不需要外部 broker。</span>';
    $('#mq-clients', c).innerHTML = s.clients.length ? s.clients.map((x) => `<div class="check-row" style="padding:6px 0"><span class="dot ok"></span><div class="grow"><b class="mono">${esc(x.id)}</b> <span class="muted">${esc(x.addr)}</span>
      <div class="muted">订阅：${x.subs.length ? x.subs.map((t) => `<code>${esc(t)}</code>`).join(' ') : '无'}</div></div></div>`).join('') : '—';
    $('#mq-code', c).textContent = `#include "mqtt_client.h"   // main/CMakeLists.txt 的 PRIV_REQUIRES 加 mqtt

static void on_mqtt(void *arg, esp_event_base_t base, int32_t id, void *data)
{
    esp_mqtt_event_handle_t e = data;
    if (id == MQTT_EVENT_CONNECTED) {
        esp_mqtt_client_subscribe(e->client, "esp32/cmd", 0);
        esp_mqtt_client_publish(e->client, "esp32/status", "online", 0, 0, 1);
    } else if (id == MQTT_EVENT_DATA) {
        printf("收到 %.*s: %.*s\\n", e->topic_len, e->topic, e->data_len, e->data);
    }
}

// Wi-Fi 连上之后:
esp_mqtt_client_config_t cfg = { .broker.address.uri = "mqtt://${ip}:${s.port}" };
esp_mqtt_client_handle_t client = esp_mqtt_client_init(&cfg);
esp_mqtt_client_register_event(client, ESP_EVENT_ANY_ID, on_mqtt, NULL);
esp_mqtt_client_start(client);`;
  },
  queueMsgs() { if (this._mq) return; this._mq = requestAnimationFrame(() => { this._mq = null; this.renderMsgs(); }); },
  renderMsgs() {
    const el = $('#mq-msgs', this.box);
    if (!el) return;
    const f = this.mqttFilter;
    const match = (t) => !f || (f.includes('+') || f.includes('#') ? new RegExp('^' + f.replace(/[.*?^${}()|[\]\\]/g, '\\$&').replace(/\+/g, '[^/]+').replace(/#$/, '.*') + '$').test(t) : t.includes(f));
    const rows = this.msgs.filter((m) => m.sys || match(m.topic)).slice(-300);
    el.innerHTML = rows.map((m) => m.sys ? `<div class="l-tr">${fmtT(m.t)}  ── ${esc(m.text)}</div>`
      : `<div style="margin-bottom:4px"><span class="l-tr">${fmtT(m.t)}</span> <span class="l-cmd">${esc(m.topic)}</span>${m.retain ? ' <span class="l-warn">[保留]</span>' : ''} <span class="l-tr">← ${esc(m.from)}${m.qos ? ` QoS${m.qos}` : ''} → ${m.to} 订阅者</span><div style="padding-left:14px">${m.text != null ? esc(m.text) || '<span class="l-tr">(空)</span>' : `<span class="l-info">${esc(m.hex)}</span>`}</div></div>`).join('') || '<span class="l-tr">还没有讯息</span>';
    el.scrollTop = el.scrollHeight;
  },

  // ------------------------------------------------------------ TCP / UDP
  mountSock() {
    const c = $('#nt-sock', this.box);
    c.innerHTML = `<div class="card"><div class="row wrap">
        <div class="seg" id="sk-mode"><button data-m="tcp-client" class="on">TCP 客户端</button><button data-m="tcp-server">TCP 服务器</button><button data-m="udp">UDP</button></div>
        <input class="input mono" id="sk-host" placeholder="板子 IP" style="width:160px"><input class="input mono" id="sk-port" placeholder="连接埠" value="3333" style="width:90px">
        <span id="sk-lp-w" style="display:none"><input class="input mono" id="sk-lport" placeholder="本机连接埠" value="3334" style="width:110px"></span>
        <button class="btn btn-primary" id="sk-open">${icon('play', 'sm')}连线</button><span class="grow"></span><span class="small muted" id="sk-state">未连线</span></div>
        <div class="small muted" id="sk-hint" style="margin-top:8px"></div></div>
      <div class="card" style="margin-top:16px"><div class="row"><h3 style="margin:0">收发纪录</h3><span class="grow"></span><label class="check small"><input type="checkbox" id="sk-hexv">以十六进位显示</label><button class="btn btn-ghost btn-sm" id="sk-clear">${icon('trash', 'sm')}</button></div>
        <div id="sk-log" class="logview" style="height:330px;min-height:0;margin-top:8px"></div>
        <div class="row" style="margin-top:10px"><input class="input grow mono" id="sk-send" placeholder="要送出的内容 (Enter 送出)">
          <select class="input" id="sk-eol" style="width:110px"><option value="">不加换行</option><option value="lf" selected>\\n</option><option value="crlf">\\r\\n</option></select>
          <label class="check small"><input type="checkbox" id="sk-hex">HEX</label><button class="btn" id="sk-go">${icon('upload', 'sm')}送出</button></div></div>`;
    this.sockMode = 'tcp-client';
    const hints = { 'tcp-client': '电脑连到板子上的 TCP 服务器 (板子 IP 会自动从监视器带入)。', 'tcp-server': '电脑当服务器，板子用 TCP 连到下方 IP 与连接埠。', udp: '本机连接埠收板子送来的封包；目标位址留空则回覆给最后一个送来的装置。' };
    const sync = () => {
      $('#sk-hint', c).innerHTML = hints[this.sockMode] + (this.sockMode !== 'tcp-client' ? ` 电脑 IP：${(this.ips || []).map((x) => `<code>${esc(x.ip)}</code>`).join(' ')}` : '');
      $('#sk-host', c).style.display = this.sockMode === 'tcp-server' ? 'none' : '';
      $('#sk-lp-w', c).style.display = this.sockMode === 'udp' ? '' : 'none';
      $('#sk-host', c).placeholder = this.sockMode === 'udp' ? '目标 IP (可留空)' : '板子 IP';
    };
    $$('#sk-mode button', c).forEach((b) => (b.onclick = () => { if (this.sockOpen) return toast('请先中断目前的连线', 'warn'); this.sockMode = b.dataset.m; $$('#sk-mode button', c).forEach((x) => x.classList.toggle('on', x === b)); sync(); }));
    $('#sk-open', c).onclick = async () => {
      if (this.sockOpen) { this.syncSock(await api.net_close()); return; }
      const r = await api.net_open(this.sockMode, $('#sk-host', c).value.trim(), +$('#sk-port', c).value, +$('#sk-lport', c).value || null);
      if (r.ok === false) return toast(r.error, 'err', '无法开启');
      this.syncSock(await api.net_status());
    };
    const send = async () => {
      const v = $('#sk-send', c).value;
      const r = await api.net_send(v, $('#sk-hex', c).checked, $('#sk-eol', c).value);
      if (r.ok === false) toast(r.error, 'warn'); else $('#sk-send', c).value = '';
    };
    $('#sk-go', c).onclick = send;
    $('#sk-send', c).onkeydown = (e) => { if (e.key === 'Enter') send(); };
    $('#sk-hexv', c).onchange = () => this.renderSock();
    $('#sk-clear', c).onclick = () => { this.netRows = []; this.renderSock(); };
    api.net_status().then((s) => { this.ips = s.ips; sync(); this.syncSock(s); });
    this.syncSockUI = sync;
  },
  syncSock(s) {
    const c = $('#nt-sock', this.box);
    this.sockOpen = !!s.open;
    $('#sk-open', c).innerHTML = s.open ? `${icon('stop', 'sm')}中断` : `${icon('play', 'sm')}${this.sockMode === 'tcp-client' ? '连线' : '开启'}`;
    $('#sk-open', c).classList.toggle('btn-primary', !s.open);
    $('#sk-state', c).textContent = s.open ? (s.mode === 'tcp-server' ? `监听中 · ${s.peers} 个连线` : s.mode === 'udp' ? 'UDP 已开启' : (s.peers ? '已连线' : '已断线')) : '未连线';
  },
  queueSock() { if (this._sk) return; this._sk = requestAnimationFrame(() => { this._sk = null; this.renderSock(); }); },
  renderSock() {
    const el = $('#sk-log', this.box);
    if (!el) return;
    const hex = $('#sk-hexv', this.box).checked;
    el.innerHTML = this.netRows.slice(-300).map((r) => r.dir === 'sys' ? `<div class="l-tr">${fmtT(r.t)}  ── ${esc(r.text)}</div>`
      : `<div><span class="l-tr">${fmtT(r.t)}</span> <span class="${r.dir === 'tx' ? 'l-cmd' : 'l-info'}">${r.dir === 'tx' ? '→ 送出' : '← ' + esc(r.src)}</span> <span class="l-tr">${r.size} B</span> ${hex || r.text == null ? esc(r.hex) : esc(r.text)}</div>`).join('') || '<span class="l-tr">还没有资料</span>';
    el.scrollTop = el.scrollHeight;
  },

  // ------------------------------------------------------------ HTTP
  mountHttp() {
    const c = $('#nt-http', this.box);
    c.innerHTML = `<div class="card"><div class="row"><select class="input" id="ht-m" style="width:100px">${['GET', 'POST', 'PUT', 'DELETE', 'PATCH'].map((m) => `<option>${m}</option>`).join('')}</select>
        <input class="input grow mono" id="ht-url" placeholder="http://板子IP/路径"><button class="btn btn-primary" id="ht-go">${icon('play', 'sm')}送出</button></div>
        <div class="grid c2" style="margin-top:10px"><div class="field"><label>Headers (每行 Key: Value)</label><textarea class="input mono" id="ht-h" rows="4" placeholder="Content-Type: application/json"></textarea></div>
        <div class="field"><label>Body (POST / PUT)</label><textarea class="input mono" id="ht-b" rows="4" placeholder='{"led": 1}'></textarea></div></div></div>
      <div class="card" style="margin-top:16px"><h3>回应<span class="grow"></span><span id="ht-meta" class="small muted"></span></h3><div id="ht-res" class="muted small">—</div></div>`;
    $('#ht-go', c).onclick = async () => {
      const headers = Object.fromEntries($('#ht-h', c).value.split('\n').map((l) => l.split(':')).filter((p) => p.length > 1 && p[0].trim()).map(([k, ...v]) => [k.trim(), v.join(':').trim()]));
      $('#ht-go', c).disabled = true; $('#ht-res', c).innerHTML = '<div class="skel" style="height:80px"></div>';
      const r = await api.http_test($('#ht-m', c).value, $('#ht-url', c).value.trim(), headers, $('#ht-b', c).value);
      $('#ht-go', c).disabled = false;
      if (r.ok === false) { $('#ht-meta', c).textContent = `${r.ms ?? ''} ms`; $('#ht-res', c).innerHTML = `<span class="err-t">${esc(r.error)}</span>`; return; }
      let body = r.text;
      if (body != null) { try { body = JSON.stringify(JSON.parse(body), null, 2); } catch { /* 不是 JSON */ } }
      $('#ht-meta', c).innerHTML = `<span class="badge ${r.status < 300 ? 'ok' : r.status < 400 ? 'warn' : 'err'}">${r.status} ${esc(r.reason || '')}</span> · ${r.ms} ms · ${r.size.toLocaleString()} B`;
      $('#ht-res', c).classList.remove('muted');
      $('#ht-res', c).innerHTML = `<details><summary class="small">Headers</summary><pre class="code small">${esc(Object.entries(r.headers).map(([k, v]) => `${k}: ${v}`).join('\n'))}</pre></details>
        <pre class="code" style="max-height:420px;overflow:auto">${body != null ? esc(body) : esc(r.hex)}</pre>`;
    };
    $('#ht-url', c).onkeydown = (e) => { if (e.key === 'Enter') $('#ht-go', c).click(); };
  },

  async show() {
    await refreshConfig();
    const host = this.boardHost();
    if (host) {
      if (!$('#sk-host', this.box).value) $('#sk-host', this.box).value = host;
      if (!$('#ht-url', this.box).value) $('#ht-url', this.box).value = `http://${host}/`;
    }
    this.renderMsgs(); this.renderSock();
  },
};
