/* ═══════════════════════════════════════════════════════════════════════════
   J.A.R.V.I.S  —  app.js  —  Main Frontend Logic
   ═══════════════════════════════════════════════════════════════════════════ */

const API = window.jarvis && window.jarvis.getApiUrl ? window.jarvis.getApiUrl() : 'http://127.0.0.1:8002';

// Guardar funções originais do console para evitar loop
const originalLog = console.log;
const originalWarn = console.warn;
const originalError = console.error;

// ─── Utility: Log to Server ────────────────────────────────────────────────
async function logToServer(level, message, details = null) {
  if (message && message.includes('/api/logs/frontend')) return;
  try {
    const body = { level, message, details };
    await fetch(API + '/api/logs/frontend', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body)
    });
  } catch (e) {
    originalError("[logToServer] Falha ao enviar log ao servidor:", e);
  }
}

// Interceptadores do console do navegador
console.log = function(...args) {
  originalLog.apply(console, args);
  const msg = args.map(a => typeof a === 'object' ? JSON.stringify(a) : String(a)).join(' ');
  logToServer('INFO', msg);
};

console.warn = function(...args) {
  originalWarn.apply(console, args);
  const msg = args.map(a => typeof a === 'object' ? JSON.stringify(a) : String(a)).join(' ');
  logToServer('WARN', msg);
};

console.error = function(...args) {
  originalError.apply(console, args);
  const msg = args.map(a => typeof a === 'object' ? JSON.stringify(a) : String(a)).join(' ');
  logToServer('ERROR', msg);
};

// Captura de exceções globais Javascript
window.onerror = function (message, source, lineno, colno, error) {
  const details = { source, lineno, colno, stack: error?.stack };
  logToServer('ERROR', `JS Exception: ${message}`, details);
  return false;
};

window.onunhandledrejection = function (event) {
  const details = { reason: String(event.reason) };
  if (event.reason instanceof Error) {
    details.stack = event.reason.stack;
  }
  logToServer('ERROR', `Promise Rejection: ${event.reason}`, details);
};

// ─── Utility: API fetch ────────────────────────────────────────────────────
async function api(method, path, body) {
  try {
    const opts = { method, headers: { 'Content-Type': 'application/json' } };
    if (body) opts.body = JSON.stringify(body);
    const r = await fetch(API + path, opts);
    if (!r.ok) {
      const errText = await r.text();
      logToServer('ERROR', `API ${method} ${path} failed with status ${r.status}`, { statusText: r.statusText, response: errText });
      return null;
    }
    return await r.json();
  } catch (err) {
    logToServer('ERROR', `Network error calling ${method} ${path}`, { error: err.message });
    return null;
  }
}
const apiGet    = (path)       => api('GET',    path);
const apiPost   = (path, body) => api('POST',   path, body);
const apiDelete = (path)       => api('DELETE', path);

// ─── Toast ─────────────────────────────────────────────────────────────────
function toast(msg, type = 'info', label = null) {
  const c = document.getElementById('toast-container');
  const el = document.createElement('div');
  el.className = `toast toast-${type}`;
  const typeLabel = label || (type === 'success' ? 'CONFIRMED' : type === 'error' ? 'ALERT' : type === 'warn' ? 'WARNING' : 'STATUS');
  el.innerHTML = `<div class="toast-label">${typeLabel}</div><div class="toast-msg">${msg}</div>`;
  c.appendChild(el);
  setTimeout(() => { el.style.opacity = '0'; el.style.transform = 'translateX(20px)'; el.style.transition = '0.3s'; setTimeout(() => el.remove(), 300); }, 3500);
}

// ═══════════════════════════════════════════════════════════════════════════
// VOICE MANAGER — LiveKit WebRTC direct connection
// ═══════════════════════════════════════════════════════════════════════════
const Voice = (() => {
  // livekit-client UMD exposes window.LivekitClient
  const LK = window.LivekitClient;

  let room = null;
  let state = 'idle'; // idle | connecting | connected | error
  let micEnabled = true;
  const audioElements = [];

  function setVoiceState(s, label) {
    state = s;
    const ws = document.getElementById('voiceWave');
    const st = document.getElementById('voiceStatus');
    const btn = document.getElementById('voiceConnectBtn');
    if (ws) {
      ws.className = 'voice-indicator ' +
        (s === 'connected' ? 'active' : s === 'connecting' ? 'pending' : s === 'error' ? 'error' : 'idle');
    }
    if (st) st.textContent = label || s.toUpperCase();
    if (btn) {
      if (s === 'connected') {
        btn.textContent = '⏹ DISCONNECT';
        btn.className = 'btn btn-sm btn-danger';
      } else if (s === 'connecting') {
        btn.textContent = '⏳ CONNECTING...';
        btn.className = 'btn btn-sm';
        btn.disabled = true;
      } else {
        btn.textContent = '🎙 CONNECT VOICE';
        btn.className = 'btn btn-sm btn-accent';
        btn.disabled = false;
      }
    }
    // status bar agent indicator
    const dot = document.getElementById('sbAgentDot');
    const lbl = document.getElementById('sbAgent');
    if (dot) dot.className = 'sb-dot' + (s === 'connected' ? '' : s === 'connecting' ? ' warning' : ' danger');
    if (lbl) lbl.textContent = s === 'connected' ? 'VOICE ACTIVE' : s === 'connecting' ? 'CONNECTING...' : 'AGENT OFFLINE';
  }

  function setAgentSpeaking(speaking) {
    const ws = document.getElementById('voiceWave');
    if (!ws) return;
    if (speaking) ws.className = 'voice-indicator agent-speaking';
    else if (state === 'connected') ws.className = 'voice-indicator active';
  }

  function cleanupAudio() {
    audioElements.forEach(el => { try { el.pause(); el.remove(); } catch {} });
    audioElements.length = 0;
  }

  async function connect() {
    if (!LK) { toast('LiveKit SDK não carregado', 'error'); return; }
    if (state === 'connected') { await disconnect(); return; }

    setVoiceState('connecting', 'ESTABLISHING UPLINK...');
    playNotify();

    console.log('[VOICE] Solicitando token ao servidor...');
    const creds = await apiGet('/api/livekit/token');
    console.log('[VOICE] Resposta do token:', creds);
    if (!creds || creds.error) {
      setVoiceState('error', 'TOKEN ERROR — CHECK .ENV');
      toast(creds?.error || 'Erro ao obter token LiveKit', 'error');
      console.error('[VOICE] Falha no token:', creds);
      setTimeout(() => setVoiceState('idle', 'IDLE — AWAITING INPUT'), 3000);
      return;
    }

    try {
      console.log('[VOICE] Conectando à sala:', creds.room, '→', creds.url);
      room = new LK.Room({
        adaptiveStream: true,
        dynacast: true,
        audioCaptureDefaults: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });

      // Agent joined → Jarvis is ready
      room.on(LK.RoomEvent.ParticipantConnected, (participant) => {
        if (!participant.isLocal) {
          setVoiceState('connected', 'JARVIS ONLINE — LISTENING');
          toast('J.A.R.V.I.S conectado — pode falar!', 'success', 'VOICE LINK');
          playNotify();
        }
      });

      // Agent left
      room.on(LK.RoomEvent.ParticipantDisconnected, (participant) => {
        if (!participant.isLocal) {
          setVoiceState('connected', 'AWAITING AGENT...');
          toast('Agente desconectou — aguardando reconexão', 'warn');
        }
      });

      // Receive agent audio
      room.on(LK.RoomEvent.TrackSubscribed, (track, _pub, participant) => {
        if (track.kind === LK.Track.Kind.Audio && !participant.isLocal) {
          const audioEl = track.attach();
          audioEl.volume = 1.0;
          document.body.appendChild(audioEl);
          audioElements.push(audioEl);
          setAgentSpeaking(true);
        }
      });

      room.on(LK.RoomEvent.TrackUnsubscribed, (track) => {
        if (track.kind === LK.Track.Kind.Audio) {
          track.detach();
          setAgentSpeaking(false);
        }
      });

      // Speaking detection — local mic
      room.on(LK.RoomEvent.LocalTrackPublished, (pub) => {
        if (pub.kind === LK.Track.Kind.Audio) {
          const ws = document.getElementById('voiceWave');
          if (ws) ws.className = 'voice-indicator active';
        }
      });

      // Connection issues
      room.on(LK.RoomEvent.Disconnected, () => {
        cleanupAudio();
        setVoiceState('idle', 'DISCONNECTED');
        room = null;
      });

      room.on(LK.RoomEvent.Reconnecting, () => setVoiceState('connecting', 'RECONNECTING...'));
      room.on(LK.RoomEvent.Reconnected, () => setVoiceState('connected', 'JARVIS ONLINE — LISTENING'));

      await room.connect(creds.url, creds.token);
      console.log('[VOICE] Sala conectada. Participantes remotos:', room.remoteParticipants.size);
      await room.localParticipant.setMicrophoneEnabled(true);
      console.log('[VOICE] Microfone habilitado.');
      micEnabled = true;
      updateMicBtn();

      setVoiceState('connecting', 'WAITING FOR AGENT...');
      // If agent already in room
      if (room.remoteParticipants.size > 0) {
        setVoiceState('connected', 'JARVIS ONLINE — LISTENING');
        toast('J.A.R.V.I.S conectado!', 'success', 'VOICE LINK');
      }

    } catch (err) {
      console.error('[VOICE] Erro na conexão:', err);
      setVoiceState('error', 'CONNECTION FAILED');
      toast('Falha na conexão de voz: ' + err.message, 'error');
      setTimeout(() => setVoiceState('idle', 'IDLE — AWAITING INPUT'), 3000);
      room = null;
    }
  }

  async function disconnect() {
    if (room) {
      await room.disconnect();
      cleanupAudio();
      room = null;
    }
    setVoiceState('idle', 'IDLE — AWAITING INPUT');
    toast('Voz desconectada', 'info');
  }

  async function toggleMicVoice() {
    if (!room) return;
    micEnabled = !micEnabled;
    await room.localParticipant.setMicrophoneEnabled(micEnabled);
    updateMicBtn();
    toast(micEnabled ? 'Microfone ativado' : 'Microfone mutado', micEnabled ? 'success' : 'warn');
  }

  function updateMicBtn() {
    const btn = document.getElementById('voiceMicBtn');
    if (btn) {
      btn.textContent = micEnabled ? '🎙 MIC ON' : '🔇 MIC OFF';
      btn.className = micEnabled ? 'btn btn-sm btn-accent' : 'btn btn-sm btn-danger';
    }
  }

  return { connect, disconnect, toggleMicVoice, getState: () => state };
})();


// ─── Audio (Web Audio API synth) ───────────────────────────────────────────
const AudioCtx = window.AudioContext || window.webkitAudioContext;
let audioCtx = null;
function ensureAudio() { if (!audioCtx) audioCtx = new AudioCtx(); }

function playTone(freq = 880, dur = 0.08, type = 'sine', vol = 0.2) {
  try {
    ensureAudio();
    const osc = audioCtx.createOscillator();
    const gain = audioCtx.createGain();
    osc.connect(gain); gain.connect(audioCtx.destination);
    osc.type = type; osc.frequency.value = freq;
    gain.gain.setValueAtTime(vol, audioCtx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.001, audioCtx.currentTime + dur);
    osc.start(); osc.stop(audioCtx.currentTime + dur);
  } catch {}
}

function playBootSound() {
  const notes = [220, 330, 440, 660, 880, 1100];
  notes.forEach((f, i) => setTimeout(() => playTone(f, 0.12, 'sine', 0.15), i * 120));
}
function playClick()  { playTone(660, 0.05, 'square', 0.1); }
function playAlert()  { [880, 660, 880].forEach((f,i) => setTimeout(() => playTone(f, 0.1, 'sawtooth', 0.12), i * 120)); }
function playNotify() { [440, 660].forEach((f,i) => setTimeout(() => playTone(f, 0.08, 'sine', 0.12), i * 100)); }

// ─── Boot Sequence ─────────────────────────────────────────────────────────
async function runBoot() {
  const steps = document.querySelectorAll('#bootList li');
  const fill  = document.getElementById('bootProgressFill');

  // Small delay before starting
  await delay(400);
  playBootSound();

  for (let i = 0; i < steps.length; i++) {
    steps[i].classList.add('pending');
    fill.style.width = `${((i + 0.5) / steps.length) * 100}%`;
    await delay(280 + Math.random() * 120);
    steps[i].classList.remove('pending');
    steps[i].classList.add('done');
    fill.style.width = `${((i + 1) / steps.length) * 100}%`;
  }
  await delay(350);

  // Fade out boot screen
  const boot = document.getElementById('boot-screen');
  boot.style.transition = 'opacity 0.6s ease';
  boot.style.opacity = '0';
  document.getElementById('app').style.display = 'flex';
  setTimeout(() => boot.remove(), 650);

  // Start app
  initApp();
}

function delay(ms) { return new Promise(r => setTimeout(r, ms)); }

// ─── Navigation ────────────────────────────────────────────────────────────
let currentPanel = 'overview';
const panelLoaders = {};

function navigate(panel) {
  if (panel === currentPanel) return;
  playClick();
  document.querySelectorAll('.nav-btn').forEach(b => b.classList.toggle('active', b.dataset.panel === panel));
  document.querySelectorAll('.panel').forEach(p => p.classList.toggle('active', p.id === `panel-${panel}`));
  currentPanel = panel;
  if (panelLoaders[panel]) panelLoaders[panel]();
}

// ─── Status Bar Clock ──────────────────────────────────────────────────────
function startClock() {
  const el = document.getElementById('sbTime');
  setInterval(() => {
    const n = new Date();
    el.textContent = n.toLocaleTimeString('pt-BR', { hour12: false });
  }, 1000);
}

// ─── Adaptive Poller ──────────────────────────────────────────────────────
// Polls at `activeMs` when `panelId` is the current panel, `idleMs` otherwise.
// Avoids wasting CPU on panels the user isn't looking at.
function adaptivePoll(fn, panelId, activeMs, idleMs) {
  let timer = null;
  function schedule() {
    const ms = (currentPanel === panelId) ? activeMs : idleMs;
    timer = setTimeout(async () => { try { await fn(); } catch {} schedule(); }, ms);
  }
  schedule();
  return () => clearTimeout(timer); // returns cancel fn
}

// ─── API health poll ───────────────────────────────────────────────────────
async function pollApiStatus() {
  const dot = document.getElementById('sbApiDot');
  const lbl = document.getElementById('sbApi');
  const data = await apiGet('/api/health');
  if (data) {
    dot.className = 'sb-dot';
    lbl.textContent = 'API ONLINE';
  } else {
    dot.className = 'sb-dot danger';
    lbl.textContent = 'API OFFLINE';
  }
}

// ─── Console Agent status poll ────────────────────────────────────────────
async function loadAgentStatus() {
  const d = await apiGet('/api/agent/status');
  if (!d) return;

  const status = d.status || 'offline';

  // Status bar
  const dot = document.getElementById('sbAgentDot');
  const lbl = document.getElementById('sbAgent');
  const clsMap = { offline: 'danger', listening: '', thinking: 'warning', speaking: '' };
  const lblMap = { offline: 'AGENT OFFLINE', listening: 'LISTENING...', thinking: 'THINKING...', speaking: 'SPEAKING' };
  if (dot) dot.className = 'sb-dot' + (clsMap[status] ? ' ' + clsMap[status] : '');
  if (lbl) lbl.textContent = lblMap[status] || 'AGENT OFFLINE';

  // Voice indicator animation
  const wave = document.getElementById('voiceWave');
  if (wave) {
    wave.className = 'voice-indicator ' +
      (status === 'listening' ? 'active' :
       status === 'thinking'  ? 'pending' :
       status === 'speaking'  ? 'agent-speaking' :
       'idle');
  }

  // Console status label
  const statusEl = document.getElementById('consoleStatus');
  if (statusEl) {
    const colorMap = { offline: '#ef4444', listening: 'var(--arc-blue)', thinking: 'var(--arc-gold)', speaking: 'var(--arc-green, #22c55e)' };
    const iconMap  = { offline: '◉ OFFLINE', listening: '◉ LISTENING...', thinking: '◈ THINKING...', speaking: '▶ SPEAKING' };
    statusEl.innerHTML = `<span style="color:${colorMap[status] || '#fff'}">${iconMap[status] || '◉ OFFLINE'}</span>`;
  }

  // Transcript
  const transcriptEl = document.getElementById('consoleTranscript');
  if (transcriptEl && d.transcript && d.transcript.length > 0) {
    const atBottom = transcriptEl.scrollHeight - transcriptEl.scrollTop <= transcriptEl.clientHeight + 20;
    const recent = d.transcript.slice(-8);
    transcriptEl.innerHTML = recent.map(item => {
      const isUser = item.role === 'user';
      const text = item.text.replace(/</g, '&lt;').replace(/>/g, '&gt;');
      return `<div class="console-msg ${isUser ? 'console-user' : 'console-agent'}">
        <span class="console-role">${isUser ? '👤' : '🤖'}</span>
        <span class="console-text">${text}</span>
        <span class="console-ts">${item.ts}</span>
      </div>`;
    }).join('');
    if (atBottom) transcriptEl.scrollTop = transcriptEl.scrollHeight;
  }
}

// ─── Window Controls ───────────────────────────────────────────────────────
let pinned = false;
function bindTitleBar() {
  document.getElementById('btnMin').onclick   = () => { playClick(); window.jarvis.minimize(); };
  document.getElementById('btnMax').onclick   = () => { playClick(); window.jarvis.maximize(); };
  document.getElementById('btnClose').onclick = () => { playClick(); window.jarvis.close(); };
  document.getElementById('btnPin').onclick   = () => {
    playClick();
    pinned = !pinned;
    window.jarvis.alwaysOnTop(pinned);
    document.getElementById('btnPin').style.color = pinned ? 'var(--arc-blue)' : '';
  };
}

// ─── Init App ──────────────────────────────────────────────────────────────
function initApp() {
  bindTitleBar();
  startClock();
  pollApiStatus();
  setInterval(pollApiStatus, 15000);

  // Console agent status — poll every 2s when overview visible, 8s otherwise
  loadAgentStatus();
  adaptivePoll(loadAgentStatus, 'overview', 2000, 8000);

  // Bind sidebar nav
  document.querySelectorAll('.nav-btn[data-panel]').forEach(btn => {
    btn.addEventListener('click', () => navigate(btn.dataset.panel));
  });

  // Load all panels
  renderOverview();
  renderSystem();
  renderSpotify();
  renderTrading();
  renderBrowser();
  renderComms();
  renderAI();
  renderTerminal();
  renderMemory();
  renderAgenda();

  // Kick off data loads with adaptive polling
  loadOverview();
  _startOverviewPoll();
  loadSystem();

  // Inicialização automática do agente de voz (LiveKit) quando a API estiver online
  async function connectVoiceWhenReady() {
    console.log('[VOICE] Aguardando API ficar online para conexão automática...');
    // Aceleramos o polling para cada 500ms (timeout total mantido em 60s -> 120 iterações)
    for (let i = 0; i < 120; i++) {
      const health = await apiGet('/api/health');
      if (health) {
        console.log('[VOICE] API online! Iniciando conexão de voz...');
        try {
          await Voice.connect();
        } catch (err) {
          console.error('[VOICE] Falha ao conectar automaticamente:', err);
        }
        return;
      }
      await delay(500);
    }
    console.warn('[VOICE] API não respondeu após 60s. Conexão automática de voz cancelada.');
  }
  connectVoiceWhenReady();
}

// ═══════════════════════════════════════════════════════════════════════════
// PANEL 1 — OVERVIEW (HUD)
// ═══════════════════════════════════════════════════════════════════════════
function renderOverview() {
  document.getElementById('panel-overview').innerHTML = `
    <div class="panel-header">
      <div class="panel-title">OVERVIEW</div>
      <div class="panel-subtitle">STARK INDUSTRIES · JARVIS HUD</div>
    </div>
    <div class="grid-2" style="flex:1;min-height:0;">
      <div class="flex flex-col gap-16">
        <!-- Clock -->
        <div class="card" style="text-align:center;padding:24px 16px;">
          <div class="card-title">TEMPORAL SYNC</div>
          <div class="hud-clock" id="ovClock">--:--:--</div>
          <div class="hud-date" id="ovDate">--- --, ----</div>
        </div>
        <!-- Voice status -->
        <div class="card">
          <div class="card-title">CONSOLE AGENT</div>
          <div class="flex items-center gap-12" style="margin-bottom:10px;">
            <div class="voice-indicator idle" id="voiceWave">
              <div class="voice-bar"></div><div class="voice-bar"></div>
              <div class="voice-bar"></div><div class="voice-bar"></div>
              <div class="voice-bar"></div>
            </div>
            <div style="flex:1;">
              <div style="font-family:var(--font-hud);font-size:11px;letter-spacing:2px;" id="consoleStatus">OFFLINE</div>
              <div class="text-muted font-mono mt-8" style="font-size:9px;">Console Mode · Local Audio</div>
            </div>
          </div>
          <!-- Controles Rápidos de Voz -->
          <div class="flex gap-8" style="margin-bottom:12px; margin-top:4px;">
            <button class="btn btn-sm btn-accent" id="voiceConnectBtn" onclick="Voice.connect()">🎙 CONNECT VOICE</button>
            <button class="btn btn-sm btn-accent" id="voiceMicBtn" onclick="Voice.toggleMicVoice()">🎙 MIC ON</button>
          </div>
          <div id="consoleTranscript" class="console-transcript"></div>
        </div>
        <!-- Weather -->
        <div class="card">
          <div class="card-title">ATMOSPHERIC DATA</div>
          <div id="ovWeather" class="font-mono text-muted" style="font-size:12px;">Carregando...</div>
        </div>
      </div>
      <div class="flex flex-col gap-16">
        <!-- System quick stats -->
        <div class="card">
          <div class="card-title">SYSTEM VITALS</div>
          <div class="grid-3">
            <div class="stat-block">
              <div class="stat-value" id="ovCpu">--%</div>
              <div class="stat-label">CPU</div>
            </div>
            <div class="stat-block">
              <div class="stat-value" id="ovRam">--%</div>
              <div class="stat-label">RAM</div>
            </div>
            <div class="stat-block">
              <div class="stat-value" id="ovBat">--%</div>
              <div class="stat-label">BATTERY</div>
            </div>
          </div>
        </div>
        <!-- Trading quick status -->
        <div class="card">
          <div class="card-title">TRADING INTEL</div>
          <div id="ovTrading" class="font-mono text-muted" style="font-size:12px;">Carregando...</div>
        </div>
        <!-- Briefing -->
        <div class="card" style="flex:1;">
          <div class="card-title">MORNING BRIEFING</div>
          <div id="ovBriefing" style="font-size:12px;line-height:1.6;color:var(--text-muted);overflow-y:auto;max-height:180px;">Clique em LOAD para carregar o briefing.</div>
          <div class="mt-8">
            <button class="btn btn-sm" onclick="loadBriefing()">▶ LOAD BRIEFING</button>
          </div>
        </div>
      </div>
    </div>
  `;
  // Clock updater — shared with startClock, reuse same 1s tick via delegation
  setInterval(() => {
    const n = new Date();
    const cl = document.getElementById('ovClock');
    const dt = document.getElementById('ovDate');
    if (cl) cl.textContent = n.toLocaleTimeString('pt-BR', { hour12: false });
    if (dt) dt.textContent = n.toLocaleDateString('pt-BR', { weekday: 'long', year: 'numeric', month: 'long', day: 'numeric' });
  }, 1000);
}
// Overview: 30s when visible, 60s in background (otimizado para menor uso de CPU)
function _startOverviewPoll() { adaptivePoll(loadOverview, 'overview', 30000, 60000); }

async function loadOverview() {
  const sys = await apiGet('/api/system');
  if (sys) {
    const cpuEl = document.getElementById('ovCpu');
    const ramEl = document.getElementById('ovRam');
    const batEl = document.getElementById('ovBat');
    if (cpuEl) cpuEl.textContent = sys.cpu_pct + '%';
    if (ramEl) ramEl.textContent = sys.ram_pct + '%';
    if (batEl) batEl.textContent = (sys.battery_pct ?? '--') + '%';
    const sb = document.getElementById('sbBattery');
    if (sb) sb.textContent = '⚡ ' + (sys.battery_pct ?? '--') + '%';
  }
  const trading = await apiGet('/api/trading/status');
  const ovT = document.getElementById('ovTrading');
  if (ovT && trading) {
    if (trading.error) { ovT.textContent = 'Analise-Quant offline'; }
    else {
      ovT.innerHTML = `<span class="text-arc">${trading.active_positions ?? 0}</span> posições ativas · <span class="text-gold">${trading.last_signal ?? 'N/A'}</span>`;
    }
  }
}

async function loadBriefing() {
  const el = document.getElementById('ovBriefing');
  if (!el) return;
  el.textContent = 'Gerando briefing...';
  const d = await apiGet('/api/briefing');
  el.textContent = d?.briefing ?? 'Não foi possível obter o briefing.';
}
// loadOverview interval is managed by adaptivePoll — started in initApp

// ═══════════════════════════════════════════════════════════════════════════
// PANEL 2 — SYSTEM
// ═══════════════════════════════════════════════════════════════════════════
const APPS = [
  { name: 'Chrome',    icon: 'M12 2a10 10 0 100 20A10 10 0 0012 2zm0 4a6 6 0 110 12A6 6 0 0112 6z', app: 'chrome' },
  { name: 'Spotify',   icon: 'M12 2C6.477 2 2 6.477 2 12s4.477 10 10 10 10-4.477 10-10S17.523 2 12 2zm4.5 14.5c-2.5-1.5-5.5-1.8-9-.9-.3.1-.5-.1-.6-.4-.1-.3.1-.5.4-.6 3.9-1 7.3-.6 10 1.1.3.2.4.5.2.8-.1.3-.4.4-.7.2-.2.1-.2.1-.3 0zm1.2-2.7c-2.9-1.8-7.3-2.3-10.7-1.3-.4.1-.8-.1-.9-.5-.1-.4.1-.8.5-.9 3.9-1.2 8.7-.6 12 1.5.3.2.4.6.2.9-.2.3-.6.4-.9.2-.2.1-.2.1 0 .1zm.1-2.8c-3.4-2-9-2.2-12.2-1.2-.5.1-1-.2-1.1-.7-.1-.5.2-1 .7-1.1 3.7-1.1 9.8-0.9 13.7 1.4.5.3.6.9.3 1.3-.3.4-.9.5-1.3.3-.1 0-.1 0 0 0z',    app: 'spotify' },
  { name: 'Discord',   icon: 'M20.317 4.492c-1.53-.69-3.17-1.2-4.885-1.49a.075.075 0 0 0-.079.036c-.21.369-.444.85-.608 1.23a18.566 18.566 0 0 0-5.487 0 12.36 12.36 0 0 0-.617-1.23A.077.077 0 0 0 8.562 3c-1.714.29-3.354.8-4.885 1.491a.07.07 0 0 0-.032.027C.533 9.093-.32 13.555.099 17.961a.08.08 0 0 0 .031.055 20.03 20.03 0 0 0 5.993 2.98.078.078 0 0 0 .084-.026c.462-.62.874-1.275 1.226-1.963.021-.04.001-.088-.041-.104a13.201 13.201 0 0 1-1.872-.878.075.075 0 0 1-.008-.125c.126-.093.252-.19.372-.287a.075.075 0 0 1 .078-.01c3.927 1.764 8.18 1.764 12.061 0a.075.075 0 0 1 .079.009c.12.098.245.195.372.288a.075.075 0 0 1-.006.125c-.598.344-1.22.635-1.873.877a.075.075 0 0 0-.041.105c.36.687.772 1.341 1.225 1.962a.077.077 0 0 0 .084.028 19.963 19.963 0 0 0 6.002-2.981.076.076 0 0 0 .032-.054c.5-5.094-.838-9.52-3.549-13.442a.06.06 0 0 0-.031-.028z', app: 'discord' },
  { name: 'VS Code',   icon: 'M17.5 3L9 12l-4-4L3 10l6 6-1 1 1.5 1.5L21 7z', app: 'code' },
  { name: 'Notion',    icon: 'M3 3h18v18H3z M9 9h6M9 12h6M9 15h4', app: 'notion' },
  { name: 'Terminal',  icon: 'M4 17l6-6-6-6M12 19h8', app: 'terminal' },
  { name: 'Calc',      icon: 'M5 3h14a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2zm2 4v2h10V7H7zm0 4h2v2H7v-2zm4 0h2v2h-2v-2zm4 0h2v6h-2v-6zm-8 4h2v2H7v-2zm4 0h2v2h-2v-2z', app: 'calculadora' },
  { name: 'FIFA Bot',  icon: 'M12 2a10 10 0 100 20A10 10 0 0012 2zm-1 5h2v6l4 2-1 2-5-3V7z', app: 'fifa_bot' },
];

function renderSystem() {
  document.getElementById('panel-system').innerHTML = `
    <div class="panel-header">
      <div class="panel-title">SYSTEM</div>
      <div class="panel-subtitle">HARDWARE & PROCESS CONTROL</div>
    </div>
    <div class="grid-3">
      <!-- CPU Gauge -->
      <div class="card" style="align-items:center;display:flex;flex-direction:column;gap:0;">
        <div class="card-title">PROCESSOR</div>
        <div class="gauge-wrap">
          <div class="gauge"><svg viewBox="0 0 100 100" width="100" height="100"><circle class="gauge-bg" cx="50" cy="50" r="42"/><circle class="gauge-arc" id="cpuArc" cx="50" cy="50" r="42" stroke-dasharray="264" stroke-dashoffset="264"/></svg><div class="gauge-value"><div class="val" id="cpuVal">--%</div><div class="unit">CPU</div></div></div>
          <div class="gauge-label">UTILIZATION</div>
        </div>
      </div>
      <!-- RAM Gauge -->
      <div class="card" style="align-items:center;display:flex;flex-direction:column;gap:0;">
        <div class="card-title">MEMORY</div>
        <div class="gauge-wrap">
          <div class="gauge"><svg viewBox="0 0 100 100" width="100" height="100"><circle class="gauge-bg" cx="50" cy="50" r="42"/><circle class="gauge-arc" id="ramArc" cx="50" cy="50" r="42" stroke-dasharray="264" stroke-dashoffset="264"/></svg><div class="gauge-value"><div class="val" id="ramVal">--%</div><div class="unit">RAM</div></div></div>
          <div class="gauge-label">UTILIZATION</div>
        </div>
      </div>
      <!-- Battery Gauge -->
      <div class="card" style="align-items:center;display:flex;flex-direction:column;gap:0;">
        <div class="card-title">POWER</div>
        <div class="gauge-wrap">
          <div class="gauge"><svg viewBox="0 0 100 100" width="100" height="100"><circle class="gauge-bg" cx="50" cy="50" r="42"/><circle class="gauge-arc" id="batArc" cx="50" cy="50" r="42" stroke-dasharray="264" stroke-dashoffset="264"/></svg><div class="gauge-value"><div class="val" id="batVal">--%</div><div class="unit">BAT</div></div></div>
          <div class="gauge-label">CHARGE</div>
        </div>
      </div>
    </div>

    <!-- Volume Control -->
    <div class="card">
      <div class="card-title">AUDIO</div>
      <div class="flex items-center gap-12">
        <button class="btn btn-sm btn-icon" onclick="toggleMute()" id="muteBtn">🔊</button>
        <input type="range" min="0" max="100" value="50" id="volSlider" style="flex:1;" oninput="setVolume(this.value)">
        <span class="font-mono text-muted" id="volLabel" style="width:32px;text-align:right;">50%</span>
        <div id="audioDeviceWrap" style="display:flex;gap:8px;align-items:center;">
          <select class="form-select" id="audioDeviceSelect" onchange="setAudioDevice(this.value)" style="width:200px;padding:5px 8px;font-size:11px;"></select>
        </div>
      </div>
    </div>

    <!-- App Launcher -->
    <div class="card">
      <div class="card-title">APP LAUNCHER</div>
      <div class="grid-auto">
        ${APPS.map(a => `<div class="app-btn" onclick="openApp('${a.app}')"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><path d="${a.icon}"/></svg>${a.name}</div>`).join('')}
      </div>
    </div>

    <!-- Force Shutdown -->
    <div class="card" style="border-color: var(--danger);">
      <div class="card-title text-danger">FORCE SHUTDOWN</div>
      <div class="flex items-center gap-12" style="justify-content: space-between; display: flex; align-items: center;">
        <span class="text-muted" style="font-size: 11px;">Encerrar instantaneamente todas as janelas do Prompt de Comando (CMD), PowerShell e processos do Jarvis.</span>
        <button class="btn btn-danger" onclick="killAllPrompts()">☠️ SHUTDOWN GERAL</button>
      </div>
    </div>

    <!-- Processes -->
    <div class="card">
      <div class="card-title">TOP PROCESSES <span class="text-muted font-mono" style="font-size:9px;margin-left:auto;">by RAM</span></div>
      <div id="procList"></div>
    </div>
  `;
  // System: 30s when visible, 60s in background (otimizado para menor uso de CPU)
  adaptivePoll(loadSystem, 'system', 30000, 60000);
}

function setGauge(arcId, valId, pct) {
  const arc = document.getElementById(arcId);
  const val = document.getElementById(valId);
  if (!arc || !val) return;
  const circumference = 264;
  const offset = circumference - (pct / 100) * circumference;
  arc.style.strokeDashoffset = offset;
  arc.className = 'gauge-arc' + (pct > 85 ? ' danger' : pct > 65 ? ' warning' : '');
  val.textContent = pct + '%';
}

async function loadSystem() {
  const d = await apiGet('/api/system');
  if (!d) return;
  setGauge('cpuArc', 'cpuVal', Math.round(d.cpu_pct));
  setGauge('ramArc', 'ramVal', Math.round(d.ram_pct));
  setGauge('batArc', 'batVal', d.battery_pct ?? 0);

  const sb = document.getElementById('sbBattery');
  if (sb) sb.textContent = '⚡ ' + (d.battery_pct ?? '--') + '%';

  // Volume slider
  const vs = document.getElementById('volSlider');
  const vl = document.getElementById('volLabel');
  if (vs && d.volume_pct != null) { vs.value = d.volume_pct; vl.textContent = d.volume_pct + '%'; }

  // Processes
  const pl = document.getElementById('procList');
  if (pl && d.processes) {
    pl.innerHTML = d.processes.slice(0, 15).map(p => `
      <div class="proc-item">
        <div class="proc-name">${p.name}</div>
        <div class="proc-bar"><div class="progress-bar"><div class="progress-fill" style="width:${Math.min(p.ram_pct, 100)}%"></div></div></div>
        <div class="proc-pct">${p.ram_pct.toFixed(1)}%</div>
      </div>`).join('');
  }

  // Audio devices (only load once)
  const sel = document.getElementById('audioDeviceSelect');
  if (sel && sel.options.length <= 1 && d.audio_devices) {
    sel.innerHTML = d.audio_devices.map(dev => `<option value="${dev}">${dev}</option>`).join('');
  }
}

async function setVolume(val) {
  document.getElementById('volLabel').textContent = val + '%';
  await apiPost('/api/volume', { level: parseInt(val) });
}

async function toggleMute() {
  const btn = document.getElementById('muteBtn');
  const d = await apiPost('/api/mute', {});
  if (d) { btn.textContent = d.muted ? '🔇' : '🔊'; toast(d.muted ? 'Audio muted' : 'Audio unmuted'); }
}

async function openApp(app) {
  playClick();
  const d = await apiPost('/api/app/open', { app_name: app });
  toast(d?.result ?? 'Opening ' + app, 'info', 'LAUNCHER');
}

async function setAudioDevice(name) {
  const d = await apiPost('/api/audio-device', { device_name: name });
  toast(d?.result ?? 'Audio device changed', 'success', 'AUDIO');
}

async function killAllPrompts() {
  playClick();
  if (confirm("Deseja realmente encerrar todas as janelas do prompt e processos do Jarvis de forma forçada?")) {
    toast("Enviando sinal de desligamento geral...", "warning", "SYSTEM");
    try {
      await apiPost('/api/system/shutdown', {});
      toast("Processo de encerramento iniciado. Desconectando...", "error", "SYSTEM");
    } catch (e) {
      toast("Erro ao enviar sinal de desligamento", "error", "SYSTEM");
    }
  }
}

// ═══════════════════════════════════════════════════════════════════════════
// PANEL 3 — SPOTIFY
// ═══════════════════════════════════════════════════════════════════════════
function renderSpotify() {
  document.getElementById('panel-spotify').innerHTML = `
    <div class="panel-header">
      <div class="panel-title">MUSIC</div>
      <div class="panel-subtitle">SPOTIFY INTEGRATION</div>
    </div>
    <div class="grid-2">
      <!-- Player -->
      <div class="card">
        <div class="card-title">NOW PLAYING</div>
        <div class="spotify-player">
          <img class="spotify-cover" id="spCover" src="" alt="cover" onerror="this.style.background='var(--bg-input)'">
          <div class="spotify-track">
            <div class="track-name" id="spTrack">— No Track —</div>
            <div class="artist-name" id="spArtist">Connect Spotify to continue</div>
          </div>
          <div class="progress-bar" style="width:100%;">
            <div class="progress-fill" id="spProgress" style="width:0%"></div>
          </div>
          <div class="spotify-controls">
            <button class="sp-btn" onclick="spControl('previous')" title="Previous">⏮</button>
            <button class="sp-btn play-btn" id="spPlayBtn" onclick="spToggle()">▶</button>
            <button class="sp-btn" onclick="spControl('next')" title="Next">⏭</button>
          </div>
          <div class="flex items-center gap-8" style="width:100%;">
            <span style="font-size:11px;">🔈</span>
            <input type="range" min="0" max="100" value="50" id="spVolSlider" oninput="spSetVolume(this.value)" style="flex:1;">
            <span class="font-mono text-muted" style="font-size:10px;" id="spVolLabel">50%</span>
          </div>
        </div>
      </div>
      <!-- Playlists -->
      <div class="card">
        <div class="card-title">PLAYLISTS</div>
        <div id="spPlaylists" style="overflow-y:auto;max-height:360px;"></div>
      </div>
    </div>
  `;
  panelLoaders.spotify = loadSpotify;
  loadSpotify();
  // Spotify: 6s when visible, 30s in background
  adaptivePoll(loadSpotifyStatus, 'spotify', 6000, 30000);
}

async function loadSpotify() {
  await loadSpotifyStatus();
  const plData = await apiGet('/api/spotify/playlists');
  const pl = document.getElementById('spPlaylists');
  if (pl && plData?.playlists) {
    pl.innerHTML = plData.playlists.map(p => `
      <div class="playlist-item" onclick="playPlaylist('${p.name}')">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polygon points="5 3 19 12 5 21 5 3"/></svg>
        <div class="playlist-name">${p.name}</div>
        <div class="playlist-count">${p.tracks ?? ''}</div>
      </div>`).join('');
  }
}

async function loadSpotifyStatus() {
  const d = await apiGet('/api/spotify/status');
  if (!d || d.error) return;
  const trackEl = document.getElementById('spTrack');
  const artEl   = document.getElementById('spArtist');
  const btn     = document.getElementById('spPlayBtn');
  const prog    = document.getElementById('spProgress');
  if (trackEl) trackEl.textContent = d.track || '— No Track —';
  if (artEl)   artEl.textContent   = d.artist || '';
  if (btn)     btn.textContent     = d.is_playing ? '⏸' : '▶';
  if (prog && d.progress_pct != null) prog.style.width = d.progress_pct + '%';
}

async function spControl(cmd) { playClick(); await apiPost('/api/spotify/control', { command: cmd }); setTimeout(loadSpotifyStatus, 500); }
async function spToggle() { playClick(); await apiPost('/api/spotify/control', { command: 'play_pause' }); setTimeout(loadSpotifyStatus, 500); }
async function spSetVolume(val) { document.getElementById('spVolLabel').textContent = val + '%'; await apiPost('/api/spotify/control', { command: 'volume', value: val }); }
async function playPlaylist(name) { playClick(); const d = await apiPost('/api/spotify/control', { command: 'play_playlist', playlist_name: name }); toast(d?.result ?? 'Playing ' + name, 'success', 'MUSIC'); setTimeout(loadSpotifyStatus, 1000); }

// ═══════════════════════════════════════════════════════════════════════════
// PANEL 4 — TRADING
// ═══════════════════════════════════════════════════════════════════════════
function renderTrading() {
  document.getElementById('panel-trading').innerHTML = `
    <div class="panel-header">
      <div class="panel-title">TRADING</div>
      <div class="panel-subtitle">ANALISE-QUANT INTELLIGENCE</div>
    </div>
    <div id="tradingSignals" class="grid-3"></div>
    <div class="grid-2">
      <!-- Positions table -->
      <div class="card">
        <div class="card-title">OPEN POSITIONS</div>
        <div style="overflow-x:auto;">
          <table class="data-table">
            <thead><tr><th>ATIVO</th><th>TIPO</th><th>ENTRADA</th><th>ATUAL</th><th>P&L</th></tr></thead>
            <tbody id="posicoesTbody"><tr class="empty-row"><td colspan="5">Carregando...</td></tr></tbody>
          </table>
        </div>
      </div>
      <!-- SQL Console -->
      <div class="card">
        <div class="card-title">SQL CONSOLE <span class="badge ok" style="margin-left:auto;font-size:8px;">READ-ONLY</span></div>
        <div class="form-group">
          <textarea class="form-textarea" id="sqlInput" placeholder="SELECT * FROM posicoes LIMIT 10" style="height:100px;"></textarea>
        </div>
        <div class="flex gap-8 mt-8">
          <button class="btn btn-sm" onclick="runSQL()">▶ EXECUTE</button>
          <button class="btn btn-sm btn-gold" onclick="document.getElementById('sqlInput').value='SELECT * FROM posicoes LIMIT 20'">POSIÇÕES</button>
          <button class="btn btn-sm btn-gold" onclick="document.getElementById('sqlInput').value='SELECT * FROM eventos ORDER BY created_at DESC LIMIT 20'">EVENTOS</button>
        </div>
        <div id="sqlResult" class="terminal-body mt-8" style="height:160px;margin-top:8px;"></div>
      </div>
    </div>
  `;
  panelLoaders.trading = loadTrading;
  loadTrading();
  // Trading: 15s when visible, 60s in background
  adaptivePoll(loadTrading, 'trading', 15000, 60000);
}

async function loadTrading() {
  const d = await apiGet('/api/trading/status');
  const sigEl = document.getElementById('tradingSignals');
  if (!d || !sigEl) return;
  if (d.error) {
    sigEl.innerHTML = `<div class="card" style="grid-column:1/-1;text-align:center;color:var(--text-muted);">Analise-Quant offline · ${d.error}</div>`;
    return;
  }
  sigEl.innerHTML = `
    <div class="signal-card ${d.signal_type?.toLowerCase() ?? 'neutral'}">
      <div class="card-title">ÚLTIMO SINAL</div>
      <div class="signal-type">${d.last_signal ?? 'N/A'}</div>
      <div class="text-muted font-mono" style="font-size:10px;margin-top:6px;">${d.signal_time ?? ''}</div>
    </div>
    <div class="card">
      <div class="card-title">POSIÇÕES</div>
      <div class="stat-value">${d.active_positions ?? 0}</div>
      <div class="stat-label">ABERTAS</div>
    </div>
    <div class="card">
      <div class="card-title">SISTEMA</div>
      <div class="badge ${d.running ? 'ok' : 'error'}" style="font-size:11px;">${d.running ? 'RUNNING' : 'STOPPED'}</div>
    </div>
  `;
  // Load positions
  const pos = await apiPost('/api/trading/query', { sql_query: 'SELECT * FROM posicoes LIMIT 30' });
  const tbody = document.getElementById('posicoesTbody');
  if (tbody && pos?.rows?.length > 0) {
    tbody.innerHTML = pos.rows.map(r => `<tr>${Object.values(r).map(v => `<td>${v ?? ''}</td>`).join('')}</tr>`).join('');
  } else if (tbody) {
    tbody.innerHTML = '<tr class="empty-row"><td colspan="5">Sem posições abertas</td></tr>';
  }
}

async function runSQL() {
  const q = document.getElementById('sqlInput').value.trim();
  if (!q) return;
  const out = document.getElementById('sqlResult');
  out.textContent = 'Executing...';
  const d = await apiPost('/api/trading/query', { sql_query: q });
  if (!d) { out.textContent = 'API offline'; return; }
  if (d.error) { out.textContent = '❌ ' + d.error; return; }
  if (d.rows?.length === 0) { out.textContent = 'No rows returned.'; return; }
  out.textContent = d.text ?? JSON.stringify(d.rows, null, 2);
}

// ═══════════════════════════════════════════════════════════════════════════
// PANEL 5 — BROWSER
// ═══════════════════════════════════════════════════════════════════════════
function renderBrowser() {
  document.getElementById('panel-browser').innerHTML = `
    <div class="panel-header">
      <div class="panel-title">BROWSER</div>
      <div class="panel-subtitle">WEB NAVIGATION CONTROL</div>
    </div>
    <div class="grid-2">
      <div class="card">
        <div class="card-title">TAB CONTROL</div>
        <div class="flex gap-8 mb-8">
          <button class="btn btn-sm" onclick="refreshTabs()">↻ REFRESH</button>
          <button class="btn btn-sm btn-gold" onclick="newTab()">+ NEW TAB</button>
        </div>
        <div id="tabList" style="display:flex;flex-direction:column;gap:4px;overflow-y:auto;max-height:300px;"></div>
      </div>
      <div class="card">
        <div class="card-title">NAVIGATION</div>
        <div class="form-group">
          <div class="form-label">URL / SEARCH</div>
          <div class="form-row">
            <div class="form-group" style="flex:1;"><input class="form-input" id="browserUrl" placeholder="https://..." onkeydown="if(event.key==='Enter')browserNavigate()"></div>
            <button class="btn" onclick="browserNavigate()">GO</button>
          </div>
        </div>
        <div class="flex gap-8 mt-8" style="flex-wrap:wrap;">
          <button class="btn btn-sm" onclick="browserAction('go_back')">◄ BACK</button>
          <button class="btn btn-sm" onclick="browserAction('go_forward')">FORWARD ►</button>
          <button class="btn btn-sm" onclick="browserAction('scroll_down')">▼ SCROLL</button>
          <button class="btn btn-sm" onclick="browserAction('scroll_up')">▲ SCROLL</button>
          <button class="btn btn-sm btn-gold" onclick="browserAction('screenshot')">📷 SHOT</button>
        </div>
        <div class="card-title mt-8">CURRENT PAGE</div>
        <div id="browserCurrent" class="font-mono text-muted" style="font-size:11px;word-break:break-all;">—</div>
        <div class="card-title mt-8">READ PAGE TEXT</div>
        <button class="btn btn-sm" onclick="readPage()">READ</button>
        <div id="browserText" style="font-size:11px;color:var(--text-muted);margin-top:8px;max-height:120px;overflow-y:auto;line-height:1.5;"></div>
      </div>
    </div>
  `;
  panelLoaders.browser = refreshTabs;
}

async function refreshTabs() {
  const d = await apiGet('/api/browser/tabs');
  const el = document.getElementById('tabList');
  if (!el) return;
  if (!d || d.error || !d.tabs?.length) { el.innerHTML = '<div class="text-muted font-mono" style="font-size:11px;padding:8px;">Nenhum browser ativo</div>'; return; }
  el.innerHTML = d.tabs.map((t, i) => `
    <div class="tab-item ${t.active ? 'active' : ''}" onclick="switchTab(${i})">
      <div class="tab-index">${i + 1}</div>
      <div style="flex:1;overflow:hidden;"><div class="tab-title">${t.title || 'New Tab'}</div><div class="tab-url">${t.url || ''}</div></div>
      <button class="btn btn-sm btn-danger btn-icon" onclick="event.stopPropagation();closeTab(${i})" style="padding:4px 6px;font-size:9px;">✕</button>
    </div>`).join('');
  const cur = document.getElementById('browserCurrent');
  const active = d.tabs.find(t => t.active);
  if (cur && active) cur.textContent = active.url || '—';
}

async function switchTab(idx) { playClick(); await apiPost('/api/browser/action', { action: 'switch', value: String(idx) }); setTimeout(refreshTabs, 400); }
async function closeTab(idx)  { playClick(); await apiPost('/api/browser/action', { action: 'close_tab', value: String(idx) }); setTimeout(refreshTabs, 400); }
async function newTab() { playClick(); const url = document.getElementById('browserUrl').value || ''; await apiPost('/api/browser/action', { action: 'new_tab', value: url }); setTimeout(refreshTabs, 800); }
async function browserNavigate() { const url = document.getElementById('browserUrl').value; if (!url) return; playClick(); await apiPost('/api/browser/action', { action: 'navigate', value: url }); setTimeout(refreshTabs, 1200); }
async function browserAction(action) { playClick(); const d = await apiPost('/api/browser/action', { action }); toast(d?.result ?? action, 'info', 'BROWSER'); if (action === 'screenshot') toast('Screenshot enviado ao Telegram', 'success', 'SCREENSHOT'); }
async function readPage() { const d = await apiGet('/api/browser/read'); const el = document.getElementById('browserText'); if (el) el.textContent = d?.text ?? 'Nada para ler.'; }

// ═══════════════════════════════════════════════════════════════════════════
// PANEL 6 — COMMS
// ═══════════════════════════════════════════════════════════════════════════
function renderComms() {
  document.getElementById('panel-comms').innerHTML = `
    <div class="panel-header">
      <div class="panel-title">COMMS</div>
      <div class="panel-subtitle">COMMUNICATIONS HUB</div>
    </div>
    <div class="comm-tabs">
      <button class="comm-tab active" onclick="showCommTab('telegram',this)">TELEGRAM</button>
      <button class="comm-tab" onclick="showCommTab('email',this)">EMAIL</button>
      <button class="comm-tab" onclick="showCommTab('notion',this)">NOTION</button>
    </div>
    <!-- Telegram -->
    <div id="commTab-telegram" class="card">
      <div class="card-title">TELEGRAM</div>
      <div class="form-group">
        <div class="form-label">MESSAGE</div>
        <textarea class="form-textarea" id="tgMsg" placeholder="Enter message..."></textarea>
      </div>
      <div class="flex gap-8 mt-8">
        <button class="btn" onclick="sendTelegram()">▶ SEND</button>
        <button class="btn btn-gold" onclick="sendScreenshot()">📷 SCREENSHOT</button>
      </div>
    </div>
    <!-- Email -->
    <div id="commTab-email" class="card hidden">
      <div class="card-title">SEND EMAIL</div>
      <div class="grid-2 gap-12">
        <div class="form-group"><div class="form-label">TO</div><input class="form-input" id="emailTo" placeholder="recipient@email.com"></div>
        <div class="form-group"><div class="form-label">SUBJECT</div><input class="form-input" id="emailSubj" placeholder="Subject..."></div>
      </div>
      <div class="form-group mt-8"><div class="form-label">MESSAGE</div><textarea class="form-textarea" id="emailMsg" placeholder="Message body..."></textarea></div>
      <button class="btn mt-8" onclick="sendEmail()">▶ SEND EMAIL</button>
    </div>
    <!-- Notion -->
    <div id="commTab-notion" class="card hidden">
      <div class="card-title">NOTION</div>
      <div class="form-row">
        <div class="form-group" style="flex:1;"><input class="form-input" id="notionQuery" placeholder="Search Notion..." onkeydown="if(event.key==='Enter')searchNotion()"></div>
        <button class="btn" onclick="searchNotion()">SEARCH</button>
      </div>
      <div id="notionResults" class="mt-8" style="font-size:12px;color:var(--text-muted);"></div>
      <div class="card-title mt-8">CREATE NOTE</div>
      <div class="form-group"><div class="form-label">TITLE</div><input class="form-input" id="notionTitle" placeholder="Note title..."></div>
      <div class="form-group mt-8"><div class="form-label">CONTENT</div><textarea class="form-textarea" id="notionContent" placeholder="Note content..."></textarea></div>
      <button class="btn mt-8" onclick="createNotion()">+ CREATE NOTE</button>
    </div>
  `;
}

function showCommTab(tab, btn) {
  document.querySelectorAll('[id^="commTab-"]').forEach(el => el.classList.add('hidden'));
  document.getElementById('commTab-' + tab).classList.remove('hidden');
  document.querySelectorAll('.comm-tab').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
}

async function sendTelegram() {
  const msg = document.getElementById('tgMsg').value.trim();
  if (!msg) return;
  const d = await apiPost('/api/telegram/send', { message: msg });
  toast(d?.result ?? 'Sent!', 'success', 'TELEGRAM');
  document.getElementById('tgMsg').value = '';
}
async function sendScreenshot() { const d = await apiPost('/api/ai/screenshot', {}); toast(d?.result ?? 'Screenshot sent', 'success', 'TELEGRAM'); }
async function sendEmail() {
  const to = document.getElementById('emailTo').value;
  const subj = document.getElementById('emailSubj').value;
  const msg  = document.getElementById('emailMsg').value;
  if (!to || !subj || !msg) { toast('Fill all fields', 'error'); return; }
  const d = await apiPost('/api/email', { to, subject: subj, message: msg });
  toast(d?.result ?? 'Email sent', 'success', 'EMAIL');
}
async function searchNotion() {
  const q = document.getElementById('notionQuery').value;
  const d = await apiPost('/api/notion/search', { query: q });
  const el = document.getElementById('notionResults');
  if (d?.results?.length) {
    el.innerHTML = d.results.map(r => `<div style="padding:6px 0;border-bottom:1px solid var(--border-dim);">${r.title}</div>`).join('');
  } else { el.textContent = 'No results.'; }
}
async function createNotion() {
  const title = document.getElementById('notionTitle').value;
  const content = document.getElementById('notionContent').value;
  if (!title) { toast('Title required', 'error'); return; }
  const d = await apiPost('/api/notion/create', { title, content });
  toast(d?.result ?? 'Note created', 'success', 'NOTION');
}

// ═══════════════════════════════════════════════════════════════════════════
// PANEL 7 — AI
// ═══════════════════════════════════════════════════════════════════════════
function renderAI() {
  document.getElementById('panel-ai').innerHTML = `
    <div class="panel-header">
      <div class="panel-title">A.I. ANALYSIS</div>
      <div class="panel-subtitle">VISION & DOCUMENT INTELLIGENCE</div>
    </div>
    <div class="grid-2">
      <div class="flex flex-col gap-16">
        <!-- Screen Analyze -->
        <div class="card">
          <div class="card-title">SCREEN ANALYSIS</div>
          <div class="form-group">
            <div class="form-label">QUERY</div>
            <input class="form-input" id="aiQuery" placeholder="What do you see? Describe the error...">
          </div>
          <button class="btn mt-8" onclick="analyzeScreen()">🔍 ANALYZE SCREEN</button>
          <div id="aiScreenResult" style="margin-top:12px;font-size:12px;line-height:1.6;color:var(--text-primary);max-height:200px;overflow-y:auto;"></div>
        </div>
        <!-- OCR -->
        <div class="card">
          <div class="card-title">OCR — TEXT EXTRACTION</div>
          <button class="btn" onclick="runOCR()">📷 EXTRACT TEXT FROM SCREEN</button>
          <div id="ocrResult" class="font-mono mt-8" style="font-size:11px;color:var(--text-primary);max-height:200px;overflow-y:auto;white-space:pre-wrap;"></div>
        </div>
      </div>
      <div class="flex flex-col gap-16">
        <!-- Clipboard -->
        <div class="card">
          <div class="card-title">CLIPBOARD</div>
          <div class="flex gap-8">
            <button class="btn btn-sm" onclick="clipGet()">📋 GET</button>
            <button class="btn btn-sm btn-danger" onclick="clipClear()">✕ CLEAR</button>
          </div>
          <textarea class="form-textarea mt-8" id="clipText" placeholder="Clipboard content..." style="height:80px;"></textarea>
          <button class="btn btn-sm mt-8" onclick="clipSet()">▲ SET CLIPBOARD</button>
        </div>
        <!-- Document Summarize -->
        <div class="card">
          <div class="card-title">DOCUMENT ANALYSIS</div>
          <div class="form-group">
            <div class="form-label">FILE PATH</div>
            <input class="form-input" id="docPath" placeholder="C:\path\to\file.pdf">
          </div>
          <button class="btn mt-8" onclick="summarizeDoc()">📄 SUMMARIZE</button>
          <div id="docResult" style="margin-top:12px;font-size:12px;line-height:1.6;color:var(--text-primary);max-height:200px;overflow-y:auto;"></div>
        </div>
      </div>
    </div>
  `;
}

async function analyzeScreen() {
  const q = document.getElementById('aiQuery').value || 'Descreva o que está na tela';
  const el = document.getElementById('aiScreenResult');
  el.textContent = 'Analyzing...';
  const d = await apiPost('/api/ai/screen', { query: q });
  el.textContent = d?.result ?? 'Erro na análise.';
}
async function runOCR() {
  const el = document.getElementById('ocrResult');
  el.textContent = 'Extracting text...';
  const d = await apiGet('/api/ai/ocr');
  el.textContent = d?.text ?? 'No text found.';
}
async function clipGet() { const d = await apiGet('/api/clipboard'); const el = document.getElementById('clipText'); if (el && d?.text != null) el.value = d.text; }
async function clipSet() { const text = document.getElementById('clipText').value; await apiPost('/api/clipboard', { action: 'set', text }); toast('Clipboard updated', 'success'); }
async function clipClear() { await apiPost('/api/clipboard', { action: 'clear' }); document.getElementById('clipText').value = ''; toast('Clipboard cleared'); }
async function summarizeDoc() {
  const path = document.getElementById('docPath').value.trim();
  if (!path) { toast('Enter a file path', 'error'); return; }
  const el = document.getElementById('docResult');
  el.textContent = 'Summarizing...';
  const d = await apiPost('/api/ai/summarize', { filepath: path });
  el.textContent = d?.summary ?? d?.error ?? 'Error.';
}

// ═══════════════════════════════════════════════════════════════════════════
// PANEL 8 — TERMINAL (LOGS)
// ═══════════════════════════════════════════════════════════════════════════
let logFilter = 'ALL';
let logLines  = [];

function renderTerminal() {
  document.getElementById('panel-terminal').innerHTML = `
    <div class="panel-header">
      <div class="panel-title">TERMINAL</div>
      <div class="panel-subtitle">LIVE LOG STREAM</div>
    </div>
    <div class="card" style="flex:1;display:flex;flex-direction:column;">
      <div class="card-title">
        LOG STREAM
        <div style="display:flex;gap:6px;margin-left:auto;">
          ${['ALL','INFO','WARNING','ERROR','DEBUG'].map(l => `<button class="btn btn-sm ${l==='ALL'?'btn-gold':''}" onclick="setLogFilter('${l}',this)">${l}</button>`).join('')}
          <button class="btn btn-sm" onclick="clearLogs()">CLEAR</button>
        </div>
      </div>
      <div class="terminal-body" id="logBody" style="flex:1;height:auto;"></div>
    </div>
  `;
  panelLoaders.terminal = () => {};
  setInterval(pollLogs, 2000);
}

async function pollLogs() {
  const d = await apiGet('/api/logs');
  if (!d?.lines) return;
  const fresh = d.lines.filter(l => !logLines.includes(l));
  if (!fresh.length) return;
  logLines = [...logLines, ...fresh].slice(-500);
  renderLogs();
}

function renderLogs() {
  const body = document.getElementById('logBody');
  if (!body) return;
  const visible = logFilter === 'ALL' ? logLines : logLines.filter(l => l.includes(logFilter));
  body.innerHTML = visible.map(line => {
    const parts = line.match(/^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d),\d+ - (\w+) - (.*)$/) || [];
    if (parts.length) {
      return `<div class="log-line"><span class="log-time">${parts[1]}</span><span class="log-level ${parts[2]}">${parts[2]}</span><span class="log-msg">${parts[3]}</span></div>`;
    }
    return `<div class="log-line"><span class="log-msg">${line}</span></div>`;
  }).join('');
  body.scrollTop = body.scrollHeight;
}

function setLogFilter(f, btn) {
  logFilter = f;
  document.querySelectorAll('#panel-terminal .btn-sm').forEach(b => b.classList.remove('btn-gold'));
  btn.classList.add('btn-gold');
  renderLogs();
}
function clearLogs() { logLines = []; renderLogs(); }

// ═══════════════════════════════════════════════════════════════════════════
// PANEL 9 — MEMORY
// ═══════════════════════════════════════════════════════════════════════════
function renderMemory() {
  document.getElementById('panel-memory').innerHTML = `
    <div class="panel-header">
      <div class="panel-title">MEMORY</div>
      <div class="panel-subtitle">NEURAL MEMORY MATRIX</div>
    </div>
    <div class="grid-2">
      <div class="card">
        <div class="card-title">SEMANTIC SEARCH</div>
        <div class="form-row">
          <div class="form-group" style="flex:1;"><input class="form-input" id="memSearch" placeholder="Search memories..." onkeydown="if(event.key==='Enter')searchMem()"></div>
          <button class="btn" onclick="searchMem()">SEARCH</button>
        </div>
        <div id="memSearchResults" style="margin-top:10px;font-size:12px;"></div>
        <div class="card-title mt-8">ADD MEMORY</div>
        <textarea class="form-textarea" id="memContent" placeholder="Save this information permanently..."></textarea>
        <button class="btn mt-8" onclick="addMemory()">+ SAVE MEMORY</button>
      </div>
      <div class="card">
        <div class="card-title">ALL MEMORIES <button class="btn btn-sm" style="margin-left:auto;" onclick="loadMemories()">↻</button></div>
        <div id="memList" style="overflow-y:auto;max-height:320px;display:flex;flex-direction:column;gap:6px;"></div>
      </div>
    </div>
    <div class="card">
      <div class="card-title">USER PROFILE</div>
      <div class="grid-2">
        <div>
          <div id="profileList" style="font-size:12px;line-height:1.8;"></div>
        </div>
        <div>
          <div class="form-group"><div class="form-label">KEY</div><input class="form-input" id="profileKey" placeholder="preference_key"></div>
          <div class="form-group mt-8"><div class="form-label">VALUE</div><input class="form-input" id="profileVal" placeholder="value"></div>
          <button class="btn mt-8 btn-sm" onclick="setProfile()">SAVE PROFILE</button>
        </div>
      </div>
    </div>
  `;
  panelLoaders.memory = loadMemories;
  loadMemories();
  loadProfile();
}

async function loadMemories() {
  const d = await apiGet('/api/memories');
  const el = document.getElementById('memList');
  if (!el) return;
  if (!d?.memories?.length) { el.innerHTML = '<div class="text-muted font-mono" style="font-size:11px;padding:8px;">No memories stored</div>'; return; }
  el.innerHTML = d.memories.map(m => `
    <div style="display:flex;gap:8px;align-items:flex-start;padding:8px;border:1px solid var(--border-dim);border-radius:4px;">
      <div style="flex:1;"><div style="font-size:12px;">${m.content}</div><div class="font-mono text-muted" style="font-size:9px;margin-top:3px;">${m.timestamp || ''}</div></div>
      <button class="btn btn-sm btn-danger" onclick="deleteMemory(${m.id})">✕</button>
    </div>`).join('');
}
async function deleteMemory(id) { playClick(); await apiDelete('/api/memories?id=' + id); loadMemories(); toast('Memory deleted', 'warn'); }
async function addMemory() {
  const content = document.getElementById('memContent').value.trim();
  if (!content) return;
  await apiPost('/api/memories', { content });
  document.getElementById('memContent').value = '';
  loadMemories();
  toast('Memory saved', 'success');
}
async function searchMem() {
  const q = document.getElementById('memSearch').value;
  const d = await apiPost('/api/memories/search', { query: q });
  const el = document.getElementById('memSearchResults');
  if (!d?.results?.length) { el.textContent = 'No results.'; return; }
  el.innerHTML = d.results.map(r => `<div style="padding:5px 0;border-bottom:1px solid var(--border-dim);font-size:12px;">${r.content}</div>`).join('');
}
async function loadProfile() {
  const d = await apiGet('/api/profile');
  const el = document.getElementById('profileList');
  if (!el || !d?.profile) return;
  el.innerHTML = Object.entries(d.profile).map(([k,v]) => `<div><span class="text-arc font-mono">${k}:</span> ${v}</div>`).join('');
}
async function setProfile() {
  const key = document.getElementById('profileKey').value.trim();
  const val = document.getElementById('profileVal').value.trim();
  if (!key || !val) return;
  await apiPost('/api/profile', { key, value: val });
  toast(`Profile: ${key} = ${val}`, 'success', 'PROFILE');
  loadProfile();
}

// ═══════════════════════════════════════════════════════════════════════════
// PANEL 10 — AGENDA
// ═══════════════════════════════════════════════════════════════════════════
function renderAgenda() {
  document.getElementById('panel-agenda').innerHTML = `
    <div class="panel-header">
      <div class="panel-title">AGENDA</div>
      <div class="panel-subtitle">REMINDERS & SCHEDULED TASKS</div>
    </div>
    <div class="grid-2">
      <div class="card">
        <div class="card-title">ACTIVE REMINDERS <button class="btn btn-sm" style="margin-left:auto;" onclick="loadReminders()">↻</button></div>
        <div id="reminderList" style="display:flex;flex-direction:column;gap:6px;overflow-y:auto;max-height:280px;"></div>
        <div class="card-title mt-8">ADD REMINDER</div>
        <div class="form-group"><div class="form-label">DESCRIPTION</div><input class="form-input" id="remDesc" placeholder="Remind me to..."></div>
        <div class="form-group mt-8"><div class="form-label">IN HOW MANY MINUTES?</div><input class="form-input" id="remMin" type="number" min="1" value="30"></div>
        <button class="btn mt-8" onclick="addReminder()">+ SET REMINDER</button>
      </div>
      <div class="card">
        <div class="card-title">PERFORMANCE</div>
        <div class="grid-2">
          <div class="stat-block card"><div class="stat-value" id="perfLatency">--</div><div class="stat-label">LATENCY MS</div></div>
          <div class="stat-block card"><div class="stat-value" id="perfCache">--%</div><div class="stat-label">CACHE HIT</div></div>
          <div class="stat-block card"><div class="stat-value" id="perfInteract">--</div><div class="stat-label">INTERACTIONS</div></div>
        </div>
        <div class="card-title mt-8">TOP TOOLS</div>
        <div id="topTools" style="font-size:12px;"></div>
      </div>
    </div>
  `;
  panelLoaders.agenda = () => { loadReminders(); loadPerformance(); };
  loadReminders();
  loadPerformance();
}

async function loadReminders() {
  const d = await apiGet('/api/reminders');
  const el = document.getElementById('reminderList');
  if (!el) return;
  if (!d?.reminders?.length) { el.innerHTML = '<div class="text-muted font-mono" style="font-size:11px;padding:8px;">No pending reminders</div>'; return; }
  el.innerHTML = d.reminders.map(r => `
    <div style="display:flex;gap:8px;align-items:center;padding:8px;border:1px solid var(--border-dim);border-radius:4px;">
      <div style="flex:1;"><div style="font-size:12px;">${r.description}</div><div class="font-mono text-muted" style="font-size:9px;margin-top:3px;">⏰ ${r.remind_at}</div></div>
      <button class="btn btn-sm btn-success" onclick="doneReminder(${r.id})">✓ DONE</button>
    </div>`).join('');
}
async function doneReminder(id) { playClick(); await apiDelete('/api/reminders?id=' + id); loadReminders(); toast('Reminder completed', 'success'); }
async function addReminder() {
  const desc = document.getElementById('remDesc').value.trim();
  const min  = parseInt(document.getElementById('remMin').value) || 30;
  if (!desc) return;
  await apiPost('/api/reminders', { description: desc, minutes: min });
  document.getElementById('remDesc').value = '';
  loadReminders();
  toast(`Reminder in ${min}min: ${desc}`, 'success', 'REMINDER');
  playNotify();
}
async function loadPerformance() {
  const d = await apiGet('/api/performance');
  if (!d) return;
  const lat = document.getElementById('perfLatency');
  const cac = document.getElementById('perfCache');
  const int = document.getElementById('perfInteract');
  const top = document.getElementById('topTools');
  if (lat) lat.textContent = Math.round(d.gemini_latency ?? 0);
  if (cac) cac.textContent = d.cache_hit_rate ?? '--';
  if (int) int.textContent = d.total_interactions ?? 0;
  if (top && d.top_tools?.length) {
    top.innerHTML = d.top_tools.map((t, i) => `
      <div style="display:flex;gap:8px;align-items:center;padding:4px 0;">
        <span class="text-arc font-mono" style="font-size:10px;width:16px;">${i+1}</span>
        <span style="flex:1;">${t.tool}</span>
        <span class="font-mono text-muted" style="font-size:10px;">${t.usage_count}x</span>
      </div>`).join('');
  }
}

// ─── Start ─────────────────────────────────────────────────────────────────
window.addEventListener('DOMContentLoaded', () => {
  runBoot();
});
