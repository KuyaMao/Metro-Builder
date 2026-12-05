// the game's own Spotify player: page served with its key, token handed out, device id reported back, errors passed on
const http=require('http');const EventEmitter=require('events');const mk=require('../windows/spPlayer.js');
let fails=0;const ok=(c,m)=>{if(!c){fails++;console.log('FAIL',m);}};
const get=(u,o={})=>new Promise(r=>{const q=http.request(u,o,res=>{let b='';res.on('data',d=>b+=d);res.on('end',()=>r({s:res.statusCode,b}));});if(o.body)q.write(o.body);q.end();});
(async()=>{
  // browser lookup: Edge first, then Chrome
  const env={'ProgramFiles(x86)':'C:\\PF86',ProgramFiles:'C:\\PF',LOCALAPPDATA:'C:\\L'};
  ok(/msedge/.test(mk.findBrowser(env,f=>/Edge/.test(f))),'edge found');ok(/chrome/.test(mk.findBrowser(env,f=>/Chrome/.test(f))),'chrome found');ok(mk.findBrowser(env,()=>false)===null,'no browser');
  let spawned=null,hid=0;const fake=(exe,args)=>{const p=new EventEmitter();p.kill=()=>p.emit('exit');spawned={exe,args,p};
    const url=args.find(a=>a.startsWith('--app=')).slice(6);
    setTimeout(async()=>{const pg=await get(url);ok(pg.s===200&&/sdk\.scdn\.co\/spotify-player\.js/.test(pg.b),'player page');
      const k=new URL(url).searchParams.get('k');const t=await get(`http://127.0.0.1:${new URL(url).port}/token?k=${k}`);ok(JSON.parse(t.b).access==='TOKEN1','token');
      const bad=await get(`http://127.0.0.1:${new URL(url).port}/token?k=nope`);ok(bad.s===403,'wrong key refused');
      await get(`http://127.0.0.1:${new URL(url).port}/state?k=${k}`,{method:'POST',body:JSON.stringify({ev:'ready',id:'DEV9'})});},100);return p;};
  const P=mk({getAccess:async()=>'TOKEN1',dataDir:require('os').tmpdir()+'/mbsp-test',spawnImpl:fake,browser:()=>'C:\\Edge\\msedge.exe',hide:()=>hid++});
  const r=await P.start(5000);ok(r.ok&&r.id==='DEV9','ready with device id '+JSON.stringify(r));ok(hid===1,'window hidden');
  ok(spawned.args.includes('--autoplay-policy=no-user-gesture-required')&&spawned.args.some(a=>a.startsWith('--user-data-dir=')),'browser flags');
  const r2=await P.start(1000);ok(r2.ok&&r2.id==='DEV9','second start reuses player');
  P.stop();ok(!P.status().running,'stopped');
  // a Spotify account error (not Premium) comes back as an error, not a wait
  const fake2=(exe,args)=>{const p=new EventEmitter();p.kill=()=>{};const url=args.find(a=>a.startsWith('--app=')).slice(6),k=new URL(url).searchParams.get('k');
    setTimeout(()=>get(`http://127.0.0.1:${new URL(url).port}/state?k=${k}`,{method:'POST',body:JSON.stringify({ev:'account_error',msg:'premium'})}),100);return p;};
  const P2=mk({getAccess:async()=>'T',dataDir:require('os').tmpdir()+'/mbsp-test2',spawnImpl:fake2,browser:()=>'x'});
  const e=await P2.start(5000);ok(!e.ok&&e.err==='account','account error '+JSON.stringify(e));P2.stop();
  const P3=mk({getAccess:async()=>'T',dataDir:'/tmp/x',spawnImpl:fake2,browser:()=>null});ok((await P3.start(500)).err==='no-browser','no browser reported');P3.stop();
  console.log(fails?fails+' failed':'all Spotify player checks passed');process.exit(fails?1:0);})();
