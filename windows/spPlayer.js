// Metro Builder: the game's own Spotify player (Spotify Premium), so music plays without the Spotify app.
// Spotify's Web Playback SDK only runs in the browsers Spotify supports (it refuses Electron), so the player page runs in
// Microsoft Edge (part of every Windows 10/11; Chrome if Edge is missing) in its own small app window, kept off-screen.
// The page is served from 127.0.0.1 with a one-off key; it gets its token from here and reports its device id back.
const http = require('http');
const crypto = require('crypto');
const fs = require('fs');
const path = require('path');
const { spawn } = require('child_process');

const NAME = 'Metro Builder';

function pageHtml(key) {
  return `<!doctype html><html><head><meta charset="utf-8"><title>${NAME} player</title>
<style>body{font:14px system-ui,sans-serif;background:#0f2a30;color:#fff;margin:0;display:grid;place-items:center;height:100vh;text-align:center}</style></head>
<body><div><b>${NAME} · Spotify player</b><p id="m">Starting…</p><p style="opacity:.6">This window plays the game's music. It closes with the game.</p></div>
<script>
const K=${JSON.stringify(key)};
const post=o=>fetch('/state?k='+K,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(o)}).catch(()=>{});
const say=t=>{document.getElementById('m').textContent=t;};
window.onSpotifyWebPlaybackSDKReady=()=>{
  const p=new Spotify.Player({name:${JSON.stringify(NAME)},volume:0.7,
    getOAuthToken:cb=>fetch('/token?k='+K).then(r=>r.json()).then(j=>cb(j.access||'')).catch(()=>cb(''))});
  p.addListener('ready',({device_id})=>{say('Ready');post({ev:'ready',id:device_id});});
  p.addListener('not_ready',({device_id})=>{say('Offline');post({ev:'not_ready',id:device_id});});
  for(const e of['initialization_error','authentication_error','account_error','playback_error'])p.addListener(e,({message})=>{say(e+': '+message);post({ev:e,msg:message});});
  p.connect().then(ok=>{if(!ok)post({ev:'initialization_error',msg:'connect failed'});});
  window._p=p;
};
setTimeout(()=>{if(!window.Spotify)post({ev:'initialization_error',msg:'Spotify player did not load (no internet?)'});},20000);
</script>
<script src="https://sdk.scdn.co/spotify-player.js"></script>
</body></html>`;
}

// Edge first (every Windows 10/11 has it), then Chrome
function findBrowser(env = process.env, exists = fs.existsSync) {
  const roots = [env['ProgramFiles(x86)'], env.ProgramFiles, env.LOCALAPPDATA].filter(Boolean);
  const rel = [['Microsoft', 'Edge', 'Application', 'msedge.exe'], ['Google', 'Chrome', 'Application', 'chrome.exe']];
  for (const r of rel) for (const root of roots) { const f = path.join(root, ...r); if (exists(f)) return f; }
  return null;
}

module.exports = function createPlayer({ getAccess, dataDir, spawnImpl = spawn, browser = findBrowser, hide = () => {} }) {
  let srv = null, port = 0, key = '', proc = null, dev = null, lastErr = null, waiters = [];
  const settle = () => { for (const w of waiters.splice(0)) w(); };
  function serve() {
    if (srv) return Promise.resolve();
    key = crypto.randomBytes(18).toString('hex');
    return new Promise((res, rej) => {
      srv = http.createServer(async (q, r) => {
        const u = new URL(q.url, 'http://127.0.0.1');
        if (u.searchParams.get('k') !== key) { r.writeHead(403); return r.end(); }
        if (u.pathname === '/player') { r.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store' }); return r.end(pageHtml(key)); }
        if (u.pathname === '/token') { let a = ''; try { a = await getAccess(); } catch (e) {} r.writeHead(200, { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' }); return r.end(JSON.stringify({ access: a || '' })); }
        if (u.pathname === '/state' && q.method === 'POST') {
          let b = ''; q.on('data', d => { b += d; if (b.length > 4096) q.destroy(); });
          q.on('end', () => {
            let o = {}; try { o = JSON.parse(b); } catch (e) {}
            if (o.ev === 'ready' && o.id) { dev = String(o.id); lastErr = null; hide(); }
            else if (o.ev === 'not_ready') dev = null;
            else if (o.ev) lastErr = o.ev === 'account_error' ? 'account' : o.ev === 'authentication_error' ? 'auth' : o.ev === 'playback_error' ? 'playback' : 'init';
            settle(); r.writeHead(204); r.end();
          });
          return;
        }
        r.writeHead(404); r.end();
      });
      srv.on('error', e => { srv = null; rej(e); });
      srv.listen(0, '127.0.0.1', () => { port = srv.address().port; res(); });
    });
  }
  function launch() {
    const exe = browser();
    if (!exe) return false;
    const url = `http://127.0.0.1:${port}/player?k=${key}`;
    try { fs.mkdirSync(dataDir, { recursive: true }); } catch (e) {}
    proc = spawnImpl(exe, ['--app=' + url, '--user-data-dir=' + dataDir, '--no-first-run', '--no-default-browser-check', '--disable-sync',
      '--autoplay-policy=no-user-gesture-required', '--disable-background-timer-throttling', '--disable-renderer-backgrounding', '--disable-backgrounding-occluded-windows',
      '--window-size=420,260', '--window-position=-32000,-32000',
      // sound only: no graphics card work, no extensions, one page process (keeps the game's frame rate for the game)
      '--disable-gpu', '--disable-extensions', '--disable-features=msEdgeStartupBoost,Translate,EdgeCollections', '--renderer-process-limit=1'], { windowsHide: true, stdio: 'ignore' });
    proc.on('exit', () => { proc = null; dev = null; settle(); });
    proc.on('error', () => { proc = null; lastErr = 'no-browser'; settle(); });
    return true;
  }
  // the player's device id, starting the player when it is not running (waits up to `ms`)
  async function start(ms = 25000) {
    if (dev && proc) return { ok: true, id: dev };
    try { await serve(); } catch (e) { return { ok: false, err: 'port' }; }
    lastErr = null;
    if (!proc && !launch()) return { ok: false, err: 'no-browser' };
    const t0 = Date.now();
    while (!dev && !lastErr && Date.now() - t0 < ms) await new Promise(r => { waiters.push(r); setTimeout(r, 500); });
    return dev ? { ok: true, id: dev } : { ok: false, err: lastErr || 'timeout' };
  }
  function stop() { if (proc) try { proc.kill(); } catch (e) {} proc = null; dev = null; if (srv) try { srv.close(); } catch (e) {} srv = null; }
  return { start, stop, status: () => ({ ok: true, running: !!proc, id: dev, err: lastErr }), _url: () => `http://127.0.0.1:${port}/player?k=${key}` };
};
module.exports.findBrowser = findBrowser;
