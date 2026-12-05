// Metro Builder: Spotify Premium control through the Spotify Web API (Spotify Connect), for the radio.
// Sign-in is the Authorization Code flow with PKCE (no client secret): the player's own Spotify "app" Client ID, a one-off
// listener on http://127.0.0.1:<port>/callback for the redirect, and a refresh token kept (encrypted) on this PC.
const http = require('http');
const crypto = require('crypto');

const b64url = b => b.toString('base64').replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
const SCOPES = 'streaming user-read-email user-read-private user-read-playback-state user-modify-playback-state user-read-currently-playing playlist-read-private playlist-read-collaborative user-library-read user-read-recently-played';
// streaming, user-read-email and user-read-private are what Spotify's player (Web Playback SDK) needs for the game's own player
// only what the in-game Spotify panel shows: the player, your playlists, liked songs, saved albums, recently played and search
const Q = '(\\?[A-Za-z0-9_=&%.,:+*-]*)?$';
const PATH_OK = new RegExp('^(\\/me(\\/player(\\/(play|pause|next|previous|shuffle|repeat|seek|devices|currently-playing|volume|queue|recently-played))?|\\/playlists|\\/tracks|\\/albums)?|\\/search|\\/playlists\\/[A-Za-z0-9]{10,40}(\\/items)?|\\/albums\\/[A-Za-z0-9]{10,40}(\\/tracks)?)' + Q);

function page(ok, msg) {
  return `<!doctype html><meta charset="utf-8"><title>Metro Builder · Spotify</title><body style="font:16px system-ui,sans-serif;background:#0f2a30;color:#fff;display:grid;place-items:center;height:100vh;margin:0"><div style="text-align:center;max-width:420px"><h2 style="color:${ok ? '#1ed760' : '#ff8a80'}">${ok ? 'Spotify is connected' : 'Spotify was not connected'}</h2><p>${msg}</p></div></body>`;
}

module.exports = function createSpotifyApi({ store, openUrl, fetchImpl = globalThis.fetch, accounts = 'https://accounts.spotify.com', api = 'https://api.spotify.com/v1', port = 43821, loginTimeout = 180000 }) {
  let tok = null, pending = null, refreshing = null;
  try { tok = store.load() || null; } catch (e) { tok = null; }
  const save = () => { try { store.save(tok); } catch (e) {} };

  async function token(body) {
    const r = await fetchImpl(accounts + '/api/token', { method: 'POST', headers: { 'Content-Type': 'application/x-www-form-urlencoded' }, body: new URLSearchParams(body).toString() });
    let j = null; try { j = await r.json(); } catch (e) {}
    if (!r.ok || !j || !j.access_token) throw new Error((j && (j.error_description || j.error)) || ('token http ' + r.status));
    return j;
  }
  async function refresh() {
    if (refreshing) return refreshing;
    refreshing = (async () => {
      try {
        const j = await token({ grant_type: 'refresh_token', refresh_token: tok.refresh, client_id: tok.cid });
        tok = Object.assign({}, tok, { access: j.access_token, refresh: j.refresh_token || tok.refresh, scope: j.scope || tok.scope, exp: Date.now() + Math.max(60, (j.expires_in || 3600) - 60) * 1000 });
        save();
      } catch (e) { tok = null; save(); throw new Error('signed-out'); }
      finally { refreshing = null; }
    })();
    return refreshing;
  }
  async function call(method, path, body) {
    if (!tok) return { ok: false, err: 'signed-out' };
    if (!/^(GET|PUT|POST)$/.test(method) || typeof path !== 'string' || !PATH_OK.test(path)) return { ok: false, err: 'bad request' };
    try { if (Date.now() > tok.exp) await refresh(); } catch (e) { return { ok: false, err: 'signed-out' }; }
    const go = () => fetchImpl(api + path, { method, headers: Object.assign({ Authorization: 'Bearer ' + tok.access }, body !== undefined ? { 'Content-Type': 'application/json' } : {}), body: body !== undefined ? JSON.stringify(body) : (method === 'GET' ? undefined : '') });
    let r;
    try {
      r = await go();
      if (r.status === 401) { await refresh(); r = await go(); }
    } catch (e) { return { ok: false, err: e.message === 'signed-out' ? 'signed-out' : 'network' }; }
    let text = '', j = null; try { text = await r.text(); j = text ? JSON.parse(text) : null; } catch (e) { j = null; }
    const out = { ok: r.ok, status: r.status, body: j };
    if (!r.ok) { out.err = (j && j.error && (j.error.reason || j.error.message)) || ('http ' + r.status); if (r.status === 429) out.retry = +(r.headers.get('retry-after') || 1); }
    return out;
  }
  function login(cid) {
    cid = String(cid || '').trim();
    if (!/^[0-9a-fA-F]{32}$/.test(cid)) return Promise.resolve({ ok: false, err: 'That is not a Client ID: it is 32 letters and numbers, from your app’s Settings on developer.spotify.com' });
    if (pending) return pending;
    const ver = b64url(crypto.randomBytes(48)), chal = b64url(crypto.createHash('sha256').update(ver).digest()), state = b64url(crypto.randomBytes(16));
    const redirect = `http://127.0.0.1:${port}/callback`;
    const url = accounts + '/authorize?' + new URLSearchParams({ client_id: cid, response_type: 'code', redirect_uri: redirect, code_challenge_method: 'S256', code_challenge: chal, scope: SCOPES, state }).toString();
    pending = new Promise(resolve => {
      let done = false, timer = null;
      const fin = r => { if (done) return; done = true; clearTimeout(timer); try { srv.close(); } catch (e) {} pending = null; resolve(r); };
      const srv = http.createServer(async (q, res) => {
        const u = new URL(q.url, 'http://127.0.0.1');
        if (u.pathname !== '/callback') { res.writeHead(404); res.end(); return; }
        const code = u.searchParams.get('code'), err = u.searchParams.get('error');
        if (u.searchParams.get('state') !== state || !code) {
          res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' }); res.end(page(false, err === 'access_denied' ? 'You chose not to allow it. You can close this tab.' : 'Something went wrong (' + (err || 'no code') + '). Close this tab and try Connect again in the game.'));
          return fin({ ok: false, err: err === 'access_denied' ? 'You did not allow Metro Builder to control Spotify' : 'Spotify sign-in failed: ' + (err || 'no code') });
        }
        try {
          const j = await token({ grant_type: 'authorization_code', code, redirect_uri: redirect, client_id: cid, code_verifier: ver });
          tok = { cid, access: j.access_token, refresh: j.refresh_token, exp: Date.now() + Math.max(60, (j.expires_in || 3600) - 60) * 1000, name: '', id: '', scope: j.scope || SCOPES };
          const me = await call('GET', '/me'); tok.name = (me.ok && me.body && (me.body.display_name || me.body.id)) || ''; tok.id = (me.ok && me.body && me.body.id) || ''; save();
          res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' }); res.end(page(true, 'Go back to Metro Builder: the radio now controls your Spotify. You can close this tab.'));
          fin({ ok: true, name: tok.name });
        } catch (e) {
          res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' }); res.end(page(false, 'Spotify refused the sign-in (' + e.message + '). Check the Redirect URI in your app is exactly ' + redirect));
          fin({ ok: false, err: 'Spotify refused the sign-in: ' + e.message });
        }
      });
      srv.on('error', e => fin({ ok: false, err: e.code === 'EADDRINUSE' ? 'Port ' + port + ' is busy on this PC; close other apps using it and try again' : 'Could not start the sign-in: ' + e.message }));
      srv.listen(port, '127.0.0.1', () => { Promise.resolve(openUrl(url)).catch(() => fin({ ok: false, err: 'Could not open the browser' })); });
      timer = setTimeout(() => fin({ ok: false, err: 'The sign-in took too long; try Connect again' }), loginTimeout);
    });
    return pending;
  }
  return {
    login, call,
    // a fresh access token, only for the game's own player page on this PC (spPlayer.js)
    access: async () => { if (!tok) return ''; if (Date.now() > tok.exp) await refresh(); return tok.access; },
    status: () => ({ ok: true, on: !!tok, name: (tok && tok.name) || '', id: (tok && tok.id) || '', cid: (tok && tok.cid) || '', scope: (tok && tok.scope) || '', need: tok ? SCOPES.split(' ').filter(x => !(tok.scope || '').split(' ').includes(x)) : [] }),
    logout: () => { tok = null; save(); return { ok: true }; }
  };
};
