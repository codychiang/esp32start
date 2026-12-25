// 全局状态 (设定、开发板、串口、项目) + 简单订阅
import { api } from './api.js';

const subs = new Set();
export const state = {
  info: null,
  config: null,
  boards: [],
  activeBoard: null,
  ports: [],
  projects: [],
  activeProject: null,
  idf: { active: null, installed: [] },
  targets: {},
};

export function subscribe(fn) { subs.add(fn); return () => subs.delete(fn); }
export function notify(what) { for (const fn of subs) { try { fn(what); } catch (e) { console.error(e); } } }

export function board() {
  return state.boards.find((b) => b.id === state.activeBoard) || state.boards[0] || { target: 'esp32s3', port: '' };
}

export async function refreshConfig() {
  state.config = await api.get_config();
  return state.config;
}

export async function refreshBoards() {
  const r = await api.boards();
  state.boards = r.boards; state.activeBoard = r.active; state.targets = r.targets;
  notify('boards');
}

export async function refreshPorts() {
  state.ports = (await api.ports_list()) || [];
  notify('ports');
  return state.ports;
}

export async function refreshProjects() {
  const r = await api.projects_list();
  state.projects = r.projects || []; state.activeProject = r.active;
  notify('projects');
  return state.projects;
}

export async function refreshIdf() {
  const d = await api.dashboard();
  if (d && d.idf) { state.idf = d.idf; notify('idf'); }
  return d;
}

export async function setConfig(key, value) {
  const r = await api.set_config(key, value);
  await refreshConfig();
  notify('config');
  return r;
}
