const http=require('http');const mk=require(require('path').join(__dirname,'..','windows','spotifyApi.js'));
let calls=[],tokenN=0,fails=0;const ok=(c,m)=>{if(!c){fails++;console.log('FAIL',m);}};
const srv=http.createServer((q,r)=>{let b='';q.on('data',d=>b+=d);q.on('end',()=>{calls.push([q.method,q.url,q.headers.authorization||'',b]);
  if(q.url==='/api/token'){const p=new URLSearchParams(b);tokenN++;
    if(p.get('grant_type')==='authorization_code'){if(!p.get('code_verifier')||p.get('code')!=='CODE1'){r.writeHead(400);return r.end('{"error":"invalid_grant"}');}r.writeHead(200,{'Content-Type':'application/json'});return r.end(JSON.stringify({access_token:'A1',refresh_token:'R1',expires_in:3600}));}
    if(p.get('grant_type')==='refresh_token'){r.writeHead(200);return r.end(JSON.stringify({access_token:'A2',expires_in:3600}));}}
  if(q.url==='/v1/me'){r.writeHead(200);return r.end('{"display_name":"Mao"}');}
  if(q.url.startsWith('/v1/me/player')){if(q.headers.authorization==='Bearer A1'&&q.url==='/v1/me/player/next'){r.writeHead(401);return r.end('{"error":{"status":401,"message":"expired"}}');}
    if(q.url==='/v1/me/player'&&q.method==='GET'){r.writeHead(204);return r.end();}
    if(q.url==='/v1/me/player/play'){r.writeHead(404);return r.end('{"error":{"status":404,"message":"Player command failed: No active device found","reason":"NO_ACTIVE_DEVICE"}}');}
    r.writeHead(204);return r.end();}
  r.writeHead(404);r.end();});});
srv.listen(43900,'127.0.0.1',async()=>{
  let saved=null;const store={load:()=>null,save:t=>{saved=t;}};
  const S=mk({store,port:43901,accounts:'http://127.0.0.1:43900',api:'http://127.0.0.1:43900/v1',openUrl:async u=>{const p=new URL(u);
     if(p.searchParams.get('code_challenge_method')!=='S256'||p.searchParams.get('redirect_uri')!=='http://127.0.0.1:43901/callback')throw new Error('bad url');
     setTimeout(()=>http.get('http://127.0.0.1:43901/callback?code=CODE1&state='+p.searchParams.get('state'),res=>res.resume()),50);}});
  const bid=await S.login('xyz');ok(!bid.ok,'bad id refused');
  const li=await S.login('0123456789abcdef0123456789abcdef');console.log('login',JSON.stringify(li));ok(li.ok&&li.name==='Mao','login');
  ok(S.status().on&&saved&&saved.refresh==='R1','token saved');
  ok((await S.call('GET','/me/player')).status===204,'state');
  ok((await S.call('POST','/me/player/next')).ok,'refresh after 401');
  ok((await S.call('PUT','/me/player/play',{context_uri:'spotify:playlist:x'})).err==='NO_ACTIVE_DEVICE','no device reported');
  ok((await S.call('GET','/me/playlists')).err==='bad request'&&(await S.call('DELETE','/me/player')).err==='bad request','paths limited to the player');
  // state mismatch
  const S2=mk({store:{load:()=>null,save(){}},port:43902,accounts:'http://127.0.0.1:43900',api:'http://127.0.0.1:43900/v1',openUrl:async u=>{setTimeout(()=>http.get('http://127.0.0.1:43902/callback?code=CODE1&state=WRONG',res=>res.resume()),50);}});
  ok(!(await S2.login('0123456789abcdef0123456789abcdef')).ok,'state mismatch refused');
  const S3=mk({store:{load:()=>null,save(){}},port:43903,loginTimeout:300,accounts:'http://127.0.0.1:43900',api:'http://127.0.0.1:43900/v1',openUrl:async()=>{}});
  ok(!(await S3.login('0123456789abcdef0123456789abcdef')).ok,'timeout');
  S.logout();ok(!S.status().on&&(await S.call('GET','/me/player')).err==='signed-out','logout');
  console.log(fails?fails+' failed':'all Spotify API checks passed');
  srv.close();process.exit(fails?1:0);});
