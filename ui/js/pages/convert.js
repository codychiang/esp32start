// 板子改造精灵：把 ESP32-S3 做的 DAPLink (或其他成品板) 改成可以自己写程序的开发板
import { api } from '../api.js';
import { icon } from '../icons.js';
import { $, $$, esc, toast, confirmBox } from '../ui.js';
import { follow } from '../tasks.js';
import { go } from '../router.js';
import { refreshBoards, refreshPorts, refreshProjects } from '../state.js';
import { sound } from '../sound.js';

const STEPS = [
  { id: 'detect', title: '进入下载模式' },
  { id: 'chip', title: '读取芯片' },
  { id: 'backup', title: '备份原固件' },
  { id: 'setup', title: '建立开发板并烧录' },
  { id: 'done', title: '完成' },
];

const KIND = {
  esp_usb_jtag: ['ok', 'ESP 内置 USB-JTAG / 下载模式', '可以直接烧录'],
  dap: ['warn', 'CMSIS-DAP / DAPLink', '正在跑 DAP 固件，USB 被占用'],
  esp_app: ['warn', 'ESP 自订 USB 装置', '芯片正在跑自己的 USB 程序 (很可能就是 DAP 固件)'],
  ch347: ['info', 'WCH CH347', '这是硬件除错器，不是要改造的板子'],
  other: ['', '其他 USB 装置', ''],
};

export default {
  id: 'convert',
  title: '板子改造精灵',
  icon: 'board',
  async mount(box) {
    this.box = box;
    this.cur = 'detect';
    this.data = { port: null, chip: null, backup: null, project: null };
    box.innerHTML = `
      <div class="page-head"><div><h1>板子改造精灵</h1><p>把 ESP32-S3 做的 DAPLink 等成品板，改成可以自己写程序、用 USB 直接除错的开发板。原本的固件会先备份，随时能还原。</p></div>
      <div class="actions"><button class="btn btn-ghost btn-sm" id="cv-reset">${icon('reset', 'sm')}重新开始</button></div></div>
      <div class="wiz"><div class="steps" id="cv-steps"></div><div id="cv-body"></div></div>`;
    $('#cv-reset', box).onclick = () => { this.data = { port: null, chip: null, backup: null, project: null }; this.goStep('detect'); };
    this.render();
  },
  show() { if (this.cur === 'detect') this.startPoll(); },
  hide() { this.stopPoll(); },

  goStep(id) { this.cur = id; this.render(); },
  render() {
    const doneIdx = STEPS.findIndex((s) => s.id === this.cur);
    $('#cv-steps', this.box).innerHTML = STEPS.map((s, i) => `<div class="s ${s.id === this.cur ? 'on' : ''} ${i < doneIdx ? 'done' : ''}" data-s="${s.id}"><span class="n">${i < doneIdx ? icon('check', 'sm') : i + 1}</span><span>${s.title}</span></div>`).join('');
    $$('#cv-steps .s', this.box).forEach((n, i) => (n.onclick = () => { if (i <= doneIdx) this.goStep(n.dataset.s); }));
    const step = STEPS[doneIdx];
    const body = $('#cv-body', this.box);
    body.innerHTML = `<div class="card"><span class="badge acc">步骤 ${doneIdx + 1} / ${STEPS.length}</span><h3 style="font-size:19px;margin-top:10px">${step.title}</h3><div id="cv-c"></div></div>`;
    this.stopPoll();
    this['step_' + step.id]($('#cv-c', body));
  },

  // ------------------------------------------------------------ 1. 下载模式
  step_detect(c) {
    c.innerHTML = `
      <p class="sub">ESP32-S3 的 DAP 固件会占用 USB，要先让芯片进入「下载模式」。进去后电脑会看到 <b>USB JTAG/serial debug unit</b> (303A:1001)，本页会自动侦测。</p>
      <div class="grid c2" style="gap:16px;align-items:start">
        <div>
          <h5>试试板子上的按键 (通常其中一颗是 BOOT = GPIO0)</h5>
          <ol class="small" style="line-height:1.9;margin:6px 0 0 18px">
            <li>拔掉 USB 线</li>
            <li><b>按住</b>其中一颗按键</li>
            <li>插上 USB 线，等 1 秒后放开</li>
            <li>右边出现绿色的「可以直接烧录」就成功了；没有的话换另一颗再试</li>
          </ol>
          <details style="margin-top:12px"><summary class="small">两颗都不是 BOOT 怎么办？</summary>
            <div class="small muted" style="margin-top:6px;line-height:1.8">
              用杜邦线或镊子把模组的 <b>IO0</b> 短接到 <b>GND</b>，同时插上 USB，再移开。<br>
              ESP32-S3-WROOM-1 模组的 IO0 是第 27 脚 (模组侧边靠底部)，请对照模组丝印。<br>
              也可以用三用电表通路档量按键焊点，找跟 IO0 相通的那颗。
            </div></details>
          <details style="margin-top:8px"><summary class="small">我的板子没有 DAP 固件 / 已经是绿色</summary>
            <div class="small muted" style="margin-top:6px;line-height:1.8">只走 Wi-Fi 的 DAP 固件 (例如 wireless-esp8266-dap) 不占 USB，插上就是 303A:1001，直接下一步即可。</div></details>
        </div>
        <div>
          <h5>目前侦测到的 USB 装置 <span class="muted small" id="cv-tick"></span></h5>
          <div id="cv-devs"><div class="skel" style="height:42px"></div></div>
          <h5 style="margin-top:14px">驱动</h5>
          <div id="cv-drv" class="small muted">进入下载模式后会自动检查：串口用 Windows 内建驱动；JTAG 除错需要另外安装 WinUSB 驱动 (可一键安装)。</div>
        </div>
      </div>
      <div class="btn-row" style="margin-top:16px"><span class="grow"></span><button class="btn btn-primary" id="cv-next" disabled>下一步 ${icon('arrow', 'sm')}</button></div>`;
    $('#cv-next', c).onclick = () => this.goStep('chip');
    this.wasReady = false; this.drvKey = null;
    this.startPoll();
  },
  startPoll() {
    this.stopPoll();
    const tick = async () => {
      const r = await api.convert_scan();
      if (!r || r.ok === false || this.cur !== 'detect') return;
      this.renderDevs(r);
    };
    tick();
    this.timer = setInterval(tick, 1200);
  },
  stopPoll() { clearInterval(this.timer); this.timer = null; },
  renderDevs(r) {
    const list = $('#cv-devs', this.box);
    if (!list) return;
    const devs = r.devices.filter((d) => d.kind !== 'other' || d.ports.length);
    const others = r.devices.length - devs.length;
    list.innerHTML = (devs.length ? devs.map((d) => {
      const [cls, label, desc] = KIND[d.kind];
      return `<div class="check-row"><span class="dot ${cls}"></span><div class="grow"><b>${esc(label)}</b> <span class="mono small muted">${d.vid}:${d.pid}</span>
        <div class="muted small">${esc(d.names.join(' / '))}${d.ports.length ? ' · ' + esc(d.ports.join(', ')) : ''}${desc ? ' — ' + esc(desc) : ''}${d.error ? ' · <span class="err-t">驱动有问题</span>' : ''}</div></div></div>`;
    }).join('') : '<div class="muted small" style="padding:10px 0">没有看到 ESP 相关装置。请插上板子 (确认 USB 线可以传资料)。</div>')
      + (others ? `<div class="muted small" style="margin-top:6px">另有 ${others} 个与 ESP 无关的 USB 装置 (键鼠、蓝牙等) 已隐藏</div>` : '');
    $('#cv-tick', this.box).textContent = '· 每秒自动更新';
    this.renderDrivers(r.drivers || []);
    const ready = r.ready;
    const btn = $('#cv-next', this.box);
    if (btn) btn.disabled = !ready;
    if (ready) {
      this.data.port = ready.ports[0];
      if (!this.wasReady) { sound.play('connect'); toast(`找到了！${ready.ports[0]} 可以烧录`, 'ok', '已进入下载模式'); }
    }
    this.wasReady = !!ready;
  },

  renderDrivers(checks) {
    const box = $('#cv-drv', this.box);
    if (!box || this.installing) return;
    const key = JSON.stringify(checks.map((c) => [c.id, c.ok]));
    if (key === this.drvKey) return;
    this.drvKey = key;
    if (!checks.length) return;
    box.classList.remove('muted');
    box.innerHTML = checks.map((c, i) => `<div class="check-row"><span class="dot ${c.ok ? 'ok' : c.id === 'esp-jtag' ? 'warn' : 'err'}"></span>
      <div class="grow"><b>${esc(c.title)}</b><div class="muted small">${esc(c.detail)}</div></div>
      ${c.fix ? `<button class="btn btn-sm ${c.id === 'esp-jtag' ? '' : 'btn-primary'}" data-fix="${i}">${esc(c.fix.label)}</button>` : ''}</div>`).join('');
    $$('[data-fix]', box).forEach((b) => (b.onclick = async () => {
      const f = checks[b.dataset.fix].fix;
      if (f.type === 'link') return api.open_url(f.url);
      this.installing = true; b.disabled = true; b.textContent = '安装中… (请按 UAC 的「是」)';
      const d = await follow(await api.drivers_install([f.kind]), {});
      this.installing = false; this.drvKey = null;
      toast(d.status === 'ok' ? '驱动安装完成。若仍显示未安装，请拔插一次 USB。' : (d.error || '驱动安装失败'), d.status === 'ok' ? 'ok' : 'err');
    }));
  },

  // ------------------------------------------------------------ 2. 芯片
  step_chip(c) {
    c.innerHTML = `<p class="sub">用 esptool 读取芯片型号、Flash、PSRAM 与 MAC，确认是 ESP32-S3 并决定之后的设定。</p>
      <div id="cv-info"></div>
      <div class="progress" id="cv-prog" style="margin:12px 0"><i></i></div><div class="logview" id="cv-log" style="max-height:200px"></div>
      <div class="btn-row" style="margin-top:16px"><button class="btn" id="cv-read">${icon('chip', 'sm')}读取 (${esc(this.data.port || '?')})</button><span class="grow"></span><button class="btn btn-primary" id="cv-next" ${this.data.chip ? '' : 'disabled'}>下一步 ${icon('arrow', 'sm')}</button></div>`;
    const show = (info) => {
      const s3 = /ESP32-S[23]/i.test(info.chip || '');
      $('#cv-info', c).innerHTML = `<table class="tbl"><tr><td style="width:140px">芯片</td><td><b>${esc(info.chip || '?')}</b> ${s3 ? '<span class="badge ok">支持</span>' : '<span class="badge warn">本精灵针对 ESP32-S3</span>'}</td></tr>
        <tr><td>Flash</td><td>${esc(info.flash_size || info.embedded_flash || '?')}</td></tr><tr><td>PSRAM</td><td>${esc(info.psram || '?')}</td></tr>
        <tr><td>MAC</td><td class="mono">${esc(info.mac || '?')}</td></tr><tr><td>USB 模式</td><td>${esc(info.usb_mode || '—')}</td></tr></table>`;
    };
    if (this.data.chip) show(this.data.chip);
    $('#cv-read', c).onclick = async () => {
      $('#cv-read', c).disabled = true;
      const d = await follow(await api.toolbox_chip(this.data.port), { log: $('#cv-log', c), progress: $('#cv-prog', c) });
      $('#cv-read', c).disabled = false;
      if (d.status === 'ok' && d.result) { this.data.chip = d.result; show(d.result); $('#cv-next', c).disabled = false; }
      else toast('读取失败：确认板子仍在下载模式 (303A:1001)，必要时回上一步重新进入', 'err');
    };
    $('#cv-next', c).onclick = () => this.goStep('backup');
    if (!this.data.chip) $('#cv-read', c).click();
  },

  // ------------------------------------------------------------ 3. 备份
  step_backup(c) {
    const mac = (this.data.chip?.mac || '').replace(/:/g, '');
    c.innerHTML = `<p class="sub">把整片 Flash (含 DAP 固件与设定) 读出来存到 ChipForge 的 backups 资料夹。之后在「完成」页或芯片工具箱可以一键还原，板子就变回 DAPLink。</p>
      <div id="cv-bk">${this.data.backup ? `<div class="hint info"><div>已备份：<span class="mono">${esc(this.data.backup)}</span></div></div>` : ''}</div>
      <div class="progress" id="cv-prog" style="margin:12px 0"><i></i></div><div class="logview" id="cv-log" style="max-height:200px"></div>
      <div class="btn-row" style="margin-top:16px"><button class="btn btn-primary" id="cv-go">${icon('download', 'sm')}开始备份</button><button class="btn btn-ghost" id="cv-skip">跳过</button><span class="grow"></span><button class="btn btn-primary" id="cv-next" ${this.data.backup ? '' : 'disabled'}>下一步 ${icon('arrow', 'sm')}</button></div>`;
    $('#cv-go', c).onclick = async () => {
      $('#cv-go', c).disabled = true;
      const d = await follow(await api.toolbox_backup(this.data.port, `daplink-original-${mac || 'board'}`), { log: $('#cv-log', c), progress: $('#cv-prog', c) });
      $('#cv-go', c).disabled = false;
      if (d.status === 'ok' && d.result) {
        this.data.backup = d.result;
        $('#cv-bk', c).innerHTML = `<div class="hint info"><div>已备份：<span class="mono">${esc(d.result)}</span></div></div>`;
        $('#cv-next', c).disabled = false;
      } else toast('备份失败，请看日志', 'err');
    };
    $('#cv-skip', c).onclick = async () => {
      if (await confirmBox('不备份？', '不备份就无法把板子还原成原本的 DAPLink (除非你能在网络上找到同一版固件)。确定跳过吗？', { okText: '跳过', danger: true })) this.goStep('setup');
    };
    $('#cv-next', c).onclick = () => this.goStep('setup');
  },

  // ------------------------------------------------------------ 4. 设定 + 烧录
  step_setup(c) {
    const chip = this.data.chip || {};
    c.innerHTML = `<p class="sub">建立一个开发板设定与「板子体检」项目，然后编译并烧录。体检程序会帮你找出这片板子的按键与 LED 接在哪些 GPIO。</p>
      <div class="grid c2"><div class="field"><label>开发板名称</label><input class="input" id="cv-bname" value="DAPLink 改造板"></div>
        <div class="field"><label>项目名称</label><input class="input mono" id="cv-pname" value="my_board"></div></div>
      <div class="hint info" style="margin-top:4px"><div>会自动套用：主控台改为 <b>USB-Serial-JTAG</b> (这片板子没有 USB 转 UART)、Flash ${esc(chip.flash_size || chip.embedded_flash || '依默认')}${chip.psram && chip.psram !== '无' ? `、启用 PSRAM (${esc(chip.psram)})` : ''}、JTAG 使用芯片内置 USB-JTAG。</div></div>
      <div class="progress" id="cv-prog" style="margin:12px 0"><i></i></div><div class="small muted" id="cv-text"></div><div class="logview" id="cv-log" style="max-height:260px"></div><div id="cv-hints"></div>
      <div class="btn-row" style="margin-top:16px"><button class="btn btn-primary" id="cv-go">${icon('bolt', 'sm')}建立并烧录</button><span class="grow"></span><button class="btn btn-primary" id="cv-next" ${this.data.project ? '' : 'disabled'}>下一步 ${icon('arrow', 'sm')}</button></div>`;
    $('#cv-go', c).onclick = async () => {
      const pname = $('#cv-pname', c).value.trim();
      if (!/^[A-Za-z0-9_-]+$/.test(pname)) return toast('项目名称只能用英文、数字、底线与减号', 'warn');
      $('#cv-go', c).disabled = true;
      try {
        if (!this.data.project) {
          const r = await api.convert_setup($('#cv-bname', c).value.trim() || 'DAPLink 改造板', this.data.port, chip, pname);
          if (r.ok === false) { toast(r.error, 'err'); return; }
          this.data.project = r.project;
          await Promise.all([refreshBoards(), refreshProjects(), refreshPorts()]);
        }
        const d = await follow(await api.project_action(this.data.project, 'build_flash', this.data.port, null),
          { log: $('#cv-log', c), progress: $('#cv-prog', c), text: $('#cv-text', c), hints: $('#cv-hints', c) });
        if (d.status === 'ok') { $('#cv-next', c).disabled = false; toast('烧录完成！板子已重新开机执行体检程序', 'ok'); this.goStep('done'); }
        else toast('没有完成，请看日志与下方建议', 'err');
      } finally { const b = $('#cv-go', c); if (b) b.disabled = false; }
    };
    $('#cv-next', c).onclick = () => this.goStep('done');
  },

  // ------------------------------------------------------------ 5. 完成
  step_done(c) {
    c.innerHTML = `<p class="sub">这片板子现在是你的开发板了。项目 <b class="mono">${esc(this.data.project || '')}</b> 已设为目前项目，之后按顶部「编译并烧录」就能更新程序，不用再按 BOOT。</p>
      <div class="grid c3" style="gap:12px">
        <div class="card"><h5>${icon('terminal', 'sm')} 看体检结果</h5><p class="small muted">开监视器：按板子上的按键会印出 GPIO 编号；LED 测试会轮流点亮每一脚，看到 LED 亮时记下印出的脚位。</p><button class="btn btn-sm" id="cv-mon">打开监视器</button></div>
        <div class="card"><h5>${icon('bug', 'sm')} JTAG 除错</h5><p class="small muted">同一条 USB 线就是内置 USB-JTAG，可以设断点、单步、看变数。</p><button class="btn btn-sm" id="cv-dbg">前往 JTAG 除错</button></div>
        <div class="card"><h5>${icon('code', 'sm')} 写自己的程序</h5><p class="small muted">修改 main/main.c，或从「项目」用其他模板 (记得把主控台设为 USB-Serial-JTAG)。</p><button class="btn btn-sm" id="cv-prj">前往项目</button></div>
      </div>
      <div class="card" style="margin-top:14px"><h5>${icon('reset', 'sm')} 想变回 DAPLink？</h5>
        <p class="small muted">${this.data.backup ? `用刚才的备份 <span class="mono">${esc(this.data.backup)}</span> 写回整片 Flash (位址 0x0)。` : '这次没有备份；可到「芯片工具箱 → 烧录 .bin」写入你找到的 DAP 固件。'}程序正在执行时 ChipForge 会自动让芯片进下载模式。</p>
        <button class="btn btn-sm" id="cv-restore" ${this.data.backup ? '' : 'disabled'}>还原原固件</button></div>`;
    $('#cv-mon', c).onclick = () => go('monitor');
    $('#cv-dbg', c).onclick = () => go('debug');
    $('#cv-prj', c).onclick = () => go('projects');
    $('#cv-restore', c).onclick = async () => {
      if (!(await confirmBox('还原原固件', '会覆盖目前的程序，把板子变回原本的 DAPLink。确定吗？', { okText: '还原', danger: true }))) return;
      const r = await api.toolbox_write(this.data.port, this.data.backup, '0x0', false);
      if (r.ok === false) return toast(r.error, 'err');
      const d = await follow(r, {});
      toast(d.status === 'ok' ? '已还原，拔插 USB 后就是 DAPLink' : '还原失败，请到芯片工具箱查看日志', d.status === 'ok' ? 'ok' : 'err');
    };
  },
};
