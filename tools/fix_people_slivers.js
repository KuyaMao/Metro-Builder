/* Removes the stretched "shard" triangles some Low Poly People figures have between the forearm and the body (left over when
   the export lowered the arms from the T-pose: the skin between the arm and the side stayed joined, so thin triangles were
   pulled out beside the elbows). A forearm or the lower half of an upper arm never joins the torso on a real body.
   Usage: node tools/fix_people_slivers.js game/modelpack.js */
const fs=require('fs'),f=process.argv[2],s=fs.readFileSync(f,'utf8'),i0=s.indexOf('window.PEOPLEPACK=')+18,i1=s.lastIndexOf(';');
const P=JSON.parse(s.slice(i0,i1));
for(const id in P.c){const c=P.c[id],J=P.J[id],vb=Buffer.from(c.v,'base64'),idx=new Uint16Array(Buffer.from(c.i,'base64').buffer.slice(0));
  const y=i=>c.mn[1]+(vb.readInt16LE(i*14+2)+32768)/65535*(c.mx[1]-c.mn[1]),seg=i=>vb[i*14+10],keep=[];let cut=0;
  for(let t=0;t<idx.length;t+=3){const T=[idx[t],idx[t+1],idx[t+2]],S=T.map(seg),body=S.map(x=>x<=1);
    const bad=body.some(x=>x)&&!body.every(x=>x)&&S.some((x,k)=>x===9||x===11||((x===8||x===10)&&y(T[k])<J.el[1]+.004));
    if(bad)cut++;else keep.push(...T);}
  c.i=Buffer.from(new Uint16Array(keep).buffer).toString('base64');console.log(id,'removed',cut);}
fs.writeFileSync(f,s.slice(0,i0)+JSON.stringify(P)+s.slice(i1));
