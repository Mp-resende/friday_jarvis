const { app, BrowserWindow, ipcMain, shell, screen, globalShortcut, session, Tray, Menu, clipboard } = require('electron');
const path = require('path');
const fs = require('fs');
const http = require('http');
const { spawn } = require('child_process');

// Permissões e flags WebRTC para áudio instantâneo no Electron
app.commandLine.appendSwitch('autoplay-policy', 'no-user-gesture-required');
app.commandLine.appendSwitch('enable-features', 'WebRTCPeerConnectionWithLocalId');

const ROOT = path.join(__dirname, '..');

function jarvisRootCandidates() {
  return [
    process.env.JARVIS_HOME,
    process.env.PORTABLE_EXECUTABLE_DIR,
    process.env.PORTABLE_EXECUTABLE_FILE ? path.dirname(process.env.PORTABLE_EXECUTABLE_FILE) : null,
    process.cwd(),
    path.dirname(process.execPath),
    path.join(__dirname, '..'),
    path.join(__dirname, '..', '..'),
  ].filter(Boolean);
}

function findExternalFile(filename) {
  for (const dir of jarvisRootCandidates()) {
    const c = path.join(dir, filename);
    try {
      if (fs.existsSync(c)) return c;
    } catch (e) {}
  }
  return null;
}

function readEnvPort() {
  const envFile = findExternalFile('.env');
  if (envFile) {
    try {
      const m = fs.readFileSync(envFile, 'utf8').match(/^PORT\s*=\s*(\d+)/m);
      if (m) return parseInt(m[1], 10);
    } catch (e) { /* sem .env */ }
  }
  return 8002;
}

function readSettings() {
  const sFile = findExternalFile('jarvis_settings.json');
  if (sFile) {
    try { return JSON.parse(fs.readFileSync(sFile, 'utf8')); } catch (e) { return {}; }
  }
  return {};
}

function getDashboardIndexPath() {
  const bundled = path.join(__dirname, 'src', 'dashboard', 'index.html');
  if (fs.existsSync(bundled)) return bundled;

  const extCandidates = [
    findExternalFile(path.join('dashboard', 'index.html')),
    path.join(process.cwd(), 'dashboard', 'index.html'),
    path.join(path.dirname(process.execPath), 'dashboard', 'index.html'),
    path.join(__dirname, '..', 'dashboard', 'index.html'),
  ];
  for (const c of extCandidates) {
    if (c && fs.existsSync(c)) return c;
  }
  return bundled;
}

let PORT = readEnvPort();
let API_BASE = `http://127.0.0.1:${PORT}`;
process.env.JARVIS_API_URL = API_BASE;

let mainWindow = null;
let islandWindow = null;
let regionWindow = null;
let regionResultWindow = null;
let activeRegionDisplay = null;
let tray = null;
let isRestoring = false;
let dictationActive = false;
let islandVisibleBeforeDictation = false;
let dictationHideTimer = null;

/**
 * Contexto entregue ao preload (que roda em sandbox e não pode ler disco).
 * Resolvido por IPC síncrono no carregamento de cada janela.
 */
function appContext() {
  let token = '';
  const tokFile = findExternalFile('.dashboard_token');
  if (tokFile) {
    try {
      token = fs.readFileSync(tokFile, 'utf8').trim();
    } catch (e) { /* token ainda não gerado pela API */ }
  }
  const cfg = readSettings();
  return { apiUrl: API_BASE, token, ui: cfg.ui || {} };
}
ipcMain.on('app:context', (event) => { event.returnValue = appContext(); });

const ISLAND_WIDTH = 500;
const ISLAND_HEIGHT = 96;

function checkPing(port) {
  return new Promise((resolve) => {
    const req = http.get(`http://127.0.0.1:${port}/api/ping`, { timeout: 1200 }, (res) => {
      res.resume();
      resolve(res.statusCode === 200);
    });
    req.on('error', () => resolve(false));
    req.on('timeout', () => { req.destroy(); resolve(false); });
  });
}

async function apiAlive() {
  if (await checkPing(PORT)) return true;
  if (PORT !== 8002 && await checkPing(8002)) {
    PORT = 8002;
    API_BASE = `http://127.0.0.1:8002`;
    process.env.JARVIS_API_URL = API_BASE;
    return true;
  }
  return false;
}

let backendStarted = false;
function startJarvisBackend() {
  if (backendStarted) return false;
  backendStarted = true;
  for (const dir of jarvisRootCandidates()) {
    const py = path.join(dir, 'venv', 'Scripts', 'pythonw.exe');
    const launcher = path.join(dir, 'launcher.py');
    if (fs.existsSync(py) && fs.existsSync(launcher)) {
      try {
        console.log('[GUI] Auto-iniciando Jarvis backend via launcher.py em:', dir);
        const child = spawn(py, [launcher], {
          cwd: dir,
          detached: true,
          stdio: 'ignore'
        });
        child.unref();
        return true;
      } catch (err) {
        console.error('[GUI] Erro ao iniciar backend:', err);
      }
    }
  }
  return false;
}

async function loadUi() {
  // 1. Tenta por até 3 segundos caso a API já esteja iniciando
  for (let i = 0; i < 6; i++) {
    if (await apiAlive()) {
      return mainWindow?.loadURL(API_BASE + '/');
    }
    await new Promise((r) => setTimeout(r, 500));
  }

  // 2. Se a API realmente não subiu após 3s, tenta iniciar o backend uma única vez
  if (!backendStarted) {
    startJarvisBackend();
  }

  // 3. Carrega o arquivo local empacotado para resposta visual instantânea sem tela preta
  const localIndex = getDashboardIndexPath();
  if (fs.existsSync(localIndex)) {
    mainWindow?.loadFile(localIndex);
  } else {
    mainWindow?.loadURL(API_BASE + '/');
  }

  // 4. Assim que a API estiver pronta em background, redireciona para a URL viva oficial
  const pollInterval = setInterval(async () => {
    if (!mainWindow || mainWindow.isDestroyed()) {
      clearInterval(pollInterval);
      return;
    }
    if (await apiAlive()) {
      clearInterval(pollInterval);
      mainWindow.loadURL(API_BASE + '/');
    }
  }, 1500);
}

function positionIsland() {
  if (!islandWindow || islandWindow.isDestroyed()) return;
  const primaryDisplay = screen.getPrimaryDisplay();
  const x = Math.round(primaryDisplay.bounds.x + (primaryDisplay.bounds.width - ISLAND_WIDTH) / 2);
  const y = primaryDisplay.bounds.y + 6;
  islandWindow.setBounds({ x, y, width: ISLAND_WIDTH, height: ISLAND_HEIGHT });
}

function createIslandWindow() {
  if (islandWindow && !islandWindow.isDestroyed()) return;

  const iconPath = path.join(__dirname, 'src', 'assets', 'icon.ico');
  const primaryDisplay = screen.getPrimaryDisplay();
  const x = Math.round(primaryDisplay.bounds.x + (primaryDisplay.bounds.width - ISLAND_WIDTH) / 2);
  const y = primaryDisplay.bounds.y + 6;

  islandWindow = new BrowserWindow({
    width: ISLAND_WIDTH,
    height: ISLAND_HEIGHT,
    x,
    y,
    frame: false,
    transparent: true,
    alwaysOnTop: true,
    skipTaskbar: true,
    resizable: false,
    focusable: true,
    show: false,
    hasShadow: false,
    backgroundColor: '#00000000',
    icon: fs.existsSync(iconPath) ? iconPath : undefined,
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
    },
  });

  islandWindow.loadFile(path.join(__dirname, 'src', 'island.html'));

  islandWindow.on('closed', () => {
    islandWindow = null;
  });
}

function showIsland() {
  if (!islandWindow || islandWindow.isDestroyed()) {
    createIslandWindow();
  }
  positionIsland();
  islandWindow.setAlwaysOnTop(true, 'screen-saver');
  islandWindow.setIgnoreMouseEvents(false);
  islandWindow.showInactive();
  const cfg = readSettings();
  const ctx = appContext();
  const payload = { ui: cfg.ui || {}, apiUrl: ctx.apiUrl, token: ctx.token };
  // Na primeira exibição o renderer pode ainda estar carregando e perder o evento.
  if (islandWindow.webContents.isLoading()) {
    islandWindow.webContents.once('did-finish-load', () => {
      islandWindow?.webContents.send('island:state-update', payload);
    });
  } else {
    islandWindow.webContents.send('island:state-update', payload);
  }
}

function hideIsland() {
  if (islandWindow && !islandWindow.isDestroyed() && islandWindow.isVisible()) {
    islandWindow.hide();
  }
}

function showMain() {
  if (!mainWindow || mainWindow.isDestroyed()) return createWindow();
  isRestoring = true;
  hideIsland();
  if (mainWindow.isMinimized()) mainWindow.restore();
  mainWindow.show();
  mainWindow.focus();
  setTimeout(() => { isRestoring = false; }, 400);
}

function createTray() {
  if (tray) return;
  const iconPath = path.join(__dirname, 'src', 'assets', 'icon.ico');
  if (!fs.existsSync(iconPath)) {
    console.warn('[GUI] Ícone da bandeja não encontrado; tray desativado.');
    return;
  }
  try {
    tray = new Tray(iconPath);
    tray.setToolTip('J.A.R.V.I.S');
    tray.setContextMenu(Menu.buildFromTemplate([
      { label: 'Abrir J.A.R.V.I.S', click: showMain },
      { label: 'Ditado Inteligente (Ctrl+Shift+D)', click: toggleDictation },
      { label: 'Draw to Focus — Tela (Ctrl+Shift+S)', click: openRegionOverlay },
      { type: 'separator' },
      { label: 'Mostrar ilha', click: showIsland },
      { label: 'Ocultar ilha', click: hideIsland },
      { type: 'separator' },
      { label: 'Sair', click: () => app.quit() },
    ]));
    tray.on('click', showMain);
    tray.on('double-click', showMain);
  } catch (e) {
    console.error('[GUI] tray:', e);
    tray = null;
  }
}

function createWindow() {
  const { width, height } = screen.getPrimaryDisplay().workAreaSize;
  const iconPath = path.join(__dirname, 'src', 'assets', 'icon.ico');
  mainWindow = new BrowserWindow({
    width: Math.min(1560, width - 40),
    height: Math.min(960, height - 40),
    minWidth: 980,
    minHeight: 640,
    frame: false,
    backgroundColor: '#000000',
    icon: fs.existsSync(iconPath) ? iconPath : undefined,
    show: false,
    webPreferences: { preload: path.join(__dirname, 'preload.js'), contextIsolation: true, nodeIntegration: false, sandbox: true },
  });

  // Token local para o caso de fallback via file://
  session.defaultSession.webRequest.onBeforeSendHeaders(
    { urls: ['http://127.0.0.1:*/*', 'http://localhost:*/*'] },
    (details, cb) => {
      try {
        const tokFile = findExternalFile('.dashboard_token');
        const tok = tokFile ? fs.readFileSync(tokFile, 'utf8').trim() : '';
        if (tok) details.requestHeaders['X-Jarvis-Token'] = tok;
      } catch (e) { /* ainda não gerado */ }
      cb({ requestHeaders: details.requestHeaders });
    }
  );

  // Permissões estritamente necessárias para microfone, áudio, WebRTC e área de transferência em origens locais
  const ALLOWED_PERMISSIONS = new Set(['media', 'microphone', 'audioCapture', 'clipboard-sanitized-write', 'fullscreen']);
  const isTrustedOrigin = (origin) => {
    if (!origin) return false;
    if (origin.startsWith('file://')) return true;
    try {
      const u = new URL(origin);
      return u.hostname === '127.0.0.1' || u.hostname === 'localhost';
    } catch (e) {
      return false;
    }
  };
  session.defaultSession.setPermissionRequestHandler((wc, perm, cb) => {
    const url = wc?.getURL?.() || '';
    cb(ALLOWED_PERMISSIONS.has(perm) && isTrustedOrigin(url));
  });
  session.defaultSession.setPermissionCheckHandler((_wc, perm, requestingOrigin) => {
    return ALLOWED_PERMISSIONS.has(perm) && isTrustedOrigin(requestingOrigin || '');
  });

  // Links externos abrem no navegador padrão
  mainWindow.webContents.setWindowOpenHandler(({ url }) => { shell.openExternal(url); return { action: 'deny' }; });

  mainWindow.once('ready-to-show', () => mainWindow.show());

  // Ilha Dinâmica acionada ao minimizar ou ocultar
  mainWindow.on('minimize', () => {
    if (!isRestoring) showIsland();
  });

  mainWindow.on('restore', () => {
    hideIsland();
  });

  mainWindow.on('show', () => {
    if (!mainWindow.isMinimized()) hideIsland();
  });

  mainWindow.on('hide', () => {
    if (!isRestoring && mainWindow && !mainWindow.isDestroyed()) showIsland();
  });

  mainWindow.webContents.on('before-input-event', (_e, input) => {
    if (input.type === 'keyDown' && input.key === 'F12') mainWindow.webContents.toggleDevTools();
    if (input.type === 'keyDown' && input.key === 'F5') mainWindow.webContents.reload();
  });

  mainWindow.on('closed', () => {
    mainWindow = null;
    if (islandWindow && !islandWindow.isDestroyed()) {
      islandWindow.close();
    }
  });

  loadUi();
}

// Window IPC handlers
ipcMain.on('window:minimize', () => mainWindow?.minimize());
ipcMain.on('window:maximize', () => { if (mainWindow?.isMaximized()) mainWindow.unmaximize(); else mainWindow?.maximize(); });
ipcMain.on('window:close', () => mainWindow?.close());
ipcMain.on('window:alwaysOnTop', (_e, flag) => mainWindow?.setAlwaysOnTop(!!flag));
ipcMain.on('open:external', (_e, url) => { if (/^https?:\/\//.test(url)) shell.openExternal(url); });

function postApiJson(apiPath, bodyObj, timeoutMs = 45000) {
  return new Promise((resolve, reject) => {
    const payload = JSON.stringify(bodyObj || {});
    const ctx = appContext();
    const u = new URL(`${ctx.apiUrl}${apiPath}`);
    const headers = {
      'Content-Type': 'application/json',
      'Content-Length': Buffer.byteLength(payload),
    };
    if (ctx.token) headers['X-Jarvis-Token'] = ctx.token;

    const req = http.request({
      hostname: u.hostname,
      port: u.port,
      path: u.pathname + u.search,
      method: 'POST',
      headers,
      timeout: timeoutMs,
    }, (res) => {
      const chunks = [];
      res.on('data', (c) => chunks.push(c));
      res.on('end', () => {
        const raw = Buffer.concat(chunks).toString('utf8');
        try {
          const parsed = JSON.parse(raw || '{}');
          if (res.statusCode >= 400) {
            return reject(new Error(parsed.error || `HTTP ${res.statusCode}`));
          }
          resolve(parsed);
        } catch (err) {
          reject(err);
        }
      });
    });
    req.on('error', reject);
    req.on('timeout', () => { req.destroy(new Error('Timeout na API do Jarvis')); });
    req.write(payload);
    req.end();
  });
}

function toggleDictation() {
  const cfg = readSettings();
  if (cfg.dictation && cfg.dictation.enabled === false) return;

  if (dictationHideTimer) {
    clearTimeout(dictationHideTimer);
    dictationHideTimer = null;
  }

  if (!dictationActive) {
    islandVisibleBeforeDictation = !!(islandWindow && !islandWindow.isDestroyed() && islandWindow.isVisible());
    showIsland();
    dictationActive = true;
    const sendStart = () => islandWindow?.webContents.send('dictation:toggle', { action: 'start' });
    if (islandWindow && islandWindow.webContents.isLoading()) {
      islandWindow.webContents.once('did-finish-load', () => setTimeout(sendStart, 80));
    } else {
      sendStart();
    }
  } else {
    dictationActive = false;
    islandWindow?.webContents.send('dictation:toggle', { action: 'stop' });
  }
}

function showRegionResultWindow(resultData, disp) {
  if (regionResultWindow && !regionResultWindow.isDestroyed()) {
    regionResultWindow.close();
  }
  const wa = (disp || screen.getPrimaryDisplay()).workArea;
  const w = Math.min(460, wa.width - 40);
  const h = Math.min(340, wa.height - 40);
  const x = Math.round(wa.x + wa.width - w - 24);
  const y = Math.round(wa.y + wa.height - h - 24);

  regionResultWindow = new BrowserWindow({
    width: w,
    height: h,
    x,
    y,
    frame: false,
    transparent: true,
    alwaysOnTop: true,
    skipTaskbar: true,
    resizable: true,
    backgroundColor: '#00000000',
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
    },
  });
  regionResultWindow.setAlwaysOnTop(true, 'screen-saver');
  regionResultWindow.loadFile(path.join(__dirname, 'src', 'region_result.html'));
  regionResultWindow.webContents.once('did-finish-load', () => {
    regionResultWindow?.webContents.send('vision:region-result', {
      ...resultData,
      ui: readSettings().ui || {},
    });
  });
  regionResultWindow.on('closed', () => { regionResultWindow = null; });
}

function openRegionOverlay() {
  if (regionWindow && !regionWindow.isDestroyed()) {
    regionWindow.focus();
    return;
  }
  if (regionResultWindow && !regionResultWindow.isDestroyed()) {
    regionResultWindow.close();
  }

  const cursor = screen.getCursorScreenPoint();
  const disp = screen.getDisplayNearestPoint(cursor);
  activeRegionDisplay = disp;

  regionWindow = new BrowserWindow({
    x: disp.bounds.x,
    y: disp.bounds.y,
    width: disp.bounds.width,
    height: disp.bounds.height,
    frame: false,
    transparent: true,
    alwaysOnTop: true,
    skipTaskbar: true,
    resizable: false,
    movable: false,
    fullscreenable: false,
    hasShadow: false,
    backgroundColor: '#00000000',
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
    },
  });

  regionWindow.setAlwaysOnTop(true, 'screen-saver');
  regionWindow.loadFile(path.join(__dirname, 'src', 'region_overlay.html'));
  regionWindow.webContents.once('did-finish-load', () => {
    regionWindow?.webContents.send('region:init', {
      displayBounds: disp.bounds,
      scaleFactor: disp.scaleFactor || 1,
      ui: readSettings().ui || {},
    });
    regionWindow?.focus();
  });
  regionWindow.on('closed', () => { regionWindow = null; });
}

// Dynamic Island IPC handlers
ipcMain.on('island:restore-main', () => {
  showMain();
});

ipcMain.on('island:close', () => {
  hideIsland();
});

ipcMain.on('island:mouse-enter', () => {
  if (islandWindow && !islandWindow.isDestroyed()) {
    islandWindow.setIgnoreMouseEvents(false);
  }
});

ipcMain.on('island:mouse-leave', () => {
  if (islandWindow && !islandWindow.isDestroyed()) {
    islandWindow.setIgnoreMouseEvents(true, { forward: true });
  }
});

// Dictation & Draw-to-Focus IPC handlers
ipcMain.on('dictation:finished', () => {
  dictationActive = false;
  if (!islandVisibleBeforeDictation) {
    dictationHideTimer = setTimeout(() => {
      if (!dictationActive) hideIsland();
    }, 1800);
  }
});

ipcMain.on('vision:start-region', () => {
  openRegionOverlay();
});

ipcMain.on('region:cancel', () => {
  if (regionWindow && !regionWindow.isDestroyed()) regionWindow.close();
});

ipcMain.on('region-result:close', () => {
  if (regionResultWindow && !regionResultWindow.isDestroyed()) regionResultWindow.close();
});

ipcMain.on('clipboard:copy', (_e, text) => {
  if (typeof text === 'string' && text) clipboard.writeText(text);
});

ipcMain.on('region:submit', async (_e, payload) => {
  const disp = activeRegionDisplay || screen.getPrimaryDisplay();
  const rect = payload?.rect || {};
  let physRect = null;
  try {
    if (regionWindow && !regionWindow.isDestroyed() && rect.width > 5 && rect.height > 5) {
      physRect = screen.dipToScreenRect(regionWindow, {
        x: Math.round(disp.bounds.x + rect.x),
        y: Math.round(disp.bounds.y + rect.y),
        width: Math.round(rect.width),
        height: Math.round(rect.height),
      });
    }
  } catch (err) {
    const sf = disp.scaleFactor || 1;
    physRect = {
      x: Math.round((disp.bounds.x + (rect.x || 0)) * sf),
      y: Math.round((disp.bounds.y + (rect.y || 0)) * sf),
      width: Math.round((rect.width || 0) * sf),
      height: Math.round((rect.height || 0) * sf),
    };
  }

  if (regionWindow && !regionWindow.isDestroyed()) {
    regionWindow.close();
  }

  // Aguarda o compositor do Windows remover o overlay antes do screenshot
  await new Promise((r) => setTimeout(r, 170));

  const regionPayload = {
    ...(payload?.normalized || {}),
    ...(physRect ? { phys_rect: physRect } : {}),
  };
  const mode = payload?.mode === 'ocr' ? 'ocr' : 'analyze';
  const query = payload?.query || 'Analise esta região da tela.';

  try {
    const res = mode === 'ocr'
      ? await postApiJson('/api/ai/ocr', { region: regionPayload })
      : await postApiJson('/api/ai/screen', {
          query,
          region: regionPayload,
          audio_base64: payload?.audio_base64 || '',
          audio_mime: payload?.audio_mime || 'audio/webm',
        });

    const out = {
      mode,
      query: payload?.audio_base64 ? '(pergunta por voz)' : query,
      text: mode === 'ocr' ? (res.text || '') : (res.result || ''),
    };
    showRegionResultWindow(out, disp);
    if (mainWindow && !mainWindow.isDestroyed()) {
      mainWindow.webContents.send('vision:region-result', out);
    }
  } catch (err) {
    showRegionResultWindow({ mode, query, error: `Falha ao analisar seleção: ${err.message}` }, disp);
  }
});

const gotLock = app.requestSingleInstanceLock();
if (!gotLock) {
  app.quit();
} else {
  app.on('second-instance', () => {
    if (mainWindow) {
      if (mainWindow.isMinimized()) mainWindow.restore();
      mainWindow.show();
      mainWindow.focus();
      hideIsland();
    }
  });

  app.whenReady().then(() => {
    createWindow();
    createIslandWindow();
    createTray();

    try {
      const cfg = readSettings();
      const dCfg = cfg.dictation || {};
      globalShortcut.register('CommandOrControl+Shift+J', () => {
        if (!mainWindow) return createWindow();
        if (mainWindow.isVisible() && !mainWindow.isMinimized()) {
          mainWindow.hide();
        } else {
          showMain();
        }
      });
      globalShortcut.register(dCfg.hotkey || 'CommandOrControl+Shift+D', toggleDictation);
      globalShortcut.register(dCfg.region_hotkey || 'CommandOrControl+Shift+S', openRegionOverlay);
    } catch (e) { console.error('[GUI] atalho global:', e); }
  });
}

app.on('will-quit', () => {
  globalShortcut.unregisterAll();
  if (tray) {
    tray.destroy();
    tray = null;
  }
});
app.on('window-all-closed', () => {
  const cfg = readSettings();
  if (cfg.system && cfg.system.shutdown_on_gui_close) {
    const ctx = appContext();
    const headers = { 'Content-Type': 'application/json' };
    if (ctx.token) headers['X-Jarvis-Token'] = ctx.token;
    const req = http.request(`${API_BASE}/api/system/shutdown`, { method: 'POST', headers });
    req.on('error', () => {});
    req.end('{}');
  }
  app.quit();
});
