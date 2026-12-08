/* Smooth shading for the Low Poly People figures: the pack's normals are flat (one per face), so every polygon showed as a
   hard facet on faces, arms and bodies. Each vertex gets the average normal of the faces that meet at its position, except
   across sharp creases (more than about 60 degrees, e.g. a shoe sole or a collar), which stay crisp.
   Usage: node tools/smooth_people_normals.js game/modelpack.js */
const fs=require('fs'),f=process.argv[2],s=fs.readFileSync(f,'utf8'),i0=s.indexOf('window.PEOPLEPACK=')+18,i1=s.lastIndexOf(';');
const P=JSON.parse(s.slice(i0,i1)),COS=Math.cos(60*Math.PI/180);
for(const id in P.c){const c=P.c[id],vb=Buffer.from(c.v,'base64'),n=c.n,idx=new Uint16Array(Buffer.from(c.i,'base64').buffer.slice(0));
  const pos=[],key=[];for(let i=0;i<n;i++){const o=i*14,q=[vb.readInt16LE(o),vb.readInt16LE(o+2),vb.readInt16LE(o+4)];pos.push(q.map((v,k)=>c.mn[k]+(v+32768)/65535*(c.mx[k]-c.mn[k])));key.push(q.join(','));}
  const fn=[],vf=Array.from({length:n},()=>[]);
  for(let t=0;t<idx.length;t+=3){const a=pos[idx[t]],b=pos[idx[t+1]],cc=pos[idx[t+2]],u=[b[0]-a[0],b[1]-a[1],b[2]-a[2]],v=[cc[0]-a[0],cc[1]-a[1],cc[2]-a[2]];
    const N=[u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]];fn.push(N);for(let k=0;k<3;k++)vf[idx[t+k]].push(t/3);}
  const byKey=new Map();for(let i=0;i<n;i++){(byKey.get(key[i])||byKey.set(key[i],[]).get(key[i])).push(i);}
  const unit=v=>{const l=Math.hypot(...v)||1;return v.map(x=>x/l);};let changed=0;
  for(let i=0;i<n;i++){const own=vf[i].length?unit(vf[i].reduce((s,f)=>[s[0]+fn[f][0],s[1]+fn[f][1],s[2]+fn[f][2]],[0,0,0])):null;if(!own)continue;
    const acc=[0,0,0];for(const j of byKey.get(key[i]))for(const f of vf[j]){const u=unit(fn[f]);if(u[0]*own[0]+u[1]*own[1]+u[2]*own[2]>=COS){acc[0]+=fn[f][0];acc[1]+=fn[f][1];acc[2]+=fn[f][2];}}
    const N=unit(acc);for(let k=0;k<3;k++)vb.writeInt8(Math.round(N[k]*127),i*14+6+k);changed++;}
  c.v=vb.toString('base64');console.log(id,n,'verts smoothed',changed);}
fs.writeFileSync(f,s.slice(0,i0)+JSON.stringify(P)+s.slice(i1));
