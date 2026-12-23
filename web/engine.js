/* Shared by the page and the audio thread: starts the synth core (WebAssembly, made from core.c) and passes controls to it. */
function wrapCore(x, rate) {
  const m = x.memory.buffer;
  x.core_init(rate);
  const P = new Int32Array(m, x.core_params(), 48), G = new Int32Array(m, x.core_globals(), 7), F = new Float32Array(m, x.core_faders(), 4), H = new Int32Array(m, x.core_hist(), 64), O = new Uint16Array(m, x.core_own(), 4), M = new Int16Array(m, x.core_moves(), 198), io = new Int16Array(m, x.core_io(), 263), K = new Int16Array(m, x.core_easy_keep(), 64);
  const tape = n => { const k = x.core_tape_size(n), p = n < 0 ? x.core_tape_data() : x.core_tape(n); return k ? [...new Uint16Array(m, p, k)] : undefined; };   /* a long song: the present one (-1), or a saved one */
  const u = v => v & 65535, loops = a => { const n = 20 + a[16] + a[17] + a[18] + a[19]; return a.slice(0, 16).some(Boolean) ? [...a.slice(0, n)].map(u) : null; };   /* 16 lengths, 4 counts, the changes */
  const all = new Uint8Array(m), copy = new Uint8Array(m.byteLength), Hb = new Int8Array(m, x.core_hist(), 256);
  let saves = 0, moved = 0, posts = 0, kept = '', long = 0;
  return {
    P, G, F, L: new Float32Array(m, x.core_left(), 1024), R: new Float32Array(m, x.core_right(), 1024),
    render: n => x.core_block(n),
    /* 24 state numbers, 48 channel settings, 7 global settings, 64 words of played notes, 24 more: songs, tapping, tapped rhythms, loop numbers, loops, the easy mode */
    snap() { const o = new Int32Array(167); o.set(new Int32Array(m, x.core_state(), 24)); o.set(P, 24); o.set(G, 72); o.set(H, 79); o.set(new Int32Array(m, x.core_more(), 24), 143); return o; },
    songs: () => [0, 1, 2, 3].map(n => { if (!x.core_slot_get(n)) return null; const a = [...io]; return { p: a.slice(0, 48), g: a.slice(48, 55), s: a.slice(57, 61).map(u), r: a.slice(61, 65).map(u), m: loops(a.slice(65)), l: tape(n) }; }),
    moves: () => loops(M),
    /* the notes of the next 15 steps, for the display: the synth goes on without sound, and then it gets its old memory back */
    ahead() { if (!x.core_state || !new Int32Array(m, x.core_state(), 1)[0]) return null; copy.set(all); x.core_ahead(15); const n = Hb.slice(); all.set(copy); return n; },
    /* for the page: the numbers, the songs after a save, the loops after a change, and each second the easy mode: its parts, and what the person has tapped */
    post() { const d = { s: this.snap(), n: this.ahead() }; if (d.s[148] !== saves) { saves = d.s[148]; d.songs = this.songs(); } if (d.s[164] !== moved) { moved = d.s[164]; d.m = loops(M); }
      const id = x.core_tape_now(); if (id !== long) { long = id; d.l = tape(-1) || null; }
      if (!(++posts % 64) && (d.s[165] & 15 || kept)) { x.core_easy_keep(); const e = [...K]; if (e.join() !== kept) { kept = e.join(); d.e = e; } } return d; },
    on(e) {
      if (e[0] === 'b') x.core_button(e[1], e[2]);
      else if (e[0] === 'f') x.core_fader(e[1], e[2]);
      else if (e[0] === 'catch') x.core_catch(e[1]);
      else if (e[0] === 'load') { const d = e[1]; x.core_easy(0, -1); if (e[2]) x.core_mark(); P.set(d.p); G.set(d.g); F.set(d.f); O.set(d.r || [0, 0, 0, 0]); M.fill(0); if (d.m) M.set(d.m); x.core_apply(); if (d.s) d.s.forEach((v, c) => x.core_seed(c, v)); if (d.l) { new Uint16Array(m, x.core_tape(-1), 2040).fill(0).set(d.l.slice(0, 2040)); x.core_tape_in(); } }
      else if (e[0] === 'songs') e[1].forEach((d, n) => { if (d) { io.fill(0); io.set([...d.p, ...d.g, n, 0, ...d.s, ...d.r, ...d.m || []]); x.core_slot_put(n); new Uint16Array(m, x.core_tape_new(n), 2040).fill(0).set((d.l || []).slice(0, 2040)); x.core_tape_slot(n); } });
      else if (e[0] === 'late') x.core_late(e[1]);
      else if (e[0] === 'menu') x.core_menu();
      else if (e[0] === 'easy') { if (e[2]) { K.set(e[2]); K[0] = K[0] & ~1 | e[1]; x.core_easy_back(K.byteOffset); } else x.core_easy(e[1], -1); }
    }
  };
}
const makeCore = (bytes, rate) => wrapCore(new WebAssembly.Instance(new WebAssembly.Module(bytes), {}).exports, rate);
if (typeof AudioWorkletProcessor === 'function') registerProcessor('stemless', class extends AudioWorkletProcessor {
  constructor(o) {
    super(); const p = o.processorOptions; this.c = makeCore(p.wasm, sampleRate); this.k = 0;
    this.port.onmessage = e => this.c.on(e.data);
  }
  process(_, [out]) {
    const n = out[0].length; this.c.render(n); out[0].set(this.c.L.subarray(0, n)); if (out[1]) out[1].set(this.c.R.subarray(0, n));
    if ((this.k = (this.k + 1) % 6) === 0) { const d = this.c.post(); d.t = currentTime; this.port.postMessage(d, [d.s.buffer]); }
    return true;
  }
});
