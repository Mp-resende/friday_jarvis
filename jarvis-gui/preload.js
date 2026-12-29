/**
 * preload.js — ponte segura entre a interface e o processo principal.
 *
 * Roda em sandbox (padrão do Electron), então aqui só existe o módulo 'electron'.
 * Nada de fs/path: URL da API, token e preferências de UI vêm do main process
 * via IPC síncrono ('app:context'), resolvido uma única vez no carregamento.
 */
const { contextBridge, ipcRenderer } = require('electron');

let ctx = { apiUrl: '', token: '', ui: {} };
try {
  const fromMain = ipcRenderer.sendSync('app:context');
  if (fromMain && typeof fromMain === 'object') ctx = { ...ctx, ...fromMain };
} catch (e) {
  // main ainda não registrou o handler — segue com os padrões
}

const resolvedApiUrl = () => ctx.apiUrl || (typeof location !== 'undefined' && location.protocol.startsWith('http') ? location.origin : '');

contextBridge.exposeInMainWorld('jarvis', {
  // Controles da janela principal
  minimize: () => ipcRenderer.send('window:minimize'),
  maximize: () => ipcRenderer.send('window:maximize'),
  close: () => ipcRenderer.send('window:close'),
  alwaysOnTop: (flag) => ipcRenderer.send('window:alwaysOnTop', !!flag),
  openExternal: (url) => ipcRenderer.send('open:external', url),

  // Contexto (síncrono no carregamento, sem leitura de disco no renderer)
  token: ctx.token || '',
  apiUrl: resolvedApiUrl(),
  getApiUrl: () => resolvedApiUrl(),
  getApiToken: () => ctx.token || '',
  getUiSettings: () => ctx.ui || {},
  refreshContext: () => {
    try {
      const fresh = ipcRenderer.sendSync('app:context');
      if (fresh && typeof fresh === 'object') {
        ctx = { ...ctx, ...fresh };
        return ctx;
      }
    } catch (e) { /* mantém o cache */ }
    return ctx;
  },

  // Ilha dinâmica
  restoreMain: () => ipcRenderer.send('island:restore-main'),
  closeIsland: () => ipcRenderer.send('island:close'),
  setIslandHover: (isHovering) => ipcRenderer.send(isHovering ? 'island:mouse-enter' : 'island:mouse-leave'),
  onIslandState: (cb) => {
    const handler = (_e, data) => cb(data);
    ipcRenderer.on('island:state-update', handler);
    return () => ipcRenderer.removeListener('island:state-update', handler);
  },

  // Ditado inteligente system-wide
  onDictationToggle: (cb) => {
    const handler = (_e, data) => cb(data);
    ipcRenderer.on('dictation:toggle', handler);
    return () => ipcRenderer.removeListener('dictation:toggle', handler);
  },
  notifyDictationFinished: (payload) => ipcRenderer.send('dictation:finished', payload || {}),

  // Draw to Focus (seleção de região da tela)
  startRegionSelect: () => ipcRenderer.send('vision:start-region'),
  cancelRegionSelect: () => ipcRenderer.send('region:cancel'),
  submitRegionSelect: (payload) => ipcRenderer.send('region:submit', payload),
  onRegionInit: (cb) => {
    const handler = (_e, data) => cb(data);
    ipcRenderer.on('region:init', handler);
    return () => ipcRenderer.removeListener('region:init', handler);
  },
  onRegionResult: (cb) => {
    const handler = (_e, data) => cb(data);
    ipcRenderer.on('vision:region-result', handler);
    return () => ipcRenderer.removeListener('vision:region-result', handler);
  },
  closeRegionResult: () => ipcRenderer.send('region-result:close'),
  copyText: (text) => ipcRenderer.send('clipboard:copy', String(text || '')),
});
