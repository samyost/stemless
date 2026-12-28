/* Takes a song apart: the drums, the bass, the other instruments, and the voice. split.c does the work, in some threads at the same time, so the page stays free */
const Split = (() => {
const SEG = 485100, ALL = 486400, FADE = 48510;   /* pieces of 11 seconds. Two pieces overlap for one second or a little more */
function thread(post) {                      /* the work of one thread. It gets the program and its numbers first, and then one piece after the other */
  let e, I, O; return async d => { try {
    if (d.module) { e = (await WebAssembly.instantiate(d.module, {})).exports; const B = e.memory.buffer; new Uint8Array(B, e.split_file(), e.split_size()).set(d.numbers); I = new Float32Array(B, e.split_in(), 2 * 486400); O = new Float32Array(B, e.split_out(), 2 * 486400); return post({ ready: e.split_ready() === 1 }); }
    I.fill(0); I.set(d.l); I.set(d.r, 486400); e.split_begin(); const o = [];
    for (let left = 1; left;) { left = e.split_step(); if (left < 4) { const x = new Float32Array(d.l.length); for (let i = 0; i < x.length; i++) x[i] = (O[i] + O[486400 + i]) / 2; o.push(x); } post({ step: 1 }); if (d.page) await new Promise(r => setTimeout(r)); }
    post({ k: d.k, o }, o.map(x => x.buffer));
  } catch (x) { post({ error: String(x && x.message || x) }); } };
}
const bytes = s => { if (Uint8Array.fromBase64) return Uint8Array.fromBase64(s); const b = atob(s), o = new Uint8Array(b.length); for (let i = 0; i < o.length; i++) o[i] = b.charCodeAt(i); return o; };   /* 14 million letters */
const many = () => { const c = navigator.hardwareConcurrency || 4, m = navigator.deviceMemory || 4; return Math.max(1, Math.min(4, Math.round(c / 2), Math.floor(m / 2))); };   /* threads: each one needs about 160 MB */
let stop = null;
/* l and r: the two sides of the song, 44100 samples in one second. give(parts, at, last) gets the four parts piece by piece, from the start to the end: the drums, the bass, the other instruments, the voice, each as one side */
async function run(l, r, tell, give, threads = many()) {
  const N = l.length, count = N <= SEG ? 1 : Math.ceil((N - SEG) / (SEG - FADE)) + 1, starts = Array.from({ length: count }, (_, k) => count > 1 ? Math.round(k * (N - SEG) / (count - 1)) : 0);
  let mid = 0, size = 0; for (let i = 0; i < N; i++) mid += (l[i] + r[i]) / 2; mid /= N; for (let i = 0; i < N; i++) size += ((l[i] + r[i]) / 2 - mid) ** 2; size = Math.sqrt(size / N); if (size < 1e-5) throw new Error('silent');
  const fast = bytes(Split.fast), module = await WebAssembly.compile(WebAssembly.validate(fast) ? fast : bytes(Split.plain)), numbers = bytes(Split.numbers), text = `const f = (${thread})((m, t) => postMessage(m, t)); onmessage = e => f(e.data);`;
  const piece = (x, at) => { const o = new Float32Array(Math.min(SEG, N - at)); for (let i = 0; i < o.length; i++) o[i] = (x[at + i] - mid) / size; return o; }, all = [], done = new Map(); let next = 0, ready = 0, steps = 0, url = null, end = false;
  const go = () => { while (done.has(ready)) {   /* the song is ready from the start of this piece to the start of the next one. Each sample is the average of the pieces that have it */
    const from = starts[ready], to = ready + 1 < count ? starts[ready + 1] : N, o = [0, 1, 2, 3].map(() => new Float32Array(to - from)), sum = new Float32Array(to - from);
    for (const [k, p] of done) { if (k > ready) continue; const at = starts[k], n = p[0].length; for (let i = from; i < Math.min(to, at + n); i++) { const j = i - at, w = Math.min(1, at ? (j + 1) / FADE : 1, at + n < N ? (n - j) / FADE : 1); sum[i - from] += w; for (let c = 0; c < 4; c++) o[c][i - from] += p[c][j] * w; } }
    for (const x of o) for (let i = 0; i < x.length; i++) x[i] *= size / (sum[i] || 1); ready++; for (const [k, p] of done) if (k < ready && starts[k] + p[0].length <= to) done.delete(k); give(o, from, ready === count);
  } };
  try {
    await new Promise((ok, no) => {
      stop = () => no(new Error('stopped'));
      const work = page => { let send, one; const hear = m => {
        if (end) return; if (m.error) return no(new Error(m.error)); if (m.step) { steps++; tell(steps / (15 * count)); return; }
        if (m.ready === false) return no(new Error('numbers'));
        if (m.o) { done.set(m.k, m.o); try { go(); } catch (e) { return no(e); } }
        if (ready === count) return ok(); if (next < count) { const k = next++, a = piece(l, starts[k]), b = piece(r, starts[k]); send({ k, l: a, r: b, page }, [a.buffer, b.buffer]); }
      };
        if (page) { const f = thread(m => setTimeout(hear, 0, m)); send = m => f(m); } else { one = new Worker(url); all.push(one); one.onmessage = e => hear(e.data); one.onerror = e => { e.preventDefault?.(); if (!ready && !steps && !end) { all.splice(0).forEach(w => w.terminate()); if (!work.page) { work.page = true; next = 0; work(true); } } else no(new Error('thread')); }; send = (m, t) => one.postMessage(m, t); }
        send({ module, numbers }); };
      try { url = URL.createObjectURL(new Blob([text], { type: 'text/javascript' })); for (let k = 0; k < Math.min(threads, count); k++) work(false); } catch (e) { all.splice(0).forEach(w => w.terminate()); work.page = true; work(true); }   /* a browser that allows no threads: the page does it alone, and slowly */
    });
  } finally { end = true; stop = null; all.forEach(w => w.terminate()); if (url) URL.revokeObjectURL(url); }
}
return { run, stop: () => stop && stop(), many };
})();
