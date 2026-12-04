// Metro Builder for Windows: a full-screen window around the offline game file.
const { app, BrowserWindow, Menu, globalShortcut, shell } = require('electron');
const path = require('path');

// use the fast graphics card and keep WebGL on even on older drivers
app.commandLine.appendSwitch('force_high_performance_gpu');
app.commandLine.appendSwitch('ignore-gpu-blocklist');
app.commandLine.appendSwitch('enable-gpu-rasterization');

function createWindow() {
  const win = new BrowserWindow({
    width: 1600, height: 900, minWidth: 1024, minHeight: 640,
    backgroundColor: '#0f2a30', title: 'Metro Builder', show: false, autoHideMenuBar: true,
    fullscreen: true,
    webPreferences: { backgroundThrottling: false, spellcheck: false, contextIsolation: true, v8CacheOptions: 'bypassHeatCheck' }
  });
  Menu.setApplicationMenu(null);
  win.loadFile(path.join(__dirname, 'app', 'index.html'));
  // full screen by default (F11 toggles); shown as soon as the first frame is ready
  win.once('ready-to-show', () => { win.setFullScreen(true); win.show(); });
  // F11: full screen on/off (leaving full screen keeps the window maximised)
  win.webContents.on('before-input-event', (e, input) => {
    if (input.type === 'keyDown' && input.key === 'F11') { const f = !win.isFullScreen(); win.setFullScreen(f); if (!f) win.maximize(); e.preventDefault(); }
  });
  // links open nothing inside the game window; Spotify links (from the radio) go to the Spotify app, or the browser without it
  win.webContents.setWindowOpenHandler(({ url }) => {
    if (/^spotify:(playlist|album|track|artist|show|episode):[A-Za-z0-9]+$/.test(url) || /^https:\/\/(open|accounts)\.spotify\.com\//.test(url)) shell.openExternal(url).catch(() => { const m = url.match(/^spotify:(\w+):(\w+)$/); if (m) shell.openExternal('https://open.spotify.com/' + m[1] + '/' + m[2]).catch(() => {}); });
    return { action: 'deny' };
  });
}

app.whenReady().then(createWindow);
app.on('window-all-closed', () => app.quit());
