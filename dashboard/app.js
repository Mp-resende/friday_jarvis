/* J.A.R.V.I.S v4 — interface. Sem frameworks: módulos simples em um arquivo. */
'use strict';

// ───────────────────────── utilidades ─────────────────────────
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const debounce = (fn, ms) => { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; };
const store = {
  get(k, d) { try { const v = localStorage.getItem('jarvis.' + k); return v == null ? d : JSON.parse(v); } catch { return d; } },
  set(k, v) { try { localStorage.setItem('jarvis.' + k, JSON.stringify(v)); } catch { /* sem storage */ } },
};

// Captura e armazena token de autenticação via URL (ex: ?token=...)
try {
  const qToken = new URLSearchParams(window.location.search).get('token');
  if (qToken) {
    store.set('token', qToken);
  }
} catch { /* sem storage */ }

const API = location.protocol.startsWith('http') ? location.origin
  : ((window.jarvis && window.jarvis.getApiUrl && window.jarvis.getApiUrl()) || '');
const IS_ELECTRON = !!(window.jarvis && window.jarvis.minimize);

async function req(method, path, body) {
  const opt = { method, headers: {} };
  const tok = store.get('token', '') || (window.jarvis && (window.jarvis.getApiToken ? window.jarvis.getApiToken() : window.jarvis.token)) || '';
  if (tok) {
    opt.headers['X-Jarvis-Token'] = tok;
  }
  if (body !== undefined) { opt.headers['Content-Type'] = 'application/json'; opt.body = JSON.stringify(body); }
  let res;
  try { res = await fetch(API + path, opt); } catch { throw new Error('API offline — o servidor do Jarvis não está respondendo.'); }
  let data = {};
  try { data = await res.json(); } catch { /* corpo vazio */ }
  if (res.status === 403 && !IS_ELECTRON) {
    const err = new Error(data.error || 'Token de acesso necessário');
    err.status = 403;
    throw err;
  }
  if (!res.ok) throw new Error(data.error || `Erro ${res.status}`);
  return data;
}
const api = {
  get: (p) => req('GET', p),
  post: (p, b = {}) => req('POST', p, b),
  del: (p) => req('DELETE', p),
};
async function act(promise, okMsg) {
  try { const r = await promise; if (okMsg !== false) toast(okMsg || r.message || 'Feito.', 'ok'); return r; }
  catch (e) { toast(e.message, 'err'); fx('error'); return null; }
}

// Markdown leve e seguro para respostas do chat
function md(text) {
  let s = esc(text);
  s = s.replace(/```(\w+)?\n?([\s\S]*?)```/g, (_, l, c) => `<pre><code>${c}</code></pre>`);
  s = s.replace(/`([^`\n]+)`/g, '<code>$1</code>');
  s = s.replace(/\*\*([^*\n]+)\*\*/g, '<b>$1</b>').replace(/(^|[^*])\*([^*\n]+)\*/g, '$1<i>$2</i>');
  s = s.replace(/(https?:\/\/[^\s)<]+)/g, '<a href="$1" target="_blank" rel="noopener">$1</a>');
  s = s.split(/\n{2,}/).map((block) => {
    if (/^\s*([-*•]|\d+\.)\s/m.test(block) && block.split('\n').every((l) => /^\s*([-*•]|\d+\.)\s/.test(l) || !l.trim())) {
      return '<ul>' + block.split('\n').filter((l) => l.trim()).map((l) => `<li>${l.replace(/^\s*([-*•]|\d+\.)\s/, '')}</li>`).join('') + '</ul>';
    }
    return block.startsWith('<pre>') ? block : `<p>${block.replace(/\n/g, '<br>')}</p>`;
  }).join('');
  return s;
}

// ───────────────────────── ícones (SVG inline, funcionam offline) ─────────────────────────
const ICONS = {
  core: '<circle cx="12" cy="12" r="3"/><circle cx="12" cy="12" r="7.5"/><path d="M12 1.5v3M12 19.5v3M1.5 12h3M19.5 12h3"/>',
  chat: '<path d="M21 12a8 8 0 0 1-11.6 7.1L4 20.5l1.4-4.9A8 8 0 1 1 21 12Z"/>',
  system: '<rect x="4" y="4" width="16" height="16" rx="3"/><rect x="9" y="9" width="6" height="6" rx="1"/><path d="M9 1.5V4M15 1.5V4M9 20v2.5M15 20v2.5M1.5 9H4M1.5 15H4M20 9h2.5M20 15h2.5"/>',
  music: '<path d="M9 18V5l11-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="17" cy="16" r="3"/>',
  memory: '<path d="M9.5 3A3.5 3.5 0 0 0 6 6.5v.1A3.5 3.5 0 0 0 3.5 13a3.5 3.5 0 0 0 2 5.5A3.5 3.5 0 0 0 12 19V5.5A2.5 2.5 0 0 0 9.5 3ZM14.5 3A3.5 3.5 0 0 1 18 6.5v.1a3.5 3.5 0 0 1 2.5 6.4 3.5 3.5 0 0 1-2 5.5A3.5 3.5 0 0 1 12 19"/>',
  trading: '<path d="M3 3v18h18"/><path d="m7 15 4-4 3 3 6-7"/>',
  tools: '<path d="M14.7 6.3a4 4 0 0 0-5.4 5.2L3 17.8V21h3.2l6.3-6.3a4 4 0 0 0 5.2-5.4l-2.6 2.6-2.4-.5-.5-2.4 2.5-2.7Z"/>',
  health: '<path d="M3 12h4l2-5 4 10 2-5h6"/>',
  settings: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1Z"/>',
  power: '<path d="M12 2v10"/><path d="M18.4 6.6a9 9 0 1 1-12.8 0"/>',
  mic: '<rect x="9" y="2" width="6" height="12" rx="3"/><path d="M5 10a7 7 0 0 0 14 0M12 17v5"/>',
  micOff: '<path d="m2 2 20 20M9 9v1a3 3 0 0 0 5.1 2.1M15 9.3V5a3 3 0 0 0-5.9-.7"/><path d="M17 16.9A7 7 0 0 1 5 10M19 10a7 7 0 0 1-.1 1.2M12 17v5"/>',
  send: '<path d="m22 2-7 20-4-9-9-4Z"/><path d="M22 2 11 13"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="m21 21-4.3-4.3"/>',
  play: '<path d="M7 4v16l13-8Z"/>', pause: '<path d="M7 4h3v16H7zM14 4h3v16h-3z"/>',
  next: '<path d="m5 4 10 8-10 8ZM19 5v14"/>', prev: '<path d="m19 20-10-8 10-8ZM5 19V5"/>',
  vol: '<path d="M11 5 6 9H2v6h4l5 4Z"/><path d="M15.5 8.5a5 5 0 0 1 0 7M19 5a10 10 0 0 1 0 14"/>',
  mute: '<path d="M11 5 6 9H2v6h4l5 4Z"/><path d="m22 9-6 6M16 9l6 6"/>',
  trash: '<path d="M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6"/>', check: '<path d="M20 6 9 17l-5-5"/>',
  plus: '<path d="M12 5v14M5 12h14"/>', x: '<path d="M18 6 6 18M6 6l12 12"/>', refresh: '<path d="M21 12a9 9 0 1 1-2.6-6.4L21 8"/><path d="M21 3v5h-5"/>',
  min: '<path d="M5 12h14"/>', max: '<rect x="5" y="5" width="14" height="14" rx="2"/>', pin: '<path d="M12 17v5M9 3h6l-1 6 4 4H6l4-4Z"/>',
  command: '<path d="M18 3a3 3 0 0 0-3 3v12a3 3 0 1 0 3-3H6a3 3 0 1 0 3 3V6a3 3 0 1 0-3 3h12a3 3 0 0 0 0-6Z"/>',
  camera: '<path d="M4 7h3l2-3h6l2 3h3a1 1 0 0 1 1 1v11a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V8a1 1 0 0 1 1-1Z"/><circle cx="12" cy="13" r="4"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
  bell: '<path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"/><path d="M10.3 21a1.9 1.9 0 0 0 3.4 0"/>',
  bolt: '<path d="M13 2 3 14h9l-1 8 10-12h-9Z"/>', telegram: '<path d="m22 3-20 8 7 2 2 7 4-5 5 4Z"/><path d="m9 13 13-10"/>',
  mail: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="m3 7 9 6 9-6"/>', eye: '<path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/>',
  doc: '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Z"/><path d="M14 2v6h6M8 13h8M8 17h6"/>', globe: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18"/>',
  key: '<circle cx="8" cy="15" r="4"/><path d="m11 12 9-9M16 7l3 3M14 9l2 2"/>', palette: '<circle cx="13.5" cy="6.5" r="1.5"/><circle cx="17.5" cy="10.5" r="1.5"/><circle cx="8.5" cy="7.5" r="1.5"/><circle cx="6.5" cy="12.5" r="1.5"/><path d="M12 2a10 10 0 0 0 0 20c1 0 1.7-.8 1.7-1.7 0-.5-.2-.9-.5-1.2-.3-.3-.5-.7-.5-1.2 0-.9.8-1.7 1.7-1.7H16a6 6 0 0 0 6-6c0-4.4-4.5-8.2-10-8.2Z"/>',
  user: '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>', wave: '<path d="M2 12h2M6 8v8M10 4v16M14 7v10M18 10v4M22 12h0"/>',
  download: '<path d="M12 3v12M7 10l5 5 5-5M5 21h14"/>', upload: '<path d="M12 21V9M7 14l5-5 5 5M5 3h14"/>',
  app: '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
  clip: '<rect x="8" y="2" width="8" height="4" rx="1"/><path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2"/>',
  link: '<path d="M10 13a5 5 0 0 0 7.5.5l3-3a5 5 0 0 0-7-7l-1.7 1.7"/><path d="M14 11a5 5 0 0 0-7.5-.5l-3 3a5 5 0 0 0 7 7l1.7-1.7"/>',
  swap: '<path d="m16 3 4 4-4 4M20 7H4M8 21l-4-4 4-4M4 17h16"/>',
};
const icon = (n, cls = '') => `<svg class="i ${cls}" viewBox="0 0 24 24" aria-hidden="true">${ICONS[n] || ICONS.core}</svg>`;

// ───────────────────────── gerenciador de dispositivos & salas ─────────────────────────
const DeviceManager = (() => {
  const DEVICES = [
    { id: 'desktop', name: 'Computador', room: 'jarvis-desktop', icon: '💻' },
    { id: 'mobile', name: 'Celular', room: 'jarvis-mobile', icon: '📱' },
    { id: 'tablet', name: 'Tablet', room: 'jarvis-tablet', icon: '📟' },
  ];

  function detect() {
    const saved = localStorage.getItem('jarvis_device_id');
    if (saved && DEVICES.some((d) => d.id === saved)) return saved;
    if (window.JarvisNative || /Electron/i.test(navigator.userAgent)) return 'desktop';
    if (/Mobi|Android|iPhone|iPod/i.test(navigator.userAgent)) return 'mobile';
    if (/iPad|Tablet/i.test(navigator.userAgent)) return 'tablet';
    return 'desktop';
  }

  let currentId = detect();

  function get() { return currentId; }
  function getDevice(id) { return DEVICES.find((d) => d.id === (id || currentId)) || DEVICES[0]; }
  function getName(id) { return getDevice(id).name; }

  function set(id) {
    const d = getDevice(id);
    currentId = d.id;
    localStorage.setItem('jarvis_device_id', currentId);
    updateUI();
    toast(`Dispositivo deste acesso: ${d.name}`, 'ok');
  }

  function cycle() {
    const idx = DEVICES.findIndex((d) => d.id === currentId);
    const next = DEVICES[(idx + 1) % DEVICES.length];
    set(next.id);
  }

  function updateUI() {
    const pill = $('#devicePillText');
    const d = getDevice();
    if (pill) pill.textContent = d.name;
    const dp = $('#devicePill');
    if (dp) dp.title = `Dispositivo atual: ${d.name} (${d.room}). Clique para alternar (Computador / Celular / Tablet).`;
  }

  async function transferHere() {
    const d = getDevice();
    try {
      toast(`Transferindo Jarvis para este dispositivo (${d.name})...`, 'info', 3000);
      await api.post('/api/livekit/transfer', { target: d.id });
      if (!Voice.isLive()) {
        await Voice.connect();
      } else {
        toast(`J.A.R.V.I.S transferido para ${d.name}.`, 'ok');
      }
    } catch (e) {
      toast(`Falha na transferência: ${e.message}`, 'err');
    }
  }

  return { get, getDevice, getName, set, cycle, updateUI, transferHere, DEVICES };
})();

// ───────────────────────── toasts e sons ─────────────────────────
function toast(msg, type = 'info', ms = 3800) {
  const el = document.createElement('div');
  el.className = `toast ${type}`;
  el.textContent = msg;
  $('#toasts').appendChild(el);
  setTimeout(() => { el.style.opacity = '0'; el.style.transition = 'opacity .3s'; setTimeout(() => el.remove(), 320); }, ms);
}
let audioCtx = null;
function fx(kind) {
  if (!state.cfg?.ui?.sounds) return;
  try {
    audioCtx = audioCtx || new (window.AudioContext || window.webkitAudioContext)();
    const tones = { click: [880, .03, .04], on: [520, .12, .06, 780], off: [600, .12, .06, 380], error: [220, .2, .07], msg: [1046, .06, .035] };
    const [f, dur, vol, f2] = tones[kind] || tones.click;
    const o = audioCtx.createOscillator(), g = audioCtx.createGain();
    o.type = 'sine'; o.frequency.setValueAtTime(f, audioCtx.currentTime);
    if (f2) o.frequency.exponentialRampToValueAtTime(f2, audioCtx.currentTime + dur);
    g.gain.setValueAtTime(vol, audioCtx.currentTime); g.gain.exponentialRampToValueAtTime(.0001, audioCtx.currentTime + dur);
    o.connect(g).connect(audioCtx.destination); o.start(); o.stop(audioCtx.currentTime + dur + .02);
  } catch { /* áudio indisponível */ }
}

// ───────────────────────── estado global ─────────────────────────
const state = {
  cfg: null, meta: null, panel: null,
  voice: 'off',            // off | connecting | live
  agentState: 'offline',   // initializing | listening | thinking | speaking | idle | offline
  level: 0,                // amplitude de áudio 0..1 (alimenta o orbe)
  transcript: [],
  chat: store.get('chat', []),
  system: null,
};

// ───────────────────────── temas e aparência ─────────────────────────
const THEMES = {
  oled:      { name: 'OLED Black', accent: '#00f2fe', accent2: '#9b51e0', bg: '#000000', bg2: '#06070a', surfaceRgb: '10, 12, 16', lineRgb: '0, 242, 254', text: '#ffffff', muted: '#9eabbf', faint: '#5e6878', n1: '#003344', n2: '#2a0b45', pureBlack: true },
  cyberpunk: { name: 'Cyberpunk Neon', accent: '#ff007f', accent2: '#ffe600', bg: '#000000', bg2: '#0b060d', surfaceRgb: '16, 10, 18', lineRgb: '255, 0, 127', text: '#ffffff', muted: '#bfa3c6', faint: '#6f5775', n1: '#4a0026', n2: '#403800', pureBlack: true },
  matrix:    { name: 'Matrix Terminal', accent: '#00ff66', accent2: '#00e5a3', bg: '#000000', bg2: '#030a05', surfaceRgb: '8, 16, 10', lineRgb: '0, 255, 102', text: '#f0fff4', muted: '#92c7a3', faint: '#4e735a', n1: '#003d19', n2: '#002e21', pureBlack: true },
  blood:     { name: 'Blood Moon', accent: '#ff2a55', accent2: '#ff7b00', bg: '#000000', bg2: '#0d0507', surfaceRgb: '18, 9, 12', lineRgb: '255, 42, 85', text: '#fff0f3', muted: '#c79ba2', faint: '#755459', n1: '#4a0812', n2: '#3d1c00', pureBlack: true },
  gold:      { name: 'Royal Gold', accent: '#ffd700', accent2: '#ff9100', bg: '#000000', bg2: '#0c0a05', surfaceRgb: '18, 15, 8', lineRgb: '255, 215, 0', text: '#fffdf2', muted: '#c7bd99', faint: '#756d50', n1: '#3d3200', n2: '#381f00', pureBlack: true },
  void:      { name: 'Deep Void', accent: '#b5179e', accent2: '#4cc9f0', bg: '#000000', bg2: '#090512', surfaceRgb: '15, 9, 22', lineRgb: '181, 23, 158', text: '#faf5ff', muted: '#b4a1cb', faint: '#68577d', n1: '#330440', n2: '#0a2a47', pureBlack: true },
  arc:       { name: 'Arc Reactor', accent: '#38e1ff', accent2: '#8b5cf6', bg: '#081022', bg2: '#0d1732', surfaceRgb: '16, 28, 58', lineRgb: '56, 225, 255', text: '#e8f1ff', muted: '#8ea3c7', faint: '#5d6f95', n1: '#1b2c66', n2: '#2a1650' },
  stark:     { name: 'Stark Armor', accent: '#ffc24b', accent2: '#ff3344', bg: '#120608', bg2: '#1c0b0f', surfaceRgb: '34, 14, 18', lineRgb: '255, 194, 75', text: '#fff5ea', muted: '#d4a89c', faint: '#8a5c54', n1: '#4a1018', n2: '#3a2008' },
  vibranium: { name: 'Vibranium', accent: '#b69cff', accent2: '#00f0ff', bg: '#0c091a', bg2: '#140f2c', surfaceRgb: '24, 18, 48', lineRgb: '182, 156, 255', text: '#f2f0ff', muted: '#a9a1c9', faint: '#685f87', n1: '#2d2266', n2: '#14294a' },
  ultron:    { name: 'Ultron Core', accent: '#ff4d4d', accent2: '#ff9900', bg: '#120707', bg2: '#1e0d0d', surfaceRgb: '36, 14, 14', lineRgb: '255, 77, 77', text: '#fff2f2', muted: '#cca0a0', faint: '#785656', n1: '#4a1712', n2: '#2b1b0c' },
  aurora:    { name: 'Aurora Boreal', accent: '#3ee6a8', accent2: '#38b6ff', bg: '#041215', bg2: '#081d22', surfaceRgb: '10, 32, 36', lineRgb: '62, 230, 168', text: '#e6fff6', muted: '#8ec4b4', faint: '#517a6f', n1: '#0d4a45', n2: '#152a5c' },
  mono:      { name: 'Grafite Stealth', accent: '#00ffff', accent2: '#e2e8f0', bg: '#0b0d10', bg2: '#12161b', surfaceRgb: '22, 26, 32', lineRgb: '160, 180, 200', text: '#ffffff', muted: '#9ba4b5', faint: '#5a6270', n1: '#1b2028', n2: '#15171d' },
};

function hexToRgb(hex) {
  if (!hex || typeof hex !== 'string') return [0, 242, 254];
  let c = hex.replace('#', '').trim();
  if (c.length === 3) c = c.split('').map((x) => x + x).join('');
  if (c.length !== 6) return [0, 242, 254];
  const num = parseInt(c, 16);
  if (isNaN(num)) return [0, 242, 254];
  return [(num >> 16) & 255, (num >> 8) & 255, num & 255];
}

function rgbToHex(r, g, b) {
  const clamp = (v) => Math.max(0, Math.min(255, Math.round(v)));
  return '#' + [r, g, b].map((v) => clamp(v).toString(16).padStart(2, '0')).join('');
}

function getBrightness(hex) {
  const [r, g, b] = hexToRgb(hex);
  return (r * 299 + g * 587 + b * 114) / 1000;
}

function mix(hexA, hexB, w) {
  const a = hexToRgb(hexA), b = hexToRgb(hexB);
  return '#' + a.map((v, i) => Math.round(v * w + b[i] * (1 - w)).toString(16).padStart(2, '0')).join('');
}

function applyUI(ui) {
  ui = ui || {};
  const r = document.documentElement.style;
  const themeKey = ui.theme || 'oled';
  const t = THEMES[themeKey] || THEMES.oled;
  const isCustom = themeKey === 'custom';

  // Modo Preto Absoluto / OLED Dark
  const isPureBlack = Boolean(ui.pure_black || (t.pureBlack && ui.pure_black !== false));

  // Cores de destaque (Accent 1 e Accent 2)
  const accent = isCustom ? (ui.accent || '#00f2fe') : t.accent;
  const accent2 = isCustom ? (ui.accent2 || '#9b51e0') : t.accent2;
  const [ar, ag, ab] = hexToRgb(accent);
  const [a2r, a2g, a2b] = hexToRgb(accent2);

  // Fundo e nebulosas
  let bg, bg2, n1, n2;
  if (isPureBlack) {
    bg = '#000000';
    bg2 = '#06070a';
    n1 = mix(accent, '#000000', 0.22);
    n2 = mix(accent2, '#000000', 0.20);
  } else if (isCustom) {
    bg = ui.bg || '#0a1226';
    const [bgr, bgg, bgb] = hexToRgb(bg);
    bg2 = rgbToHex(bgr * 1.35 + 8, bgg * 1.35 + 8, bgb * 1.35 + 8);
    n1 = mix(accent, bg, 0.28);
    n2 = mix(accent2, bg, 0.28);
  } else {
    bg = t.bg;
    bg2 = t.bg2;
    n1 = t.n1;
    n2 = t.n2;
  }

  // Opacidade, desfoque e contraste
  const opacity = ui.glass_opacity ?? (isPureBlack ? 0.65 : 0.55);
  const blur = (ui.glass_blur ?? 18) + 'px';
  const contrast = ui.contrast || 'medium';

  // Superfícies e linhas (elimina elementos azuis quando outro tema/cor for escolhido)
  let surfaceRgb, surface2Rgb, lineRgb, textCol, mutedCol, faintCol;

  if (isPureBlack) {
    // Preto Absoluto: superfícies escuras puras com sutil matiz do tema para harmonia máxima
    const [sr, sg, sb] = hexToRgb(mix(accent, '#08090d', 0.05));
    surfaceRgb = `${sr}, ${sg}, ${sb}`;
    surface2Rgb = `${Math.min(255, sr + 14)}, ${Math.min(255, sg + 14)}, ${Math.min(255, sb + 18)}`;
    lineRgb = `${ar}, ${ag}, ${ab}`;
    textCol = '#ffffff';
    mutedCol = '#a6b0c3';
    faintCol = '#626b7d';
  } else if (isCustom) {
    // Customizado: deriva as superfícies dinamicamente do fundo escolhido
    const [bgr, bgg, bgb] = hexToRgb(bg);
    const sr = Math.min(255, Math.round(bgr * 1.4 + ar * 0.08 + 10));
    const sg = Math.min(255, Math.round(bgg * 1.4 + ag * 0.08 + 12));
    const sb = Math.min(255, Math.round(bgb * 1.4 + ab * 0.08 + 18));
    surfaceRgb = `${sr}, ${sg}, ${sb}`;
    surface2Rgb = `${Math.min(255, sr + 14)}, ${Math.min(255, sg + 14)}, ${Math.min(255, sb + 18)}`;
    lineRgb = `${ar}, ${ag}, ${ab}`;
    textCol = '#f0f5ff';
    mutedCol = '#9cb0d0';
    faintCol = '#637493';
  } else {
    // Tema pré-definido
    surfaceRgb = t.surfaceRgb || '16, 28, 58';
    surface2Rgb = t.surface2Rgb || surfaceRgb;
    lineRgb = t.lineRgb || `${ar}, ${ag}, ${ab}`;
    textCol = t.text || '#e8f1ff';
    mutedCol = t.muted || '#8ea3c7';
    faintCol = t.faint || '#5d6f95';
  }

  // Alpha das bordas conforme o nível de contraste
  let lineAlpha, lineStrongAlpha;
  if (contrast === 'vivid') {
    lineAlpha = isPureBlack ? 0.32 : 0.28;
    lineStrongAlpha = isPureBlack ? 0.65 : 0.52;
  } else if (contrast === 'soft') {
    lineAlpha = isPureBlack ? 0.12 : 0.10;
    lineStrongAlpha = isPureBlack ? 0.24 : 0.20;
  } else {
    // medium (equilibrado)
    lineAlpha = isPureBlack ? 0.22 : 0.16;
    lineStrongAlpha = isPureBlack ? 0.44 : 0.34;
  }

  const surface = `rgba(${surfaceRgb}, ${opacity})`;
  const surface2 = `rgba(${surface2Rgb}, ${Math.min(0.94, opacity + 0.15)})`;
  const line = `rgba(${lineRgb}, ${lineAlpha})`;
  const lineStrong = `rgba(${lineRgb}, ${lineStrongAlpha})`;
  const glow = `rgba(${ar}, ${ag}, ${ab}, ${contrast === 'vivid' ? 0.65 : 0.45})`;
  const accentText = getBrightness(accent) > 135 ? '#041018' : '#ffffff';

  r.setProperty('--accent', accent);
  r.setProperty('--accent-2', accent2);
  r.setProperty('--accent-text', accentText);
  r.setProperty('--bg', bg);
  r.setProperty('--bg-2', bg2);
  r.setProperty('--surface', surface);
  r.setProperty('--surface-2', surface2);
  r.setProperty('--line', line);
  r.setProperty('--line-strong', lineStrong);
  r.setProperty('--glow', glow);
  r.setProperty('--text', textCol);
  r.setProperty('--muted', mutedCol);
  r.setProperty('--faint', faintCol);
  r.setProperty('--nebula-1', n1);
  r.setProperty('--nebula-2', n2);
  r.setProperty('--blur', blur);
  r.setProperty('--glass-opacity', opacity);
  r.setProperty('--radius', (ui.radius ?? 16) + 'px');
  r.setProperty('--ui-scale', (ui.scale ?? 100) / 100);
  r.setProperty('--font', `"${ui.font || 'Sora'}", "Segoe UI", system-ui, sans-serif`);

  const d = document.documentElement.dataset;
  d.density = ui.density || 'comfortable';
  d.bg = ui.background || 'nebula';
  d.anim = ui.animations === false ? 'off' : 'on';
  d.particles = ui.particles === false ? 'off' : 'on';
  d.scan = ui.scanlines ? 'on' : 'off';
  d.pureBlack = isPureBlack ? 'on' : 'off';
  d.contrast = contrast;

  if (typeof Perf !== 'undefined') Perf.apply();
}
const cssVar = (n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim();

// ───────────────────────── desempenho ─────────────────────────
// Modo leve: sem desfoque de vidro e partículas, orbe a 30 fps. Liga pela Config ou sozinho
// quando a máquina não consegue manter a animação fluida.
const Perf = (() => {
  const P = { lite: false, auto: false };
  P.apply = () => {
    const ui = state.cfg?.ui || {};
    P.lite = ui.performance_mode === 'on' || (ui.performance_mode !== 'off' && P.auto);
    document.documentElement.dataset.perf = P.lite ? 'on' : 'off';
  };
  let last = performance.now(), slow = 0, warned = false;
  function watch(now) {
    requestAnimationFrame(watch);
    const dt = now - last; last = now;
    if (document.hidden || dt > 1000) return;           // aba oculta / volta de suspensão
    slow = dt > 33 ? slow + 1 : Math.max(0, slow - 2);    // abaixo de ~30 fps
    if (slow > 120 && !P.auto && state.cfg?.ui?.performance_mode === 'auto') {
      P.auto = true; P.apply();
      if (!warned) { warned = true; toast('Animações reduzidas automaticamente para manter tudo fluido.', 'warn', 6000); }
    }
  }
  P.start = () => requestAnimationFrame(watch);
  return P;
})();

// ───────────────────────── partículas de fundo ─────────────────────────
const Particles = (() => {
  const cv = $('#particles'), ctx = cv.getContext('2d');
  let pts = [], w = 0, h = 0, skip = 0;
  function resize() {
    w = cv.width = innerWidth * devicePixelRatio; h = cv.height = innerHeight * devicePixelRatio;
    const n = Math.min(90, Math.round((innerWidth * innerHeight) / 22000));
    pts = Array.from({ length: n }, () => ({ x: Math.random() * w, y: Math.random() * h, vx: (Math.random() - .5) * .15, vy: (Math.random() - .5) * .15, r: Math.random() * 1.4 + .3 }));
  }
  function frame() {
    requestAnimationFrame(frame);
    if (document.hidden || Perf.lite || document.documentElement.dataset.particles === 'off' || document.documentElement.dataset.anim === 'off') return;
    if ((skip = (skip + 1) % 2)) return;   // 30 fps bastam para o fundo
    ctx.clearRect(0, 0, w, h);
    const c = cssVar('--accent') || '#38e1ff';
    ctx.fillStyle = c; ctx.strokeStyle = c;
    for (const p of pts) {
      p.x = (p.x + p.vx * devicePixelRatio + w) % w; p.y = (p.y + p.vy * devicePixelRatio + h) % h;
      ctx.globalAlpha = .35; ctx.beginPath(); ctx.arc(p.x, p.y, p.r * devicePixelRatio, 0, 7); ctx.fill();
    }
    ctx.lineWidth = .5 * devicePixelRatio;
    for (let i = 0; i < pts.length; i++) for (let j = i + 1; j < pts.length; j++) {
      const dx = pts[i].x - pts[j].x, dy = pts[i].y - pts[j].y, d = dx * dx + dy * dy, max = (120 * devicePixelRatio) ** 2;
      if (d < max) { ctx.globalAlpha = .12 * (1 - d / max); ctx.beginPath(); ctx.moveTo(pts[i].x, pts[i].y); ctx.lineTo(pts[j].x, pts[j].y); ctx.stroke(); }
    }
  }
  addEventListener('resize', debounce(resize, 200));
  return { start() { resize(); frame(); } };
})();

// ───────────────────────── navegação ─────────────────────────
const PANELS = [
  { id: 'core', label: 'Núcleo', icon: 'core' },
  { id: 'projects', label: 'Projetos', icon: 'app' },
  { id: 'chat', label: 'Conversa', icon: 'chat' },
  { id: 'system', label: 'Sistema', icon: 'system' },
  { id: 'music', label: 'Música', icon: 'music' },
  { id: 'memory', label: 'Memória', icon: 'memory' },
  { id: 'trading', label: 'Trading', icon: 'trading' },
  { id: 'activity', label: 'Atividade', icon: 'clip' },
  { id: 'tools', label: 'Ferramentas', short: 'Atalhos', icon: 'tools' },
  { id: 'health', label: 'Saúde', icon: 'health' },
  { id: 'settings', label: 'Config', icon: 'settings' },
];
const views = {};       // id -> { render(el), refresh?(), every?: ms }
const timers = {};

function buildRail() {
  $('#rail').innerHTML = PANELS.map((p) => `<button class="rail-btn" data-go="${p.id}" title="${p.label}">${icon(p.icon)}<span>${p.short || p.label}</span></button>`).join('')
    + `<div class="rail-spacer"></div><button class="rail-btn power" id="powerBtn" title="Encerrar todo o J.A.R.V.I.S">${icon('power')}<span>Desligar</span></button>`;
  $$('#rail [data-go]').forEach((b) => b.addEventListener('click', () => { fx('click'); go(b.dataset.go); }));
  $('#powerBtn').addEventListener('click', shutdownAll);
}

function go(id) {
  if (!views[id]) id = 'core';
  state.panel = id;
  store.set('panel', id);
  $$('#rail [data-go]').forEach((b) => b.classList.toggle('active', b.dataset.go === id));
  $$('.panel').forEach((p) => p.classList.toggle('active', p.dataset.panel === id));
  const el = $(`.panel[data-panel="${id}"]`);
  const v = views[id];
  if (!el.dataset.ready) { v.render(el); el.dataset.ready = '1'; }
  Object.values(timers).forEach(clearInterval);
  if (v.refresh) {
    v.refresh();
    const ms = v.every || Math.max(2, state.cfg?.ui?.refresh_seconds || 5) * 1000;
    let busy = false;
    timers[id] = setInterval(async () => {
      if (document.hidden || busy) return;   // não empilha requisições se a API estiver lenta
      busy = true;
      try { await v.refresh(); } catch { /* erros já tratados na tela */ } finally { busy = false; }
    }, ms);
  }
}

async function shutdownAll() {
  if (!confirm('Encerrar todo o J.A.R.V.I.S (API, voz, Telegram e interface)?')) return;
  await Voice.disconnect(true);
  await act(api.post('/api/system/shutdown'), 'Encerrando o J.A.R.V.I.S...');
  setTimeout(() => { if (IS_ELECTRON) window.jarvis.close(); else document.body.innerHTML = '<div style="display:grid;place-items:center;height:100vh;color:#8ea3c7;font-family:sans-serif">J.A.R.V.I.S encerrado. Pode fechar esta aba.</div>'; }, 900);
}

// ───────────────────────── relógio e saudação ─────────────────────────
function tickClock() {
  const now = new Date();
  $('#clock').textContent = now.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit', timeZone: 'America/Sao_Paulo' });
  const h = +now.toLocaleString('pt-BR', { hour: 'numeric', hour12: false, timeZone: 'America/Sao_Paulo' });
  const part = h < 5 ? 'Boa madrugada' : h < 12 ? 'Bom dia' : h < 18 ? 'Boa tarde' : 'Boa noite';
  const name = state.cfg?.assistant?.user_name || '';
  const date = now.toLocaleDateString('pt-BR', { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'America/Sao_Paulo' });
  $('#greeting').textContent = `${part}${name ? ', ' + name : ''}. Hoje é ${date}.`;
}

// ───────────────────────── orbe (visualização da voz) ─────────────────────────
const Orb = (() => {
  let cv = null, ctx = null, t = 0, smooth = 0, frameN = 0;
  const LABELS = {
    offline: ['Em espera', 'Toque no orbe para conversar'], connecting: ['Conectando', 'Abrindo o canal de voz...'],
    initializing: ['Iniciando', 'O agente está entrando na sala'], idle: ['Pronto', 'Pode falar'],
    listening: ['Ouvindo', 'Estou ouvindo'], thinking: ['Pensando', 'Processando o pedido'], speaking: ['Falando', ''],
  };
  function attach(canvas) {
    cv = canvas; ctx = cv.getContext('2d');
    const ro = new ResizeObserver(() => { const r = cv.getBoundingClientRect(); cv.width = r.width * devicePixelRatio; cv.height = r.height * devicePixelRatio; });
    ro.observe(cv);
  }
  function mode() {
    if (state.voice === 'connecting') return 'connecting';
    if (state.voice !== 'live') return 'offline';
    return state.agentState === 'offline' ? 'initializing' : state.agentState;
  }
  function label() {
    const [a, b] = LABELS[mode()] || LABELS.idle;
    const lab = $('#orbLabel');
    if (lab) lab.innerHTML = `<b>${a}</b><span>${b}</span>`;
  }
  function frame() {
    requestAnimationFrame(frame);
    if (!cv || !cv.offsetParent || document.hidden || !cv.width) return;
    if (Perf.lite && (frameN = (frameN + 1) % 2)) return;   // modo leve: ~30 fps
    const m = mode();
    const W = cv.width, H = cv.height, cx = W / 2, cy = H / 2, R = Math.min(W, H) * 0.36;
    const accent = cssVar('--accent'), accent2 = cssVar('--accent-2');
    const anim = document.documentElement.dataset.anim !== 'off';
    smooth += ((state.level || 0) - smooth) * 0.25;
    const lv = m === 'offline' ? 0 : smooth;
    const speed = { offline: .15, connecting: 1.6, initializing: 1, idle: .35, listening: .6, thinking: 2.2, speaking: .9 }[m] || .4;
    if (anim) t += 0.016 * speed;
    ctx.clearRect(0, 0, W, H);

    // halo
    const halo = ctx.createRadialGradient(cx, cy, R * .1, cx, cy, R * 1.6);
    halo.addColorStop(0, hexA(m === 'thinking' ? accent2 : accent, m === 'offline' ? .10 : .22 + lv * .3));
    halo.addColorStop(1, 'transparent');
    ctx.fillStyle = halo; ctx.fillRect(0, 0, W, H);

    // anéis de pontos
    const rings = Perf.lite ? [[.62, 36, 1], [.84, 52, -1], [1.06, 72, 1]] : [[.62, 56, 1], [.84, 84, -1], [1.06, 120, 1]];
    rings.forEach(([k, n, dir], ri) => {
      for (let i = 0; i < n; i++) {
        const a = (i / n) * Math.PI * 2 + t * dir * (0.4 + ri * 0.15);
        const wobble = Math.sin(a * (3 + ri) + t * 3) * (4 + lv * 26) * devicePixelRatio;
        const r = R * k + wobble;
        const x = cx + Math.cos(a) * r, y = cy + Math.sin(a) * r;
        const s = (1.1 + ri * .25 + lv * 2.2 * Math.abs(Math.sin(a * 2 + t))) * devicePixelRatio;
        ctx.globalAlpha = m === 'offline' ? .25 : .45 + .5 * Math.abs(Math.sin(a + t * 1.3));
        ctx.fillStyle = (m === 'thinking' && ri === 1) || (ri === 2 && i % 3 === 0) ? accent2 : accent;
        ctx.beginPath(); ctx.arc(x, y, s, 0, 7); ctx.fill();
      }
    });
    ctx.globalAlpha = 1;

    // arcos do reator
    ctx.lineWidth = 2 * devicePixelRatio; ctx.lineCap = 'round';
    for (let i = 0; i < 3; i++) {
      const start = t * (i % 2 ? -1.2 : 1) + i * 2.1;
      ctx.strokeStyle = hexA(i === 1 ? accent2 : accent, m === 'offline' ? .25 : .75);
      ctx.beginPath(); ctx.arc(cx, cy, R * (0.44 + i * 0.035), start, start + 0.9 + lv * 1.2); ctx.stroke();
    }

    // núcleo
    const cr = R * (0.30 + lv * 0.10 + (m === 'listening' ? Math.sin(t * 4) * .01 : 0));
    const core = ctx.createRadialGradient(cx - cr * .3, cy - cr * .3, cr * .1, cx, cy, cr);
    core.addColorStop(0, m === 'offline' ? 'rgba(220,230,255,.25)' : 'rgba(255,255,255,.95)');
    core.addColorStop(.35, hexA(accent, m === 'offline' ? .25 : .85));
    core.addColorStop(1, hexA(accent2, m === 'offline' ? .05 : .25));
    ctx.fillStyle = core; ctx.beginPath(); ctx.arc(cx, cy, cr, 0, 7); ctx.fill();
  }
  function hexA(hex, a) {
    hex = (hex || '#38e1ff').trim();
    if (!hex.startsWith('#')) return hex;
    const n = parseInt(hex.slice(1), 16);
    return `rgba(${(n >> 16) & 255},${(n >> 8) & 255},${n & 255},${a})`;
  }
  requestAnimationFrame(frame);
  return { attach, label };
})();

// ───────────────────────── mascote expressivo (avatar dinâmico) ─────────────────────────
const Mascot = (() => {
  let box = null;
  let curExpression = 'repouso';
  let tempTimer = null;
  let blinkTimer = null;
  let isBlinking = false;

  const EXPRESSIONS = {
    repouso: {
      render: (acc) => `
        <ellipse cx="74" cy="94" rx="13" ry="15" fill="${acc}" filter="url(#botGlow)" />
        <ellipse cx="126" cy="94" rx="13" ry="15" fill="${acc}" filter="url(#botGlow)" />
      `,
      led: 'var(--accent)',
    },
    ouvindo: {
      render: (acc) => `
        <circle cx="74" cy="94" r="16" fill="${acc}" filter="url(#botGlow)" />
        <circle cx="126" cy="94" r="16" fill="${acc}" filter="url(#botGlow)" />
        <circle cx="77" cy="91" r="5" fill="#ffffff" />
        <circle cx="129" cy="91" r="5" fill="#ffffff" />
      `,
      led: '#ff2a55',
      waves: true,
    },
    pensando: {
      render: (acc) => `
        <ellipse cx="80" cy="85" rx="14" ry="14" fill="${acc}" filter="url(#botGlow)" />
        <ellipse cx="132" cy="85" rx="14" ry="14" fill="${acc}" filter="url(#botGlow)" />
        <circle cx="83" cy="81" r="4" fill="#ffffff" />
        <circle cx="135" cy="81" r="4" fill="#ffffff" />
      `,
      led: '#ffb84d',
    },
    falando: {
      render: (acc) => `
        <ellipse cx="74" cy="90" rx="13" ry="15" fill="${acc}" filter="url(#botGlow)" />
        <ellipse cx="126" cy="90" rx="13" ry="15" fill="${acc}" filter="url(#botGlow)" />
        <rect id="botMouth" x="92" y="112" width="16" height="12" rx="6" fill="${acc}" class="talking-mouth" filter="url(#botGlow)" />
      `,
      led: 'var(--accent)',
    },
    feliz: {
      render: (acc) => `
        <path d="M 60 96 Q 74 76 88 96" stroke="${acc}" stroke-width="6.5" stroke-linecap="round" fill="none" filter="url(#botGlow)" />
        <path d="M 112 96 Q 126 76 140 96" stroke="${acc}" stroke-width="6.5" stroke-linecap="round" fill="none" filter="url(#botGlow)" />
      `,
      led: 'var(--accent)',
      blush: true,
    },
    rindo: {
      render: (acc) => `
        <path d="M 60 94 Q 74 76 88 94" stroke="${acc}" stroke-width="6.5" stroke-linecap="round" fill="none" filter="url(#botGlow)" />
        <path d="M 112 94 Q 126 76 140 94" stroke="${acc}" stroke-width="6.5" stroke-linecap="round" fill="none" filter="url(#botGlow)" />
        <path d="M 90 108 Q 100 126 110 108 Z" fill="${acc}" filter="url(#botGlow)" />
      `,
      led: 'var(--accent)',
      blush: true,
    },
    carinho: {
      render: () => `
        <g transform="translate(62, 82) scale(0.85)"><path d="M 14 6 A 6 6 0 0 0 2 12 C 2 19 14 26 14 26 C 14 26 26 19 26 12 A 6 6 0 0 0 14 6 Z" fill="#ff2a70" filter="url(#botGlow)" /></g>
        <g transform="translate(114, 82) scale(0.85)"><path d="M 14 6 A 6 6 0 0 0 2 12 C 2 19 14 26 14 26 C 14 26 26 19 26 12 A 6 6 0 0 0 14 6 Z" fill="#ff2a70" filter="url(#botGlow)" /></g>
      `,
      led: '#ff2a70',
      blush: true,
    },
    descolado: {
      render: (acc) => `
        <path d="M 52 86 L 148 86 L 142 108 C 140 114, 118 116, 114 108 L 108 94 L 92 94 L 86 108 C 82 116, 60 114, 58 108 Z" fill="#0c1018" stroke="${acc}" stroke-width="3" filter="url(#botGlow)" />
        <line x1="62" y1="90" x2="78" y2="106" stroke="#ffffff" stroke-width="2.5" stroke-linecap="round" opacity="0.8" />
        <line x1="120" y1="90" x2="136" y2="106" stroke="#ffffff" stroke-width="2.5" stroke-linecap="round" opacity="0.8" />
      `,
      led: 'var(--accent)',
    },
    surpreso: {
      render: (acc) => `
        <circle cx="74" cy="94" r="19" fill="none" stroke="${acc}" stroke-width="4.5" filter="url(#botGlow)" />
        <circle cx="74" cy="94" r="7" fill="${acc}" />
        <circle cx="126" cy="94" r="19" fill="none" stroke="${acc}" stroke-width="4.5" filter="url(#botGlow)" />
        <circle cx="126" cy="94" r="7" fill="${acc}" />
      `,
      led: 'var(--accent)',
    },
    bravo: {
      render: () => `
        <path d="M 58 84 L 90 94 A 14 14 0 0 1 64 106 Z" fill="#ff2a44" filter="url(#botGlow)" />
        <path d="M 142 84 L 110 94 A 14 14 0 0 0 136 106 Z" fill="#ff2a44" filter="url(#botGlow)" />
      `,
      led: '#ff2a44',
    },
    chorando: {
      render: (acc) => `
        <path d="M 60 98 Q 74 112 88 98" stroke="${acc}" stroke-width="6.5" stroke-linecap="round" fill="none" filter="url(#botGlow)" />
        <path d="M 112 98 Q 126 112 140 98" stroke="${acc}" stroke-width="6.5" stroke-linecap="round" fill="none" filter="url(#botGlow)" />
      `,
      led: 'var(--accent)',
      tears: true,
    },
    dormindo: {
      render: (acc) => `
        <line x1="60" y1="96" x2="88" y2="96" stroke="${acc}" stroke-width="5.5" stroke-linecap="round" opacity="0.6" />
        <line x1="112" y1="96" x2="140" y2="96" stroke="${acc}" stroke-width="5.5" stroke-linecap="round" opacity="0.6" />
      `,
      led: 'var(--faint)',
      zzz: true,
    },
    conseguiu: {
      render: () => `
        <g transform="translate(56, 76) scale(0.9)"><polygon points="20,2 25,14 38,15 28,24 31,37 20,30 9,37 12,24 2,15 15,14" fill="#ffd700" filter="url(#botGlow)" /></g>
        <g transform="translate(108, 76) scale(0.9)"><polygon points="20,2 25,14 38,15 28,24 31,37 20,30 9,37 12,24 2,15 15,14" fill="#ffd700" filter="url(#botGlow)" /></g>
      `,
      led: '#ffd700',
    }
  };

  function template() {
    return `
      <div id="mascotWrapper" class="bot-floating" title="Clique para conversar com o Jarvis">
        <svg viewBox="0 0 200 180" id="mascotSvg">
          <defs>
            <filter id="botGlow" x="-50%" y="-50%" width="200%" height="200%">
              <feGaussianBlur stdDeviation="3.2" result="blur"/>
              <feMerge><feMergeNode in="blur"/><feMergeNode in="SourceGraphic"/></feMerge>
            </filter>
            <linearGradient id="mascotGlass" x1="0" y1="0" x2="1" y2="1">
              <stop offset="0%" stop-color="#ffffff" stop-opacity="0.18"/>
              <stop offset="35%" stop-color="#ffffff" stop-opacity="0.03"/>
              <stop offset="100%" stop-color="#ffffff" stop-opacity="0"/>
            </linearGradient>
          </defs>
          <g id="botWaves" class="hidden">
            <circle cx="155" cy="15" r="14" fill="none" stroke="var(--accent)" stroke-width="2" class="wave-anim" />
            <circle cx="155" cy="15" r="22" fill="none" stroke="var(--accent)" stroke-width="1.5" class="wave-anim" style="animation-delay: 0.4s" />
          </g>
          <path d="M 128 42 L 155 15" stroke="#ffffff" stroke-width="5" stroke-linecap="round" />
          <circle id="botLed" cx="155" cy="15" r="8" fill="var(--accent)" class="led-pulsing" filter="url(#botGlow)" />
          <g id="botZzz" class="hidden">
            <text x="165" y="10" fill="var(--accent)" font-family="Unbounded, sans-serif" font-weight="bold" font-size="12" class="zzz-item-1">z</text>
            <text x="175" y="0" fill="var(--accent)" font-family="Unbounded, sans-serif" font-weight="bold" font-size="15" class="zzz-item-2">Z</text>
            <text x="186" y="-12" fill="var(--accent)" font-family="Unbounded, sans-serif" font-weight="bold" font-size="18" class="zzz-item-3">Z</text>
          </g>
          <rect x="14" y="80" width="10" height="30" rx="5" fill="#ffffff" opacity="0.9" />
          <rect x="176" y="80" width="10" height="30" rx="5" fill="#ffffff" opacity="0.9" />
          <rect x="22" y="32" width="156" height="126" rx="46" fill="#ffffff" stroke="var(--accent)" stroke-width="2.5" />
          <rect x="34" y="44" width="132" height="102" rx="36" fill="#000000" />
          <path d="M 36 68 C 36 50, 50 46, 70 46 L 150 46 C 160 46, 164 50, 164 56 C 140 60, 60 74, 36 102 Z" fill="url(#mascotGlass)" pointer-events="none" />
          <g id="botBlush" class="hidden">
            <ellipse cx="54" cy="112" rx="8" ry="4.5" fill="#ff4d79" opacity="0.65" />
            <ellipse cx="146" cy="112" rx="8" ry="4.5" fill="#ff4d79" opacity="0.65" />
          </g>
          <g id="botTears" class="hidden">
            <ellipse cx="74" cy="116" rx="3.5" ry="6" fill="#00f2fe" class="tear-anim" />
            <ellipse cx="126" cy="116" rx="3.5" ry="6" fill="#00f2fe" class="tear-anim" style="animation-delay: 0.3s" />
          </g>
          <g id="botFace"></g>
        </svg>
      </div>`;
  }

  function setExpression(exprKey, durationMs = 0) {
    if (tempTimer) { clearTimeout(tempTimer); tempTimer = null; }
    curExpression = exprKey;
    paint();
    if (durationMs > 0) {
      tempTimer = setTimeout(() => {
        tempTimer = null;
        sync();
      }, durationMs);
    }
  }

  function react(exprKey, durationMs = 2600) {
    setExpression(exprKey, durationMs);
  }

  function paint() {
    const face = $('#botFace');
    if (!face) return;
    const def = EXPRESSIONS[curExpression] || EXPRESSIONS.repouso;
    const acc = cssVar('--accent') || '#00f2fe';

    face.innerHTML = def.render(acc);

    const led = $('#botLed');
    if (led) led.style.fill = def.led || 'var(--accent)';

    const waves = $('#botWaves');
    if (waves) waves.classList.toggle('hidden', !def.waves);

    const blush = $('#botBlush');
    if (blush) blush.classList.toggle('hidden', !def.blush);

    const tears = $('#botTears');
    if (tears) tears.classList.toggle('hidden', !def.tears);

    const zzz = $('#botZzz');
    if (zzz) zzz.classList.toggle('hidden', !def.zzz);
  }

  function sync() {
    if (tempTimer) return;
    if (state.voice === 'connecting') {
      setExpression('pensando');
    } else if (state.voice !== 'live') {
      setExpression('dormindo');
    } else {
      const st = state.agentState;
      if (st === 'listening') setExpression('ouvindo');
      else if (st === 'thinking' || st === 'initializing') setExpression('pensando');
      else if (st === 'speaking') setExpression('falando');
      else setExpression('repouso');
    }
  }

  function startBlinkLoop() {
    if (blinkTimer) clearInterval(blinkTimer);
    blinkTimer = setInterval(() => {
      if (curExpression === 'repouso' && !tempTimer && !isBlinking) {
        const face = $('#botFace');
        if (face) {
          isBlinking = true;
          face.innerHTML = `
            <line x1="60" y1="94" x2="88" y2="94" stroke="var(--accent)" stroke-width="5" stroke-linecap="round" filter="url(#botGlow)" />
            <line x1="112" y1="94" x2="140" y2="94" stroke="var(--accent)" stroke-width="5" stroke-linecap="round" filter="url(#botGlow)" />
          `;
          setTimeout(() => {
            isBlinking = false;
            if (curExpression === 'repouso' && !tempTimer) paint();
          }, 200);
        }
      }
    }, 4400);
  }

  // Modula a boquinha no ritmo do áudio em tempo real
  function frameAudio() {
    if (curExpression === 'falando') {
      const mouth = $('#botMouth');
      if (mouth) {
        const lv = state.level || 0;
        const h = Math.max(6, Math.min(22, 8 + lv * 38));
        const w = Math.max(12, Math.min(24, 14 + lv * 20));
        mouth.setAttribute('height', h);
        mouth.setAttribute('width', w);
        mouth.setAttribute('x', 100 - w / 2);
        mouth.setAttribute('y', 118 - h / 2);
      }
    }
    requestAnimationFrame(frameAudio);
  }
  requestAnimationFrame(frameAudio);
  startBlinkLoop();

  return { template, setExpression, react, sync };
})();

function notifyAvatarState() {
  Orb.label();
  Mascot.sync();
}

// ───────────────────────── voz (LiveKit) ─────────────────────────
const Voice = (() => {
  const LK = window.LivekitClient;
  let room = null, micOn = true, analyser = null, micAnalyser = null, levelTimer = null;
  const audioEls = [];
  const segments = new Map();
  // Voz remota roteada pela Web Audio API: track.sid -> { src, an }
  const audioGraphs = new Map();

  // Garante um AudioContext ativo. No Android, o destino da Web Audio API usa
  // sempre AudioAttributes.USAGE_MEDIA (STREAM_MUSIC), nunca USAGE_VOICE_COMMUNICATION.
  function ensureAudioContext() {
    audioCtx = audioCtx || new (window.AudioContext || window.webkitAudioContext)({ latencyHint: 'interactive' });
    if (audioCtx.state === 'suspended') audioCtx.resume().catch(() => {});
    return audioCtx;
  }

  function disconnectGraph(sid) {
    const g = audioGraphs.get(sid);
    if (!g) return;
    try { g.src.disconnect(); } catch { /* já desconectado */ }
    try { g.an.disconnect(); } catch { /* já desconectado */ }
    audioGraphs.delete(sid);
  }

  // WebView/navegador mobile pode suspender o contexto ao trocar de app.
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'visible' && room) ensureAudioContext();
  });
  document.addEventListener('pointerdown', () => {
    if (room) ensureAudioContext();
  }, { passive: true });

  function setVoice(v, text) {
    state.voice = v;
    const pill = $('#voicePill');
    pill.dataset.state = v === 'live' ? 'live' : v === 'connecting' ? 'busy' : '';
    $('#voicePillText').textContent = text || (v === 'live' ? 'Voz conectada' : v === 'connecting' ? 'Conectando...' : 'Voz desligada');
    notifyAvatarState();
    const b = $('#voiceBtn');
    if (b) {
      b.innerHTML = v === 'live' ? `${icon('x')} Encerrar voz` : v === 'connecting' ? 'Conectando...' : `${icon('mic')} Conversar por voz`;
      b.className = v === 'live' ? 'btn danger' : 'btn primary';
    }
    const m = $('#micBtn'); if (m) m.disabled = v !== 'live';

    // Notifica o aplicativo Android para ativar o Foreground Service (tela desligada)
    try {
      if (window.JarvisNative && typeof window.JarvisNative.onVoiceStateChanged === 'function') {
        window.JarvisNative.onVoiceStateChanged(v === 'live');
      }
    } catch (eNative) {
      console.warn('JarvisNative bridge:', eNative);
    }
  }

  function analyse(track, isMic) {
    try {
      const ctx = ensureAudioContext();
      if (!track || !track.mediaStreamTrack) return;
      const src = ctx.createMediaStreamSource(new MediaStream([track.mediaStreamTrack]));
      const an = ctx.createAnalyser(); an.fftSize = 512; src.connect(an);
      if (isMic) {
        micAnalyser = an;
      } else {
        analyser = an;
        // Roteia a voz do Jarvis pelo AudioContext (STREAM_MUSIC / canal de mídia padrão),
        // desviando do driver de telefonia (STREAM_VOICE_CALL) do Chromium.
        // O elemento <audio> fica mudo; a Web Audio API é a única saída audível.
        src.connect(ctx.destination);
        if (track.sid) audioGraphs.set(track.sid, { src, an });
      }
      if (!levelTimer) levelTimer = setInterval(() => {
        const buf = new Uint8Array(256);
        const lvl = (a) => { if (!a) return 0; a.getByteTimeDomainData(buf); let s = 0; for (const v of buf) s += ((v - 128) / 128) ** 2; return Math.min(1, Math.sqrt(s / buf.length) * 4); };
        state.level = state.agentState === 'speaking' ? lvl(analyser) : Math.max(lvl(analyser), lvl(micAnalyser) * .7);
      }, 50);
      return true;
    } catch (e) { console.warn('analyser', e); return false; }
  }

  function caption(who, text, done) {
    if (!state.cfg?.ui?.show_captions) return;
    const box = $('#captions');
    $('#capWho').textContent = who; $('#capText').textContent = text;
    box.classList.remove('hidden');
    clearTimeout(caption._t);
    caption._t = setTimeout(() => box.classList.add('hidden'), done ? 3500 : 8000);
  }

  async function onTranscription(reader, participant) {
    const isUser = participant.identity === room?.localParticipant?.identity;
    const who = isUser ? 'Você' : (state.cfg?.assistant?.name || 'J.A.R.V.I.S');
    const segId = reader?.info?.attributes?.['lk.segment_id']
      || reader?.info?.attributes?.segment_id
      || reader?.info?.id;
    const isFinalAttr = reader?.info?.attributes?.['lk.transcription_final'] === 'true'
      || reader?.info?.attributes?.final === 'true';
    let text = '';
    try {
      for await (const chunk of reader) {
        text += chunk;
        caption(who, text, false);
        Core.liveLine(segId, isUser ? 'user' : 'agent', text, false);
      }
    } catch { /* stream interrompido */ }
    if (text.trim()) {
      caption(who, text, isFinalAttr);
      Core.liveLine(segId, isUser ? 'user' : 'agent', text, isFinalAttr);
    }
  }

  async function connect() {
    if (!LK) { toast('Biblioteca LiveKit não carregada (dashboard/lib).', 'err'); return; }
    if (room) return disconnect();
    fx('click');
    setVoice('connecting');
    try {
      // Desbloqueia contexto de áudio em resposta ao clique do usuário
      try {
        ensureAudioContext();
      } catch (errCtx) {
        console.warn('AudioContext resume:', errCtx);
      }

      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
        throw new Error('Microfone inacessível no navegador. Para usar no celular, acesse via HTTPS (ou pelo aplicativo Jarvis APK) para liberar as permissões de áudio.');
      }

      const curDev = DeviceManager.get();
      const data = await api.get(`/api/livekit/token?device=${encodeURIComponent(curDev)}&transfer=1`);
      if (!data.agent_running) {
        toast('O agente de voz não estava rodando — iniciando agora.', 'warn');
        await api.post('/api/system/component', { component: 'agent', action: 'start' }).catch(() => {});
      }
      room = new LK.Room({ adaptiveStream: true, dynacast: true,
        audioCaptureDefaults: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 } });
      room.registerTextStreamHandler('lk.transcription', onTranscription);
      room.on(LK.RoomEvent.TrackSubscribed, (track) => {
        if (track.kind !== 'audio') return;
        // O elemento <audio> existe apenas para o LiveKit manter o pipeline da faixa.
        // Ele fica MUDO: sem áudio renderizado pelo elemento, o Chromium não abre o
        // canal de telefonia (USAGE_VOICE_COMMUNICATION / STREAM_VOICE_CALL).
        const el = track.attach();
        el.autoplay = true;
        el.muted = true;
        el.setAttribute('playsinline', '');
        el.style.display = 'none';
        document.body.appendChild(el); audioEls.push(el);
        el.play().catch(() => {});
        try { window.JarvisNative?.setAudioModeNormal?.(); } catch {}
        // O som audível vem 100% da Web Audio API → STREAM_MUSIC.
        // Fallback: se a Web Audio API falhar, libera o elemento para não deixar o agente mudo.
        if (!analyse(track, false)) el.muted = false;
      });
      room.on(LK.RoomEvent.TrackUnsubscribed, (track) => {
        if (track.kind !== 'audio') return;
        disconnectGraph(track.sid);
        const attached = new Set(track.attachedElements || []);
        const keep = [];
        audioEls.forEach((el) => {
          const mine = attached.has(el) ||
            (el.srcObject && [...el.srcObject.getTracks()].includes(track.mediaStreamTrack));
          if (mine) { try { el.pause(); el.srcObject = null; el.remove(); } catch { /* */ } }
          else keep.push(el);
        });
        audioEls.length = 0; audioEls.push(...keep);
        try { track.detach(); } catch { /* */ }
      });
      room.on(LK.RoomEvent.ParticipantAttributesChanged, (changed, p) => {
        if (!p.isLocal && changed['lk.agent.state']) {
          state.agentState = changed['lk.agent.state'];
          notifyAvatarState();
          try {
            const st = state.agentState === 'speaking' ? 'Falando...' : state.agentState === 'listening' ? 'Ouvindo...' : 'Voz Ativa';
            window.JarvisNative?.updateVoiceStatus(st);
            if (state.agentState === 'speaking') window.JarvisNative?.vibrate('speaking');
            else if (state.agentState === 'listening') window.JarvisNative?.vibrate('listening');
          } catch {}
        }
      });
      room.on(LK.RoomEvent.ParticipantConnected, (p) => {
        if (!p.isLocal) { state.agentState = p.attributes?.['lk.agent.state'] || 'idle'; fx('on'); setVoice('live'); notifyAvatarState(); toast('J.A.R.V.I.S entrou na conversa.', 'ok'); }
      });
      room.on(LK.RoomEvent.ParticipantDisconnected, async (p) => {
        if (!p.isLocal && (p.isAgent || p.identity.startsWith('agent'))) {
          state.agentState = 'offline';
          notifyAvatarState();
          try {
            const st = await api.get('/api/livekit/status');
            if (st.is_active && st.current_device && st.current_device !== DeviceManager.get()) {
              toast(`J.A.R.V.I.S foi transferido para ${st.current_device_name || 'outro aparelho'}.`, 'warn', 7000);
              disconnect(true);
            }
          } catch {}
        }
      });
      room.on(LK.RoomEvent.Disconnected, () => cleanup());
      await room.connect(data.url, data.token);

      try {
        await room.localParticipant.setMicrophoneEnabled(true, {
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        });
      } catch (micErr) {
        console.error('Falha ao habilitar microfone:', micErr);
        toast('Atenção: Microfone bloqueado ou permissão negada: ' + (micErr.message || micErr), 'warn', 6000);
      }

      const micPub = [...room.localParticipant.audioTrackPublications.values()][0];
      if (micPub?.track) analyse(micPub.track, true);
      micOn = true;
      const agentHere = [...room.remoteParticipants.values()].some((p) => p.isAgent || p.identity.startsWith('agent'));
      state.agentState = agentHere ? 'idle' : 'offline';
      setVoice('live');
      fx('on');
      setTimeout(() => { if (room && state.agentState === 'offline') toast('O agente ainda não entrou. Verifique a aba Saúde ou reinicie o agente em Sistema.', 'warn', 6000); }, 15000);
    } catch (e) {
      cleanup();
      toast('Não foi possível conectar a voz: ' + e.message, 'err', 6000);
      fx('error');
    }
  }

  function cleanup() {
    [...audioGraphs.keys()].forEach(disconnectGraph);
    audioEls.splice(0).forEach((el) => { try { el.pause(); el.srcObject = null; el.remove(); } catch { /* */ } });
    clearInterval(levelTimer); levelTimer = null; analyser = micAnalyser = null; state.level = 0;
    room = null; state.agentState = 'offline';
    setVoice('off');
  }

  async function disconnect(silent) {
    if (room) { try { await room.disconnect(); } catch { /* */ } fx('off'); }
    cleanup();
    if (!silent) toast('Voz desconectada.');
  }

  async function toggleMic() {
    if (!room) return;
    micOn = !micOn;
    await room.localParticipant.setMicrophoneEnabled(micOn, {
      echoCancellation: true,
      noiseSuppression: true,
      autoGainControl: true,
    });
    const b = $('#micBtn');
    if (b) { b.innerHTML = icon(micOn ? 'mic' : 'micOff') + (micOn ? ' Microfone' : ' Mudo'); b.classList.toggle('danger', !micOn); }
  }

  async function sendText(text) {
    if (!room) return false;
    await room.localParticipant.sendText(text, { topic: 'lk.chat' });
    return true;
  }

  const vApi = { connect, disconnect, toggleMic, sendText, isLive: () => !!room, setVoice, toggleLive: () => room ? disconnect() : connect() };
  window.Voice = vApi;
  return vApi;
})();

// ───────────────────────── paleta de comandos ─────────────────────────
const Palette = (() => {
  let items = [], sel = 0;
  const base = () => [
    ...PANELS.map((p) => ({ label: `Ir para ${p.label}`, icon: p.icon, run: () => go(p.id) })),
    { label: Voice.isLive() ? 'Encerrar voz' : 'Conversar por voz', icon: 'mic', hint: 'Ctrl+Espaço', run: () => Voice.connect() },
    { label: 'Tocar / pausar música', icon: 'play', run: () => act(api.post('/api/spotify/control', { command: 'play_pause' })) },
    { label: 'Próxima música', icon: 'next', run: () => act(api.post('/api/spotify/control', { command: 'next' })) },
    { label: 'Alternar mudo do PC', icon: 'mute', run: () => act(api.post('/api/mute'), 'Mudo alternado.') },
    { label: 'Enviar print da tela ao Telegram', icon: 'camera', run: () => act(api.post('/api/telegram/screenshot')) },
    { label: 'Reiniciar agente de voz', icon: 'refresh', run: () => act(api.post('/api/system/component', { component: 'agent', action: 'restart' })) },
    { label: 'Verificar saúde do sistema', icon: 'health', run: () => go('health') },
    { label: 'Encerrar o J.A.R.V.I.S', icon: 'power', run: shutdownAll },
  ];
  function render(q) {
    const ql = q.trim().toLowerCase();
    items = base().filter((i) => !ql || i.label.toLowerCase().includes(ql));
    if (ql) items.push({ label: `Perguntar ao Jarvis: “${q.trim()}”`, icon: 'chat', run: () => { go('chat'); Chat.send(q.trim()); } });
    sel = Math.min(sel, items.length - 1);
    $('#paletteList').innerHTML = items.map((i, n) => `<div class="pal-item ${n === sel ? 'on' : ''}" data-n="${n}">${icon(i.icon)}<span>${esc(i.label)}</span>${i.hint ? `<small>${i.hint}</small>` : ''}</div>`).join('');
    $$('#paletteList .pal-item').forEach((el) => el.addEventListener('click', () => run(+el.dataset.n)));
  }
  function run(n) { const it = items[n]; close(); if (it) it.run(); }
  function open() { $('#palette').classList.remove('hidden'); const i = $('#paletteInput'); i.value = ''; sel = 0; render(''); i.focus(); }
  function close() { $('#palette').classList.add('hidden'); }
  function init() {
    $('#paletteInput').addEventListener('input', (e) => { sel = 0; render(e.target.value); });
    $('#paletteInput').addEventListener('keydown', (e) => {
      if (e.key === 'ArrowDown') { sel = Math.min(items.length - 1, sel + 1); render(e.target.value); e.preventDefault(); }
      if (e.key === 'ArrowUp') { sel = Math.max(0, sel - 1); render(e.target.value); e.preventDefault(); }
      if (e.key === 'Enter') run(sel);
      if (e.key === 'Escape') close();
    });
    $('#palette').addEventListener('click', (e) => { if (e.target.id === 'palette') close(); });
  }
  return { open, close, init };
})();

// ───────────────────────── ações rápidas ─────────────────────────
const QUICK = {
  voice: { label: 'Voz', icon: 'mic', run: () => Voice.connect() },
  chat: { label: 'Conversa', icon: 'chat', run: () => go('chat') },
  spotify_toggle: { label: 'Tocar/pausar', icon: 'play', run: () => act(api.post('/api/spotify/control', { command: 'play_pause' })) },
  spotify_next: { label: 'Próxima faixa', icon: 'next', run: () => act(api.post('/api/spotify/control', { command: 'next' })) },
  mute: { label: 'Mudo', icon: 'mute', run: () => act(api.post('/api/mute'), 'Mudo alternado.') },
  screenshot: { label: 'Print p/ Telegram', icon: 'camera', run: () => act(api.post('/api/telegram/screenshot')) },
  briefing: { label: 'Resumo do dia', icon: 'sun', run: () => { go('chat'); Chat.send('Me dê o resumo do dia: clima, lembretes e notícias principais.'); } },
  reminders: { label: 'Lembretes', icon: 'bell', run: () => { go('memory'); Memory.tab('reminders'); } },
  health: { label: 'Saúde', icon: 'health', run: () => go('health') },
  restart_agent: { label: 'Reiniciar voz', icon: 'refresh', run: () => act(api.post('/api/system/component', { component: 'agent', action: 'restart' })) },
  ocr: { label: 'Ler tela', icon: 'eye', run: () => { go('tools'); Tools.ocr(); } },
  draw_focus: { label: 'Foco na tela', icon: 'eye', run: () => { if (window.jarvis?.startRegionSelect) window.jarvis.startRegionSelect(); else toast('Disponível no app desktop (Ctrl+Shift+S).', 'ok'); } },
};

// ───────────────────────── NÚCLEO ─────────────────────────
const Core = (() => {
  const lines = new Map();
  function feedHtml(list) {
    if (!list.length) return `<div class="empty">Quando você conversar por voz, a transcrição aparece aqui.<br>Você também pode escrever abaixo.</div>`;
    return list.map((m) => m.role === 'tool' ? `<div class="msg tool">${icon('bolt')} Usou: ${esc(m.text)}</div>`
      : m.role === 'system' ? `<div class="msg sys">${esc(m.text)}</div>`
        : `<div class="msg ${m.role === 'user' ? 'user' : 'agent'}">${esc(m.text)}</div>`).join('');
  }
  let paintQueued = false;
  function paintFeed() {
    if (paintQueued) return;
    paintQueued = true;
    requestAnimationFrame(() => { paintQueued = false; paintNow(); });
  }
  function paintNow() {
    const f = $('#coreFeed'); if (!f) return;
    const nearBottom = f.scrollHeight - f.scrollTop - f.clientHeight < 80;
    f.innerHTML = feedHtml(state.transcript.slice(-60));
    if (nearBottom) f.scrollTop = f.scrollHeight;
  }
  function liveLine(id, role, text, final) {
    text = (text || '').trim();
    if (!text) return;

    if (lines.has(id)) {
      const entry = lines.get(id);
      entry.text = text;
      entry.role = role;
      if (final) entry.final = true;
    } else {
      // Se não temos esse id mapeado, verificar se a última entrada do feed pertence ao mesmo papel
      // e é um prefixo, extensão ou repetição da fala em andamento (evita duplicações por rotação de stream)
      const last = state.transcript[state.transcript.length - 1];
      if (last && last.role === role && (!last.final || !final)) {
        const lastTxt = (last.text || '').trim();
        if (text.startsWith(lastTxt) || lastTxt.startsWith(text) || text === lastTxt) {
          last.text = text;
          if (final) last.final = true;
          lines.set(id, last);
          paintFeed();
          return;
        }
      }

      const entry = { role, text, final: !!final };
      lines.set(id, entry);
      state.transcript.push(entry);
    }

    if (lines.size > 100) {
      const oldKeys = Array.from(lines.keys()).slice(0, 50);
      oldKeys.forEach((k) => lines.delete(k));
    }
    paintFeed();
  }
  function render(el) {
    el.innerHTML = `
      <div class="core">
        <div class="glass orb-zone">
          <div class="avatar-toggle-bar">
            <button type="button" class="avatar-toggle-btn" id="avatarToggleBtn" title="Alternar entre Mascote e Orbe"></button>
          </div>
          <div style="position:relative;width:100%;height:100%;min-height:340px;display:flex;align-items:center;justify-content:center;">
            ${Mascot.template()}
            <canvas id="orb" title="Clique para conversar por voz"></canvas>
            <div class="orb-label" id="orbLabel"></div>
          </div>
          <div class="orb-actions">
            <button class="btn primary" id="voiceBtn"></button>
            <button class="btn" id="micBtn" disabled>${icon('mic')} Microfone</button>
            <button class="btn" id="transferBtn" style="display:none"></button>
          </div>
        </div>
        <div class="core-side">
          <div class="readouts">
            <div class="glass readout"><span class="k">${icon('sun')} <span id="rWeatherCity">Clima</span></span><span class="v small" id="rWeather">—</span></div>
            <div class="glass readout"><span class="k">${icon('system')} Processador · memória</span><span class="v" id="rCpu">—</span><div class="bar"><i id="rCpuBar"></i></div></div>
            <div class="glass readout"><span class="k">${icon('music')} Tocando</span><span class="v small" id="rMusic">—</span></div>
            <div class="glass readout"><span class="k">${icon('bell')} Próximo lembrete</span><span class="v small" id="rReminder">—</span></div>
          </div>
          <div class="glass box transcript">
            <div class="box-title">Conversa ao vivo <span class="sub" id="agentInfo"></span></div>
            <div class="feed" id="coreFeed"></div>
            <div>
              <div class="quick" id="quickActions" style="margin:6px 0 10px"></div>
              <form class="composer" id="coreForm">
                <input class="input" id="coreInput" placeholder="Escreva para o Jarvis..." autocomplete="off">
                <button class="btn primary" title="Enviar">${icon('send')}</button>
              </form>
            </div>
          </div>
        </div>
      </div>`;
    Orb.attach($('#orb'));
    $('#orb').addEventListener('click', () => Voice.connect());
    const mascotWrap = $('#mascotWrapper');
    if (mascotWrap) mascotWrap.addEventListener('click', () => Voice.connect());
    $('#voiceBtn').addEventListener('click', () => Voice.connect());
    $('#micBtn').addEventListener('click', () => Voice.toggleMic());
    $('#transferBtn')?.addEventListener('click', () => DeviceManager.transferHere());
    $('#avatarToggleBtn').addEventListener('click', () => {
      const cur = state.cfg?.ui?.avatar_style || 'mascot';
      const next = cur === 'mascot' ? 'orb' : 'mascot';
      state.cfg.ui.avatar_style = next;
      updateAvatarView();
      save('ui');
      toast(`Visualizador: ${next === 'mascot' ? 'Mascote' : 'Orbe'} ativado.`, 'ok');
    });
    $('#coreForm').addEventListener('submit', async (e) => {
      e.preventDefault();
      const text = $('#coreInput').value.trim(); if (!text) return;
      $('#coreInput').value = '';
      if (Voice.isLive()) {
        state.transcript.push({ role: 'user', text, final: true }); paintFeed();
        await Voice.sendText(text);
      } else {
        state.transcript.push({ role: 'user', text, final: true }); paintFeed();
        const pending = { role: 'agent', text: '…' }; state.transcript.push(pending); paintFeed();
        try {
          const r = await api.post('/api/chat', { message: text, history: state.transcript.slice(-12, -2).filter((m) => m.role === 'user' || m.role === 'agent').map((m) => ({ role: m.role === 'user' ? 'user' : 'assistant', content: m.text })) });
          pending.text = r.reply;
          fx('msg');
          Mascot.react('conseguiu', 3000);
        } catch (err) {
          pending.text = 'Erro: ' + err.message;
          Mascot.react('chorando', 3000);
        }
        paintFeed();
      }
    });
    renderQuick();
    Voice.setVoice(state.voice);
    updateAvatarView();
    paintFeed();
  }
  function updateAvatarView() {
    const isMascot = (state.cfg?.ui?.avatar_style || 'mascot') === 'mascot';
    const mascotEl = $('#mascotWrapper');
    const orbEl = $('#orb');
    const toggleBtn = $('#avatarToggleBtn');
    if (mascotEl) mascotEl.style.display = isMascot ? 'flex' : 'none';
    if (orbEl) orbEl.style.display = isMascot ? 'none' : 'block';
    if (toggleBtn) {
      toggleBtn.innerHTML = isMascot ? `🤖 Mascote <span style="opacity:0.55">| Orbe</span>` : `⚛️ Orbe <span style="opacity:0.55">| Mascote</span>`;
      toggleBtn.classList.toggle('on', isMascot);
    }
    notifyAvatarState();
  }
  function renderQuick() {
    const q = $('#quickActions'); if (!q) return;
    q.innerHTML = (state.cfg.ui.quick_actions || []).filter((k) => QUICK[k]).map((k) => `<button class="chip" data-q="${k}">${icon(QUICK[k].icon)}${QUICK[k].label}</button>`).join('');
    $$('[data-q]', q).forEach((b) => b.addEventListener('click', () => { fx('click'); QUICK[b.dataset.q].run(); }));
  }
  async function refresh() {
    api.get('/api/system').then((s) => {
      state.system = s;
      $('#rCpu').textContent = `${Math.round(s.cpu_pct)}% · ${Math.round(s.ram_pct)}%`;
      $('#rCpuBar').style.width = Math.max(s.cpu_pct, s.ram_pct) + '%';
    }).catch(() => { $('#rCpu').textContent = 'API offline'; });
    api.get('/api/weather').then((w) => { $('#rWeatherCity').textContent = w.city; $('#rWeather').textContent = w.available ? w.raw.replace(/^[^:]+:\s*/, '') : 'Indisponível agora'; }).catch(() => {});
    api.get('/api/spotify/status').then((s) => {
      $('#rMusic').textContent = !s.auth?.authorized ? 'Spotify não autorizado' : s.track ? `${s.track} — ${s.artist}${s.is_playing ? '' : ' (pausado)'}` : 'Nada tocando';
    }).catch(() => {});
    api.get('/api/reminders').then((r) => {
      const n = r.reminders[0];
      $('#rReminder').textContent = n ? `${n.remind_at.slice(11, 16)} · ${n.description}` : 'Nenhum pendente';
    }).catch(() => {});
    api.get('/api/livekit/status').then((lk) => {
      const tb = $('#transferBtn');
      if (!tb) return;
      const myDev = DeviceManager.get();
      if (lk.is_active && lk.current_device && lk.current_device !== myDev) {
        tb.style.display = 'inline-flex';
        tb.className = 'btn accent';
        tb.innerHTML = `${icon('swap')} Puxar Jarvis para cá`;
        tb.title = `Jarvis está ativo no ${lk.current_device_name}. Clique para transferir a voz para este aparelho.`;
      } else {
        tb.style.display = 'none';
      }
    }).catch(() => {});
    api.get('/api/agent/status').then((a) => {
      $('#agentInfo').textContent = a.process_running ? 'agente de voz ativo' : 'agente de voz parado';
      if (!Voice.isLive() && a.transcript?.length && !state.transcript.length) {
        state.transcript = a.transcript.map((m) => ({ role: m.role === 'agent' ? 'agent' : m.role, text: m.text })); paintFeed();
      }
    }).catch(() => {});
  }
  return { render, refresh, liveLine, renderQuick, updateAvatarView };
})();
views.core = Core;

// ───────────────────────── CONVERSA ─────────────────────────
const Chat = (() => {
  let busy = false;
  const SUGGEST = ['Que horas são e como está o tempo?', 'Quais são meus lembretes?', 'Toque minha playlist de foco', 'Pesquise as notícias de tecnologia de hoje', 'O que você lembra sobre mim?'];
  function paint() {
    const f = $('#chatFeed'); if (!f) return;
    f.innerHTML = state.chat.length ? state.chat.map((m) => `<div class="msg ${m.role === 'user' ? 'user' : 'agent'}">${m.role === 'user' ? esc(m.content).replace(/\n/g, '<br>') : md(m.content)}</div>`).join('')
      : `<div class="empty">Pergunte qualquer coisa. O Jarvis usa as mesmas ferramentas da voz: clima, Spotify, lembretes, memória, apps, Telegram e mais.</div>`;
    if (busy) f.insertAdjacentHTML('beforeend', '<div class="msg agent"><span class="typing"><i></i><i></i><i></i></span></div>');
    f.scrollTop = f.scrollHeight;
  }
  async function send(text) {
    text = (text || '').trim(); if (!text || busy) return;
    const history = state.chat.slice(-20);
    state.chat.push({ role: 'user', content: text }); busy = true; paint();
    try {
      const r = await api.post('/api/chat', { message: text, history });
      state.chat.push({ role: 'assistant', content: r.reply }); fx('msg');
      Mascot.react('conseguiu', 3000);
      const mi = $('#chatModel'); if (mi) mi.textContent = r.model;
    } catch (e) {
      state.chat.push({ role: 'assistant', content: '⚠️ ' + e.message }); fx('error');
      Mascot.react('chorando', 3000);
    }
    busy = false; store.set('chat', state.chat.slice(-60)); paint();
  }
  function render(el) {
    el.innerHTML = `
      <div class="panel-head"><div><h1>Conversa</h1><p>Chat escrito com o Jarvis. O histórico fica salvo neste computador.</p></div>
        <div class="row"><span class="tag" id="chatModel">${esc(state.cfg.chat.model)}</span><button class="btn sm ghost" id="chatClear">${icon('trash')} Limpar</button></div></div>
      <div class="glass chat">
        <div class="feed" id="chatFeed"></div>
        <div class="chat-foot">
          <div class="quick">${SUGGEST.map((s) => `<button class="chip" data-s="${esc(s)}">${esc(s)}</button>`).join('')}</div>
          <form class="composer" id="chatForm" style="border:0;padding:0">
            <textarea class="input" id="chatInput" rows="1" placeholder="Mensagem para o Jarvis (Enter envia, Shift+Enter quebra linha)" style="min-height:44px;height:44px"></textarea>
            <button class="btn primary" style="height:44px">${icon('send')} Enviar</button>
          </form>
        </div>
      </div>`;
    const input = $('#chatInput');
    $('#chatForm').addEventListener('submit', (e) => { e.preventDefault(); const v = input.value; input.value = ''; input.style.height = '44px'; send(v); });
    input.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); $('#chatForm').requestSubmit(); } });
    input.addEventListener('input', () => { input.style.height = '44px'; input.style.height = Math.min(200, input.scrollHeight) + 'px'; });
    $$('[data-s]', el).forEach((b) => b.addEventListener('click', () => send(b.dataset.s)));
    $('#chatClear').addEventListener('click', () => { state.chat = []; store.set('chat', []); paint(); });
    paint();
  }
  return { render, send };
})();
views.chat = Chat;

// ───────────────────────── SISTEMA ─────────────────────────
const gauge = (id, label) => `<div class="glass gauge"><svg viewBox="0 0 120 120"><circle class="track" cx="60" cy="60" r="52"/><circle class="val" id="${id}" cx="60" cy="60" r="52" stroke-dasharray="326.7" stroke-dashoffset="326.7"/></svg><div class="num" id="${id}N">—</div><div class="lbl">${label}</div></div>`;
const setGauge = (id, pct, text) => { const c = $('#' + id); if (!c) return; c.style.strokeDashoffset = 326.7 * (1 - Math.min(100, Math.max(0, pct || 0)) / 100); const n = $('#' + id + 'N'); n.textContent = text ?? `${Math.round(pct)}%`; n.classList.toggle('txt', !/^\d/.test(n.textContent)); };
const fmtUptime = (s) => { const d = Math.floor(s / 86400), h = Math.floor(s % 86400 / 3600), m = Math.floor(s % 3600 / 60); return d ? `${d}d ${h}h` : `${h}h ${m}m`; };

const System = (() => {
  const APPS = [['chrome', 'Chrome', 'globe'], ['spotify', 'Spotify', 'music'], ['vscode', 'VS Code', 'command'], ['notepad', 'Bloco de notas', 'doc'],
    ['calculadora', 'Calculadora', 'app'], ['explorer', 'Explorador', 'app'], ['terminal', 'Terminal', 'command'], ['whatsapp', 'WhatsApp', 'chat'],
    ['discord', 'Discord', 'chat'], ['notion', 'Notion', 'doc'], ['gerenciador de tarefas', 'Gerenciador', 'system'], ['configurações', 'Configurações', 'settings']];
  const COMP = { agent: 'Agente de voz', telegram: 'Bot do Telegram', api: 'API e painel' };
  let volTouched = 0;
  function render(el) {
    el.innerHTML = `
      <div class="panel-head"><div><h1>Sistema</h1><p>Telemetria do computador, áudio, programas e os serviços do próprio Jarvis.</p></div><span class="tag" id="sysUptime"></span></div>
      <svg width="0" height="0" style="position:absolute"><defs><linearGradient id="gaugeGrad" x1="0" x2="1"><stop offset="0" stop-color="var(--accent)"/><stop offset="1" stop-color="var(--accent-2)"/></linearGradient></defs></svg>
      <div class="grid cols-4">${gauge('gCpu', 'Processador')}${gauge('gRam', 'Memória RAM')}${gauge('gDisk', 'Disco do sistema')}${gauge('gBat', 'Bateria')}</div>
      <div class="grid cols-2" style="margin-top:var(--gap)">
        <div class="glass box"><h2>Serviços do Jarvis</h2><div class="stack" id="comps"></div></div>
        <div class="glass box"><h2>Áudio</h2>
          <div class="stack">
            <div class="row">${icon('vol')}<input type="range" id="vol" min="0" max="100" style="flex:1"><span class="range-val" id="volV">—</span>
              <button class="btn sm" id="muteBtn">${icon('mute')} Mudo</button></div>
            <div class="field"><label for="audioDev">Saída de áudio</label><select class="input" id="audioDev"><option value="">Carregando dispositivos…</option></select></div>
          </div>
        </div>
      </div>
      <div class="grid cols-2" style="margin-top:var(--gap)">
        <div class="glass box"><h2>Abrir programas</h2>
          <div class="app-grid">${APPS.map(([k, l, i]) => `<button class="app-tile" data-app="${k}">${icon(i)}${l}</button>`).join('')}</div>
          <form class="row" id="appForm" style="margin-top:12px"><input class="input" id="appName" placeholder="Outro programa (nome)" style="flex:1"><button class="btn" name="open">Abrir</button><button class="btn danger" type="button" id="appClose">Fechar</button></form>
        </div>
        <div class="glass box"><h2>Processos que mais usam memória</h2><div class="list" id="procs"></div></div>
      </div>`;
    $$('[data-app]', el).forEach((b) => b.addEventListener('click', () => act(api.post('/api/app/open', { app_name: b.dataset.app }))));
    $('#appForm').addEventListener('submit', (e) => { e.preventDefault(); const n = $('#appName').value.trim(); if (n) act(api.post('/api/app/open', { app_name: n })); });
    $('#appClose').addEventListener('click', () => { const n = $('#appName').value.trim(); if (n && confirm(`Fechar todos os processos de "${n}"?`)) act(api.post('/api/app/close', { app_name: n })); });
    const vol = $('#vol');
    const send = debounce((v) => act(api.post('/api/volume', { level: +v }), false), 180);
    vol.addEventListener('input', () => { volTouched = Date.now(); $('#volV').textContent = vol.value + '%'; send(vol.value); });
    $('#muteBtn').addEventListener('click', async () => { const r = await act(api.post('/api/mute'), false); if (r) toast(r.muted === true ? 'Áudio silenciado.' : r.muted === false ? 'Áudio restaurado.' : 'Mudo alternado.', 'ok'); });
    $('#audioDev').addEventListener('change', (e) => e.target.value && act(api.post('/api/audio-device', { device_name: e.target.value })));
  }
  async function refresh() {
    let s;
    try { s = await api.get('/api/system'); } catch (e) { $('#comps').innerHTML = `<div class="empty">${esc(e.message)}</div>`; return; }
    setGauge('gCpu', s.cpu_pct); setGauge('gRam', s.ram_pct, `${Math.round(s.ram_pct)}%`);
    setGauge('gDisk', s.disk_pct);
    if (s.battery) setGauge('gBat', s.battery.percent, `${s.battery.percent}%${s.battery.plugged ? '⚡' : ''}`); else setGauge('gBat', 100, 'Na tomada');
    $('#sysUptime').textContent = `Ligado há ${fmtUptime(s.uptime_secs)} · RAM ${s.ram_used_gb}/${s.ram_total_gb} GB`;
    if (s.volume_pct != null && Date.now() - volTouched > 3000) { $('#vol').value = s.volume_pct; $('#volV').textContent = s.volume_pct + '%'; }
    const dev = $('#audioDev');
    if (s.audio_devices && dev.dataset.n != s.audio_devices.length) {
      dev.dataset.n = s.audio_devices.length;
      dev.innerHTML = `<option value="">Escolher dispositivo…</option>` + s.audio_devices.map((d) => `<option>${esc(d)}</option>`).join('');
    }
    $('#procs').innerHTML = s.processes.map((p) => `<div class="item"><div class="grow t">${esc(p.name)}</div><span class="m">${p.ram_pct}% RAM</span></div>`).join('');
    $('#comps').innerHTML = Object.entries(COMP).map(([k, l]) => {
      const on = s.components?.[k];
      const btns = k === 'api' ? '<span class="tag ok">sempre ativo</span>' : on
        ? `<button class="btn sm" data-c="${k}" data-a="restart">${icon('refresh')} Reiniciar</button><button class="btn sm danger" data-c="${k}" data-a="stop">Parar</button>`
        : `<button class="btn sm primary" data-c="${k}" data-a="start">Iniciar</button>`;
      return `<div class="comp"><span class="dot ${on ? 'on' : ''}"></span><div class="grow"><b>${l}</b><div class="m">${on ? 'Rodando' : 'Parado'}</div></div>${btns}</div>`;
    }).join('');
    $$('[data-c]', $('#comps')).forEach((b) => b.addEventListener('click', async () => { b.disabled = true; await act(api.post('/api/system/component', { component: b.dataset.c, action: b.dataset.a })); setTimeout(refresh, 1500); }));
  }
  return { render, refresh, every: 3000 };
})();
views.system = System;

// ───────────────────────── MÚSICA ─────────────────────────
const Music = (() => {
  const fmt = (ms) => { const s = Math.floor((ms || 0) / 1000); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`; };
  const cmd = (command, extra = {}) => act(api.post('/api/spotify/control', { command, ...extra }), false).then((r) => { if (r?.message && !/^(Música|Próxima|Faixa)/.test(r.message)) toast(r.message); setTimeout(refresh, 600); });
  const DEV_ICONS = { Computer: '💻', Smartphone: '📱', Speaker: '🔊', CastVideo: '📺', CastAudio: '📻' };

  function updateDevices(devices = [], currentDeviceName = '') {
    const sel = $('#spDeviceSelect');
    if (!sel) return;
    if (document.activeElement === sel && sel.dataset.interacting === '1') return;
    if (!devices.length) {
      sel.innerHTML = '<option value="">Sem dispositivos ativos</option>';
      return;
    }
    const opts = devices.map((d) => {
      const ico = DEV_ICONS[d.type] || '🎵';
      const active = d.is_active || (currentDeviceName && d.name.toLowerCase() === currentDeviceName.toLowerCase());
      return `<option value="${esc(d.id)}"${active ? ' selected' : ''}>${ico} ${esc(d.name)}${active ? ' (ativo)' : ''}</option>`;
    }).join('');
    sel.innerHTML = opts;
  }

  function render(el) {
    el.innerHTML = `
      <div class="panel-head">
        <div><h1>Música</h1><p>Controle do Spotify no dispositivo selecionado.</p></div>
        <div class="row" style="gap:8px;align-items:center">
          <span class="faint" style="font-size:13px;display:flex;align-items:center;gap:4px">${icon('music')} Dispositivo:</span>
          <select class="input sm" id="spDeviceSelect" style="min-width:180px;max-width:240px" title="Dispositivo de reprodução">
            <option value="">Carregando dispositivos…</option>
          </select>
          <button class="btn sm ghost" id="spReloadDevs" title="Atualizar dispositivos">${icon('refresh')}</button>
        </div>
      </div>
      <div class="glass box" id="spAuth" style="display:none;margin-bottom:var(--gap)"></div>
      <div class="glass box player">
        <div class="cover" id="spCover">${icon('music')}</div>
        <div class="stack" style="gap:14px">
          <div><div class="track-name" id="spTrack">Nada tocando</div><div class="muted" id="spArtist"></div></div>
          <div><div class="progress"><i id="spProg"></i></div><div class="row between faint" style="font-size:12px;margin-top:6px"><span id="spPos">0:00</span><span id="spDur">0:00</span></div></div>
          <div class="ctrl">
            <button class="icon-btn" id="spPrev" title="Anterior">${icon('prev')}</button>
            <button class="btn primary big" id="spPlay" title="Tocar/pausar">${icon('play')}</button>
            <button class="icon-btn" id="spNext" title="Próxima">${icon('next')}</button>
            <div class="row" style="margin-left:auto;min-width:200px">${icon('vol')}<input type="range" id="spVol" min="0" max="100" style="flex:1"></div>
          </div>
          <form class="row" id="spSearch"><input class="input" id="spQuery" placeholder="Tocar uma música, artista ou playlist..." style="flex:1">
            <button class="btn" name="t">Tocar música</button><button class="btn" type="button" id="spPl">Tocar playlist</button></form>
        </div>
      </div>
      <div class="glass box" style="margin-top:var(--gap)"><div class="box-title">Suas playlists <button class="btn sm ghost" id="spReload">${icon('refresh')}</button></div><div class="pl-grid" id="spPlaylists"><div class="empty">Carregando…</div></div></div>`;
    $('#spPrev').onclick = () => cmd('previous'); $('#spNext').onclick = () => cmd('next'); $('#spPlay').onclick = () => cmd('play_pause');
    $('#spVol').addEventListener('change', (e) => cmd('volume', { value: +e.target.value }));
    $('#spSearch').addEventListener('submit', (e) => { e.preventDefault(); const q = $('#spQuery').value.trim(); if (q) cmd('play_track', { query: q }).then(() => toast('Procurando “' + q + '”...')); });
    $('#spPl').onclick = () => { const q = $('#spQuery').value.trim(); if (q) cmd('play_playlist', { query: q }); };
    $('#spReload').onclick = loadPlaylists;
    
    const devSel = $('#spDeviceSelect');
    devSel.addEventListener('focus', () => { devSel.dataset.interacting = '1'; });
    devSel.addEventListener('blur', () => { devSel.dataset.interacting = '0'; });
    devSel.addEventListener('change', async (e) => {
      const devId = e.target.value;
      if (!devId) return;
      const opt = e.target.selectedOptions?.[0];
      const devName = opt ? opt.text.replace(/\s*\(ativo\)$/, '') : 'dispositivo';
      toast(`Transferindo reprodução para ${devName}...`);
      await cmd('transfer', { value: devId });
      setTimeout(loadDevices, 600);
    });
    $('#spReloadDevs').onclick = loadDevices;

    loadDevices();
    loadPlaylists();
  }
  async function loadDevices() {
    try {
      const r = await api.get('/api/spotify/devices');
      updateDevices(r.devices || []);
    } catch {}
  }
  async function loadPlaylists() {
    const box = $('#spPlaylists');
    try {
      const r = await api.get('/api/spotify/playlists');
      box.innerHTML = r.playlists.length ? r.playlists.map((p) => `<button class="pl" data-pl="${esc(p.name)}"><div class="art" style="background-image:url('${esc(p.cover_url || '')}')"></div><div>${esc(p.name)}<br><small>${p.tracks ?? '?'} faixas</small></div></button>`).join('')
        : `<div class="empty">${esc(r.error || 'Nenhuma playlist encontrada. Se você autorizou antes desta versão, clique em “Reautorizar” para liberar a leitura de playlists.')}</div>`;
      $$('[data-pl]', box).forEach((b) => b.addEventListener('click', () => cmd('play_playlist', { query: b.dataset.pl })));
    } catch (e) { box.innerHTML = `<div class="empty">${esc(e.message)}</div>`; }
  }
  async function refresh() {
    let s; try { s = await api.get('/api/spotify/status'); } catch { return; }
    const auth = $('#spAuth');
    if (!s.auth?.authorized || s.auth?.missing_scopes?.length) {
      auth.style.display = '';
      auth.innerHTML = `<div class="row between"><div><b>${s.auth?.authorized ? 'Permissões do Spotify incompletas' : 'Spotify não autorizado'}</b><div class="muted">${s.auth?.configured ? (s.auth?.authorized ? 'Falta acesso às playlists. Reautorize para listar e tocar suas playlists.' : 'Autorize o Jarvis a controlar o seu Spotify.') : 'Configure SPOTIFY_CLIENT_ID e SPOTIFY_CLIENT_SECRET em Config → Chaves.'}</div></div>
        ${s.auth?.configured ? `<button class="btn primary" id="spAuthBtn">${s.auth?.auth_running ? 'Aguardando navegador...' : s.auth?.authorized ? 'Reautorizar' : 'Autorizar Spotify'}</button>` : ''}</div>`;
      const b = $('#spAuthBtn'); if (b) b.onclick = () => act(api.post('/api/spotify/authorize'));
    } else auth.style.display = 'none';
    $('#spTrack').textContent = s.track || (s.error ? 'Spotify indisponível' : 'Nada tocando');
    $('#spArtist').textContent = s.track ? `${s.artist}${s.album ? ' · ' + s.album : ''}` : (s.error || 'Abra o Spotify em algum dispositivo e dê play.');
    $('#spCover').style.backgroundImage = s.cover_url ? `url('${s.cover_url}')` : '';
    $('#spCover').innerHTML = s.cover_url ? '' : icon('music');
    $('#spProg').style.width = (s.progress_pct || 0) + '%';
    $('#spPos').textContent = fmt(s.progress_ms); $('#spDur').textContent = fmt(s.duration_ms);
    $('#spPlay').innerHTML = icon(s.is_playing ? 'pause' : 'play');
    updateDevices(s.devices || [], s.device);
    if (s.volume != null && document.activeElement !== $('#spVol')) $('#spVol').value = s.volume;
  }
  return { render, refresh, every: 2500 };
})();
views.music = Music;

// ───────────────────────── MEMÓRIA ─────────────────────────
const Memory = (() => {
  let current = 'memories';
  const TABS = { memories: 'Memórias', profile: 'Perfil', reminders: 'Lembretes', graph: 'Relações' };
  function render(el) {
    el.innerHTML = `
      <div class="panel-head"><div><h1>Memória</h1><p>O que o Jarvis sabe sobre você. Tudo aqui é usado como contexto na voz, no chat e no Telegram.</p></div>
        <div class="seg" id="memTabs">${Object.entries(TABS).map(([k, l]) => `<button data-t="${k}">${l}</button>`).join('')}</div></div>
      <div id="memBody"></div>`;
    $$('#memTabs button').forEach((b) => b.addEventListener('click', () => tab(b.dataset.t)));
    tab(current);
  }
  function tab(t) {
    current = t;
    if (state.panel !== 'memory') return;
    $$('#memTabs button').forEach((b) => b.classList.toggle('on', b.dataset.t === t));
    ({ memories, profile, reminders, graph })[t]();
  }
  function memories() {
    $('#memBody').innerHTML = `
      <div class="grid cols-2">
        <div class="glass box"><h2>Ensinar algo novo</h2>
          <form class="stack" id="memAdd"><textarea class="input" id="memText" placeholder="Ex.: Prefiro reuniões depois das 14h. Meu time usa C# e Python."></textarea><div class="row"><button class="btn primary">${icon('plus')} Guardar memória</button></div></form></div>
        <div class="glass box"><h2>Buscar por significado</h2>
          <form class="row" id="memSearch"><input class="input" id="memQ" placeholder="Ex.: o que eu gosto de beber?" style="flex:1"><button class="btn">${icon('search')} Buscar</button></form>
          <div class="list" id="memResults" style="margin-top:10px"></div></div>
      </div>
      <div class="glass box" style="margin-top:var(--gap)"><div class="box-title">Todas as memórias <span class="sub" id="memCount"></span></div><div class="list" id="memList"></div></div>`;
    $('#memAdd').addEventListener('submit', async (e) => { e.preventDefault(); const c = $('#memText').value.trim(); if (!c) return; if (await act(api.post('/api/memories', { content: c }))) { $('#memText').value = ''; loadMem(); } });
    $('#memSearch').addEventListener('submit', async (e) => {
      e.preventDefault(); const q = $('#memQ').value.trim(); if (!q) return;
      $('#memResults').innerHTML = '<div class="empty">Buscando…</div>';
      const r = await act(api.post('/api/memories/search', { query: q }), false);
      $('#memResults').innerHTML = r?.results?.length ? r.results.map((m) => `<div class="item"><div class="grow t">${esc(m.content)}</div><span class="tag">${Math.round(m.score * 100)}%</span></div>`).join('') : '<div class="empty">Nada relacionado.</div>';
    });
    loadMem();
  }
  async function loadMem() {
    const r = await api.get('/api/memories').catch((e) => ({ memories: [], error: e.message }));
    $('#memCount').textContent = `${r.memories.length} itens`;
    $('#memList').innerHTML = r.memories.length ? r.memories.map((m) => `<div class="item"><div class="grow"><div class="t">${esc(m.content)}</div><div class="m">${esc(m.timestamp || '')}${m.indexed ? '' : ' · ainda não indexada para busca semântica'}</div></div><div class="acts"><button class="icon-btn danger" data-del="${m.id}" title="Excluir">${icon('trash')}</button></div></div>`).join('')
      : `<div class="empty">${esc(r.error || 'Nenhuma memória ainda. Diga “Jarvis, lembre que…” ou escreva acima.')}</div>`;
    $$('[data-del]', $('#memList')).forEach((b) => b.addEventListener('click', async () => { if (await act(api.del('/api/memories?id=' + b.dataset.del))) loadMem(); }));
  }
  async function profile() {
    $('#memBody').innerHTML = `<div class="glass box"><h2>Perfil permanente</h2>
      <form class="row" id="profForm"><input class="input" id="profK" placeholder="Chave (ex.: cidade, empresa, cargo)" style="flex:1"><input class="input" id="profV" placeholder="Valor" style="flex:2"><button class="btn primary">Salvar</button></form>
      <div class="list" id="profList" style="margin-top:12px"></div></div>`;
    $('#profForm').addEventListener('submit', async (e) => { e.preventDefault(); const key = $('#profK').value.trim(); if (!key) return; if (await act(api.post('/api/profile', { key, value: $('#profV').value.trim() }))) { $('#profK').value = $('#profV').value = ''; profile(); } });
    const r = await api.get('/api/profile').catch(() => ({ profile: [] }));
    $('#profList').innerHTML = r.profile.length ? r.profile.map((p) => `<div class="item"><b style="min-width:180px">${esc(p.key)}</b><div class="grow t">${esc(p.value)}</div><div class="acts"><button class="icon-btn" data-edit="${esc(p.key)}" data-val="${esc(p.value)}" title="Editar">${icon('doc')}</button><button class="icon-btn danger" data-delk="${esc(p.key)}" title="Remover">${icon('trash')}</button></div></div>`).join('') : '<div class="empty">Perfil vazio.</div>';
    $$('[data-edit]').forEach((b) => b.addEventListener('click', () => { $('#profK').value = b.dataset.edit; $('#profV').value = b.dataset.val; $('#profV').focus(); }));
    $$('[data-delk]').forEach((b) => b.addEventListener('click', async () => { if (await act(api.del('/api/profile?key=' + encodeURIComponent(b.dataset.delk)))) profile(); }));
  }
  async function reminders() {
    $('#memBody').innerHTML = `<div class="grid cols-2">
      <div class="glass box"><h2>Novo lembrete</h2>
        <form class="stack" id="remForm"><input class="input" id="remDesc" placeholder="O que lembrar?">
          <div class="row"><div class="seg" id="remMode"><button type="button" data-m="min" class="on">Daqui a</button><button type="button" data-m="at">Horário</button></div>
          <input class="input" id="remMin" type="number" min="1" value="30" style="width:110px"><span class="muted" id="remUnit">minutos</span>
          <input class="input hidden" id="remAt" type="datetime-local" style="width:auto"></div>
          <div><button class="btn primary">${icon('bell')} Agendar</button></div></form>
        <p class="faint" style="margin:12px 0 0">Os lembretes chegam no Telegram na hora marcada (se o bot estiver ativo).</p></div>
      <div class="glass box"><div class="box-title">Pendentes <button class="btn sm ghost" id="remDoneBtn">Ver concluídos</button></div><div class="list" id="remList"></div></div></div>`;
    let mode = 'min', showDone = false;
    $$('#remMode button').forEach((b) => b.addEventListener('click', () => { mode = b.dataset.m; $$('#remMode button').forEach((x) => x.classList.toggle('on', x === b)); $('#remMin').classList.toggle('hidden', mode !== 'min'); $('#remUnit').classList.toggle('hidden', mode !== 'min'); $('#remAt').classList.toggle('hidden', mode !== 'at'); }));
    $('#remForm').addEventListener('submit', async (e) => {
      e.preventDefault(); const d = $('#remDesc').value.trim(); if (!d) return;
      const body = mode === 'min' ? { description: d, minutes: +$('#remMin').value } : { description: d, at_time: $('#remAt').value.replace('T', ' ') };
      if (await act(api.post('/api/reminders', body))) { $('#remDesc').value = ''; load(); }
    });
    $('#remDoneBtn').addEventListener('click', () => { showDone = !showDone; $('#remDoneBtn').textContent = showDone ? 'Ver pendentes' : 'Ver concluídos'; load(); });
    async function load() {
      const r = await api.get('/api/reminders' + (showDone ? '?done=1' : '')).catch(() => ({ reminders: [] }));
      $('#remList').innerHTML = r.reminders.length ? r.reminders.map((x) => `<div class="item">${icon(x.done ? 'check' : 'bell')}<div class="grow"><div class="t">${esc(x.description)}</div><div class="m">${esc(x.remind_at.slice(0, 16).replace(/(\d+)-(\d+)-(\d+)/, '$3/$2/$1'))}</div></div><div class="acts">${x.done ? '' : `<button class="icon-btn" data-done="${x.id}" title="Concluir">${icon('check')}</button>`}<button class="icon-btn danger" data-purge="${x.id}" title="Excluir">${icon('trash')}</button></div></div>`).join('') : `<div class="empty">${showDone ? 'Nenhum concluído.' : 'Nada pendente.'}</div>`;
      $$('[data-done]').forEach((b) => b.addEventListener('click', async () => { await act(api.del('/api/reminders?id=' + b.dataset.done)); load(); }));
      $$('[data-purge]').forEach((b) => b.addEventListener('click', async () => { await act(api.del('/api/reminders?purge=1&id=' + b.dataset.purge)); load(); }));
    }
    load();
  }
  async function graph() {
    const r = await api.get('/api/knowledge').catch(() => ({ relations: [] }));
    $('#memBody').innerHTML = `<div class="glass box"><h2>Relações conhecidas <span class="sub">sujeito → relação → objeto</span></h2><div class="list">${r.relations.length ? r.relations.map((x) => `<div class="item"><div class="grow t"><b>${esc(x.subject)}</b> <span class="muted">${esc(x.relation)}</span> ${esc(x.object)}</div><div class="acts"><button class="icon-btn danger" data-kg="${x.id}">${icon('trash')}</button></div></div>`).join('') : '<div class="empty">Peça por voz: “Jarvis, registre que o projeto X fica em C:\\Projetos”.</div>'}</div></div>`;
    $$('[data-kg]').forEach((b) => b.addEventListener('click', async () => { await act(api.del('/api/knowledge?id=' + b.dataset.kg)); graph(); }));
  }
  return { render, tab };
})();
views.memory = Memory;

// ───────────────────────── TRADING ─────────────────────────
const Trading = (() => {
  const table = (rows) => {
    if (!rows?.length) return '<div class="empty">Sem resultados.</div>';
    const cols = Object.keys(rows[0]);
    return `<div class="tbl-wrap"><table class="tbl"><thead><tr>${cols.map((c) => `<th>${esc(c)}</th>`).join('')}</tr></thead><tbody>${rows.map((r) => `<tr>${cols.map((c) => `<td>${esc(r[c] ?? '')}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
  };
  const PRESETS = [['Posições abertas', "SELECT ticker, preco_medio, quantidade_atual, total_investido FROM posicoes WHERE status='aberta'"],
    ['Maiores lucros', 'SELECT ticker, lucro_realizado FROM posicoes ORDER BY lucro_realizado DESC LIMIT 10'],
    ['Resultado total', "SELECT COUNT(*) AS trades, ROUND(SUM(lucro_realizado),2) AS lucro FROM posicoes WHERE status='fechada'"],
    ['Configuração', 'SELECT * FROM config']];
  function render(el) {
    el.innerHTML = `
      <div class="panel-head"><div><h1>Trading</h1><p>Sistema Analise-Quant (B3): sinais gerados e consultas somente leitura ao banco.</p></div><span class="tag" id="trPath"></span></div>
      <div class="grid cols-3" id="trStats"></div>
      <div class="glass box" style="margin-top:var(--gap)"><div class="box-title">Sinais <span class="sub" id="trGen"></span></div><div id="trSignals"></div></div>
      <div class="glass box" style="margin-top:var(--gap)"><h2>Consulta SQL</h2>
        <div class="quick" style="margin-bottom:10px">${PRESETS.map(([l, q]) => `<button class="chip" data-sql="${esc(q)}">${l}</button>`).join('')}</div>
        <form class="stack" id="sqlForm"><textarea class="input mono" id="sql" rows="3" placeholder="SELECT ..."></textarea><div><button class="btn primary">Executar</button></div></form>
        <div id="sqlOut" style="margin-top:12px"></div></div>`;
    $$('[data-sql]', el).forEach((b) => b.addEventListener('click', () => { $('#sql').value = b.dataset.sql; $('#sqlForm').requestSubmit(); }));
    $('#sqlForm').addEventListener('submit', async (e) => { e.preventDefault(); const r = await act(api.post('/api/trading/query', { sql_query: $('#sql').value }), false); $('#sqlOut').innerHTML = r ? table(r.rows) : ''; });
    refresh();
  }
  async function refresh() {
    const s = await api.get('/api/trading/status').catch(() => null); if (!s) return;
    $('#trPath').textContent = s.available ? 'Pasta conectada' : 'Pasta não encontrada';
    $('#trStats').innerHTML = [['Posições abertas', s.open_positions], ['Posições fechadas', s.closed_positions], ['Lucro realizado', s.realized_profit == null ? '—' : 'R$ ' + Number(s.realized_profit).toLocaleString('pt-BR')]]
      .map(([k, v]) => `<div class="glass readout"><span class="k">${k}</span><span class="v">${esc(v)}</span></div>`).join('');
    $('#trGen').textContent = s.generated_at ? `gerados em ${s.generated_at}` : '';
    $('#trSignals').innerHTML = s.available ? table(s.signals.map((x) => ({ Ticker: x.ticker, Entrada: x.preco_entrada, Stop: x.stop_loss, Alvo: x.alvo, ...(x.score != null ? { Score: x.score } : {}) })))
      : `<div class="empty">Configure ANALISE_QUANT_PATH em Config → Chaves (atual: ${esc(s.path)}).</div>`;
  }
  return { render, refresh, every: 30000 };
})();
views.trading = Trading;

// ───────────────────────── FERRAMENTAS ─────────────────────────
const Tools = (() => {
  const out = (id, html) => { $('#' + id).innerHTML = html; };
  const busy = (id) => out(id, '<div class="empty"><span class="typing"><i></i><i></i><i></i></span></div>');
  function render(el) {
    el.innerHTML = `
      <div class="panel-head"><div><h1>Ferramentas</h1><p>Atalhos diretos para as integrações — as mesmas que o Jarvis usa quando você pede por voz.</p></div></div>
      <div class="grid cols-2">
        <div class="glass box"><h2>${icon('globe')} Pesquisar na web</h2>
          <form class="row" id="webF"><input class="input" id="webQ" placeholder="O que procurar?" style="flex:1"><button class="btn primary">Buscar</button></form><div id="webOut" style="margin-top:10px"></div></div>
        <div class="glass box"><h2>${icon('eye')} Visão da tela</h2>
          <form class="row" id="visF"><input class="input" id="visQ" placeholder="Pergunte sobre o que está na tela" style="flex:1"><button class="btn primary">Analisar</button><button class="btn" type="button" id="ocrB">Extrair texto</button><button class="btn" type="button" id="regionB" title="Selecionar uma área da tela (Ctrl+Shift+S)">Selecionar área</button></form><div id="visOut" style="margin-top:10px"></div></div>
        <div class="glass box"><h2>${icon('telegram')} Telegram</h2>
          <form class="stack" id="tgF"><textarea class="input" id="tgM" placeholder="Mensagem para o seu Telegram"></textarea><div class="row"><button class="btn primary">Enviar</button><button class="btn" type="button" id="tgShot">${icon('camera')} Enviar print da tela</button></div></form></div>
        <div class="glass box"><h2>${icon('mail')} E-mail (Gmail)</h2>
          <form class="stack" id="mailF"><input class="input" id="mTo" type="email" placeholder="Para"><input class="input" id="mSub" placeholder="Assunto"><textarea class="input" id="mBody" placeholder="Mensagem"></textarea><div><button class="btn primary">Enviar e-mail</button></div></form></div>
        <div class="glass box"><h2>${icon('doc')} Notion</h2>
          <form class="row" id="noF"><input class="input" id="noQ" placeholder="Buscar páginas" style="flex:1"><button class="btn">Buscar</button></form>
          <div class="list" id="noOut" style="margin:8px 0"></div>
          <form class="stack" id="noC"><input class="input" id="noT" placeholder="Título da nova nota"><textarea class="input" id="noB" placeholder="Conteúdo"></textarea><div><button class="btn primary">Criar nota</button></div></form></div>
        <div class="glass box"><h2>${icon('clip')} Documentos e área de transferência</h2>
          <form class="row" id="sumF"><input class="input" id="sumP" placeholder="Caminho ou nome do arquivo (.pdf, .txt, .md, .py...)" style="flex:1"><button class="btn">Resumir</button></form><div id="sumOut" style="margin:10px 0"></div>
          <div class="row"><button class="btn" id="clipGet">Ver área de transferência</button></div><div id="clipOut" style="margin-top:10px"></div></div>
      </div>`;
    $('#webF').addEventListener('submit', async (e) => { e.preventDefault(); const q = $('#webQ').value.trim(); if (!q) return; busy('webOut'); const r = await act(api.post('/api/web/search', { query: q }), false); out('webOut', r ? `<div class="msg agent" style="max-width:100%">${md(r.result)}</div>` : ''); });
    $('#visF').addEventListener('submit', async (e) => { e.preventDefault(); busy('visOut'); const r = await act(api.post('/api/ai/screen', { query: $('#visQ').value }), false); out('visOut', r ? `<div class="msg agent" style="max-width:100%">${md(r.result)}</div>` : ''); });
    $('#ocrB').addEventListener('click', ocr);
    $('#regionB')?.addEventListener('click', () => {
      if (window.jarvis?.startRegionSelect) window.jarvis.startRegionSelect();
      else toast('Disponível no app desktop (Ctrl+Shift+S).', 'ok');
    });
    $('#tgF').addEventListener('submit', async (e) => { e.preventDefault(); const m = $('#tgM').value.trim(); if (m && await act(api.post('/api/telegram/send', { message: m }))) $('#tgM').value = ''; });
    $('#tgShot').addEventListener('click', () => act(api.post('/api/telegram/screenshot')));
    $('#mailF').addEventListener('submit', async (e) => { e.preventDefault(); if (!confirm(`Enviar e-mail para ${$('#mTo').value}?`)) return; if (await act(api.post('/api/email', { to: $('#mTo').value, subject: $('#mSub').value, message: $('#mBody').value }))) $('#mailF').reset(); });
    $('#noF').addEventListener('submit', async (e) => { e.preventDefault(); const r = await act(api.post('/api/notion/search', { query: $('#noQ').value }), false); out('noOut', r ? (r.results.map((x) => `<div class="item">${icon('doc')}<div class="grow t">${esc(x.title)}</div><a class="btn sm ghost" href="${esc(x.url)}" target="_blank" rel="noopener">Abrir</a></div>`).join('') || '<div class="empty">Nada encontrado.</div>') : ''); });
    $('#noC').addEventListener('submit', async (e) => { e.preventDefault(); if (await act(api.post('/api/notion/create', { title: $('#noT').value, content: $('#noB').value }))) $('#noC').reset(); });
    $('#sumF').addEventListener('submit', async (e) => { e.preventDefault(); busy('sumOut'); const r = await act(api.post('/api/ai/summarize', { filepath: $('#sumP').value }), false); out('sumOut', r ? `<div class="msg agent" style="max-width:100%">${md(r.summary || r.error || '')}</div>` : ''); });
    $('#clipGet').addEventListener('click', async () => { const r = await act(api.get('/api/clipboard'), false); out('clipOut', r ? `<pre class="code">${esc(r.text || '(vazia)')}</pre>` : ''); });
  }
  async function ocr() {
    if (!$('#visOut')) return;
    busy('visOut'); const r = await act(api.post('/api/ai/ocr'), false);
    out('visOut', r ? `<pre class="code">${esc(r.text || '(nenhum texto)')}</pre>` : '');
  }
  return { render, ocr };
})();
views.tools = Tools;

// ───────────────────────── SAÚDE E LOGS ─────────────────────────
const Health = (() => {
  let source = 'api', filter = '', auto = true;
  const ST = { healthy: 'Saudável', degraded: 'Atenção', unhealthy: 'Falhando', unknown: 'Verificando' };
  function render(el) {
    el.innerHTML = `
      <div class="panel-head"><div><h1>Saúde</h1><p>Diagnóstico dos serviços e registros de cada componente.</p></div>
        <div class="row"><span class="tag" id="hOverall">—</span><button class="btn sm" id="hCheck">${icon('refresh')} Verificar agora</button><button class="btn sm" id="hBackup">${icon('download')} Backup do banco</button></div></div>
      <div class="grid cols-4" id="hAgent" style="margin-bottom:var(--gap)"></div>
      <div class="grid cols-2" id="hServices"></div>
      <div class="glass box" style="margin-top:var(--gap)">
        <div class="row between" style="margin-bottom:10px">
          <div class="seg" id="logSrc"><button data-s="api">API</button><button data-s="agent">Agente de voz</button><button data-s="telegram">Telegram</button><button data-s="launcher">Inicialização</button></div>
          <div class="row"><input class="input" id="logFilter" placeholder="Filtrar..." style="width:200px;height:34px"><label class="row faint"><span class="switch"><input type="checkbox" id="logAuto" checked><i></i></span> Rolar</label></div>
        </div>
        <div class="logview" id="logView"></div></div>`;
    $('#hCheck').addEventListener('click', () => loadHealth(true));
    $('#hBackup').addEventListener('click', () => act(api.post('/api/backup')));
    $$('#logSrc button').forEach((b) => b.addEventListener('click', () => { source = b.dataset.s; paintSrc(); loadLogs(); }));
    $('#logFilter').addEventListener('input', debounce((e) => { filter = e.target.value.toLowerCase(); loadLogs(); }, 200));
    $('#logAuto').addEventListener('change', (e) => { auto = e.target.checked; });
    paintSrc(); loadHealth(false);
  }
  const paintSrc = () => $$('#logSrc button').forEach((b) => b.classList.toggle('on', b.dataset.s === source));
  async function loadHealth(force) {
    if (force) $('#hOverall').textContent = 'Verificando…';
    const r = await api.get('/api/health' + (force ? '?force=1' : '')).catch((e) => ({ error: e.message }));
    if (r.error) { $('#hServices').innerHTML = `<div class="empty">${esc(r.error)}</div>`; return; }
    $('#hOverall').className = 'tag ' + ({ healthy: 'ok', degraded: 'warn', unhealthy: 'bad' }[r.overall_status] || '');
    $('#hOverall').textContent = 'Geral: ' + (ST[r.overall_status] || r.overall_status);
    $('#hServices').innerHTML = Object.values(r.services).map((s) => `<div class="glass svc"><span class="dot ${s.status}"></span><div><b>${esc(s.label)}</b><div class="faint" style="font-size:12.5px">${esc(s.detail || ST[s.status])}</div></div><span class="faint" style="font-size:12px">${s.response_time_ms ? s.response_time_ms + ' ms' : ''}</span></div>`).join('');
  }
  async function loadLogs() {
    const r = await api.get(`/api/logs?source=${source}&lines=400`).catch(() => null); if (!r) return;
    const v = $('#logView');
    const lines = r.lines.filter((l) => !filter || l.toLowerCase().includes(filter));
    v.innerHTML = lines.length ? lines.map((l) => { const lvl = (l.match(/ - (DEBUG|INFO|WARNING|ERROR|CRITICAL) - /) || l.match(/\b(DEBUG|INFO|WARNING|ERROR|CRITICAL)\b/) || [])[1] || ''; return `<div class="${lvl}">${esc(l)}</div>`; }).join('') : '<div class="faint">Sem registros para esta fonte ainda.</div>';
    if (auto) v.scrollTop = v.scrollHeight;
  }
  async function loadAgent() {
    const a = await api.get('/api/agent/status').catch(() => null); if (!a) return;
    const m = a.metrics || {}, p = a.process || {};
    const lat = m.avg_ttft_ms;
    const latCls = lat == null ? '' : lat < 900 ? 'ok' : lat < 1800 ? 'warn' : 'bad';
    const cell = (k, v, sub, cls = '') => `<div class="glass readout"><span class="k">${k}</span><span class="v ${cls ? 'tag-' + cls : ''}">${v}</span><span class="faint" style="font-size:12px">${sub}</span></div>`;
    $('#hAgent').innerHTML = !a.process_running
      ? `<div class="glass box" style="grid-column:1/-1"><b>Agente de voz parado.</b> <span class="muted">Inicie em Sistema → Serviços do Jarvis.</span></div>`
      : cell('Tempo até a voz responder', lat == null ? '—' : `${lat} ms`, m.last_ttft_ms ? `última: ${m.last_ttft_ms} ms` : 'aparece após a 1ª resposta', latCls)
        + cell('Memória do agente', p.ram_mb ? `${p.ram_mb} MB` : '—', p.ram_mb > 700 ? 'alto — considere reiniciar o agente' : 'processo de voz', p.ram_mb > 700 ? 'warn' : '')
        + cell('CPU do agente', p.cpu_pct != null ? `${p.cpu_pct}%` : '—', `${p.threads || '—'} threads`)
        + cell('Ferramentas na voz', m.tools ?? '—', `${m.responses || 0} respostas nesta sessão`);
  }
  let n = 0;
  function refresh() { loadLogs(); loadAgent(); if (++n % 6 === 0) loadHealth(false); }
  return { render, refresh, every: 3000 };
})();
views.health = Health;

// ───────────────────────── ATIVIDADE (Piloto, histórico, gastos, Claude Code) ─────────────────────────
const Projects = (() => {
  const ST = { running: ['Aberto', 'ok'], starting: ['Abrindo…', 'warn'], failed: ['Não abriu', 'bad'], stopped: ['Parado', ''] };
  const busy = new Set();   // projetos com um pedido em andamento
  let last = '', names = {};
  function render(el) {
    el.innerHTML = `
      <div class="panel-head"><div><h1>Projetos</h1></div><span class="tag" id="prjCount"></span></div>
      <div class="prj-alerts" id="prjAlerts" aria-live="polite"></div>
      <div class="prj-grid" id="prjList"><div class="empty">Carregando…</div></div>`;
    const onClick = async (e) => {
      const b = e.target.closest('[data-prj]');
      if (!b) return;
      const project = b.dataset.prj;
      if (b.dataset.a === 'log') return showLog(project);
      if (b.dataset.ask && !confirm(b.dataset.ask)) return;
      busy.add(project);
      $$(`[data-prj="${project}"]`, el).forEach((x) => { if (x.dataset.a !== 'log') x.disabled = true; });
      await act(api.post('/api/projects', { project, action: b.dataset.a, at: b.dataset.at }));
      busy.delete(project); last = ''; refresh();
    };
    $('#prjList').addEventListener('click', onClick);
    $('#prjAlerts').addEventListener('click', onClick);
  }
  async function showLog(id) {
    let box = $('#prjLog');
    if (!box) {
      box = document.createElement('div');
      box.id = 'prjLog'; box.className = 'overlay hidden';
      box.setAttribute('role', 'dialog'); box.setAttribute('aria-modal', 'true'); box.setAttribute('aria-labelledby', 'prjLogTitle');
      box.innerHTML = `<div class="mobile-box"><div class="modal-header"><div class="modal-title" id="prjLogTitle"></div>
        <button class="icon-btn" title="Fechar" aria-label="Fechar">${icon('x')}</button></div><pre class="code" id="prjLogBody" tabindex="0"></pre></div>`;
      const close = () => box.classList.add('hidden');
      box.addEventListener('click', (e) => { if (e.target === box || e.target.closest('.icon-btn')) close(); });
      addEventListener('keydown', (e) => { if (e.key === 'Escape') close(); });
      document.body.append(box);
    }
    const body = $('#prjLogBody');
    $('#prjLogTitle').textContent = `Registro: ${names[id] || id}`;
    body.textContent = 'Carregando…';
    box.classList.remove('hidden'); $('.icon-btn', box).focus();
    try { body.textContent = (await api.get(`/api/projects/log?id=${encodeURIComponent(id)}`)).lines.join('\n') || 'O registro está vazio.'; }
    catch (e) { body.textContent = e.message; }
    body.scrollTop = body.scrollHeight;
  }
  const ago = (sec) => {
    const m = Math.max(0, Math.floor((Date.now() / 1000 - sec) / 60));
    return m < 1 ? 'agora' : m < 60 ? `há ${m} min` : m < 1440 ? `há ${Math.floor(m / 60)} h` : m < 2880 ? 'há 1 dia' : `há ${Math.floor(m / 1440)} dias`;
  };
  const when = (at) => at ? ` · ${at.slice(8, 10)}/${at.slice(5, 7)} ${at.slice(11, 16)}` : '';
  const btn = (p, a, label, cls = '', ask = '') => `<button class="btn ${cls}" data-prj="${esc(p.id)}" data-a="${esc(a)}" data-ask="${esc(ask)}"${busy.has(p.id) && a !== 'log' ? ' disabled' : ''}>${label}</button>`;
  function codeRows(c) {
    if (!c) return [['Código', 'Verificando…']];
    const rows = c.version ? [['Versão', c.version]] : [];
    if (!c.git) return rows;
    if (c.commit_at) rows.push(['Último commit', `${ago(c.commit_at)}: ${c.commit}`]);
    const todo = [c.changed && `${c.changed} ${c.changed === 1 ? 'arquivo alterado' : 'arquivos alterados'} sem commit`,
      !c.remote ? 'sem repositório no GitHub' : !c.tracked ? `versão ${c.branch} nunca enviada`
        : c.ahead && `${c.ahead} ${c.ahead === 1 ? 'commit' : 'commits'} sem enviar`].filter(Boolean);
    rows.push(['GitHub', todo.length ? todo.join(', ') : 'Tudo enviado']);
    return rows;
  }
  const seenBtn = (id, at) => `<button class="btn sm ghost" data-prj="${esc(id)}" data-a="seen" data-at="${esc(at)}"${busy.has(id) ? ' disabled' : ''}>Marcar como visto</button>`;
  // Erros: uma linha cada (o texto inteiro está no cartão). Avisos de código: uma linha só, que expande.
  function alertsHtml(alerts, open) {
    const warn = alerts.filter((a) => a.level === 'warn');
    return alerts.filter((a) => a.level === 'bad').map((a) => `<div class="prj-alert bad"><b>${esc(a.project)}</b><span>${esc(a.text)}</span>${a.at ? `<time>${when(a.at).slice(3)}</time>${seenBtn(a.id, a.at)}` : ''}</div>`).join('')
      + (warn.length ? `<details class="prj-alert warn"${open ? ' open' : ''}><summary>${warn.length === 1 ? '1 projeto tem código' : `${warn.length} projetos têm código`} sem cópia no GitHub</summary><ul>${warn.map((a) => `<li><b>${esc(a.project)}</b> ${esc(a.text)}</li>`).join('')}</ul></details>` : '');
  }
  const rows = (list) => list.length ? `<dl>${list.map(([k, v]) => `<div><dt>${esc(k)}</dt><dd>${esc(v)}</dd></div>`).join('')}</dl>` : '';
  // O que não é do dia a dia fica aqui dentro: erro completo, demais dados, código, reiniciar e registro
  function more(p, facts) {
    const tools = (p.can_restart ? btn(p, 'restart', 'Reiniciar', 'sm', `Reiniciar o ${p.name}?`) : '') + (p.has_log ? btn(p, 'log', 'Registro', 'sm ghost') : '');
    return `${p.error ? `<p class="err"><b>Último erro${when(p.error.at)}</b><br>${esc(p.error.text)}</p>` : ''}${rows([...facts, ...codeRows(p.code)])}${tools ? `<div class="row">${tools}</div>` : ''}`;
  }
  const isOpen = (p, open) => open.has(p.id) ? ' open' : '';
  function card(p, open) {
    const [label, tag] = ST[p.state];
    const main = p.state === 'running'
      ? p.actions.map((a) => btn(p, a.id, esc(a.label), '', a.confirm)).join('') + (p.has_page ? btn(p, 'browse', 'Abrir no navegador') : '')
        + btn(p, 'close', 'Fechar', 'danger', `Fechar o ${p.name}?${p.close_warning ? ' ' + p.close_warning : ''}`)
      : p.state === 'failed' ? btn(p, 'open', 'Tentar de novo', 'primary') : '';
    return `<article class="glass box prj"><h2><span>${esc(p.name)}</span><span class="tag ${tag}">${label}${p.since ? ' ' + ago(p.since) : ''}</span></h2>
      ${p.state === 'failed' ? '<p class="err">Pedi para abrir, mas ele não respondeu. Veja a janela dele no computador.</p>' : ''}
      ${rows(p.facts.slice(0, 2))}
      ${main ? `<div class="row">${main}</div>` : ''}
      <details data-more="${esc(p.id)}"${isOpen(p, open)}><summary>Detalhes</summary>${more(p, p.facts.slice(2))}</details></article>`;
  }
  const idle = (p, open) => `<li class="prj"><details data-more="${esc(p.id)}"${isOpen(p, open)}><summary><b>${esc(p.name)}</b><span>${esc(p.brief)}</span></summary>${more(p, p.facts)}</details>${btn(p, 'open', 'Abrir')}</li>`;
  async function refresh() {
    let data;
    try { data = await api.get('/api/projects'); }
    catch (e) { last = ''; $('#prjCount').textContent = ''; $('#prjAlerts').innerHTML = ''; $('#prjList').innerHTML = `<div class="empty">${esc(e.message)}</div>`; return; }
    const list = data.projects;
    const key = JSON.stringify(data) + Math.floor(Date.now() / 60000);   // o minuto atualiza os "há X min"
    if (key === last || busy.size) return;   // redesenhar sem mudança tiraria o foco do botão
    last = key;
    names = Object.fromEntries(list.map((p) => [p.id, p.name]));
    $('#prjCount').textContent = `${list.filter((p) => p.state === 'running').length} de ${list.length} abertos`;
    $('#prjAlerts').innerHTML = alertsHtml(data.alerts, $('#prjAlerts details')?.open);
    const open = new Set($$('#prjList details[open]').map((d) => d.dataset.more));   // o que estava expandido continua
    const on = list.filter((p) => p.state !== 'stopped'), off = list.filter((p) => p.state === 'stopped');
    $('#prjList').innerHTML = on.map((p) => card(p, open)).join('')
      + (off.length ? `<section class="glass box prj-idle"><h2>Parados</h2><ul>${off.map((p) => idle(p, open)).join('')}</ul></section>` : '')
      || '<div class="empty">Nenhum projeto cadastrado em projects_manifest.json.</div>';
  }
  return { render, refresh, every: 5000 };
})();
views.projects = Projects;

const Activity = (() => {
  const usd = (v) => 'US$ ' + Number(v || 0).toFixed(v && v < 0.1 ? 3 : 2);
  const CC = { working: '', background: '', waiting: 'warn', finished: 'ok', error: 'bad' };
  function render(el) {
    el.innerHTML = `
      <div class="panel-head"><div><h1>Atividade</h1><p>O que o Jarvis fez, quanto gastou de IA e o que está em andamento.</p></div></div>
      <div class="grid cols-2">
        <div class="glass box"><h2>Piloto</h2>
          <form class="stack" id="pilotForm"><textarea class="input" id="pilotGoal" placeholder="Ex.: Abra a Calculadora e some 12 com 30."></textarea>
            <div class="row"><button class="btn primary">${icon('play')} Iniciar</button><button class="btn danger" type="button" id="pilotStop">Parar</button></div></form>
          <p id="pilotState" style="margin:12px 0 0"></p>
          <p class="faint" style="margin:8px 0 0">Ele usa o mouse e o teclado, e as imagens da janela em uso vão para o Gemini. Mexer no mouse interrompe. Enviar, comprar ou apagar sempre pede sua confirmação.</p></div>
        <div class="glass box"><h2>Gasto estimado de IA</h2><div id="costBody"></div></div>
      </div>
      <div class="glass box" style="margin-top:var(--gap)"><h2>Claude Code</h2><div class="list" id="ccList"></div></div>
      <div class="glass box" style="margin-top:var(--gap)"><h2>Histórico de ações</h2><div class="list" id="actList"></div></div>`;
    $('#pilotForm').addEventListener('submit', async (e) => {
      e.preventDefault(); const goal = $('#pilotGoal').value.trim(); if (!goal) return;
      if (await act(api.post('/api/pilot/start', { goal }))) { $('#pilotGoal').value = ''; refresh(); }
    });
    $('#pilotStop').addEventListener('click', async () => { await act(api.post('/api/pilot/stop')); refresh(); });
  }
  async function refresh() {
    const r = await api.get('/api/activity-center').catch((e) => ({ error: e.message }));
    if (r.error) { $('#actList').innerHTML = `<div class="empty">${esc(r.error)}</div>`; return; }
    const p = r.pilot;
    $('#pilotStop').disabled = !p.active;
    $('#pilotState').innerHTML = p.status === 'never' ? '<span class="muted">Ainda não foi usado.</span>'
      : `<b>${esc(p.active ? (p.status === 'waiting' ? 'Aguardando você' : 'Em uso') : p.status === 'done' ? 'Concluído' : 'Interrompido')}</b> · ${esc(p.goal)}<br><span class="muted">Passo ${p.step}: ${esc(p.last)}</span>`;
    const c = r.costs;
    $('#costBody').innerHTML = `<div class="row between"><b style="font-size:22px">${usd(c.month_usd)}</b><span class="muted">${c.limit_usd ? 'de ' + usd(c.limit_usd) + ' no mês' : 'no mês, sem limite'}</span></div>
      <div class="muted" style="margin:4px 0 10px">Hoje: ${usd(c.today_usd)}${c.blocked ? ' · <b class="tag bad">limite atingido, Gemini pausado</b>' : ''}</div>
      <div class="list">${c.by_task.map((t) => `<div class="item"><div class="grow t">${esc(t.name)}</div><span class="faint">${t.calls} ${t.calls === 1 ? 'chamada' : 'chamadas'}</span><b>${usd(t.usd)}</b></div>`).join('') || '<div class="empty">Nenhum uso neste mês.</div>'}</div>
      <p class="faint" style="margin:10px 0 0">Calculado pela tabela paga do Google. Na camada gratuita não há cobrança. O limite fica em Config → Gastos de IA.</p>`;
    $('#ccList').innerHTML = !r.claude.installed
      ? '<div class="empty">Avisos desativados. Para ativar, rode na pasta do Jarvis: <span class="mono">venv\\Scripts\\python claude_hook.py --install</span></div>'
      : r.claude.sessions.map((s) => `<div class="item"><div class="grow t">${esc(s.project)}</div><span class="faint">há ${s.minutes} min</span><span class="tag ${CC[s.state] || ''}">${esc(s.label)}</span></div>`).join('') || '<div class="empty">Nenhuma sessão recente.</div>';
    $('#actList').innerHTML = r.actions.map((a) => `<div class="item"><div class="grow"><div class="t"><b>${esc(a.tool)}</b> ${esc(a.detail)}</div><div class="m">${esc(a.at.slice(0, 16).replace(/(\d+)-(\d+)-(\d+)/, '$3/$2/$1'))}${a.channel ? ' · ' + esc(a.channel) : ''}${a.result ? ' · ' + esc(a.result) : ''}</div></div>${a.undone ? '<span class="tag">desfeita</span>' : a.ok ? '' : '<span class="tag bad">falhou</span>'}${a.can_undo ? `<button class="btn sm" data-undo="${a.id}">Desfazer</button>` : ''}</div>`).join('')
      || '<div class="empty">Nenhuma ação registrada ainda.</div>';
    $$('[data-undo]', $('#actList')).forEach((b) => b.addEventListener('click', async () => {
      if (!confirm('Desfazer esta ação?')) return;
      b.disabled = true; await act(api.post('/api/actions/undo', { id: +b.dataset.undo })); refresh();
    }));
  }
  return { render, refresh };
})();
views.activity = Activity;

// ───────────────────────── CONFIGURAÇÕES ─────────────────────────
const Settings = (() => {
  let section = 'ui';
  const F = (key, type, label, hint, opts = {}) => ({ key, type, label, hint, ...opts });
  const SECTIONS = () => ({
    ui: { title: 'Aparência', icon: 'palette', note: 'Mudanças aparecem na hora.', fields: [
      F('theme', 'themes', 'Tema visual'),
      F('avatar_style', 'seg', 'Estilo do assistente', 'Escolha entre o mascote com expressões ou o orbe reator', { options: [['mascot', '🤖 Mascote expressivo'], ['orb', '⚛️ Orbe Sci-Fi']] }),
      F('pure_black', 'switch', 'Modo Dark / Preto Absoluto (OLED)', 'Fundo preto puro (#000000) com alto contraste para cores que saltam aos olhos'),
      F('contrast', 'seg', 'Contraste das bordas', 'Intensidade dos contornos luminosos', { options: [['soft', 'Suave'], ['medium', 'Equilibrado'], ['vivid', 'Vibrante & Neon']] }),
      F('accent', 'color', 'Cor principal', 'Destaque primário (ativa no tema Personalizado ou ajustes)'),
      F('accent2', 'color', 'Cor secundária', 'Destaque secundário (ativa no tema Personalizado ou ajustes)'),
      F('bg', 'color', 'Cor de fundo personalizada', 'Usada no tema Personalizado quando não estiver em Preto Absoluto'),
      F('background', 'seg', 'Estilo do fundo', '', { options: [['nebula', 'Nebulosa'], ['grid', 'Grade'], ['deep', 'Profundo'], ['solid', 'Sólido']] }),
      F('font', 'select', 'Fonte da interface', '', { options: ['Sora', 'Manrope', 'IBM Plex Sans', 'Exo 2', 'Space Grotesk'].map((f) => [f, f]) }),
      F('density', 'seg', 'Densidade', '', { options: [['compact', 'Compacta'], ['comfortable', 'Confortável'], ['spacious', 'Espaçosa']] }),
      F('scale', 'range', 'Tamanho da interface', '', { min: 80, max: 130, step: 5, unit: '%' }),
      F('radius', 'range', 'Arredondamento', '', { min: 4, max: 28, step: 1, unit: 'px' }),
      F('glass_blur', 'range', 'Desfoque do vidro', '', { min: 0, max: 40, step: 1, unit: 'px' }),
      F('glass_opacity', 'range', 'Opacidade dos painéis', '', { min: .2, max: .95, step: .05 }),
      F('performance_mode', 'seg', 'Modo de desempenho', 'Leve desliga desfoque e partículas; Automático reduz sozinho se a máquina engasgar', { options: [['auto', 'Automático'], ['off', 'Visual completo'], ['on', 'Leve']] }),
      F('animations', 'switch', 'Animações'),
      F('particles', 'switch', 'Partículas no fundo'),
      F('scanlines', 'switch', 'Efeito de linhas de varredura'),
      F('boot_animation', 'switch', 'Animação de inicialização'),
      F('sounds', 'switch', 'Sons da interface'),
      F('show_captions', 'switch', 'Legendas da voz na tela'),
      F('refresh_seconds', 'range', 'Atualização dos dados', 'Intervalo das telas ao vivo', { min: 2, max: 30, step: 1, unit: 's' }),
      F('start_panel', 'select', 'Tela inicial', '', { options: PANELS.map((p) => [p.id, p.label]) }),
      F('quick_actions', 'multi', 'Ações rápidas do Núcleo', 'Escolha os atalhos exibidos', { options: Object.entries(QUICK).map(([k, v]) => [k, v.label]) }),
    ] },
    assistant: { title: 'Assistente', icon: 'user', note: 'Personalidade usada na voz, no chat e no Telegram.', fields: [
      F('name', 'text', 'Nome do assistente'),
      F('user_name', 'text', 'Seu nome'),
      F('user_title', 'text', 'Como ele te chama', 'Ex.: senhor, chefe, Marcos'),
      F('personality', 'text', 'Personalidade'),
      F('response_style', 'seg', 'Tamanho das respostas', '', { options: [['conciso', 'Concisas'], ['equilibrado', 'Equilibradas'], ['detalhado', 'Detalhadas']] }),
      F('language', 'select', 'Idioma', '', { options: [['pt-BR', 'Português (Brasil)'], ['en-US', 'Inglês'], ['es-ES', 'Espanhol']] }),
      F('city', 'text', 'Cidade padrão', 'Para clima e resumo do dia'),
      F('active_window_context', 'switch', 'Contexto da janela ativa', 'Informa ao Jarvis qual aplicativo está em foco no Windows'),
      F('auto_memory', 'switch', 'Aprender sozinho', 'Ao fim das conversas, guarda fatos duradouros sobre você (veja e apague na aba Memória)'),
      F('custom_vocabulary', 'textarea', 'Vocabulário personalizado', 'Termos próprios, siglas e nomes (separados por vírgula ou linha)'),
      F('extra_instructions', 'textarea', 'Instruções extras', 'Regras pessoais que o Jarvis deve sempre seguir'),
    ] },
    dictation: { title: 'Ditado e Tela', icon: 'bolt', note: 'Atalhos globais do app desktop (reinicie o app após alterar atalhos).', fields: [
      F('enabled', 'switch', 'Ativar ditado system-wide'),
      F('hotkey', 'text', 'Atalho do Ditado', 'Padrão: CommandOrControl+Shift+D'),
      F('region_hotkey', 'text', 'Atalho Draw to Focus', 'Padrão: CommandOrControl+Shift+S'),
      F('auto_paste', 'switch', 'Colar automaticamente', 'Cola o texto formatado direto no campo em foco'),
      F('adapt_tone', 'switch', 'Adaptar tom ao aplicativo', 'Ajusta o estilo conforme janela ativa (código, e-mail, chat)'),
      F('remove_fillers', 'switch', 'Remover vícios de linguagem', 'Limpa hesitações como "éé", "ahm" e repetições'),
      F('language', 'select', 'Idioma do ditado', '', { options: [['pt-BR', 'Português (Brasil)'], ['en-US', 'Inglês'], ['es-ES', 'Espanhol']] }),
    ] },
    voice: { title: 'Voz', icon: 'mic', note: 'Valem a partir da próxima conversa por voz.', action: ['Aplicar agora (reinicia o agente)', () => act(api.post('/api/system/component', { component: 'agent', action: 'restart' }))], fields: [
      F('voice', 'select', 'Voz', '', { options: state.meta.voices.map((v) => [v, v]) }),
      F('model', 'select', 'Modelo de voz (Gemini Live)', '', { options: state.meta.realtime_models.map((m) => [m, m]) }),
      F('temperature', 'range', 'Criatividade', 'Mais baixo = mais preciso', { min: 0, max: 1.2, step: .05 }),
      F('vad_sensitivity', 'range', 'Sensibilidade do microfone', 'Alta detecta fala mais rápido; baixa ignora ruídos', { min: .1, max: .9, step: .1 }),
      F('silence_ms', 'range', 'Pausa para responder', 'Silêncio necessário para o Jarvis entender que você terminou', { min: 150, max: 1500, step: 50, unit: 'ms' }),
      F('idle_timeout_min', 'range', 'Encerrar por inatividade', 'Desliga a voz após esse tempo sem conversa (0 = nunca)', { min: 0, max: 60, step: 1, unit: ' min' }),
      F('noise_cancellation', 'switch', 'Cancelamento de ruído no servidor', 'Filtro BVC da LiveKit Cloud — só funciona se estiver habilitado no seu projeto LiveKit. O microfone já filtra ruído no navegador.'),
      F('wake_engine', 'select', 'Palavra de ativação', 'Local: diga "Hey Jarvis", o áudio não sai do PC. Google: envia as falas à internet. Reinicie o ouvinte após mudar.', { options: [['local', 'Local (recomendado)'], ['google', 'Google (online)']] }),
      F('wake_threshold', 'range', 'Rigor da ativação local', 'Aumente se ativar sozinho; diminua se não ouvir você', { min: .2, max: .9, step: .05 }),
      F('announcements', 'switch', 'Avisos falados', 'Fala quando o Piloto ou o Claude Code terminam ou precisam de você'),
      F('memory_context', 'switch', 'Começar lembrando de você', 'Envia perfil e memórias recentes no início da conversa'),
      F('greeting_enabled', 'switch', 'Saudação ao conectar'),
      F('greeting_text', 'textarea', 'Instrução da saudação'),
      F('tool_groups', 'groups', 'Ferramentas habilitadas na voz', 'Menos ferramentas = respostas um pouco mais rápidas'),
    ] },
    chat: { title: 'Chat', icon: 'chat', fields: [
      F('model', 'select', 'Modelo', 'Se falhar, o Jarvis tenta os modelos de reserva automaticamente', { options: state.meta.chat_models.map((m) => [m, m]) }),
      F('temperature', 'range', 'Criatividade', '', { min: 0, max: 1.2, step: .05 }),
      F('max_output_tokens', 'range', 'Tamanho máximo da resposta', '', { min: 256, max: 8192, step: 256, unit: ' tokens' }),
      F('history_turns', 'range', 'Mensagens de contexto', '', { min: 2, max: 30, step: 1 }),
    ] },
    budget: { title: 'Gastos de IA', icon: 'trading', note: 'Estimativa pela tabela paga do Google. Veja o consumo na aba Atividade.', fields: [
      F('limit_usd', 'range', 'Limite por mês (US$)', 'Avisa no Telegram em 80% e 100%. 0 = sem limite', { min: 0, max: 100, step: 1 }),
      F('block', 'switch', 'Pausar o Gemini ao atingir', 'A voz é encerrada; o chat continua pela Groq, se configurada'),
    ] },
    pilot: { title: 'Piloto', icon: 'bolt', note: 'Usa mouse e teclado por você. Inicie na aba Atividade ou peça ao Jarvis.', fields: [
      F('model', 'select', 'Modelo', 'Modelos maiores acertam mais e custam mais', { options: state.meta.pilot_models.map((m) => [m, m]) }),
      F('max_steps', 'range', 'Máximo de passos', '', { min: 5, max: 50, step: 5 }),
    ] },
    claude: { title: 'Claude Code', icon: 'command', note: 'Exige ativar uma vez: venv\\Scripts\\python claude_hook.py --install', fields: [
      F('enabled', 'switch', 'Avisar sobre as sessões'),
      F('min_seconds', 'range', 'Avisar que terminou após', 'Tarefas mais curtas não geram aviso', { min: 0, max: 600, step: 30, unit: ' s' }),
      F('telegram', 'switch', 'Avisar também no Telegram'),
    ] },
    telegram: { title: 'Telegram', icon: 'telegram', action: ['Reiniciar bot', () => act(api.post('/api/system/component', { component: 'telegram', action: 'restart' }))], fields: [
      F('reminders', 'switch', 'Enviar lembretes'),
      F('trading_signals', 'switch', 'Avisar novos sinais de trading'),
      F('daily_report', 'switch', 'Relatório diário'),
      F('daily_report_hour', 'range', 'Horário do relatório', '', { min: 5, max: 22, step: 1, unit: 'h' }),
      F('health_alerts', 'switch', 'Alertas de falha nos serviços'),
      F('project_alerts', 'switch', 'Avisar quando um projeto fechar sozinho', 'Bots e servidores: FIFA Bot, Clubs Bot, QuantTrack, API Clubs e Gerador solar'),
    ] },
    system: { title: 'Inicialização', icon: 'power', note: 'Comportamento do run_jarvis.bat.', fields: [
      F('autostart_agent', 'switch', 'Iniciar o agente de voz junto'),
      F('autostart_telegram', 'switch', 'Iniciar o bot do Telegram junto'),
      F('auto_restart', 'switch', 'Reiniciar componentes que travarem'),
      F('open_gui', 'seg', 'Abrir interface em', '', { options: [['electron', 'Aplicativo'], ['browser', 'Navegador'], ['none', 'Não abrir']] }),
      F('auto_connect_voice', 'switch', 'Conectar a voz ao abrir a interface'),
      F('shutdown_on_gui_close', 'switch', 'Fechar o aplicativo encerra o Jarvis'),
    ] },
    keys: { title: 'Chaves e integrações', icon: 'key' },
    mcp: { title: 'Servidores MCP', icon: 'bolt' },
    backup: { title: 'Backup e restauração', icon: 'download' },
  });

  const save = debounce(async (sec) => {
    const st = $('#saveState');
    try { await api.post('/api/config', { settings: { [sec]: state.cfg[sec] } }); if (st) { st.textContent = 'Salvo'; st.className = 'save-state ok'; } }
    catch (e) { toast('Não salvou: ' + e.message, 'err'); }
  }, 450);
  function change(sec, key, value) {
    state.cfg[sec][key] = value;
    const st = $('#saveState'); if (st) { st.textContent = 'Salvando…'; st.className = 'save-state'; }
    if (sec === 'ui') { applyUI(state.cfg.ui); if (key === 'quick_actions') Core.renderQuick(); if (key === 'avatar_style') Core.updateAvatarView?.(); }
    if (sec === 'assistant') { $('#brandName').textContent = state.cfg.assistant.name; tickClock(); }
    save(sec);
  }
  const chipOn = 'color:var(--text);border-color:var(--accent)';
  function control(sec, f) {
    const v = state.cfg[sec][f.key];
    const id = `f_${sec}_${f.key}`;
    switch (f.type) {
      case 'text': return `<input class="input" id="${id}" value="${esc(v)}">`;
      case 'textarea': return `<textarea class="input" id="${id}">${esc(v)}</textarea>`;
      case 'color': return `<input type="color" id="${id}" value="${esc(v)}">`;
      case 'switch': return `<label class="switch"><input type="checkbox" id="${id}" ${v ? 'checked' : ''}><i></i></label>`;
      case 'select': return `<select class="input" id="${id}">${f.options.map(([k, l]) => `<option value="${esc(k)}" ${String(k) === String(v) ? 'selected' : ''}>${esc(l)}</option>`).join('')}</select>`;
      case 'seg': return `<div class="seg" id="${id}">${f.options.map(([k, l]) => `<button type="button" data-v="${k}" class="${k === v ? 'on' : ''}">${l}</button>`).join('')}</div>`;
      case 'range': return `<input type="range" id="${id}" min="${f.min}" max="${f.max}" step="${f.step}" value="${v}" style="max-width:260px"><span class="range-val" id="${id}_v">${v}${f.unit || ''}</span>`;
      case 'multi': return `<div class="quick" id="${id}">${f.options.map(([k, l]) => `<button type="button" class="chip" data-v="${k}" style="${v.includes(k) ? chipOn : ''}">${l}</button>`).join('')}</div>`;
      case 'groups': return `<div class="stack" id="${id}" style="width:100%">${Object.entries(state.meta.tool_groups).map(([k, l]) => `<label class="row between" style="padding:6px 0"><span><b style="font-weight:500">${k}</b> <span class="faint">— ${esc(l)}</span></span><span class="switch"><input type="checkbox" data-g="${k}" ${v[k] !== false ? 'checked' : ''}><i></i></span></label>`).join('')}</div>`;
      case 'themes': {
        const customBg = state.cfg.ui.pure_black ? '#000000' : (state.cfg.ui.bg || '#0a1226');
        const allThemes = [
          ...Object.entries(THEMES),
          ['custom', {
            name: 'Personalizado',
            accent: state.cfg.ui.accent || '#00f2fe',
            accent2: state.cfg.ui.accent2 || '#9b51e0',
            bg: customBg
          }]
        ];
        return `<div class="themes" id="${id}">${allThemes.map(([k, t]) =>
          `<button type="button" class="theme-card ${k === v ? 'on' : ''}" data-v="${k}">
            <div class="sw" style="background:radial-gradient(circle at 30% 40%, ${t.accent}, transparent 55%), radial-gradient(circle at 80% 70%, ${t.accent2}, transparent 55%), ${t.bg};"></div>
            <div style="font-weight:500;font-size:12px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(t.name)}</div>
          </button>`).join('')}</div>`;
      }
    }
    return '';
  }
  function bind(sec, f) {
    const el = $(`#f_${sec}_${f.key}`); if (!el) return;
    const num = (x) => (f.step && f.step < 1 ? parseFloat(x) : parseInt(x, 10));
    if (f.type === 'switch') el.addEventListener('change', () => change(sec, f.key, el.checked));
    else if (f.type === 'range') el.addEventListener('input', () => { $(`#f_${sec}_${f.key}_v`).textContent = el.value + (f.unit || ''); change(sec, f.key, num(el.value)); });
    else if (f.type === 'seg' || f.type === 'themes') $$('[data-v]', el).forEach((b) => b.addEventListener('click', () => {
      $$('[data-v]', el).forEach((x) => x.classList.toggle('on', x === b));
      const val = b.dataset.v;
      change(sec, f.key, val);
      if (f.type === 'themes' && val !== 'custom' && THEMES[val]) {
        const t = THEMES[val];
        if (t.pureBlack) {
          state.cfg.ui.pure_black = true;
          const pb = $('#f_ui_pure_black');
          if (pb) pb.checked = true;
        }
        const accEl = $('#f_ui_accent'), acc2El = $('#f_ui_accent2'), bgEl = $('#f_ui_bg');
        if (accEl) accEl.value = t.accent;
        if (acc2El) acc2El.value = t.accent2;
        if (bgEl) bgEl.value = t.bg;
      }
    }));
    else if (f.type === 'multi') $$('[data-v]', el).forEach((b) => b.addEventListener('click', () => {
      const cur = new Set(state.cfg[sec][f.key]); cur.has(b.dataset.v) ? cur.delete(b.dataset.v) : cur.add(b.dataset.v);
      b.style.cssText = cur.has(b.dataset.v) ? chipOn : ''; change(sec, f.key, [...cur]);
    }));
    else if (f.type === 'groups') $$('[data-g]', el).forEach((c) => c.addEventListener('change', () => change(sec, f.key, { ...state.cfg[sec][f.key], [c.dataset.g]: c.checked })));
    else el.addEventListener(f.type === 'color' ? 'input' : 'change', () => change(sec, f.key, el.value));
  }

  function render(el) {
    const S = SECTIONS();
    el.innerHTML = `
      <div class="panel-head"><div><h1>Configurações</h1><p>Salvas em jarvis_settings.json e aplicadas na voz, no chat, no Telegram e na interface.</p></div><span class="save-state" id="saveState"></span></div>
      <div class="settings">
        <div class="glass set-nav">${Object.entries(S).map(([k, s]) => `<button data-sec="${k}" class="${k === section ? 'on' : ''}">${icon(s.icon)}${s.title}</button>`).join('')}</div>
        <div class="glass box" id="setBody"></div>
      </div>`;
    $$('[data-sec]', el).forEach((b) => b.addEventListener('click', () => { section = b.dataset.sec; $$('[data-sec]', el).forEach((x) => x.classList.toggle('on', x === b)); paint(); }));
    paint();
  }
  function paint() {
    const s = SECTIONS()[section], body = $('#setBody');
    if (section === 'keys') return keys(body);
    if (section === 'mcp') return mcp(body);
    if (section === 'backup') return backup(body);
    const wide = ['textarea', 'themes', 'groups', 'multi'];
    body.innerHTML = `<div class="row between" style="margin-bottom:6px"><div><h2 style="margin:0;font-size:17px">${s.title}</h2>${s.note ? `<div class="faint">${s.note}</div>` : ''}</div>
      <div class="row">${s.action ? `<button class="btn sm" id="secAction">${s.action[0]}</button>` : ''}<button class="btn sm ghost" id="secReset">Restaurar padrões</button></div></div>
      <div class="set-section">${s.fields.map((f) => `<div class="set-row ${wide.includes(f.type) ? 'wide' : ''}"><div class="lbl"><b>${f.label}</b>${f.hint ? `<small>${f.hint}</small>` : ''}</div><div class="ctl">${control(section, f)}</div></div>`).join('')}</div>`;
    s.fields.forEach((f) => bind(section, f));
    if (s.action) $('#secAction').addEventListener('click', s.action[1]);
    $('#secReset').addEventListener('click', async () => {
      if (!confirm(`Restaurar os padrões de “${s.title}”?`)) return;
      const r = await act(api.post('/api/config/reset', { section }));
      if (r) { state.cfg = r.settings; applyUI(state.cfg.ui); paint(); }
    });
  }
  async function keys(body) {
    body.innerHTML = '<div class="empty">Carregando…</div>';
    const r = await api.get('/api/env').catch((e) => ({ fields: [], error: e.message }));
    body.innerHTML = `<h2 style="margin:0 0 4px;font-size:17px">Chaves e integrações</h2><div class="faint" style="margin-bottom:8px">Gravadas no arquivo .env. Chaves secretas aparecem mascaradas; deixe como está para não alterar.</div>
      <form id="envForm"><div class="set-section">${r.fields.map((f) => `<div class="set-row"><div class="lbl"><b>${esc(f.label)}</b><small class="mono">${f.key}</small></div><div class="ctl"><span class="tag ${f.set ? 'ok' : 'warn'}">${f.set ? 'definida' : 'vazia'}</span><input class="input" name="${f.key}" type="${f.secret ? 'password' : 'text'}" value="${esc(f.value)}" placeholder="${f.secret ? 'Cole a nova chave' : ''}" autocomplete="off"></div></div>`).join('')}</div>
      <div class="row" style="margin-top:14px"><button class="btn primary">Salvar chaves</button><button class="btn" type="button" id="spAuth2">${icon('music')} Autorizar Spotify</button><span class="faint">Depois de salvar, reinicie o agente de voz e o bot.</span></div></form>`;
    $('#envForm').addEventListener('submit', async (e) => {
      e.preventDefault();
      const values = {};
      new FormData(e.target).forEach((v, k) => { const orig = r.fields.find((x) => x.key === k); if (orig && v !== orig.value) values[k] = v; });
      if (!Object.keys(values).length) return toast('Nada mudou.');
      if (await act(api.post('/api/env', { values }))) keys(body);
    });
    $('#spAuth2').addEventListener('click', () => act(api.post('/api/spotify/authorize')));
  }
  async function mcp(body) {
    body.innerHTML = '<div class="empty">Carregando servidores MCP…</div>';
    const r = await api.get('/api/mcp/servers').catch((e) => ({ config: { mcpServers: {} }, status: { servers: [], total_tools: 0 }, error: e.message }));
    const servers = r.status?.servers || [];
    const listHtml = servers.length
      ? servers.map((s) => `<div class="item"><div class="grow"><b>${esc(s.name)}</b> <span class="tag ${s.status === 'connected' ? 'ok' : s.status === 'error' ? 'warn' : ''}">${esc(s.status)}</span><div class="faint">${esc(s.transport)} · ${s.tools?.length ? esc(s.tools.join(', ')) : 'sem ferramentas'}${s.error ? ' · ' + esc(s.error) : ''}</div></div></div>`).join('')
      : '<div class="empty">Nenhum servidor MCP configurado.</div>';
    body.innerHTML = `
      <div class="row between" style="margin-bottom:8px">
        <div><h2 style="margin:0;font-size:17px">Servidores MCP (Model Context Protocol)</h2><div class="faint">Conecte ferramentas externas via stdio ou HTTP em mcp_servers.json (${r.status?.total_tools || 0} ativa(s)).</div></div>
        <button class="btn sm" id="mcpReload">${icon('refresh')} Recarregar</button>
      </div>
      <div class="list" style="margin-bottom:14px">${listHtml}</div>
      <div class="stack">
        <label class="faint">Configuração JSON (mcp_servers.json):</label>
        <textarea class="input mono" id="mcpJson" style="min-height:190px;font-size:12px">${esc(JSON.stringify(r.config || { mcpServers: {} }, null, 2))}</textarea>
        <div class="row"><button class="btn primary" id="mcpSave">Salvar e conectar MCP</button></div>
      </div>`;
    $('#mcpReload').onclick = async () => { await act(api.post('/api/mcp/reload', {})); mcp(body); };
    $('#mcpSave').onclick = async () => {
      try {
        const parsed = JSON.parse($('#mcpJson').value);
        if (await act(api.post('/api/mcp/servers', { config: parsed }))) mcp(body);
      } catch (err) {
        toast('JSON inválido: ' + err.message, 'err');
      }
    };
  }
  function backup(body) {
    const row = (t, d, ctl) => `<div class="set-row"><div class="lbl"><b>${t}</b><small>${d}</small></div><div class="ctl">${ctl}</div></div>`;
    body.innerHTML = `<h2 style="margin:0 0 12px;font-size:17px">Backup e restauração</h2><div class="set-section">
      ${row('Exportar configurações', 'Baixa um arquivo .json com todas as preferências', `<button class="btn" id="bExp">${icon('download')} Exportar</button>`)}
      ${row('Importar configurações', 'Aplica um arquivo exportado antes', `<input type="file" id="bFile" accept=".json" class="hidden"><button class="btn" id="bImp">${icon('upload')} Importar</button>`)}
      ${row('Backup do banco de memória', 'Cópia na pasta backups (mantém os 7 mais recentes)', '<button class="btn" id="bDb">Fazer backup</button>')}
      ${row('Limpar cache', 'Força recarregar clima, música e sistema', '<button class="btn" id="bCache">Limpar</button>')}
      ${row('Restaurar tudo', 'Volta todas as configurações ao padrão (não apaga memórias)', '<button class="btn danger" id="bReset">Restaurar padrões</button>')}</div>`;
    $('#bExp').onclick = () => { const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([JSON.stringify(state.cfg, null, 2)], { type: 'application/json' })); a.download = 'jarvis_settings.json'; a.click(); };
    $('#bImp').onclick = () => $('#bFile').click();
    $('#bFile').onchange = async (e) => {
      try { const data = JSON.parse(await e.target.files[0].text()); const r = await api.post('/api/config', { settings: data }); state.cfg = r.settings; applyUI(state.cfg.ui); toast('Configurações importadas.', 'ok'); }
      catch (err) { toast('Arquivo inválido: ' + err.message, 'err'); }
    };
    $('#bDb').onclick = () => act(api.post('/api/backup'));
    $('#bCache').onclick = () => act(api.post('/api/cache/clear'));
    $('#bReset').onclick = async () => { if (!confirm('Restaurar TODAS as configurações?')) return; const r = await act(api.post('/api/config/reset', {})); if (r) { state.cfg = r.settings; applyUI(state.cfg.ui); paint(); } };
  }
  return { render };
})();
views.settings = Settings;

// ───────────────────────── conexão mobile (QR Code & Link) ─────────────────────────
const MobileConnect = (() => {
  const modal = $('#mobileModal');
  const qrContainer = $('#qrContainer');
  const urlInput = $('#mobileConnectUrl');
  const copyBtn = $('#copyMobileUrlBtn');
  const closeBtn = $('#closeMobileModal');
  const apkBox = $('#apkDownloadBox');
  const tabWifi = $('#tabWifiBtn');
  const tabTs = $('#tabTailscaleBtn');
  const modalDesc = $('#mobileModalDesc');
  const modalHint = $('#mobileModalHint');
  const apkDownloadBtn = $('#apkDownloadBtn');

  let currentData = null;
  let activeMode = 'wifi';

  function renderMode(mode) {
    activeMode = mode;
    if (!currentData) return;

    if (tabWifi) tabWifi.classList.toggle('active', mode === 'wifi');
    if (tabTs) tabTs.classList.toggle('active', mode === 'tailscale');

    if (mode === 'tailscale') {
      const url = currentData.tailscale_url || currentData.connect_url;
      urlInput.value = url;
      qrContainer.innerHTML = currentData.tailscale_qr_svg || currentData.qr_svg || '';
      if (modalDesc) modalDesc.textContent = 'Ative o Tailscale no seu celular (4G/5G ou Wi-Fi externo) e acesse:';
      if (modalHint) modalHint.innerHTML = '🌐 <b>Tailscale Ativo:</b> Funciona de qualquer lugar do mundo no seu PC (' + (currentData.tailscale_ip || '') + ').';
      if (apkDownloadBtn && currentData.tailscale_apk_url) apkDownloadBtn.href = currentData.tailscale_apk_url;
    } else {
      urlInput.value = currentData.connect_url;
      qrContainer.innerHTML = currentData.qr_svg || '';
      if (modalDesc) modalDesc.textContent = 'Conecte o seu celular na mesma rede Wi-Fi e escaneie o QR Code abaixo:';
      if (modalHint) modalHint.innerHTML = '🏠 <b>Wi-Fi Local:</b> Acesso direto na mesma rede local (' + (currentData.local_ip || '') + ').';
      if (apkDownloadBtn && currentData.apk_url) apkDownloadBtn.href = currentData.apk_url;
    }
  }

  async function open() {
    if (!modal) return;
    modal.classList.remove('hidden');
    qrContainer.innerHTML = '<div style="color:var(--faint);font-size:13px;display:flex;align-items:center;height:100%;">Carregando QR Code...</div>';
    try {
      currentData = await api.get('/api/connect-mobile');
      qrContainer.style.display = '';
      if (currentData.reachable === false) {
        if (tabTs) tabTs.style.display = 'none';
        if (apkBox) apkBox.style.display = 'none';
        urlInput.value = '';
        qrContainer.style.display = 'none';
        if (modalDesc) modalDesc.textContent = currentData.hint;
        currentData = null;
        return;
      }
      if (tabTs) tabTs.style.display = currentData.tailscale_ip ? 'inline-block' : 'none';
      renderMode(activeMode);
      if (apkBox) {
        apkBox.style.display = currentData.apk_available ? 'block' : 'none';
      }
    } catch (e) {
      qrContainer.innerHTML = '<div style="color:var(--danger);font-size:12px;">Falha ao carregar dados de rede.</div>';
    }
  }

  function close() {
    if (modal) modal.classList.add('hidden');
  }

  function init() {
    const btn = $('#mobileConnectBtn');
    if (btn) btn.onclick = open;
    if (closeBtn) closeBtn.onclick = close;
    if (tabWifi) tabWifi.onclick = () => renderMode('wifi');
    if (tabTs) tabTs.onclick = () => renderMode('tailscale');
    if (modal) {
      modal.onclick = (e) => {
        if (e.target === modal) close();
      };
    }
    if (copyBtn) {
      copyBtn.onclick = () => {
        if (urlInput.value) {
          navigator.clipboard.writeText(urlInput.value);
          toast('Link de conexão copiado!', 'ok');
        }
      };
    }
  }

  return { init, open, close };
})();

// ───────────────────────── sinais do backend ─────────────────────────
// Wake word e ações que só executam depois de o usuário tocar em Confirmar.
const Signals = (() => {
  let lastWake = 0;
  function card(c) {
    const el = document.createElement('div');
    el.className = 'toast warn'; el.dataset.confirm = c.id;
    el.innerHTML = `<b>Confirmar ação?</b><pre style="white-space:pre-wrap;max-height:220px;overflow:auto;margin:8px 0;font-size:12px">${esc(c.summary)}</pre>
      <div class="row" style="gap:8px"><button class="btn accent" data-ok="1">Confirmar</button><button class="btn" data-ok="">Cancelar</button></div>`;
    $$('button', el).forEach((b) => b.addEventListener('click', async () => {
      $$('button', el).forEach((x) => { x.disabled = true; });
      await act(api.post('/api/confirmations', { id: c.id, approve: !!b.dataset.ok }));
      el.remove();
    }));
    $('#toasts').appendChild(el);
    fx('msg');
  }
  function pilotBar(p) {
    let el = $('#pilotBar');
    if (!p?.active) { el?.remove(); return; }
    if (!el) {
      el = document.createElement('div');
      el.id = 'pilotBar'; el.className = 'toast warn';
      el.innerHTML = '<b>Piloto em uso</b><div class="m" style="margin:6px 0"></div><button class="btn sm danger">Parar</button>';
      $('button', el).addEventListener('click', () => act(api.post('/api/pilot/stop')));
      $('#toasts').appendChild(el);
    }
    $('.m', el).textContent = p.last || 'Começando…';
  }
  async function poll() {
    try {
      const s = await api.get('/api/signals');
      const ids = new Set(s.confirmations.map((c) => String(c.id)));
      $$('#toasts [data-confirm]').forEach((el) => { if (!ids.has(el.dataset.confirm)) el.remove(); });
      s.confirmations.filter((c) => !$(`#toasts [data-confirm="${c.id}"]`)).forEach(card);
      pilotBar(s.pilot);
      if (s.wake && s.wake !== lastWake) { lastWake = s.wake; if (!Voice.isLive()) Voice.connect(); }
    } catch { /* API fora do ar: a tela principal já avisa */ }
    setTimeout(poll, 2500);
  }
  return { start: poll };
})();

// ───────────────────────── inicialização ─────────────────────────
async function boot() {
  if (IS_ELECTRON) {
    document.body.classList.add('electron');
    const W = { pin: 'pin', min: 'min', max: 'max', close: 'x' };
    $$('[data-win]').forEach((b) => {
      b.innerHTML = icon(W[b.dataset.win]);
      b.addEventListener('click', () => {
        if (!window.jarvis) return;
        const a = b.dataset.win;
        if (a === 'pin') { b.classList.toggle('on'); window.jarvis.alwaysOnTop(b.classList.contains('on')); }
        else window.jarvis[{ min: 'minimize', max: 'maximize', close: 'close' }[a]]();
      });
    });
  }
  $('#paletteBtn').innerHTML = icon('command');
  const bar = $('#bootBar'), line = $('#bootLine');
  const step = (p, t) => { bar.style.width = p + '%'; line.textContent = t; };
  step(15, 'Conectando ao núcleo');
  for (let i = 0; i < 60 && !state.cfg; i++) {
    try { const c = await api.get('/api/config'); state.cfg = c.settings; state.meta = c.meta; }
    catch (e) {
      if (e && e.status === 403 && !IS_ELECTRON) {
        const entered = window.prompt('Informe o token de acesso do painel (.dashboard_token):', '');
        if (entered && entered.trim()) {
          store.set('token', entered.trim());
          continue;
        }
        line.textContent = 'Acesso negado (403). Token válido necessário.';
        return;
      }
      step(15, 'Aguardando a API do Jarvis iniciar…');
      await sleep(750);
    }
  }
  if (!state.cfg) { line.textContent = 'A API não respondeu. Rode run_jarvis.bat e recarregue (Ctrl+R).'; return; }
  applyUI(state.cfg.ui);
  $('#brandName').textContent = state.cfg.assistant.name;
  step(60, 'Calibrando a interface');
  buildRail(); Palette.init(); MobileConnect.init(); Particles.start(); Perf.start(); Signals.start();
  tickClock(); setInterval(tickClock, 15000);
  $('#voicePill').addEventListener('click', () => Voice.connect());
  $('#devicePill')?.addEventListener('click', () => DeviceManager.cycle());
  DeviceManager.updateUI();
  $('#paletteBtn').addEventListener('click', () => Palette.open());
  window.jarvis?.onRegionResult?.((data) => {
    const outBox = $('#visOut');
    if (outBox && data) {
      const txt = data.text || data.error || '';
      outBox.innerHTML = data.mode === 'ocr'
        ? `<pre class="code">${esc(txt)}</pre>`
        : `<div class="msg agent" style="max-width:100%">${md(txt)}</div>`;
    }
  });

  // ── Integrações Mobile Especiais ──
  // 1. Câmera Multimodal (Visão do Jarvis)
  const cameraBtn = $('#cameraBtn');
  const cameraInput = $('#cameraInput');
  if (cameraBtn && cameraInput) {
    cameraBtn.addEventListener('click', () => cameraInput.click());
    cameraInput.addEventListener('change', async (e) => {
      const file = e.target.files?.[0];
      if (!file) return;
      toast('Analisando foto com Gemini Vision...', 'ok', 5000);
      try { window.JarvisNative?.vibrate('listening'); } catch {}
      const reader = new FileReader();
      reader.onload = async () => {
        try {
          const res = await api.post('/api/ai/camera', {
            image: reader.result,
            query: 'Você é o JARVIS. O usuário acabou de apontar a câmera do celular para isto e quer saber o que você vê. Analise com detalhes e precisão em português.'
          });
          const ans = res.result;
          toast('Análise visual concluída!', 'ok');
          try { window.JarvisNative?.vibrate('success'); } catch {}
          go('chat');
          Chat.append('user', '[Foto da Câmera Enviada]');
          Chat.append('agent', ans);
          if (Voice.isLive()) {
            Voice.sendText('Resuma brevemente para o usuário o que você viu nesta foto: ' + ans.slice(0, 260));
          }
        } catch (err) {
          toast('Falha ao analisar imagem: ' + err.message, 'err');
        }
      };
      reader.readAsDataURL(file);
      cameraInput.value = '';
    });
  }

  // 2. Modo Carro / Direção HUD
  const carBtn = $('#carModeBtn');
  if (carBtn) {
    carBtn.addEventListener('click', () => {
      document.body.classList.toggle('car-mode');
      const isCar = document.body.classList.contains('car-mode');
      toast(isCar ? 'Modo Carro ativado.' : 'Modo Carro desativado.');
      try {
        window.JarvisNative?.vibrate('success');
        window.JarvisNative?.setKeepScreenOn(isCar);
      } catch {}
      if (isCar) go('core');
    });
  }

  // 3. Navegação por Gestos (Swipe Touch entre Abas)
  let touchStartX = 0, touchStartY = 0;
  const stageEl = $('#stage');
  if (stageEl) {
    stageEl.addEventListener('touchstart', (e) => {
      touchStartX = e.changedTouches[0].screenX;
      touchStartY = e.changedTouches[0].screenY;
    }, { passive: true });
    stageEl.addEventListener('touchend', (e) => {
      const dx = e.changedTouches[0].screenX - touchStartX;
      const dy = e.changedTouches[0].screenY - touchStartY;
      if (Math.abs(dx) > 70 && Math.abs(dx) > Math.abs(dy) * 1.5) {
        const ids = PANELS.map(p => p.id);
        const idx = ids.indexOf(state.panel || 'core');
        if (dx < 0 && idx < ids.length - 1) {
          go(ids[idx + 1]);
          try { window.JarvisNative?.vibrate('listening'); } catch {}
        } else if (dx > 0 && idx > 0) {
          go(ids[idx - 1]);
          try { window.JarvisNative?.vibrate('listening'); } catch {}
        }
      }
    }, { passive: true });
  }
  addEventListener('keydown', (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); Palette.open(); }
    if ((e.ctrlKey || e.metaKey) && e.code === 'Space') { e.preventDefault(); Voice.connect(); }
    if (e.key === 'Escape') Palette.close();
  });
  step(100, 'Pronto');
  await sleep(state.cfg.ui.boot_animation && state.cfg.ui.animations !== false ? 500 : 0);
  $('#boot').classList.add('done');
  go(state.cfg.ui.start_panel || 'core');
  if (state.cfg.system?.auto_connect_voice) setTimeout(() => Voice.connect(), 600);
  addEventListener('beforeunload', () => { Voice.disconnect(true); });
}
boot();
