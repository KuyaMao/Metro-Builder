// Metro Builder: the one bridge the game page gets – Spotify control for the radio (see main.js)
const { contextBridge, ipcRenderer } = require('electron');
contextBridge.exposeInMainWorld('mbSpotify', {
  cmd: line => ipcRenderer.invoke('mb-spotify', String(line)),   // the Spotify desktop app, through Windows' media session
  api: o => ipcRenderer.invoke('mb-spapi', o)                      // Spotify Premium on any device, through the Web API
});
