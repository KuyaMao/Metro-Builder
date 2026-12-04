// Metro Builder: the one bridge the game page gets – Spotify app control for the radio (see main.js)
const { contextBridge, ipcRenderer } = require('electron');
contextBridge.exposeInMainWorld('mbSpotify', { cmd: line => ipcRenderer.invoke('mb-spotify', String(line)) });
