/* Re-marks which parts of each Low Poly People figure take the person's own colours: skin (1), hair (2), top (3), bottom (4).
   The first export guessed the skin from the back of the head (the figures face +z, the guess looked at the wrong side), so hair
   was coloured as skin, faces as hair, bare arms as the shirt and bare legs as trousers. Here each role is found from where it is
   on the body: skin = the colour of the hands, hair = the main other colour of the head, top = the main colour of the chest front,
   bottom = the main colour of the thighs. Figures dressed for the beach or in underwear get street clothes: the bare midriff
   becomes part of the top and bare thighs part of the trousers (leggings); an open jacket over a bare chest gets a shirt.
   Usage: node tools/fix_people_roles.js game/modelpack.js */
const fs=require('fs'),f=process.argv[2],s=fs.readFileSync(f,'utf8'),i0=s.indexOf('window.PEOPLEPACK=')+18,i1=s.lastIndexOf(';');
const P=JSON.parse(s.slice(i0,i1));
const COVER={wL01a:{torso:'top',legs:'bot'},wL01b:{torso:'top'},mL01b:{torso:'shirt'}};
const lin=v=>Math.pow(v,1/2.2),key=p=>p.slice(0,3).map(v=>Math.round(lin(v)*255)).join(',');
for(const id in P.c){const c=P.c[id],vb=Buffer.from(c.v,'base64'),n=c.n,J=P.J[id];
  const V=[];for(let i=0;i<n;i++){const o=i*14,p=[0,1,2].map(k=>c.mn[k]+(vb.readInt16LE(o+k*2)+32768)/65535*(c.mx[k]-c.mn[k]));V.push({o,p,seg:vb[o+10],seg2:vb[o+11],col:c.pal[vb[o+9]].slice(0,3)});}
  const top=(flt)=>{const m={};for(const v of V)if(flt(v)){const k=key(v.col);m[k]=(m[k]||0)+1;}return Object.entries(m).sort((a,b)=>b[1]-a[1]).map(e=>e[0]);};
  const skin=top(v=>(v.seg===9||v.seg===11)&&v.p[1]<J.el[1]-.012)[0];
  const head=top(v=>v.seg===1&&v.p[1]>.108).filter(k=>k!==skin),hair=head[0];
  const chest=top(v=>(v.seg===1||v.seg===0)&&v.p[1]>.072&&v.p[1]<.095&&v.p[2]>.001).filter(k=>k!==skin&&k!==hair),tp=chest[0];
  const thigh=top(v=>(v.seg===2||v.seg===5)&&v.p[1]>.04&&v.p[1]<.056).filter(k=>k!==skin),bt=thigh[0];
  const cv=COVER[id]||{};const out=[];
  for(const v of V){const k=key(v.col);let role=0,col=v.col;
    if(k===skin){role=1;
      const y=v.p[1],torso=(v.seg===0||v.seg===1)&&y>J.hip[1]-.006&&y<.094;
      const leg=(v.seg===0||v.seg===2||v.seg===3||v.seg===5||v.seg===6)&&y>J.ank[1]+.004&&y<=J.hip[1]+.004&&!torso;
      if(torso&&cv.torso==='top')role=3;else if(torso&&cv.torso==='shirt'){role=0;col=[.88,.88,.86];}
      else if(leg&&cv.legs==='bot')role=4;}
    else if(k===hair)role=2;
    // one colour for top and trousers or skirt: the part on the legs and below the waist is the bottom
    else if(k===tp&&k===bt)role=(v.seg!==1&&v.seg<8&&v.p[1]<=J.hip[1]+.004)?4:3;else if(k===tp)role=3;else if(k===bt)role=4;
    out.push([col,role]);}
  const pal=[],pidx={};
  out.forEach(([col,role],i)=>{const kk=key(col)+'|'+role;if(!(kk in pidx)){pidx[kk]=pal.length;pal.push([col[0],col[1],col[2],role]);}vb[V[i].o+9]=pidx[kk];});
  c.pal=pal;c.v=vb.toString('base64');
  console.log(id,'skin',skin,'hair',hair,'top',tp,'bottom',bt,cv.torso||'',cv.legs||'');}
fs.writeFileSync(f,s.slice(0,i0)+JSON.stringify(P)+s.slice(i1));
