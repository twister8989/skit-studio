import fs from 'fs';
const mod=new WebAssembly.Module(fs.readFileSync(process.argv[2]));console.log('imports',WebAssembly.Module.imports(mod).length);
const e=new WebAssembly.Instance(mod,{}).exports; e.__wasm_call_ctors?.();
const enc=new TextEncoder(),dec=new TextDecoder(); const u8=()=>new Uint8Array(e.memory.buffer);
const str=(s,f)=>{const b=enc.encode(s);const p=e.blood_alloc(b.length||1,16)>>>0;u8().set(b,p);const r=f(p,b.length);e.blood_free(p,b.length||1);return r};
const h=e.skit_new(); const read=()=>{const n=e.skit_len(h);const p=e.blood_alloc(n||1,16)>>>0;e.skit_read(h,p,n);const s=dec.decode(u8().slice(p,p+n));e.blood_free(p,n||1);return s};
const run=(c,g=0)=>{const ok=str(JSON.stringify(c),(p,n)=>e.skit_run(h,p,n,g));const r=read();if(!ok)console.log('ERR',r.slice(0,90));return r};
const N=1000; const cmds=[];for(let i=0;i<N;i++){const nm='o'+i;cmds.push({op:'add',shape:['ball','box','ring','cylinder'][i%4],name:nm,pos:[i%32-16,.5,(i/32|0)-16],size:.6});if(i%2)cmds.push({op:'key',object:nm,time:0,pos:[i%32-16,.5,(i/32|0)-16]},{op:'key',object:nm,time:2,by:[0,2,0]})}
let t=performance.now();console.log(run(cmds));console.log('1000 objects batch',(performance.now()-t).toFixed(0),'ms');
const pct=(a,q)=>a.sort((x,y)=>x-y)[Math.min(a.length-1,a.length*q|0)].toFixed(2);
const pi=e.blood_alloc(80*N,16)>>>0,pc=e.blood_alloc(64,16)>>>0,pb=e.blood_alloc(32,16)>>>0;
for(let i=0;i<20;i++)e.skit_frame(h,i*.05,pi,20*N,pc,e.skit_meshes(h)&65535,pb,6);
const a0=e.skit_allocs();const ts=[];for(let i=0;i<600;i++){const s=performance.now();e.skit_frame(h,i*.01%2,pi,20*N,pc,e.skit_meshes(h)&65535,pb,6);ts.push(performance.now()-s)}
console.log('frame prep p50',pct(ts,.5),'p99',pct(ts,.99),'ms; allocations in 600 warm frames',e.skit_allocs()-a0);
const ed=[];for(let i=0;i<100;i++){const s=performance.now();run({op:'move',object:'o'+i*8,by:[0,.1,0]});ed.push(performance.now()-s)}console.log('one edit p50',pct(ed,.5),'p99',pct(ed,.99));
const un=[];for(let i=0;i<100;i++){const s=performance.now();e.skit_step(h,1);un.push(performance.now()-s)}console.log('undo p50',pct(un,.5),'p99',pct(un,.99));
t=performance.now();e.skit_step(h,1);console.log('undo of the 1000-object batch',(performance.now()-t).toFixed(1),'ms');e.skit_step(h,2);
t=performance.now();for(let i=0;i<20;i++)e.skit_pick(h,0,0,10,20,Math.sin(i)*.2,-.5,-1);console.log('pick',((performance.now()-t)/20).toFixed(2),'ms');
t=performance.now();e.skit_state(h);const s=read();console.log('state',(performance.now()-t).toFixed(1),'ms',s.length);
