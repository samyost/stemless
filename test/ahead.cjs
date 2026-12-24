/* The display shows the notes that come. The synth looks 15 steps ahead without sound: is that what it plays later, and does its sound stay the same? node ahead.cjs */
const fs = require('fs'), vm = require('vm'), W = __dirname + '/../'; const ctx={TextEncoder,TextDecoder,WebAssembly,Int32Array,Float32Array,Int16Array,Uint16Array,Int8Array,Uint8Array}; vm.createContext(ctx); vm.runInContext(fs.readFileSync(W+'web/engine.js','utf8')+';globalThis.makeCore=makeCore;globalThis.Song=Song',ctx);
const S=JSON.parse(fs.readFileSync(W+'test/starts.json')); let bad=0,all=0,worst=0,sum=0,cnt=0;
for (const easy of [0,1]) for (const [name,p,g,x={}] of S) {
  const c=ctx.makeCore(fs.readFileSync(W+'core/core.wasm'),48000), d=ctx.makeCore(fs.readFileSync(W+'core/core.wasm'),48000); for (const k of [c,d]) { k.on(['load',{o:ctx.Song.make({p:p.flat(),g,r:x.r,s:x.s,m:x.m}),f:p.map(q=>q[11]/1000),v:g[5]}]); if (easy) k.on(['easy',1]); k.on(['b',4,1]); k.on(['b',4,0]); }
  const guess={}; let abs=-1,last=-1, same=true; for (let i=0;i<48000*20/128;i++) { c.render(128); d.render(128); for (let k=0;k<128;k++) if (c.L[k]!==d.L[k]) same=false; const s=c.snap(); if (s[1]!==last) { abs++; last=s[1]; }
    if (i%6===0) { const t=performance.now(), n=c.ahead(), e=performance.now()-t; worst=Math.max(worst,e); sum+=e; cnt++; for (let q=1;q<16;q++) { const st=(s[1]+q)&15; guess[abs+q]=guess[abs+q]||[]; guess[abs+q].push([0,1,2,3].map(ch=>[...n.subarray((ch*16+st)*4,(ch*16+st)*4+4)].join()).join('|')); } }
    }
  // the truth: run again and note what is in the history one step later
  const t=ctx.makeCore(fs.readFileSync(W+'core/core.wasm'),48000); t.on(['load',{o:ctx.Song.make({p:p.flat(),g,r:x.r,s:x.s,m:x.m}),f:p.map(q=>q[11]/1000),v:g[5]}]); if (easy) t.on(['easy',1]); t.on(['b',4,1]); t.on(['b',4,0]); abs=-1; last=-1; let prev=null, wrong=0, n=0;
  for (let i=0;i<48000*20/128;i++) { t.render(128); const s=t.snap(); if (s[1]!==last) { if (abs>=1 && guess[abs]) { const h=new Int8Array(prev.buffer,79*4,256), st=last, real=[0,1,2,3].map(ch=>[...h.subarray((ch*16+st)*4,(ch*16+st)*4+4)].join()).join('|'); for (const v of guess[abs]) { n++; if (v!==real) wrong++; } } abs++; last=s[1]; } prev=s; }
  all+=n; bad+=wrong+!same; console.log((easy?'easy ':'')+name, 'sound unchanged', same, 'guesses', n, 'wrong', wrong); if (easy && name==='With drums') break; }
console.log('time mean',(sum/cnt).toFixed(3),'ms, worst',worst.toFixed(2),'ms');
console.log(`look ahead: ${all} guesses, ${bad} wrong`); process.exit(bad ? 1 : 0);
