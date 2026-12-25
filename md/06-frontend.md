# 06 前端架构

## 原则
- 纯 ES modules，**没有打包工具、没有框架**。`ui/index.html` 直接载入 `js/app.js`。
- 第三方只有 xterm.js (`ui/vendor/`)。
- 所有颜色、圆角、阴影来自 `ui/css/tokens.css` 的 CSS 变数；元件样式在 `ui/css/app.css`。
- 所有图示是内建 SVG (`ui/js/icons.js` 的 `icon(名称, 'sm'|'lg')`)，不依赖网络。

## 档案

| 档案 | 作用 |
|---|---|
| `index.html` | 启动画面 (splash)、侧边栏 (`#nav`)、顶栏 (开发板 / 串口 / 项目选择、编译、编译烧录、监视器)、`#main`、`#toasts`、底部工作列 |
| `js/app.js` | 注册页面、建立选单分组、顶栏、快捷键、命令面板指令、全域事件 (健康警示…) |
| `js/app-shell.js` | 主题、语言、新手导览、新功能视窗、命令面板、当机画面 |
| `js/api.js` | `api` Proxy、`ready`、`must()` |
| `js/bus.js` | `on(type, fn)`、`emit`、`window.cf.dispatch` |
| `js/router.js` | hash 路由 `#/页面?参数`、`register / go / onRoute / setBadge / currentPage / buildNav` |
| `js/state.js` | 全域状态 (`state.boards / ports / projects / idf / config / activeProject`)、`board()`、`refresh*()`、`subscribe()` |
| `js/tasks.js` | `follow()`、`appendLog()`、`hintCard()`、`setProgress()`、底部工作列 |
| `js/ui.js` | `$ $$ esc el toast modal confirmBox promptBox fmtBytes fmtTime fmtDur statusIcon copyText stripAnsi` |
| `js/icons.js` | SVG 图示与空状态插图 `emptyArt()` |
| `js/sound.js` | 音效 |
| `js/hexview.js` | 十六进位检视器 (虚拟卷动，ResizeObserver 处理放在对话视窗中的情况) |
| `js/pages/*.js` | 各页面 (清单见 [93-pages.md](93-pages.md)) |

## 页面生命周期

```js
export default {
  id: 'health', title: '健康监看', icon: 'heart',
  full: false,                 // true = 占满主区域 (不加边距)
  async mount(box, params) {}, // 第一次进入时建立 DOM 与事件监听 (只呼叫一次)
  show(params) {},             // 每次切换到这页
  hide() {},                   // 离开时 (停止轮询等)
};
```

- 路由第一次进入才 `mount`，之后 DOM **保留** (监视器内容、作业日志不会因换页消失)。
- 换页时自动关闭所有对话视窗。
- 事件监听写在 `mount` 里；需要「页面没开也要处理」的事件写在模组层级 (例如 `monitor.js` 追踪监视器状态、`app.js` 的健康警示)。
- 高频事件 (讯息、收发) 用 `requestAnimationFrame` 合并重绘。

## 惯例
- 后端回 `ok:false` → `toast(r.error, 'err')`；需要中断流程用 `must()`。
- 长作业：`const d = await follow(await api.xxx(), {log, progress, text, hints})`，看 `d.status`。
- 文字一律 `esc()` 后再放进 innerHTML。
- 常用版面类别：`page-head`、`card`、`grid c2/c3/c4`、`split` (左宽右窄)、`row`、`btn btn-primary/btn-ghost/btn-sm/btn-icon`、`input`、`seg` (分段按钮)、`tabs`、`badge ok/warn/err`、`dot ok/warn/err/info/run`、`hint warn/info`、`check-row`、`tbl`、`logview` (等宽深色区块，`l-error / l-warn / l-info / l-cmd / l-tr` 颜色)、`pre.code`、`skel` (骨架载入)、`empty` (空状态)。
- `.hint` 是 flex 版面：内容要包一层 `<div>`，否则文字会被拆成多栏。
- `logview` 是 `white-space: pre-wrap`：模板字串里不要放多余的换行与缩排。

## 设计
- 品牌色橘色渐层 (`--accent #ff7a1a`、`--grad`)；深色底 `#0f1218`；成功 `--ok`、警告 `--warn`、错误 `--err`、资讯 `--info`。
- 字体：系统字体 + 等宽 `--mono` (Cascadia / Consolas)。
- Logo：`ui/assets/logo.svg`、`chipforge.ico` (由 `tools/make_icon.py` 产生)。不使用乐鑫商标。

## devserver
`python -m app.devserver`：用 `ThreadingHTTPServer` 提供 `ui/` 静态档；`index.html` 回传时在 `<head>` 注入一段 SHIM，模拟 `window.pywebview.api` (呼叫 `POST /__api/<方法>`，参数为 JSON 阵列) 并长轮询 `GET /__events` 取得事件 (`bus.subscribe` 放进 queue)；浏览器的 console 错误送 `POST /__log` 写到 `logs/devserver-browser.log`。用一般浏览器 (或无头 Edge) 就能操作整个介面，测试见 [09-testing.md](09-testing.md)。
