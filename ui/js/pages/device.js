import { api } from '../api.js';
import { icon, emptyArt } from '../icons.js';
import { $, $$, esc, toast, confirmBox, fmtBytes } from '../ui.js';
import { follow } from '../tasks.js';
import { board } from '../state.js';
import { createHexView, b64ToBytes } from '../hexview.js';
import { askAI } from './ai.js';

const hex = (n) => '0x' + Number(n).toString(16).toUpperCase();
const parseNum = (v) => { v = String(v).trim().toLowerCase(); if (!v) return NaN; if (v.startsWith('0x')) return parseInt(v, 16); const m = v.match(/^(\d+)\s*([km])?b?$/); return m ? parseInt(m[1], 10) * ({ k: 1024, m: 1048576 }[m[2]] || 1) : NaN; };
const MEM_REGIONS = {
  esp32s3: [['内部 DRAM', 0x3fc88000, 0x8000], ['IRAM', 0x40370000, 0x8000], ['RTC FAST', 0x600fe000, 0x2000], ['GPIO 暂存器', 0x60004000, 0x100]],
  esp32: [['内部 DRAM', 0x3ffb0000, 0x8000], ['IRAM', 0x40080000, 0x8000], ['RTC SLOW', 0x50000000, 0x2000], ['GPIO 暂存器', 0x3ff44000, 0x100]],
  esp32c3: [['内部 SRAM', 0x3fc80000, 0x8000], ['RTC FAST', 0x50000000, 0x2000], ['GPIO 暂存器', 0x60004000, 0x100]],
};
const TYPE_CSV = { uint8_t: 'u8', int8_t: 'i8', uint16_t: 'u16', int16_t: 'i16', uint32_t: 'u32', int32_t: 'i32', uint64_t: 'u64', int64_t: 'i64', string: 'string', blob_data: 'hex2bin', blob: 'hex2bin' };

export default {
  id: 'device',
  title: '设备检视器',
  icon: 'chip',
  async mount(box) {
    this.box = box; this.tab = 'parts'; this.parts = null;
    box.innerHTML = `<div class="page-head"><div><h1>设备检视器</h1><p>直接读取开发板内部：分区、Flash、NVS 设定、eFuse、暂存器与内存。</p></div>
      <div class="actions"><span class="badge" id="dv-port"></span></div></div>
      <div class="hint warn" style="margin-bottom:14px"><span class="warn-t">${icon('info')}</span><div class="grow small">读取时会让板子进入下载模式 (程序会重新启动)。读取暂存器 / 内存时若 JTAG 除错正在执行，会改用 JTAG 读取<b>执行中的即时内容</b>。</div></div>
      <div class="tabs" id="dv-tabs">
        <button data-t="parts">${icon('layers', 'sm')}分区</button><button data-t="flash">${icon('file', 'sm')}Flash 检视</button>
        <button data-t="nvs">${icon('key', 'sm')}NVS 设定</button><button data-t="efuse">${icon('shield', 'sm')}eFuse</button>
        <button data-t="regs">${icon('sliders', 'sm')}暂存器</button><button data-t="mem">${icon('chip', 'sm')}内存</button></div>
      <div id="dv-body"></div>`;
    $$('#dv-tabs button', box).forEach((b) => (b.onclick = () => { this.tab = b.dataset.t; this.render(); }));
    this.hexv = createHexView({ name: 'flash' });
    this.memv = createHexView({ name: 'mem' });
  },
  show(params) { if (params?.tab) this.tab = params.tab; $('#dv-port', this.box).textContent = board().port ? `串口 ${board().port}` : '尚未选择串口'; this.render(); },

  async run(start, label) {
    if (!board().port && !/load|nvs_file/.test(label || '')) { toast('请先在顶部选择开发板串口', 'warn'); return null; }
    const end = await follow(await start, {});
    if (end.status !== 'ok') return null;
    return end.result;
  },

  render() {
    $$('#dv-tabs button', this.box).forEach((b) => b.classList.toggle('on', b.dataset.t === this.tab));
    const c = $('#dv-body', this.box);
    ({ parts: this.tabParts, flash: this.tabFlash, nvs: this.tabNvs, efuse: this.tabEfuse, regs: this.tabRegs, mem: this.tabMem })[this.tab].call(this, c);
  },

  // ---------------------------------------------------------------- 分区
  tabParts(c) {
    const p = this.parts;
    c.innerHTML = `<div class="card"><h3>${icon('layers')}板子上的分区表<span class="grow"></span><button class="btn btn-primary btn-sm" id="pt-read">${icon('download', 'sm')}从板子读取</button></h3>
      ${!p ? `<div class="empty" style="padding:24px">${emptyArt('chip')}<p class="small">按「从板子读取」读出 0x8000 的分区表。</p></div>` : `
      <p class="sub">Flash ${esc(p.flash_size || '?')} · ${p.partitions.length} 个分区</p>
      <table class="tbl small"><tr><th>名称</th><th>类型</th><th>位址</th><th>大小</th><th>旗标</th><th style="text-align:right">操作</th></tr>
      ${p.partitions.map((x, i) => `<tr><td><b>${esc(x.label)}</b></td><td><span class="badge">${esc(x.type)} / ${esc(x.subtype)}</span></td><td class="mono">${hex(x.offset)}</td><td>${fmtBytes(x.size)}</td>
        <td class="small muted">${x.encrypted ? '加密 ' : ''}${x.readonly ? '只读' : ''}</td><td style="text-align:right;white-space:nowrap">
        <button class="btn btn-sm btn-ghost" data-view="${i}">${icon('search', 'sm')}检视</button>${x.subtype === 'nvs' ? `<button class="btn btn-sm btn-ghost" data-nvs="${i}">${icon('key', 'sm')}NVS</button>` : ''}
        <button class="btn btn-sm btn-ghost" data-bak="${i}">${icon('download', 'sm')}备份</button><button class="btn btn-sm btn-ghost" data-res="${i}">${icon('upload', 'sm')}还原</button>
        <button class="btn btn-sm btn-ghost btn-danger" data-era="${i}">${icon('trash', 'sm')}</button></td></tr>`).join('')}</table>`}</div>`;
    $('#pt-read', c).onclick = async () => { const r = await this.run(api.dev_partitions()); if (r) { this.parts = r; this.tabParts(c); } };
    const P = (b, k) => p.partitions[b.dataset[k]];
    $$('[data-view]', c).forEach((b) => (b.onclick = async () => {
      const x = P(b, 'view'); this.tab = 'flash'; this.render();
      this.readFlash(x.offset, Math.min(x.size, 256 * 1024), x.label);
    }));
    $$('[data-nvs]', c).forEach((b) => (b.onclick = () => { this.nvsPart = P(b, 'nvs'); this.tab = 'nvs'; this.render(); this.readNvs(); }));
    $$('[data-bak]', c).forEach((b) => (b.onclick = async () => { const r = await this.run(api.dev_backup(P(b, 'bak'))); if (r?.file) { toast('已备份', 'ok'); api.reveal(r.file); } }));
    $$('[data-res]', c).forEach((b) => (b.onclick = async () => {
      const x = P(b, 'res'); const f = await api.pick_file('bin'); if (!f.file) return;
      if (await confirmBox('还原分区', `把 <code>${esc(f.file.split(/[\\/]/).pop())}</code> 写入分区 <b>${esc(x.label)}</b> (${hex(x.offset)})？原本的内容会被覆盖。`, { danger: true, okText: '写入' })) this.run(api.dev_restore(x, f.file));
    }));
    $$('[data-era]', c).forEach((b) => (b.onclick = async () => {
      const x = P(b, 'era');
      if (await confirmBox('擦除分区', `擦除 <b>${esc(x.label)}</b> (${fmtBytes(x.size)})？${x.subtype === 'nvs' ? '<br>NVS 被擦除后 Wi-Fi 帐密等设定都会消失。' : ''}${x.type === 'app' ? '<br>这是程序分区，擦除后板子可能无法开机。' : ''}`, { danger: true, okText: '擦除' })) this.run(api.dev_erase(x));
    }));
  },

  // ---------------------------------------------------------------- Flash
  tabFlash(c) {
    c.innerHTML = `<div class="card"><div class="row wrap" style="margin-bottom:10px"><label class="small muted">位址</label><input class="input mono" id="fl-a" value="${this.flA || '0x0'}" style="width:130px">
      <label class="small muted">长度</label><input class="input mono" id="fl-n" value="${this.flN || '64K'}" style="width:100px"><span class="muted small">(最多 256K 显示；更大会存成档案)</span>
      <span class="grow"></span><button class="btn" id="fl-file">${icon('folder', 'sm')}开启本机 .bin</button><button class="btn btn-primary" id="fl-go">${icon('download', 'sm')}从板子读取</button></div>
      <div class="chips small" style="margin-bottom:10px">${[['bootloader', 0x0, 0x8000], ['分区表', 0x8000, 0xc00], ['NVS (默认)', 0x9000, 0x6000], ['app 开头', 0x10000, 0x10000]].map(([l, a, n]) => `<button class="btn btn-sm btn-ghost" data-q="${a},${n}">${l}</button>`).join('')}</div>
      <div id="fl-hex"></div></div>`;
    $('#fl-hex', c).appendChild(this.hexv.el);
    $$('[data-q]', c).forEach((b) => (b.onclick = () => { const [a, n] = b.dataset.q.split(',').map(Number); $('#fl-a', c).value = hex(a); $('#fl-n', c).value = hex(n); }));
    $('#fl-go', c).onclick = () => {
      const a = parseNum($('#fl-a', c).value), n = parseNum($('#fl-n', c).value);
      if (Number.isNaN(a) || Number.isNaN(n) || n <= 0) return toast('位址或长度格式不正确 (例如 0x10000、64K)', 'warn');
      this.flA = $('#fl-a', c).value; this.flN = $('#fl-n', c).value;
      this.readFlash(a, n);
    };
    $('#fl-file', c).onclick = async () => { const f = await api.pick_file('bin'); if (!f.file) return; const r = await api.dev_load_file(f.file, 0); if (r.ok === false) return toast(r.error, 'err'); this.hexv.load(b64ToBytes(r.b64), 0, f.file.split(/[\\/]/).pop()); if (r.truncated) toast('档案较大，只显示前 256 KB', 'info'); };
  },
  async readFlash(addr, size, label = 'Flash') {
    const r = await this.run(api.dev_read_flash(addr, size));
    if (!r) return;
    if (r.too_big) { toast('资料太大无法显示，已存成档案', 'info'); api.reveal(r.file); return; }
    this.hexv.load(b64ToBytes(r.b64), r.addr, label);
  },

  // ---------------------------------------------------------------- NVS
  nvsPartition() {
    // 已读过分区表就用板子实际的 nvs 分区, 否则用 ESP-IDF 默认位置
    return this.nvsPart || this.parts?.partitions.find((p) => p.subtype === 'nvs') || { label: 'nvs', offset: 0x9000, size: 0x6000 };
  },
  tabNvs(c) {
    const part = this.nvsPartition();
    const r = this.nvs;
    c.innerHTML = `<div class="card"><h3>${icon('key')}NVS 设定<span class="grow"></span><span class="small muted">分区 ${esc(part.label)} @ ${hex(part.offset)} · ${fmtBytes(part.size)}</span>
      <button class="btn btn-sm" id="nv-file">${icon('folder', 'sm')}解析本机档案</button><button class="btn btn-primary btn-sm" id="nv-go">${icon('download', 'sm')}从板子读取</button></h3>
      <p class="sub">NVS 是程序用来保存设定的地方：Wi-Fi 帐密 (nvs.net80211)、校正值、开机次数…。敏感栏位默认隐藏。</p>
      ${!r ? `<div class="empty" style="padding:24px">${emptyArt('box')}<p class="small">按「从板子读取」。需要已安装 ESP-IDF (使用官方 nvs_tool 解析)。</p></div>` : `
      <div class="row wrap" style="margin-bottom:10px"><select class="input" id="nv-ns" style="width:200px"><option value="">全部命名空间 (${r.entries.length})</option>${r.namespaces.map((n) => `<option>${esc(n)}</option>`).join('')}</select>
        <input class="input" id="nv-q" placeholder="搜寻键名或值" style="width:220px"><label class="check small"><input type="checkbox" id="nv-show">显示敏感资料</label><span class="grow"></span>
        <button class="btn btn-sm" id="nv-csv">${icon('file', 'sm')}汇出 CSV (可用 nvs_partition_gen 重建)</button><button class="btn btn-sm" id="nv-ai">${icon('sparkles', 'sm')}AI 解读</button></div>
      <div id="nv-tbl"></div>`}</div>`;
    $('#nv-go', c).onclick = () => this.readNvs();
    $('#nv-file', c).onclick = async () => { const f = await api.pick_file('bin'); if (!f.file) return; const res = await this.run(api.dev_nvs_file(f.file), 'nvs_file'); if (res) { this.nvs = res; this.tabNvs(c); } };
    if (!r) return;
    const draw = () => {
      const ns = $('#nv-ns', c).value, q = $('#nv-q', c).value.trim().toLowerCase(), show = $('#nv-show', c).checked;
      const rows = r.entries.filter((e) => (!ns || e.namespace === ns) && (!q || `${e.key} ${e.value}`.toLowerCase().includes(q)));
      $('#nv-tbl', c).innerHTML = `<table class="tbl small"><tr><th>命名空间</th><th>键</th><th>型别</th><th>值</th></tr>${rows.map((e) => `<tr><td class="muted">${esc(e.namespace)}</td><td class="mono"><b>${esc(e.key)}</b></td><td><span class="badge">${esc(e.type)}</span></td>
        <td class="mono" style="word-break:break-all">${e.secret && !show ? '<span class="faint">●●●●●● (已隐藏)</span>' : esc(String(e.value))}${e.hex && (show || !e.secret) ? `<div class="faint" style="font-size:11px">${esc(e.hex.slice(0, 200))}${e.hex.length > 200 ? '…' : ''}</div>` : ''}</td></tr>`).join('') || '<tr><td colspan="4" class="muted">没有符合的项目</td></tr>'}</table>`;
    };
    ['#nv-ns', '#nv-q', '#nv-show'].forEach((s) => ($(s, c).oninput = draw));
    $('#nv-csv', c).onclick = async () => {
      const lines = ['key,type,encoding,value']; let cur = null;
      for (const e of r.entries) {
        if (e.namespace !== cur) { lines.push(`${e.namespace},namespace,,`); cur = e.namespace; }
        const enc = TYPE_CSV[e.type] || 'string';
        const v = enc === 'hex2bin' ? (e.hex || '').replace(/\s/g, '') : String(e.value).replace(/"/g, '""');
        lines.push(`${e.key},data,${enc},${/[,"]/.test(v) ? `"${v}"` : v}`);
      }
      const res = await api.save_export(`nvs-${Date.now()}.csv`, lines.join('\n'));
      if (res.path) { toast('已汇出 (含敏感资料，请妥善保管)', 'ok'); api.reveal(res.path); }
    };
    $('#nv-ai', c).onclick = () => askAI({ kind: 'text', data: {} }, `这是我的 ESP32 NVS 内容 (敏感值已隐藏)，请说明每个命名空间与键大概是什么用途、哪些是 ESP-IDF 系统自己存的：\n${r.entries.map((e) => `${e.namespace}/${e.key} (${e.type}) = ${e.secret ? '[隐藏]' : String(e.value).slice(0, 60)}`).join('\n')}`);
    draw();
  },
  async readNvs() {
    const part = this.nvsPartition();
    const r = await this.run(api.dev_nvs(part));
    if (r) { this.nvs = r; if (this.tab === 'nvs') this.tabNvs($('#dv-body', this.box)); }
  },

  // ---------------------------------------------------------------- eFuse
  tabEfuse(c) {
    const r = this.efuse;
    c.innerHTML = `<div class="card"><h3>${icon('shield')}eFuse<span class="badge ok" style="margin-left:6px">只读</span><span class="grow"></span><button class="btn btn-primary btn-sm" id="ef-go">${icon('download', 'sm')}从板子读取</button></h3>
      <p class="sub">eFuse 是芯片出厂与设定时烧录的一次性位元：MAC、芯片版本、Flash/PSRAM 型号、安全启动与加密状态。ChipForge 只读取，绝不烧写。</p>
      ${!r ? `<div class="empty" style="padding:24px">${emptyArt('chip')}</div>` : `
      <div class="grid c4" style="margin-bottom:14px">${Object.entries(r.secure).map(([k, v]) => `<div class="stat"><div class="ic ${v ? 'warn' : 'ok'}">${icon(v ? 'shield' : 'check')}</div><div><div class="lbl">${{ secure_boot: '安全启动', flash_encryption: 'Flash 加密', jtag_disabled: 'JTAG 已停用', download_disabled: '下载模式已停用' }[k]}</div><div class="val" style="font-size:15px">${v ? '是' : '否'}</div></div></div>`).join('')}</div>
      <table class="tbl small" style="margin-bottom:14px">${Object.entries(r.highlights).map(([k, v]) => `<tr><td class="mono" style="width:220px">${esc(k)}</td><td><b>${esc(String(v))}</b></td></tr>`).join('')}</table>
      <input class="input" id="ef-q" placeholder="搜寻 eFuse 名称或说明 (共 ${r.count} 项)" style="width:100%;margin-bottom:10px"><div id="ef-g"></div>`}</div>`;
    $('#ef-go', c).onclick = async () => { const res = await this.run(api.dev_efuse()); if (res) { this.efuse = res; this.tabEfuse(c); } };
    if (!r) return;
    const draw = () => {
      const q = $('#ef-q', c).value.trim().toLowerCase();
      $('#ef-g', c).innerHTML = r.groups.map((g) => {
        const items = g.items.filter((x) => !q || `${x.name} ${x.desc}`.toLowerCase().includes(q));
        return items.length ? `<details ${q ? 'open' : ''} class="ef-grp"><summary><b>${esc(g.label)}</b> <span class="muted small">${items.length}</span></summary><table class="tbl small">${items.map((x) => `<tr><td class="mono" style="width:260px">${esc(x.name)}</td><td><b>${esc(String(x.value))}</b> <span class="faint mono">${esc(x.raw || '')}</span><div class="muted" style="font-size:11.5px">${esc(x.desc)}</div></td><td class="small muted">${x.writeable ? '' : '已锁定'}</td></tr>`).join('')}</table></details>` : '';
      }).join('');
    };
    $('#ef-q', c).oninput = draw; draw();
  },

  // ---------------------------------------------------------------- 暂存器
  async tabRegs(c) {
    const map = await api.dev_register_map();
    const r = this.regs;
    c.innerHTML = `<div class="card"><h3>${icon('sliders')}暂存器 · ${esc(map.target)}<span class="grow"></span>
      <input class="input mono" id="rg-extra" placeholder="自订位址，例如 0x60008000, 0x6000803C" style="width:300px"><button class="btn btn-primary btn-sm" id="rg-go">${icon('download', 'sm')}读取</button></h3>
      ${r ? `<p class="sub">${r.source === 'jtag' ? `<span class="badge ok">JTAG 即时</span> 程序执行中的实际值` : `<span class="badge warn">下载模式</span> 板子处于 ROM bootloader 状态，GPIO 值反映重置后的状态，不是你的程序执行中的值 (要看执行中的值请先启动 JTAG 除错)`} · ${new Date(r.time * 1000).toLocaleTimeString()}</p>` : '<p class="sub">内建 GPIO 暂存器；也可以输入任何位址 (参考芯片技术手册)。</p>'}
      <table class="tbl small"><tr><th>暂存器</th><th>位址</th><th>值</th><th>位元 (31 → 0)</th></tr>
      ${(r ? r.registers : map.registers).map((x) => `<tr><td><b class="mono">${esc(x.name)}</b><div class="muted" style="font-size:11.5px">${esc(x.desc)}</div></td><td class="mono">${hex(x.addr)}</td>
        <td class="mono"><b>${x.value == null ? '—' : hex(x.value >>> 0)}</b></td><td>${x.value == null ? '' : `<div class="bits">${Array.from({ length: 32 }, (_, i) => 31 - i).map((b) => `<i class="${(x.value >>> b) & 1 ? 'on' : ''}" title="bit ${b}${x.group === 'GPIO' ? ` → GPIO${/1_REG/.test(x.name) ? b + 32 : b}` : ''}">${b % 4 === 0 ? b : ''}</i>`).join('')}</div>`}</td></tr>`).join('')}</table></div>`;
    $('#rg-go', c).onclick = async () => {
      const extra = $('#rg-extra', c).value.split(/[,\s]+/).filter(Boolean).map(parseNum).filter((n) => !Number.isNaN(n));
      const res = await this.run(api.dev_registers(extra));
      if (res) { this.regs = res; this.tabRegs(c); }
    };
  },

  // ---------------------------------------------------------------- 内存
  tabMem(c) {
    const t = board().target || 'esp32s3';
    const regions = MEM_REGIONS[t] || MEM_REGIONS.esp32s3;
    c.innerHTML = `<div class="card"><div class="row wrap" style="margin-bottom:10px"><label class="small muted">位址</label><input class="input mono" id="mm-a" value="${hex(regions[0][1])}" style="width:130px">
      <label class="small muted">长度</label><input class="input mono" id="mm-n" value="4K" style="width:90px">
      <span class="grow"></span><button class="btn btn-primary" id="mm-go">${icon('download', 'sm')}读取</button></div>
      <div class="chips small" style="margin-bottom:10px">${regions.map(([l, a, n]) => `<button class="btn btn-sm btn-ghost" data-r="${a},${n}">${l}</button>`).join('')}</div>
      <p class="muted small">下载模式读取的是 ROM bootloader 当下的内存；JTAG 除错执行中则读取程序的即时内存 (会短暂暂停再继续)。</p><div id="mm-hex"></div></div>`;
    $('#mm-hex', c).appendChild(this.memv.el);
    $$('[data-r]', c).forEach((b) => (b.onclick = () => { const [a, n] = b.dataset.r.split(',').map(Number); $('#mm-a', c).value = hex(a); $('#mm-n', c).value = hex(n); }));
    $('#mm-go', c).onclick = async () => {
      const a = parseNum($('#mm-a', c).value), n = parseNum($('#mm-n', c).value);
      if (Number.isNaN(a) || Number.isNaN(n) || n <= 0) return toast('位址或长度格式不正确', 'warn');
      const r = await this.run(api.dev_dump_mem(a, n));
      if (r?.b64) this.memv.load(b64ToBytes(r.b64), r.addr, r.source === 'jtag' ? 'JTAG 即时' : '下载模式');
    };
  },
};
