// Python → JS 事件. Python 端调用 window.cf.dispatch([{type, data}, ...])
const handlers = new Map();

export function on(type, fn) {
  if (!handlers.has(type)) handlers.set(type, new Set());
  handlers.get(type).add(fn);
  return () => handlers.get(type).delete(fn);
}

export function emit(type, data) {
  const hs = handlers.get(type);
  if (hs) for (const fn of hs) { try { fn(data); } catch (e) { console.error(type, e); } }
  const all = handlers.get('*');
  if (all) for (const fn of all) { try { fn({ type, data }); } catch (e) { console.error(e); } }
}

window.cf = {
  dispatch(batch) {
    for (const ev of batch) emit(ev.type, ev.data);
  },
};
