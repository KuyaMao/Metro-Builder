// Metro Builder for Windows: a full-screen window around the offline game file.
const { app, BrowserWindow, Menu, globalShortcut, shell, ipcMain } = require('electron');
const path = require('path');
const fs = require('fs');
const { spawn } = require('child_process');

// Spotify in the radio: the game controls the Spotify desktop app (full songs, its own shuffle and repeat) through Windows' media
// session, with a small PowerShell helper (smtc.ps1) that keeps running and answers one JSON line per command
let sp = null, spBuf = '', spQ = [];
function spStart() {
  if (sp || process.platform !== 'win32') return sp;
  try {
    const f = path.join(app.getPath('temp'), 'metrobuilder-smtc.ps1');
    fs.writeFileSync(f, fs.readFileSync(path.join(__dirname, 'smtc.ps1')));
    sp = spawn('powershell.exe', ['-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File', f], { windowsHide: true });
    sp.stdout.setEncoding('utf8');
    sp.stdout.on('data', d => { spBuf += d; let i; while ((i = spBuf.indexOf('\n')) >= 0) { const l = spBuf.slice(0, i).trim(); spBuf = spBuf.slice(i + 1); if (!l) continue; const q = spQ.shift(); if (q) { clearTimeout(q.t); try { q.res(JSON.parse(l)); } catch (e) { q.res({ ok: false, err: 'bad answer' }); } } } });
    const dead = () => { sp = null; spBuf = ''; for (const q of spQ.splice(0)) { clearTimeout(q.t); q.res({ ok: false, err: 'helper stopped' }); } };
    sp.on('exit', dead); sp.on('error', dead);
  } catch (e) { sp = null; }
  return sp;
}
function spCmd(line) {
  return new Promise(res => {
    if (!spStart()) return res({ ok: false, err: 'unavailable' });
    const q = { res, t: setTimeout(() => { const i = spQ.indexOf(q); if (i >= 0) spQ.splice(i, 1); res({ ok: false, err: 'timeout' }); }, 9000) };
    spQ.push(q); sp.stdin.write(line.replace(/[\r\n]/g, ' ') + '\n');
  });
}
const SP_CMD = /^(state|toggle|play|pause|next|prev|shuffle (on|off)|repeat (none|list|track)|seek \d+(\.\d+)?)$/;
ipcMain.handle('mb-spotify', async (e, line) => {
  const win = BrowserWindow.fromWebContents(e.sender);
  if (typeof line !== 'string') return { ok: false, err: 'bad command' };
  // open a playlist / album / track in the Spotify app (it starts it if nothing else is playing)
  const m = line.match(/^open spotify:(playlist|album|track|artist|show|episode):([A-Za-z0-9]{10,40})$/);
  // start the Spotify app in the background (the game stays in front): it then shows up as a device the radio can play on
  const back = () => { for (const t of [1200, 3000, 6000]) setTimeout(() => { if (win && !win.isDestroyed()) win.focus(); }, t); };
  if (line === 'launch' || m) spUsed.smtc = true;
  if (line === 'launch') { try { await shell.openExternal('spotify:'); back(); return { ok: true }; } catch (er) { return { ok: false, err: 'no-app' }; } }
  if (m) { try { await shell.openExternal('spotify:' + m[1] + ':' + m[2]); back(); return { ok: true }; } catch (er) { shell.openExternal('https://open.spotify.com/' + m[1] + '/' + m[2]).catch(() => {}); return { ok: false, err: 'no-app' }; } }
  if (!SP_CMD.test(line)) return { ok: false, err: 'bad command' };
  if (/^(play|toggle)$/.test(line)) spUsed.smtc = true;
  const r = await spCmd(line);
  // a shuffle / repeat sent as keys to the Spotify window: bring the game back to the front
  if (r && r.via === 'keys' && win && !win.isDestroyed()) setTimeout(() => { if (!win.isDestroyed()) { win.focus(); if (!win.isFullScreen()) win.show(); } }, 250);
  return r;
});

// Spotify Premium (any device) through the Web API: the player's own Client ID, PKCE sign-in, refresh token kept encrypted on this PC
let spApi = null;
function spotifyApi() {
  if (spApi) return spApi;
  const { safeStorage } = require('electron');
  const f = path.join(app.getPath('userData'), 'spotify-auth.bin');
  const store = {
    load: () => { if (!fs.existsSync(f)) return null; const b = fs.readFileSync(f); const t = safeStorage.isEncryptionAvailable() ? safeStorage.decryptString(b) : b.toString('utf8'); return JSON.parse(t); },
    save: t => { if (!t) { try { fs.unlinkSync(f); } catch (e) {} return; } const j = JSON.stringify(t); fs.writeFileSync(f, safeStorage.isEncryptionAvailable() ? safeStorage.encryptString(j) : Buffer.from(j, 'utf8')); }
  };
  spApi = require('./spotifyApi.js')({ store, openUrl: u => shell.openExternal(u) });
  return spApi;
}
ipcMain.handle('mb-spapi', async (e, o) => {
  o = o || {};
  try {
    const S = spotifyApi();
    if (o.op === 'host') return { ok: true, host: require('os').hostname() };   // the PC's name, as the Spotify app shows it in the device list
    if (o.op === 'player') { spUsed.api = true; return await player().start(); }   // the game's own Spotify player (no Spotify app needed)
    if (o.op === 'player-status') return player().status();
    if (o.op === 'status') return S.status();
    if (o.op === 'login') return await S.login(o.cid);
    if (o.op === 'logout') return S.logout();
    if (o.op === 'call' && /^\/me\/player\/play/.test(String(o.path || ''))) spUsed.api = true;
    if (o.op === 'call') return await S.call(String(o.method || 'GET'), String(o.path || ''), o.body);
    return { ok: false, err: 'bad request' };
  } catch (er) { return { ok: false, err: String(er && er.message || er) }; }
});

// the game's own Spotify player: Spotify's Web Playback SDK in an Edge app window kept out of sight (see spPlayer.js)
let spPl = null;
function player() {
  if (spPl) return spPl;
  const hide = () => { if (process.platform !== 'win32') return; for (const t of [300, 1500]) setTimeout(() => { try {
    spawn('powershell.exe', ['-NoProfile', '-NonInteractive', '-Command', "Add-Type -Name W -Namespace U -MemberDefinition '[DllImport(\"user32.dll\")] public static extern bool ShowWindow(IntPtr h,int c);'; Get-Process msedge,chrome -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowTitle -like 'Metro Builder player*' } | ForEach-Object { [U.W]::ShowWindow($_.MainWindowHandle,0) | Out-Null }"], { windowsHide: true, stdio: 'ignore' });
  } catch (e) {} }, t); };
  spPl = require('./spPlayer.js')({ getAccess: () => spotifyApi().access(), dataDir: path.join(app.getPath('userData'), 'spotify-player'), hide });
  return spPl;
}

// the game's player windows left behind (after a crash): any Edge/Chrome running with the player's own profile folder
function killPlayerBrowsers(sync = true) {
  if (process.platform !== 'win32') return;
  try { require('child_process')[sync ? 'spawnSync' : 'spawn']('powershell.exe', ['-NoProfile', '-NonInteractive', '-Command', "Get-CimInstance Win32_Process -Filter \"Name='msedge.exe' OR Name='chrome.exe'\" | Where-Object { $_.CommandLine -like '*MetroBuilder*spotify-player*' -or $_.CommandLine -like '*Metro Builder*spotify-player*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"], sync ? { windowsHide: true, timeout: 5000 } : { windowsHide: true, stdio: 'ignore' }); } catch (e) {}
}
// leaving the game stops the music it started: Spotify is paused (on whatever device it plays), the game's player closes
let spUsed = { api: false, smtc: false }, quitting = false;
app.on('before-quit', e => {
  if (quitting) return;
  quitting = true;
  const done = () => { if (spPl) spPl.stop(); killPlayerBrowsers(); if (sp) try { sp.kill(); } catch (er) {} };
  if (!spUsed.api && !spUsed.smtc) { done(); return; }
  e.preventDefault();
  const pauses = [];
  if (spUsed.api && spApi && spApi.status().on) pauses.push(spApi.call('PUT', '/me/player/pause').catch(() => {}));
  if (spUsed.smtc && sp) pauses.push(spCmd('pause').catch(() => {}));
  Promise.race([Promise.all(pauses), new Promise(r => setTimeout(r, 3000))]).then(() => { done(); app.quit(); });
});
app.whenReady().then(() => killPlayerBrowsers(false));

// use the fast graphics card and keep WebGL on even on older drivers
app.commandLine.appendSwitch('force_high_performance_gpu');
app.commandLine.appendSwitch('ignore-gpu-blocklist');
app.commandLine.appendSwitch('enable-gpu-rasterization');

function createWindow() {
  const win = new BrowserWindow({
    width: 1600, height: 900, minWidth: 1024, minHeight: 640,
    backgroundColor: '#0f2a30', title: 'Metro Builder', show: false, autoHideMenuBar: true, icon: path.join(__dirname, 'build', 'icon.png'),
    fullscreen: true,
    webPreferences: { backgroundThrottling: false, spellcheck: false, contextIsolation: true, v8CacheOptions: 'bypassHeatCheck', preload: path.join(__dirname, 'preload.js') }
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
    // the game's own release page (update notice) opens in the browser
    if (/^https:\/\/github\.com\/KuyaMao\/Metro-Builder\/releases(\/|$)/.test(url)) { shell.openExternal(url).catch(() => {}); return { action: 'deny' }; }
    if (/^spotify:(playlist|album|track|artist|show|episode):[A-Za-z0-9]+$/.test(url) || /^https:\/\/(open|accounts)\.spotify\.com\//.test(url)) shell.openExternal(url).catch(() => { const m = url.match(/^spotify:(\w+):(\w+)$/); if (m) shell.openExternal('https://open.spotify.com/' + m[1] + '/' + m[2]).catch(() => {}); });
    return { action: 'deny' };
  });
}

app.whenReady().then(createWindow);

// ---- self-update (installed game only): electron-updater reads latest.yml from the newest GitHub release, downloads the new
// installer in the background and installs it when the game closes, or straight away if the player taps "Restart now".
// The no-install MetroBuilder.exe (portable) can't replace itself, so it only gets the download banner from the game page.
let upd = null;
function updater() {
  if (upd !== null) return upd;
  upd = false;
  if (!app.isPackaged || process.env.PORTABLE_EXECUTABLE_FILE) return upd;
  try {
    const { autoUpdater } = require('electron-updater');
    autoUpdater.autoDownload = true; autoUpdater.autoInstallOnAppQuit = true; autoUpdater.allowDowngrade = false;
    const tell = msg => { for (const w of BrowserWindow.getAllWindows()) w.webContents.send('mb-upd', msg); };
    autoUpdater.on('update-available', i => tell({ s: 'available', v: i.version }));
    autoUpdater.on('update-not-available', () => tell({ s: 'none' }));
    autoUpdater.on('download-progress', p => tell({ s: 'progress', pct: Math.round(p.percent || 0) }));
    autoUpdater.on('update-downloaded', i => tell({ s: 'ready', v: i.version }));
    autoUpdater.on('error', er => tell({ s: 'error', err: String(er && er.message || er).slice(0, 200) }));
    upd = autoUpdater;
  } catch (er) { upd = false; }
  return upd;
}
ipcMain.handle('mb-upd-check', async () => { const u = updater(); if (!u) return { ok: false, why: 'not-installed' }; try { await u.checkForUpdates(); return { ok: true }; } catch (er) { return { ok: false, why: String(er && er.message || er) }; } });
ipcMain.handle('mb-upd-install', async () => { const u = updater(); if (!u) return { ok: false }; setImmediate(() => u.quitAndInstall(true, true)); return { ok: true }; });
app.on('window-all-closed', () => app.quit());
