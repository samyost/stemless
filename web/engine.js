/* Shared by the page and the audio thread: starts the synth core (WebAssembly, made from core.c) and passes controls to it.
   A song is a row of numbers here, see obj_make() in core.c. The page makes it with Song.make() and reads it with Song.read(). */
const Song = {                               /* p, g, s, r: the settings; m: the loops; l: the row of parts; x: the own sounds, for each channel [kind, the sound that it replaces, its numbers] or null; w: two own waves, each with 24 overtones, or null; v: the versions of the sounds that do not play now, as in core.c, and u: which ones play; real: the number of the file with its recordings, 0 = none; end: the last step; name; more: pieces that only a page knows */
  parts(v) {
    const o = [], put = (k, d) => o.push(k, d.length, ...d.map(n => n & 65535));
    (v.x || []).forEach((a, c) => { if (a && a.length > 2) put(4, [c | a[0] << 8, ...a.slice(1)]); }); if (v.end) put(5, [v.end]);
    if (v.name) { let b = [], t = [...v.name]; do { b = [...new TextEncoder().encode(t.join(''))]; t.pop(); } while (b.length > 40); if (b.length % 2) b.push(0); put(6, b.flatMap((n, i) => i % 2 ? [] : [n | b[i + 1] << 8])); }
    (v.w || []).forEach((h, i) => { if (h && h.some(Boolean)) put(7, [i, ...Array.from({ length: 12 }, (_, k) => (h[2 * k] || 0) | (h[2 * k + 1] || 0) << 8)]); });
    for (const a of v.v || []) put(9, a); if (v.u && v.u.some(Boolean)) put(10, v.u); if (v.real) put(11, [v.real, v.real >>> 16]);
    for (const [k, d] of v.more || []) put(k, d); return o;
  },
  make(v) {
    const o = [1, 65, ...[...v.p, ...v.g, 0, 0, ...v.s || [1, 2, 3, 4], ...v.r || [0, 0, 0, 0]].map(n => n & 65535)];
    for (const [k, d] of [[2, v.m], [3, v.l]]) if (d && d.length) o.push(k, d.length, ...d.map(n => n & 65535));
    const e = Song.parts(v); return o.length + e.length > 4080 ? [...o, ...Song.parts({ ...v, more: null })] : [...o, ...e];
  },
  read(a) {
    const v = { p: null, g: null, s: [1, 2, 3, 4], r: [0, 0, 0, 0], m: null, l: null, x: [null, null, null, null], w: [null, null], end: 0, name: '', v: [], u: null, real: 0, more: [] }, i16 = n => n << 16 >> 16;
    for (let i = 0; i + 2 <= a.length && a[i]; i += 2 + a[i + 1]) {
      const k = a[i], d = [...a.slice(i + 2, i + 2 + a[i + 1])]; if (d.length < a[i + 1]) return null;
      if (k === 1 && d.length > 54) { v.p = d.slice(0, 48).map(i16); v.g = d.slice(48, 55).map(i16); if (d.length > 64) { v.s = d.slice(57, 61); v.r = d.slice(61, 65); } }
      else if (k === 2) v.m = d; else if (k === 3) v.l = d; else if (k === 4 && d.length > 2 && (d[0] & 255) < 4) v.x[d[0] & 255] = [d[0] >> 8, ...d.slice(1).map(i16)]; else if (k === 5) v.end = d[0] || 0;
      else if (k === 6) { const b = d.flatMap(n => [n & 255, n >> 8]); while (b.length && !b.at(-1)) b.pop(); v.name = new TextDecoder().decode(new Uint8Array(b)); }
      else if (k === 7 && d[0] < 2) v.w[d[0]] = d.slice(1, 13).flatMap(n => [n & 255, n >> 8]); else if (k === 9 && d.length > 16) v.v.push(d); else if (k === 10 && d.length > 2) v.u = d.slice(0, 3); else if (k === 11 && d.length > 1) v.real = (d[0] | d[1] << 16) >>> 0; else if (k > 31) v.more.push([k, d]);
    }
    return v.p ? v : null;
  }
};
function wrapCore(x, rate) {
  const m = x.memory.buffer;
  x.core_init(rate);
  const P = new Int32Array(m, x.core_params(), 48), G = new Int32Array(m, x.core_globals(), 7), F = new Float32Array(m, x.core_faders(), 4), H = new Int32Array(m, x.core_hist(), 64), M = new Int16Array(m, x.core_moves(), 264), at = x.core_obj(), O = new Uint16Array(m, at, 4080), K = new Int16Array(m, x.core_easy_keep(), 64);
  const get = n => [...O.subarray(0, x.core_obj_get(n, at))], more = () => new Int32Array(m, x.core_more(), 30), same = (a, b) => a.length === b.length && a.every((v, i) => v === b[i]);
  const u = v => v & 65535, loops = a => { const n = 20 + a[16] + a[17] + a[18] + a[19]; return a.slice(0, 16).some(Boolean) ? [...a.slice(0, n)].map(u) : null; };   /* 16 lengths, 4 counts, the changes */
  const all = new Uint8Array(m), copy = new Uint8Array(m.byteLength), Hb = new Int8Array(m, x.core_hist(), 256);
  /* the 16 songs: what the page gave, and the same as the synth gives it back. The synth has only the four of the present bank */
  const shelf = Array(16).fill(null), seen = Array(16).fill(null), bank = () => 4 * (more()[24] & 15);
  let saves = 0, moved = 0, posts = 0, kept = '', data = 0;
  const lay = k => { const n = k & 3, o = shelf[k]; if (o) O.set(o); x.core_obj_slot(n, at, o ? o.length : 0); seen[k] = o ? get(n) : null; };
  const fill = () => { const w = x.core_waits(), b = bank(); for (let n = 0; n < 4; n++) if (w >> n & 1) lay(b + n); };
  const used = () => x.core_used(shelf.reduce((q, o, k) => o ? q | 1 << k : q, 0));
  function news() {                          /* what the person has saved or emptied with the buttons */
    const has = more()[24] >> 8, b = bank(), q = {}; fill();
    for (let k = 0; k < 16; k++) if (!(has >> k & 1)) { if (shelf[k]) q[k] = shelf[k] = seen[k] = null; } else if (k >> 2 === b >> 2) { const o = get(k & 3); if (o.length && !(seen[k] && same(o, seen[k]))) q[k] = shelf[k] = seen[k] = o; }
    return q;
  }
  /* the recordings of the songs: the synth says which piece of which file it needs next */
  const real = new Map(), bring = () => {
    const bad = x.core_real_bad() >>> 0; if (bad) real.delete(bad); const id = x.core_real_id() >>> 0; if (!id) return; const f = real.get(id);
    if (x.core_real_here() >>> 0 !== id) { if (!f) return x.core_real_none(id); const at = x.core_real_room(); if (!at) return; all.set(f.subarray(0, 1536), at); if (!x.core_real_open()) { real.delete(id); return x.core_real_none(id); } }
    for (let b; (b = x.core_real_need()) >= 0;) { all.set(f.subarray(512 * b, 512 * (b + x.core_real_blocks())), x.core_real_slot(b)); x.core_real_done(b); }
  };
  return {
    P, G, F, L: new Float32Array(m, x.core_left(), 1024), R: new Float32Array(m, x.core_right(), 1024),
    render: n => { if (x.core_waits()) fill(); bring(); x.core_block(n); },
    /* 24 state numbers, 48 channel settings, 7 global settings, 64 words of played notes, and 30 more: songs, tapping, tapped rhythms, loop numbers, loops, the band mode, the bank and the filled places, own sounds and the end, the place of the song, its data, the versions, the recordings */
    snap() { const o = new Int32Array(173); o.set(new Int32Array(m, x.core_state(), 24)); o.set(P, 24); o.set(G, 72); o.set(H, 79); o.set(more(), 143); return o; },
    moves: () => loops(M),
    beat: () => new Int32Array(m, x.core_state(), 2),   /* does it play, and the step in the bar */
    bar: () => more()[24] >> 4 & 7,          /* which bar of the loops is it? */
    real: () => x.core_real_state(),         /* see there */
    still: mask => x.core_still(mask),       /* these sounds are silent from the next bar on, one bit for each */
    /* the notes of the next 15 steps, for the display: the synth goes on without sound, and then it gets its old memory back */
    ahead() { if (!x.core_state || !new Int32Array(m, x.core_state(), 1)[0]) return null; copy.set(all); x.core_ahead(15); const n = Hb.slice(); all.set(copy); return n; },
    /* for the page: the numbers, the songs after a save, the loops after a change, the parts and the sounds of another song, and each second the band mode: its parts, and what the person has tapped */
    post() { const d = { s: this.snap(), n: this.ahead() }; if (d.s[148] !== saves) { saves = d.s[148]; const q = news(); if (Object.keys(q).length) d.songs = q; } if (d.s[164] !== moved) { moved = d.s[164]; d.m = loops(M); }
      if (d.s[170] !== data) { data = d.s[170]; d.o = get(-1); d.row = data >>> 16; }
      if (!(++posts % 64) && (d.s[165] & 15 || kept)) { x.core_easy_keep(); const e = [...K]; if (e.join() !== kept) { kept = e.join(); d.e = e; } } return d; },
    on(e) {
      if (e[0] === 'b') x.core_button(e[1], e[2]);
      else if (e[0] === 'f') x.core_fader(e[1], e[2]);
      else if (e[0] === 'catch') x.core_catch(e[1]);
      else if (e[0] === 'load') { const d = e[1]; F.set(d.f); x.core_volume(d.v); O.set(d.o); x.core_obj_now(at, d.o.length, e[2] ? 1 : 0); data = -1; if (real.has(x.core_real_id() >>> 0)) bring(); }   /* a full song: its numbers, the faders and the volume */
      else if (e[0] === 'add') { O.set(e[1]); x.core_obj_now(at, e[1].length, 1); data = -1; }   /* only another sound, and the music goes on */
      else if (e[0] === 'real') { if (e[2]) { real.delete(e[1]); real.set(e[1], e[2]); x.core_real_none(0); for (const k of real.keys()) if (real.size > 3 && k !== x.core_real_id() >>> 0) real.delete(k); } else { real.delete(e[1]); x.core_real_none(e[1]); } }   /* the file with the recordings of a song, or nothing: then the synth forgets it */
      else if (e[0] === 'songs') { const b = bank(); e[1].forEach((o, k) => { if (o ? shelf[k] && same(o, shelf[k]) : !shelf[k]) return; shelf[k] = o; if (k >> 2 === b >> 2) lay(k); }); used(); saves = more()[5]; }
      else if (e[0] === 'ver') x.core_version(e[1], e[2]);
      else if (e[0] === 'late') x.core_late(e[1]);
      else if (e[0] === 'menu') x.core_menu();
      else if (e[0] === 'lock') x.core_lock(e[1]);
      else if (e[0] === 'midi') x.core_midi(e[1], e[2], e[3]);   /* a key of a MIDI keyboard */
      else if (e[0] === 'band') { const on = more()[22] & 15 ? 1 : 0; x.core_easy_keep(); K.set(e[1]); K[0] = K[0] & ~1 | on; x.core_easy_back(K.byteOffset); }   /* what the person has tapped in the band, from the last visit. The mode stays */
      else if (e[0] === 'kind') x.core_kind(e[1]);          /* the mode: 0 = simple, 1 = full, 2 = band */
      else if (e[0] === 'option') x.core_option(e[1], e[2]);   /* 1 = the loudest volume, 2 = when it turns off */
    }
  };
}
const makeCore = (bytes, rate) => wrapCore(new WebAssembly.Instance(new WebAssembly.Module(bytes), {}).exports, rate);
/* The sound while the page records one sound with the microphone. First, the page compares what the synth has played with what the microphone hears.
   If the microphone does not hear the music, the person uses headphones: then the song plays on, and only the sound that he records is silent. If it hears the music, all of it gets silent.
   Both start with a bar, and then the page knows the time of this bar, and which bar of the loops it is */
class Hush {
  constructor() { this.how = 0; this.off = false; this.g = 1; this.old = 0; this.from = 0; this.was = null; this.at = 0; }
  ask(how, t, ch, c) {                       /* 1: listen first, 2: all silent, 3: only sound ch is silent, 0: all sounds play again */
    this.how = how; if (how === 1) { this.from = t + 1; this.was = new Float32Array(65536); this.at = 0; } else this.was = null;
    c.still(how === 3 ? 1 << ch : 0); if (!how) this.off = false;
  }
  run(c, n, t, rate) {                       /* after each block. Returns once what the synth has played, and once the start of the bar */
    const [plays, step] = c.beat(), bar = step === 0 && this.old !== 0; this.old = step; let news = null;
    if (this.how && !plays) { this.how = 0; this.was = null; this.off = true; news = { turn: { t: -1 } }; }
    else if (this.how > 1 && bar) { this.off = this.how === 2; this.how = 0; news = { turn: { t, bar: c.bar() } }; }
    if (this.was) {
      for (let i = 0; i < n; i++) { this.was[this.at] = (c.L[i] + c.R[i]) / 2; this.at = this.at + 1 & 65535; }
      if (t >= this.from) { const w = this.was, a = this.at; this.was = null; news = { heard: { t: t + n / rate, was: new Float32Array([...w.subarray(a), ...w.subarray(0, a)]) } }; }
    }
    const to = this.off ? 0 : 1, d = 1 / (.012 * rate); if (this.g === 1 && to === 1) return news;
    for (let i = 0; i < n; i++) { this.g = to > this.g ? Math.min(1, this.g + d) : Math.max(0, this.g - d); c.L[i] *= this.g; c.R[i] *= this.g; } return news;
  }
}
function processors() {                       /* only for the audio thread */
  registerProcessor('stemless', class extends AudioWorkletProcessor {
    constructor(o) {
      super(); const p = o.processorOptions; this.c = makeCore(p.wasm, sampleRate); this.k = 0; this.h = new Hush();
      this.told = false; this.port.onmessage = e => { if (e.data[0] === 'kind') this.told = true; e.data[0] === 'hush' ? this.h.ask(e.data[1], currentTime, e.data[2], this.c) : this.c.on(e.data); };   /* told: the synth has the song and the mode of the page. Before that, the page does not want to see it */
    }
    process(_, [out]) {
      const n = out[0].length; this.c.render(n); const w = this.h.run(this.c, n, currentTime, sampleRate); out[0].set(this.c.L.subarray(0, n)); if (out[1]) out[1].set(this.c.R.subarray(0, n)); if (w) this.port.postMessage(w);
      if (this.told && (this.k = (this.k + 1) % 6) === 0) { const d = this.c.post(); d.t = currentTime; this.port.postMessage(d, [d.s.buffer]); }
      return true;
    }
  });
  /* the microphone, as it is, with the time of each piece */
  registerProcessor('stemless-ear', class extends AudioWorkletProcessor {
    constructor() { super(); this.b = new Float32Array(1024); this.n = 0; this.t = 0; }
    process([i]) {
      const x = i[0]; if (!x) return true; if (!this.n) this.t = currentTime; this.b.set(x, this.n); this.n += x.length;
      if (this.n >= this.b.length) { this.port.postMessage([this.t, this.b], [this.b.buffer]); this.b = new Float32Array(1024); this.n = 0; } return true;
    }
  });
}
if (typeof AudioWorkletProcessor === 'function') processors();
/* The program for the audio thread, as text. The page makes it from what it has already, and does not ask the server for it a second time: the site can change while the page is open, and then a newer file came, which did not understand the page. The synth then played its first song, and not the song of the page */
const ENGINE = () => `${wrapCore}\nconst makeCore = ${makeCore};\n${Hush}\n(${processors})();`;
