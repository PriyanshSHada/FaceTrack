const isDesktop = window.location.protocol === 'file:';
const desktopPort = new URLSearchParams(window.location.search).get('apiPort');

export const API_BASE = isDesktop
  ? `http://127.0.0.1:${desktopPort}`
  : '/api';

export function wsUrl(path) {
  if (isDesktop) {
    return `${API_BASE.replace(/^http/, 'ws')}${path}`;
  }
  const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
  return `${proto}//${window.location.host}${path}`;
}

export function mediaUrl(path) {
  if (!path) return '';
  if (path.startsWith('http')) return path;
  const normalized = path.startsWith('/') ? path : `/matches/${path}`;
  return `${API_BASE}${normalized}`;
}

export function formatTime(seconds) {
  const s = Number(seconds) || 0;
  return `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`;
}

export function confClass(pct) {
  const n = parseFloat(pct);
  return n >= 70 ? 'high' : n >= 50 ? 'mid' : 'low';
}

export function tagForConf(pct) {
  const cls = confClass(pct);
  return cls === 'high' ? 'green' : cls === 'mid' ? 'amber' : 'red';
}

export async function apiGet(path) {
  const r = await fetch(`${API_BASE}${path}`);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.detail || `Request failed (${r.status})`);
  return data;
}

export async function apiPost(path, body, isForm = false) {
  const opts = { method: 'POST' };
  if (isForm) {
    opts.body = body;
  } else {
    opts.headers = { 'Content-Type': 'application/json' };
    opts.body = JSON.stringify(body);
  }
  const r = await fetch(`${API_BASE}${path}`, opts);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.detail || `Request failed (${r.status})`);
  return data;
}

export const PAGE_META = {
  home:     { title: 'Home',           breadcrumb: 'Home' },
  search:   { title: 'Face Search',     breadcrumb: 'Face Search' },
  cases:    { title: 'Cases',           breadcrumb: 'Cases' },
  videos:   { title: 'Videos',          breadcrumb: 'Videos' },
  timeline: { title: 'Timeline',        breadcrumb: 'Timeline' },
  audit:    { title: 'Audit Log',       breadcrumb: 'Audit Log' },
  reports:  { title: 'Reports',         breadcrumb: 'Reports' },
};
