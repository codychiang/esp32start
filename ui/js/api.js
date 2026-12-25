// 调用 Python (pywebview js_api). 用法: await api.projects_list()
import { toast } from './ui.js';

export const ready = new Promise((resolve) => {
  if (window.pywebview && window.pywebview.api) resolve();
  else window.addEventListener('pywebviewready', () => resolve(), { once: true });
});

async function call(name, ...args) {
  await ready;
  const fn = window.pywebview.api[name];
  if (!fn) throw new Error(`API ${name} 不存在`);
  return fn(...args);
}

export const api = new Proxy({}, { get: (_, name) => (...args) => call(name, ...args) });

// 回传 ok:false 时显示错误 toast 并抛出, 给 await 的地方使用
export async function must(promise, title = '操作失败') {
  const r = await promise;
  if (r && r.ok === false) {
    toast(r.error || '未知错误', 'err', title);
    const e = new Error(r.error || title);
    e.handled = true;
    throw e;
  }
  return r;
}
