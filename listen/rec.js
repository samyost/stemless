/* From a recording to a Stemless song: it finds the beat, the drums, the bass, the chords and the melody. Everything happens on this device. */
const REC_CODE = () => {
'use strict';
const SR = 22050, HOP = 256, FPS = SR / HOP;
/* ---------- a fast Fourier transform for real numbers ---------- */
function fft(n) {
  const cos = new Float64Array(n / 2), sin = new Float64Array(n / 2), rev = new Uint32Array(n), bits = Math.log2(n), re = new Float64Array(n), im = new Float64Array(n), win = new Float64Array(n);
  for (let i = 0; i < n / 2; i++) { cos[i] = Math.cos(2 * Math.PI * i / n); sin[i] = Math.sin(2 * Math.PI * i / n); }
  for (let i = 0; i < n; i++) { let r = 0; for (let b = 0; b < bits; b++) r |= (i >> b & 1) << bits - 1 - b; rev[i] = r; win[i] = .5 - .5 * Math.cos(2 * Math.PI * (i + .5) / n); }
  return (x, at, out) => {                   /* the size of each frequency of the n samples around place at */
    for (let i = 0; i < n; i++) { const v = x[at - n / 2 + i] || 0; re[rev[i]] = v * win[i]; im[rev[i]] = 0; }
    for (let s = 2; s <= n; s *= 2) { const h = s / 2, k = n / s; for (let i = 0; i < n; i += s) for (let j = 0; j < h; j++) { const a = i + j, b = a + h, c = cos[j * k], d = sin[j * k], tr = re[b] * c + im[b] * d, ti = im[b] * c - re[b] * d; re[b] = re[a] - tr; im[b] = im[a] - ti; re[a] += tr; im[a] += ti; } }
    for (let i = 0; i <= n / 2; i++) out[i] = Math.hypot(re[i], im[i]) * 4 / n; return out;
  };
}
/* ---------- how much energy is in each of 36 bands, 86 times a second ---------- */
const NB = 36, EDGE = Array.from({ length: NB + 2 }, (_, i) => 30 * Math.pow(10500 / 30, i / (NB + 1)));
function bands(x) {
  const N = 1024, T = Math.floor(x.length / HOP) + 1, f = fft(N), m = new Float64Array(N / 2 + 1), o = new Float32Array(T * NB), w = [];
  for (let b = 0; b < NB; b++) { const [a, c, e] = [EDGE[b], EDGE[b + 1], EDGE[b + 2]].map(v => v * N / SR), q = []; for (let k = Math.max(1, Math.floor(a)); k <= Math.ceil(e) && k <= N / 2; k++) { const v = k <= c ? (k - a) / (c - a) : (e - k) / (e - c); if (v > 0) q.push([k, v]); } if (!q.length) q.push([Math.max(1, Math.round(c)), 1]); w.push(q); }
  for (let t = 0; t < T; t++) { f(x, t * HOP, m); for (let b = 0; b < NB; b++) { let s = 0; for (const [k, v] of w[b]) s += v * m[k] * m[k]; o[t * NB + b] = Math.sqrt(s); } }
  return { T, o };
}
/* ---------- the beat ---------- */
function onsets(B) {                         /* how much starts at each moment: everything, and only the low bands */
  const { T, o } = B, all = new Float32Array(T), low = new Float32Array(T); let top = 0; for (const v of o) if (v > top) top = v; const k = 1000 / (top || 1), L = new Float32Array(T * NB); for (let i = 0; i < L.length; i++) L[i] = Math.log1p(k * o[i]);
  for (let t = 2; t < T; t++) for (let b = 0; b < NB; b++) { const d = L[t * NB + b] - Math.max(L[(t - 1) * NB + b], L[(t - 2) * NB + b] - .1); if (d > 0) { all[t] += d; if (b < 9) low[t] += d; } }
  const level = a => { const s = new Float32Array(T), H = Math.round(FPS * 1.5); let sum = 0, n = 0; for (let t = -H; t < T; t++) { if (t + H < T) { sum += a[t + H]; n++; } if (t - H - 1 >= 0) { sum -= a[t - H - 1]; n--; } if (t >= 0) s[t] = Math.max(0, a[t] - sum / n); } let e = 0; for (const v of s) e += v * v; e = Math.sqrt(e / T) || 1; return s.map(v => v / e); };
  return { all: level(all), low: level(low), L };
}
function tempo(on) {                         /* beats in each minute: which distance comes back again and again? */
  const T = on.length, max = Math.ceil(FPS * 60 / 40 * 4), ac = new Float64Array(max + 2), m = on.map(v => Math.min(v, 6)); let e = 0; for (const v of m) e += v * v;
  for (let d = 1; d <= max + 1 && d < T; d++) { let s = 0; for (let t = d; t < T; t++) s += m[t] * m[t - d]; ac[d] = s / e * T / (T - d); }
  const at = d => { const i = Math.floor(d), f = d - i; return i + 1 > max ? 0 : ac[i] * (1 - f) + ac[i + 1] * f; }; const list = [];
  for (let bpm = 55; bpm <= 190; bpm += .25) { const p = FPS * 60 / bpm; let s = at(p) + .7 * at(2 * p) + .6 * at(4 * p) + .5 * at(p / 2) + .35 * at(p / 4) - .35 * at(p * 1.5) - .25 * at(p * .75) - .25 * at(p / 3); s *= Math.exp(-.5 * (Math.log2(bpm / 112) / .55) ** 2); list.push([s, bpm]); }
  return list.sort((a, b) => b[0] - a[0]).slice(0, 1)[0][1];
}
function beats(on, bpm) {                    /* the row of beats with the most starts, at nearly equal distances */
  const T = on.length, p = FPS * 60 / bpm, D = new Float64Array(T), P = new Int32Array(T).fill(-1), sm = new Float32Array(T); for (let t = 0; t < T; t++) for (let k = -2; k <= 2; k++) sm[t] += Math.min(6, on[t + k] || 0) * [.25, .7, 1, .7, .25][k + 2];
  const lo = Math.round(p * .8), hi = Math.round(p * 1.25), cost = new Float64Array(hi + 1); for (let d = lo; d <= hi; d++) cost[d] = -260 * Math.log(d / p) ** 2;
  for (let t = 0; t < T; t++) { let b = 0, q = -1; for (let d = lo; d <= hi && t - d >= 0; d++) { const v = D[t - d] + cost[d]; if (v > b) { b = v; q = t - d; } } D[t] = sm[t] + b; P[t] = q; }
  let e = T - 1; for (let t = Math.max(0, T - Math.round(p)); t < T; t++) if (D[t] > D[e]) e = t; const o = []; for (let t = e; t >= 0; t = P[t]) o.push(t); return o.reverse();
}
function smooth(b) {                         /* a line through the beats around each beat: a machine keeps its tempo, and a person nearly does */
  return b.map((_, i) => { let s0 = 0, s1 = 0, s2 = 0, y0 = 0, y1 = 0; for (let k = Math.max(0, i - 8); k <= Math.min(b.length - 1, i + 8); k++) { const d = k - i, w = 1 - Math.abs(d) / 9; s0 += w; s1 += w * d; s2 += w * d * d; y0 += w * b[k]; y1 += w * d * b[k]; } return (y0 * s2 - y1 * s1) / (s0 * s2 - s1 * s1); });
}
function grid(on, bpm) {                     /* beat times in frames. Most music has one tempo from the start to the end: then the best straight row wins */
  const T = on.length, p0 = FPS * 60 / bpm, b = beats(on, bpm), at = t => { const i = Math.floor(t), f = t - i; return i < 0 || i + 1 >= T ? 0 : Math.min(6, on[i]) * (1 - f) + Math.min(6, on[i + 1]) * f; }, near = t => .5 * at(t) + .25 * at(t - 1) + .25 * at(t + 1);
  const mean = (b.length > 24 ? (b.at(-6) - b[5]) / (b.length - 11) : p0), scan = (lo, hi, dp, dq, q0, q1) => { let best = [-1]; for (let p = lo; p <= hi; p += dp) for (let q = q0; q < q1; q += dq) { let s = 0, n = 0; for (let t = q; t < T; t += p) { s += near(t); n++; } s /= n; if (s > best[0]) best = [s, p, q]; } return best; };
  let [s, p, q] = scan(mean * .992, mean * 1.008, Math.max(.002, mean / T * .9), 1.5, 0, mean); [s, p, q] = scan(p - mean / T, p + mean / T, mean / T / 6, .25, q - 1.5, q + 1.5);
  const free = b.reduce((a, t) => a + near(t), 0) / b.length, row = []; for (let t = q; t < T; t += p) row.push(t); return s > .8 * free ? { beats: row, one: true, s, free } : { beats: smooth(b), one: false, s, free };
}
/* ---------- which tempo? The sixteenth notes of the right one catch nearly all the starts, and those of a wrong one miss many ---------- */
function tempos(on) {
  const T = on.length, max = Math.ceil(FPS * 60 / 40 * 4), ac = new Float64Array(max + 2), m = on.map(v => Math.min(v, 6)); let e = 0; for (const v of m) e += v * v;
  for (let d = 1; d <= max + 1 && d < T; d++) { let s = 0; for (let t = d; t < T; t++) s += m[t] * m[t - d]; ac[d] = s / e * T / (T - d); }
  const at = d => { const i = Math.floor(d), f = d - i; return i + 1 > max ? 0 : ac[i] * (1 - f) + ac[i + 1] * f; }, list = [];
  for (let bpm = 55; bpm <= 190; bpm += .25) { const p = FPS * 60 / bpm; let s = at(p) + .7 * at(2 * p) + .6 * at(4 * p) + .5 * at(p / 2) + .35 * at(p / 4) - .35 * at(p * 1.5) - .25 * at(p * .75) - .25 * at(p / 3); s *= Math.exp(-.5 * (Math.log2(bpm / 112) / .55) ** 2); list.push([s, bpm]); }
  const o = []; for (const [s, b] of list.sort((a, b) => b[0] - a[0])) { if (o.every(q => Math.abs(q[1] / b - 1) > .04)) o.push([s, b]); if (o.length > 5 || s < .25 * list[0][0]) break; } return o;
}
function peaks(on) { const o = []; for (let t = 2; t < on.length - 2; t++) if (on[t] > .7 && on[t] >= on[t - 1] && on[t] > on[t + 1] && on[t] >= on[t - 2] && on[t] >= on[t + 2]) { const a = on[t - 1], b = on[t], c = on[t + 1], d = a - 2 * b + c; o.push([t + (d ? .5 * (a - c) / d : 0), Math.min(6, b)]); } return o; }
function caught(pk, g) {                     /* how much of the starts is on the sixteenth notes of this row, compared with chance: 0 = chance, 1 = all */
  const b = g.beats, w = 2.2; let i = 0, hit = 0, all = 0, luck = 0; for (const [t, v] of pk) { while (i + 2 < b.length && b[i + 1] <= t) i++; const p = (b[i + 1] - b[i]) / 4, q = (t - b[i]) / p, d = Math.abs(q - Math.round(q)) * p; if (t < b[0] - p * 4 || t > b.at(-1) + p * 4) continue; all += v; hit += v * Math.exp(-.5 * (d / w) ** 2); luck += v * Math.min(1, w * 2.5066 / p); } return all ? (hit - luck) / (all - luck) : 0;
}
function pulse(on) {
  const pk = peaks(on), c = tempos(on), top = c[0][0]; let best = null;
  for (const [s, bpm] of c) { const g = grid(on, bpm), q = caught(pk, g), score = q + .35 * s / top - .1 * Math.abs(Math.log2(bpm / 115)); g.bpm = bpm; g.caught = q; g.score = score; if (!best || score > best.score) best = g; } return best;
}
/* ---------- two networks listen (notes.c). Basic Pitch finds notes: 88 notes, 86 times a second, "sounds" and "starts". The second one finds the singer and the instrument that leads: 45 notes from E2 ---------- */
const NS = 43844, STEP = 142, MB = 279, SB = 192, VK = 45, VLOW = 19;
function spectrum(e, x, from) { const a = new Float32Array(e.memory.buffer, e.notes_in(), NS); for (let i = 0; i < NS; i++) a[i] = x[from + i] || 0; e.notes_spectrum(); return new Float32Array(e.memory.buffer, e.notes_raw(), 172 * 309); }
function tuning(x, wasm) {                   /* how many semitones is the music above the usual tuning? From the peaks of the spectrum at 24 places */
  let re = 0, im = 0, all = 0; for (let k = 0; k < 24; k++) { const q = spectrum(wasm.exports, x, Math.max(0, Math.floor((x.length - NS) * (k + .5) / 24))); for (let t = 16; t < 156; t += 4) { const r = q.subarray(t * 309, t * 309 + 309); let top = -99; for (let b = 36; b < 220; b++) if (r[b] > top) top = r[b]; if (top < -40) continue; for (let b = 37; b < 219; b++) if (r[b] > r[b - 1] && r[b] >= r[b + 1] && r[b] > top - 30) { const d = r[b - 1] - 2 * r[b] + r[b + 1], p = 2 * Math.PI * (b + (d < -1e-9 ? .5 * (r[b - 1] - r[b + 1]) / d : 0)) / 3, g = 10 ** ((r[b] - top) / 40); re += g * Math.cos(p); im += g * Math.sin(p); all += g; } } }
  return { off: Math.atan2(im, re) / 2 / Math.PI, clear: all ? Math.hypot(re, im) / all : 0 };
}
function stretch(x, r) {                     /* the same sound r times faster in the file: all notes move */
  const n = Math.floor((x.length - 3) / r), o = new Float32Array(n); for (let i = 0; i < n; i++) { const t = i * r, k = Math.floor(t), f = t - k, a = x[k - 1] || 0, b = x[k], c = x[k + 1] || 0, d = x[k + 2] || 0; o[i] = b + .5 * f * (c - a + f * (2 * a - 5 * b + 4 * c - d + f * (3 * (b - c) + d - a))); } return o;
}
async function listen(x, wasm, tell, side, W, rests) {   /* side: half the difference of left and right, or nothing. W: the numbers of the second network. rests: do not listen where it is silent */
  const e = wasm.exports, T = Math.floor(x.length / HOP) + 1, A = new Float32Array(T * 88), O = new Float32Array(T * 88), at = p => new Float32Array(e.memory.buffer, p, 172 * 88), T2 = (T + 1) >> 1, M = new Float32Array(T2 * MB).fill(-80), S = new Float32Array(T2 * SB).fill(-80), Q = W && new Uint8Array(T * NL); let top = 1e-6; for (const v of x) if (Math.abs(v) > top) top = Math.abs(v); const g = -20 * Math.log10(top), dB = v => Math.min(20, Math.max(-80, v + g));
  for (let t = 0; t < T; t += STEP) {
    const from = (t - 15) * HOP, m = Math.min(STEP, T - t); if (rests) { let v = 0; for (let i = Math.max(0, from); i < Math.min(x.length, from + NS); i++) if (Math.abs(x[i]) > v) v = Math.abs(x[i]); if (v < top * .004) { if (tell) await tell(.8 * Math.min(1, (t + STEP) / T)); continue; } }
    if (side && W) { const r = spectrum(e, side, from); for (let i = 0; i < m; i += 2) for (let b = 0; b < SB; b++) S[(t + i >> 1) * SB + b] = dB(r[(15 + i) * 309 + 56 + b]); }
    const a = new Float32Array(e.memory.buffer, e.notes_in(), NS); for (let i = 0; i < NS; i++) a[i] = x[from + i] || 0;
    e.notes_run(); A.set(at(e.notes_note()).subarray(15 * 88, (15 + m) * 88), t * 88); O.set(at(e.notes_onset()).subarray(15 * 88, (15 + m) * 88), t * 88); if (W) { const r = new Float32Array(e.memory.buffer, e.notes_raw(), 172 * 309); for (let i = 0; i < m; i += 2) for (let b = 0; b < MB; b++) M[(t + i >> 1) * MB + b] = dB(r[(15 + i) * 309 + 20 + b]); lines(Q, t, m, r, g); } if (tell) await tell(.8 * Math.min(1, (t + STEP) / T));
  }
  return { T, A, O, Q, V: W ? await singer(e, M, S, T2, W, tell) : null };
}
async function singer(e, M, S, T2, W, tell) {
  const n = T2 >> 1, a = new Float32Array(n * 46), l = new Float32Array(n * 46), so = new Float32Array(2 * n * VK), lo = new Float32Array(2 * n * VK), sig = v => 1 / (1 + Math.exp(-v)); new Float32Array(e.memory.buffer, e.voice_w(), W.length).set(W);
  for (let t = 0; t < 2 * n; t += 512) {
    const from = Math.max(0, t - 64), q = new Float32Array(e.memory.buffer, e.voice_in(), 640 * 471); q.fill(-80); for (let i = 0; i < 640 && from + i < T2; i++) { q.set(M.subarray((from + i) * MB, (from + i + 1) * MB), i * 471); q.set(S.subarray((from + i) * SB, (from + i + 1) * SB), i * 471 + MB); }
    e.voice_run(); const o = new Float32Array(e.memory.buffer, e.voice_out(), 320 * VK * 6 + 640), m = Math.min(256, n - t / 2);
    for (let i = 0; i < m; i++) { const r = (t - from >> 1) + i, z = t / 2 + i; for (const [b, k, h] of [[a, 0, 0], [l, 3, 1]]) { let top = o[320 * VK * 6 + 2 * r + h], s = 0; const none = top; for (let f = 0; f < VK; f++) top = Math.max(top, o[(r * VK + f) * 6 + k]); for (let f = 0; f < 46; f++) s += b[z * 46 + f] = Math.exp((f < VK ? o[(r * VK + f) * 6 + k] : none) - top); for (let f = 0; f < 46; f++) b[z * 46 + f] /= s; } for (let f = 0; f < VK; f++) for (let k = 0; k < 2; k++) { so[(2 * z + k) * VK + f] = sig(o[(r * VK + f) * 6 + 1 + k]); lo[(2 * z + k) * VK + f] = sig(o[(r * VK + f) * 6 + 4 + k]); } }
    if (tell) await tell(.8 + .2 * Math.min(1, (t + 512) / T2));
  }
  return { n, a, l, so, lo };
}
/* ---------- the small networks: their numbers are in nets.js ---------- */
function nets(raw) {
  const o = {}; for (const k in raw) { const [s, shape, b] = raw[k], bin = atob(b), a = new Float32Array(bin.length / 2); for (let i = 0; i < a.length; i++) a[i] = s * ((bin.charCodeAt(2 * i) | bin.charCodeAt(2 * i + 1) << 8) << 16 >> 16); o[k] = a; o[k + '_n'] = shape; } const v = Object.keys(raw).filter(k => /^vo_/.test(k)).sort().map(k => o[k]); if (v.length) { o.voice = new Float32Array(v.reduce((n, a) => n + a.length, 0)); let at = 0; for (const a of v) { o.voice.set(a, at); at += a.length; } } return o;
}
const OFF = [-3, -1, 0, 1, 2, 3, 5, 8];
function drums(N, B, st) {                   /* for each sixteenth note: is there a kick, a snare or a clap, a hat? Numbers above 0 say yes */
  const { T, o } = B, S = st.length; let top = 1e-9; for (const v of o) if (v > top) top = v; const Z = new Float32Array(T * NB); for (let b = 0; b < NB; b++) { let m = 0, q = 0; for (let t = 0; t < T; t++) { const v = Math.log1p(1000 * o[t * NB + b] / top) / 7; Z[t * NB + b] = v; m += v; q += v * v; } m /= T; const d = Math.sqrt(Math.max(0, q / T - m * m)) + .1; for (let t = 0; t < T; t++) Z[t * NB + b] = (Z[t * NB + b] - m) / d; }
  const H = N.dr_b.length, W = OFF.length * NB, X = new Float32Array(S * W), out = [0, 1, 2].map(() => new Float32Array(S));   /* X: how loud each band is around each sixteenth note */
  for (let s = 0; s < S; s++) { const c = Math.round(st[s]), x = X.subarray(s * W, s * W + W); OFF.forEach((f, i) => { const t = Math.min(T - 1, Math.max(0, c + f)); x.set(Z.subarray(t * NB, t * NB + NB), i * NB); }); for (let h = 0; h < H; h++) { let v = N.dr_b[h]; for (let i = 0; i < x.length; i++) v += x[i] * N.dr_a[i * H + h]; if (v > 0) for (let k = 0; k < 3; k++) out[k][s] += v * N.dr_c[h * 3 + k]; } for (let k = 0; k < 3; k++) out[k][s] += N.dr_d[k]; }
  return { kick: out[0], snare: out[1], hat: out[2], X };
}
function slices(L, st) {                     /* 8 x 88 numbers for each sixteenth note, from 0 to 1 */
  const { T, A, O } = L, S = st.length, a = new Float32Array(S * 88), o = new Float32Array(S * 88), X = new Float32Array(S * 8 * 88), clip = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
  for (let s = 0; s < S; s++) { const d = (s + 1 < S ? st[s + 1] - st[s] : st[s] - st[s - 1]), p = clip(Math.round(st[s]) + 1, 0, T - 1), q = clip(Math.round(st[s] + d * .92), p + 1, T), u = clip(Math.round(st[s]) - 2, 0, T - 1); for (let t = p; t < q; t++) for (let k = 0; k < 88; k++) a[s * 88 + k] += A[t * 88 + k] / (q - p); for (let t = u; t < Math.min(T, u + 6); t++) for (let k = 0; k < 88; k++) if (O[t * 88 + k] > o[s * 88 + k]) o[s * 88 + k] = O[t * 88 + k]; }
  const long = (v, r, c) => { const sum = new Float64Array(88); let n = 0; const add = (s, g) => { if (s < 0 || s >= S) return; n += g; for (let k = 0; k < 88; k++) sum[k] += g * v[s * 88 + k]; }; for (let s = 0; s < r; s++) add(s, 1); for (let s = 0; s < S; s++) { add(s + r, 1); add(s - r - 1, -1); for (let k = 0; k < 88; k++) X[(s * 8 + c) * 88 + k] = sum[k] / n; } };
  for (let s = 0; s < S; s++) for (let k = 0; k < 88; k++) { X[(s * 8) * 88 + k] = s ? a[(s - 1) * 88 + k] : 0; X[(s * 8 + 1) * 88 + k] = a[s * 88 + k]; X[(s * 8 + 2) * 88 + k] = s + 1 < S ? a[(s + 1) * 88 + k] : 0; X[(s * 8 + 3) * 88 + k] = s ? o[(s - 1) * 88 + k] : 0; X[(s * 8 + 4) * 88 + k] = o[s * 88 + k]; X[(s * 8 + 5) * 88 + k] = s + 1 < S ? o[(s + 1) * 88 + k] : 0; }
  long(a, 8, 6); long(o, 16, 7); return { S, X, a, o };
}
function line(N, name, F, lo, hi, D) {       /* the bass or the melody: for each sixteenth note, how probable is each note (from A0), and none (88)? once for "sounds", once for "starts". D: from drums(), because a bass note that starts makes its band louder */
  const w = N[name + '_w'], [, H, K] = N[name + '_w_n'], b = N[name + '_b'], pos = N[name + '_pos'], v = N[name + '_v'], pp = N[name + '_pp'], g = N[name + '_g'], gb = N[name + '_gb'], gv = N[name + '_gv'], gd = N[name + '_gd'], S = F.S, out = [new Float32Array(S * 89).fill(-30), new Float32Array(S * 89).fill(-30)], z = [0, 19, 31, 43, 88], h = new Float32Array(H), ew = D && N[name + '_e'], eg = N[name + '_eg'], eb = N[name + '_eb'], ev = N[name + '_ev'], W = OFF.length * NB;
  for (let s = 0; s < S; s++) {
    const x = F.X.subarray(s * 704, s * 704 + 704);
    for (let p = lo; p <= hi; p++) { for (let k = 0; k < H; k++) h[k] = b[k] + pos[k * 88 + p]; for (let c = 0; c < 8; c++) for (let i = Math.max(0, 24 - p); i < K && p + i - 24 < 88; i++) { const y = x[c * 88 + p + i - 24]; if (y > .004) { const at = (c * H) * K + i; for (let k = 0; k < H; k++) h[k] += y * w[at + k * K]; } } for (let q = 0; q < 2; q++) { let r = pp[p * 2 + q]; for (let k = 0; k < H; k++) if (h[k] > 0) r += h[k] * v[k * 2 + q]; out[q][s * 89 + p] = r; } }
    const G = []; for (let j = 0; j < 4; j++) for (let c = 0; c < 8; c++) { let m = 0; for (let p = z[j]; p < z[j + 1]; p++) m = Math.max(m, x[c * 88 + p]); G.push(m); }
    const n = gb.length; for (let q = 0; q < 2; q++) { let r = gd[q]; for (let k = 0; k < n; k++) { let y = gb[k]; for (let i = 0; i < 32; i++) y += G[i] * g[i * n + k]; if (y > 0) r += y * gv[k * 2 + q]; } out[q][s * 89 + 88] = r; }
    if (ew) { const d = D.X.subarray(s * W, s * W + W), n = eb.length; for (let k = 0; k < n; k++) { let y = eb[k]; for (let i = 0; i < W; i++) y += d[i] * ew[i * n + k]; for (let i = 0; i < 32; i++) y += G[i] * eg[i * n + k]; if (y > 0) for (let q = 0; q < 2; q++) out[q][s * 89 + 88] += y * ev[k * 2 + q]; } }
    for (const o of out) { let m = -1e9, e = 0; for (let p = 0; p < 89; p++) m = Math.max(m, o[s * 89 + p]); for (let p = 0; p < 89; p++) e += Math.exp(o[s * 89 + p] - m); e = m + Math.log(e); for (let p = 0; p < 89; p++) o[s * 89 + p] -= e; }
  }
  return { sounds: out[0], starts: out[1] };
}
function sung(V, st) {                       /* for each sixteenth note 8 x 45 numbers: the singer before, now and after, his starts before, now and after, the leading instrument, its starts. And: nobody sings, nothing leads */
  const S = st.length, Y = new Float32Array(S * 8 * VK), Z = new Float32Array(S * 2), { n, a, l, so, lo } = V, row = (P, t, w, out, z) => { const q = Math.min(n - 1.001, Math.max(0, (t / 2 - .5) / 2)), i = Math.floor(q), f = q - i; for (let k = 0; k < 46; k++) { const v = w * (P[i * 46 + k] * (1 - f) + P[(i + 1) * 46 + k] * f); if (k < VK) Y[out + k] += v; else Z[z] += v; } };
  for (let s = 0; s < S; s++) { const d = s + 1 < S ? st[s + 1] - st[s] : st[s] - st[s - 1], at = s * 8 * VK; for (const u of [.15, .38, .62, .85]) { row(a, st[s] + d * u, .25, at + VK, 2 * s); row(l, st[s] + d * u, .25, at + 6 * VK, 2 * s + 1); }
    const b = Math.min(2 * n - 1, Math.max(0, Math.ceil((st[s] - .45 * d) / 2))), e = Math.min(2 * n, Math.max(b + 1, Math.floor((st[s] + .5 * d) / 2) + 1)); for (let t = b; t < e; t++) for (let k = 0; k < VK; k++) { if (so[t * VK + k] > Y[at + 4 * VK + k]) Y[at + 4 * VK + k] = so[t * VK + k]; if (lo[t * VK + k] > Y[at + 7 * VK + k]) Y[at + 7 * VK + k] = lo[t * VK + k]; } }
  for (let s = 0; s < S; s++) for (const c of [1, 4]) for (let k = 0; k < VK; k++) { if (s) Y[(s * 8 + c - 1) * VK + k] = Y[((s - 1) * 8 + c) * VK + k]; if (s + 1 < S) Y[(s * 8 + c + 1) * VK + k] = Y[((s + 1) * 8 + c) * VK + k]; }
  return { Y, Z };
}
function melody(N, F, V, lo, hi) {           /* like line(), and it also knows what the singer network says */
  const w = N.mel_w, [, H, K] = N.mel_w_n, u = N.mel_u, Q = N.mel_u_n[2], b = N.mel_b, pos = N.mel_pos, v = N.mel_v, pp = N.mel_pp, g = N.mel_g, gb = N.mel_gb, gv = N.mel_gv, gd = N.mel_gd, S = F.S, out = [new Float32Array(S * 89).fill(-30), new Float32Array(S * 89).fill(-30)], z = [0, 19, 31, 43, 88], h = new Float32Array(H), I = gb.length, half = Q >> 1;
  for (let s = 0; s < S; s++) {
    const x = F.X.subarray(s * 704, s * 704 + 704), y = V.Y.subarray(s * 8 * VK, (s + 1) * 8 * VK);
    for (let p = lo; p <= hi; p++) {
      for (let k = 0; k < H; k++) h[k] = b[k] + pos[k * 88 + p]; for (let c = 0; c < 8; c++) for (let i = Math.max(0, 24 - p); i < K && p + i - 24 < 88; i++) { const q = x[c * 88 + p + i - 24]; if (q > .004) { const at = (c * H) * K + i; for (let k = 0; k < H; k++) h[k] += q * w[at + k * K]; } }
      for (let c = 0; c < 8; c++) for (let i = Math.max(0, half - (p - VLOW)); i < Q; i++) { const f = p - VLOW + i - half; if (f >= VK) break; const q = y[c * VK + f]; if (q > .004) { const at = (c * H) * Q + i; for (let k = 0; k < H; k++) h[k] += q * u[at + k * Q]; } }
      for (let q = 0; q < 2; q++) { let r = pp[p * 2 + q]; for (let k = 0; k < H; k++) if (h[k] > 0) r += h[k] * v[k * 2 + q]; out[q][s * 89 + p] = r; }
    }
    const G = []; for (let j = 0; j < 4; j++) for (let c = 0; c < 8; c++) { let m = 0; for (let p = z[j]; p < z[j + 1]; p++) m = Math.max(m, x[c * 88 + p]); G.push(m); } for (let c = 0; c < 8; c++) { let m = 0; for (let k = 0; k < VK; k++) m = Math.max(m, y[c * VK + k]); G.push(m); } G.push(V.Z[2 * s], V.Z[2 * s + 1]);
    for (let q = 0; q < 2; q++) { let r = gd[q]; for (let k = 0; k < I; k++) { let y = gb[k]; for (let i = 0; i < G.length; i++) y += G[i] * g[i * I + k]; if (y > 0) r += y * gv[k * 2 + q]; } out[q][s * 89 + 88] = r; }
    for (const o of out) { let m = -1e9, e = 0; for (let p = 0; p < 89; p++) m = Math.max(m, o[s * 89 + p]); for (let p = 0; p < 89; p++) e += Math.exp(o[s * 89 + p] - m); e = m + Math.log(e); for (let p = 0; p < 89; p++) o[s * 89 + p] -= e; }
  }
  return { sounds: out[0], starts: out[1] };
}
/* ---------- does the singer still hold a note, or does a new syllable start at the same height? In a held note, the overtones go on like lines. Right before a new syllable, nearly all of them get softer for a moment.
   A very small network looks at 16 overtones and at the places between them, during 0.4 s around each moment. The other networks often start a held note again, because most notes are short ---------- */
const CLEAR = 2;                             /* so clear must a new syllable be. With a higher number, two syllables become one note more often. With a lower one, a long note becomes many */
const LINES = 64, NL = 245, OV = 16, HW = 18, OVER = Array.from({ length: OV }, (_, i) => Math.round(36 * Math.log2(i + 1))), GAPS = Array.from({ length: 10 }, (_, i) => Math.round(36 * Math.log2(i + 1.5)));
const lines = (Q, t, m, r, g) => { for (let i = 0; i < m; i++) for (let b = 0; b < NL; b++) { const v = r[(15 + i) * 309 + LINES + b] + g; Q[(t + i) * NL + b] = v <= -80 ? 0 : v >= 20 ? 255 : (v + 80) * 2.55; } };
function fine(x, wasm) {                     /* only the spectrum, 86 times a second: for tests that have the rest already */
  const e = wasm.exports, T = Math.floor(x.length / HOP) + 1, Q = new Uint8Array(T * NL); let top = 1e-6; for (const v of x) if (Math.abs(v) > top) top = Math.abs(v); const g = -20 * Math.log10(top);
  for (let t = 0; t < T; t += STEP) lines(Q, t, Math.min(STEP, T - t), spectrum(e, x, (t - 15) * HOP), g); return Q;
}
function fresh(N, Q, p, t0, t1) {            /* p: the note, from A0. How sure is a new syllable at the best moment between the frames t0 and t1? */
  const T = Q.length / NL, W = 2 * HW + 1, n = t1 - t0 + W, over = new Float32Array(OV * n), gap = new Float32Array(OV * n), at = (t, k, d) => { const b = 3 * p + k - LINES; if (b < 1 || b > NL - 2 || t < 0 || t >= T) return 0; const i = t * NL + b, x = Q[i - 1], y = Q[i], z = Q[i + 1]; return d > 0 ? Math.max(x, y, z) : Math.min(x, y, z); };
  for (let i = 0; i < n; i++) { const g = GAPS.map(k => at(t0 - HW + i, k, -1)); for (let j = 0; j < OV; j++) { over[j * n + i] = at(t0 - HW + i, OVER[j], 1); const m = Math.min(9, j); gap[j * n + i] = Math.max(g[m], g[Math.max(0, m - 1)]); } }
  const A = N.ho_a, H1 = N.ho_b.length, H2 = N.ho_d.length, H3 = N.ho_f.length, u = new Float32Array(H1), q = new Float32Array(OV * H2), mid = new Float32Array(OV), l = new Float32Array(OV), clip = (v, a, b) => v < a ? a : v > b ? b : v; let best = -99;
  for (let t = 0; t <= t1 - t0; t += 2) {
    for (let j = 0; j < OV; j++) mid[j] = over.slice(j * n + t, j * n + t + W).sort()[HW]; const top = mid.slice().sort(), ref = (top[OV - 1] + top[OV - 2] + top[OV - 3]) / 3; let most = -1e9, sum = 0;
    for (let j = 0; j < OV; j++) {
      const m = mid[j], g = clip((m - ref) / 51, -2.5, .5); for (let k = 0; k < H1; k++) u[k] = N.ho_b[k] + N.ho_pos[j * H1 + k] + g * A[2 * W * H1 + k];
      for (let i = 0; i < W; i++) { const a = clip((over[j * n + t + i] - m) / 30.6, -2.5, 1.5), b = clip((gap[j * n + t + i] - m) / 30.6, -3, 1.5); for (let k = 0; k < H1; k++) u[k] += a * A[i * H1 + k] + b * A[(W + i) * H1 + k]; }
      let w = N.ho_ws[0] * g; for (let k = 0; k < H2; k++) { let v = N.ho_d[k]; for (let i = 0; i < H1; i++) if (u[i] > 0) v += u[i] * N.ho_c[i * H2 + k]; v = v > 0 ? v : 0; q[j * H2 + k] = v; w += v * N.ho_w[k]; } l[j] = w; if (w > most) most = w;
    }
    for (let j = 0; j < OV; j++) sum += l[j] = Math.exp(l[j] - most); let out = N.ho_h[0]; const z = new Float32Array(2 * H2); for (let k = 0; k < H2; k++) for (let j = 0; j < OV; j++) { const v = q[j * H2 + k]; z[k] += v * l[j] / sum; if (v > z[H2 + k]) z[H2 + k] = v; }
    for (let k = 0; k < H3; k++) { let v = N.ho_f[k]; for (let i = 0; i < 2 * H2; i++) v += z[i] * N.ho_e[i * H3 + k]; if (v > 0) out += v * N.ho_g[k]; } if (out > best) best = out;
  } return best;
}
async function held(N, ml, Y, Q, st, tell) { /* a new start of a note that a singer sings already, or sang a moment ago, counts only as much as the network above believes it. Y: from sung() */
  const S = st.length, at = (s, p) => s < 0 ? 0 : Math.min(Math.exp(ml.sounds[s * 89 + p]), 2 * (Y.Y[(s * 8 + 1) * VK + p - VLOW] || 0));
  for (let i = 1; i < S; i++) { const d = (i + 1 < S ? st[i + 1] - st[i] : st[i] - st[i - 1]) / 2, z = i * 89;
    for (let p = Math.max(LOW, VLOW); p < VLOW + VK && p <= HIGH; p++) { const was = Math.exp(ml.starts[z + p]), on = was < .08 ? 0 : Math.max(at(i - 1, p), .8 * at(i - 2, p), .64 * at(i - 3, p)); if (on < .15) continue; const v = 1.3 * sig(3 * (fresh(N, Q, p, Math.floor(st[i] - d), Math.ceil(st[i] + d)) - CLEAR)), now = Math.min(.97, was * (1 - on + on * v)); ml.starts[z + p] = Math.log(Math.max(now, 1e-9)); ml.starts[z + 88] = Math.log(Math.min(1, Math.max(1e-9, Math.exp(ml.starts[z + 88]) + was - now))); }
    if (tell && !(i % 200)) await tell(i / S); }
}
function joined(row, sings, most) {          /* between two sung notes there is often only a consonant. Then the first note goes on until the second one starts. most: such a gap has at most so many steps */
  const o = row.map(v => ({ ...v })); for (let i = 1; i < o.length; i++) { if (o[i].p >= 0 || o[i - 1].p < 0) continue; let j = i; while (j < o.length && o[j].p < 0) j++; if (j < o.length && j - i <= most && sings(i - 1) > .4 && sings(j) > .4) for (let k = i; k < j; k++) o[k] = { p: o[i - 1].p, on: false }; i = j; } return o;
}
function chords(N, F, s0, n, len = 8) {      /* n parts of 8 sixteenth notes: how probable are the 144 chords? */
  const out = new Float32Array(n * 144), zone = [k => k < 20, k => k >= 20 && k < 32, k => k >= 32 && k < 51, k => k >= 51], H = N.ch_b.length;
  for (let i = 0; i < n; i++) {
    const x = new Float32Array(96), a = new Float32Array(88), o = new Float32Array(88); for (let s = s0 + i * len; s < s0 + (i + 1) * len; s++) if (s >= 0 && s < F.S) for (let k = 0; k < 88; k++) { a[k] += F.a[s * 88 + k] / len; o[k] = Math.max(o[k], F.o[s * 88 + k]); }
    [a, o].forEach((v, c) => { for (let k = 0; k < 88; k++) { const r = zone.findIndex(f => f(k)); x[(c * 4 + r) * 12 + (k + 21) % 12] += v[k]; } }); let top = 0; for (let r = 0; r < 8; r++) { let s = 0; for (let k = 0; k < 12; k++) s += x[r * 12 + k]; top = Math.max(top, s); } for (let k = 0; k < 96; k++) x[k] /= top + .5;
    let m = -1e9; for (let r = 0; r < 12; r++) { const h = new Float32Array(H); for (let k = 0; k < H; k++) { h[k] = N.ch_b[k]; for (let q = 0; q < 8; q++) for (let j = 0; j < 12; j++) h[k] += x[q * 12 + (j + r) % 12] * N.ch_a[(q * 12 + j) * H + k]; } for (let t = 0; t < 12; t++) { let v = N.ch_d[t]; for (let k = 0; k < H; k++) if (h[k] > 0) v += h[k] * N.ch_c[k * 12 + t]; out[i * 144 + r * 12 + t] = v; m = Math.max(m, v); } }
    let e = 0; for (let k = 0; k < 144; k++) e += Math.exp(out[i * 144 + k] - m); e = m + Math.log(e); for (let k = 0; k < 144; k++) out[i * 144 + k] -= e;
  }
  return out;
}
function sixteenths(g) { const b = g.beats, o = []; for (let i = 0; i + 1 < b.length; i++) for (let k = 0; k < 4; k++) o.push(b[i] + k * (b[i + 1] - b[i]) / 4); return o; }
/* ---------- from probabilities to notes ---------- */
function follow(F, a, b, lo, hi, o = {}) {   /* the most probable way through steps a to b: at each step a new note, the same note, or silence */
  const n = hi - lo + 2, N1 = n - 1, S = b - a, ws = o.sounds ?? .6, hop = o.hop ?? .03, bias = o.bias ?? 0, mid = o.mid, st = F.starts, so = F.sounds, from = new Int16Array(S * n), first = new Uint8Array(S * n), up = new Float64Array(n), U = new Int16Array(n), dn = new Float64Array(n), W = new Int16Array(n), prior = new Float64Array(n); if (mid !== undefined) for (let p = 0; p < N1; p++) prior[p] = -Math.min(4, ((p + lo - mid) / (o.wide ?? 8)) ** 2 * .5);
  let d = new Float64Array(n), e = new Float64Array(n);
  for (let i = 0; i < S; i++) {
    const t = (a + i) * 89, none = st[t + 88], z = i * n; let top = -1e9, at = 0; for (let r = 0; r < n; r++) if (d[r] > top) { top = d[r]; at = r; }
    for (let p = 0; p < N1; p++) { if (p && up[p - 1] - hop > d[p]) { up[p] = up[p - 1] - hop; U[p] = U[p - 1]; } else { up[p] = d[p]; U[p] = p; } } for (let p = N1 - 1; p >= 0; p--) { if (p < N1 - 1 && dn[p + 1] - hop > d[p]) { dn[p] = dn[p + 1] - hop; W[p] = W[p + 1]; } else { dn[p] = d[p]; W[p] = p; } }
    for (let p = 0; p < N1; p++) { let m = d[N1], r = N1; if (up[p] > m) { m = up[p]; r = U[p]; } if (dn[p] > m) { m = dn[p]; r = W[p]; } if (top - 14 * hop > m) { m = top - 14 * hop; r = at; } const now = m + st[t + lo + p] + bias + prior[p], stay = d[p] + none; if (now > stay) { e[p] = now; from[z + p] = r; first[z + p] = 1; } else { e[p] = stay; from[z + p] = p; } e[p] += ws * so[t + lo + p]; }
    e[N1] = top + none + ws * so[t + 88]; from[z + N1] = at; [d, e] = [e, d];
  }
  let s = 0; for (let p = 0; p < n; p++) if (d[p] > d[s]) s = p; const out = new Array(S); out.sum = d[s]; for (let i = S - 1; i >= 0; i--) { out[i] = s === N1 ? { p: -1, on: false } : { p: s + lo + 21, on: !!first[i * n + s] }; s = from[i * n + s]; } return out;
}
function pick(F, a, b, lo, hi, o = {}) {     /* the notes that are worth playing in steps a to b. follow() plays only what is more probable than silence, and then a melody has holes. Here a note counts by how probable it is, less a small price. again: one more price if the same note starts again while it sounds */
  const S = b - a, n = hi - lo + 2, N1 = n - 1, th = o.th ?? .28, near = .5, w = .25, c = .3, hop = .006, again = o.again ?? 0, W = F.starts.length / 89, prior = new Float64Array(n), from = new Int16Array(S * n), first = new Uint8Array(S * n), P = new Float64Array(S * n); let d = new Float64Array(n), e = new Float64Array(n); if (o.mid !== undefined) for (let p = 0; p < N1; p++) prior[p] = -.03 * Math.min(4, ((p + lo - o.mid) / (o.wide ?? 8)) ** 2 * .5);
  const st = (t, p) => t < 0 || t >= W ? 0 : Math.exp(F.starts[t * 89 + p]); for (let i = 0; i < S; i++) for (let p = 0; p < N1; p++) { const v = st(a + i, p + lo), l = st(a + i - 1, p + lo), r = st(a + i + 1, p + lo); P[i * n + p] = v >= l && v > r ? Math.min(1, v + near * (l + r)) : v; }   /* a start that is a little unsure of its step counts whole */
  for (let i = 0; i < S; i++) {
    const t = a + i, z = i * n; let top = -1e9, at = 0; for (let r = 0; r < n; r++) if (d[r] > top) { top = d[r]; at = r; }
    for (let p = 0; p < N1; p++) { const q = P[z + p]; let m = d[N1], k = N1; if (q > .02) for (let j = 0; j < N1; j++) { const v = d[j] - (j === p ? again : hop * Math.min(14, Math.abs(j - p))); if (v > m) { m = v; k = j; } } const go = m + q - th + prior[p], stay = d[p]; if (go > stay) { e[p] = go; from[z + p] = k; first[z + p] = 1; } else { e[p] = stay; from[z + p] = p; } e[p] += w * (Math.exp(F.sounds[t * 89 + p + lo]) - c); }
    e[N1] = top; from[z + N1] = at; [d, e] = [e, d];
  }
  let s = 0; for (let p = 0; p < n; p++) if (d[p] > d[s]) s = p; const out = new Array(S); for (let i = S - 1; i >= 0; i--) { out[i] = s === N1 ? { p: -1, on: false } : { p: s + lo + 21, on: !!first[i * n + s] }; s = from[i * n + s]; } return out;
}
function pooled(F, at, L, sure = 0) {        /* what several places say together: the mean of their probabilities. sure: how much of the product goes into it, 0 to 1 */
  const S = F.starts.length / 89, o = { sounds: new Float32Array(L * 89).fill(-30), starts: new Float32Array(L * 89).fill(-30) };
  for (const k of ['sounds', 'starts']) for (let i = 0; i < L; i++) { const on = at.map(a => a + i).filter(t => t >= 0 && t < S); if (!on.length) { o[k][i * 89 + 88] = 0; continue; } let e = 0, m = -1e9; for (let p = 0; p < 89; p++) { let v = 0, g = 0; for (const t of on) { const l = F[k][t * 89 + p]; v += Math.exp(l); g += Math.max(-7, l); } v = Math.log(v / on.length + 1e-9) * (1 - sure) + sure * g / on.length * Math.sqrt(on.length); o[k][i * 89 + p] = v; if (v > m) m = v; } for (let p = 0; p < 89; p++) e += Math.exp(o[k][i * 89 + p] - m); e = m + Math.log(e); for (let p = 0; p < 89; p++) o[k][i * 89 + p] -= e; } return o;
}
function habits(F, a, b) {                   /* the usual height of this melody, and how far it goes from there */
  const one = follow(F, a, b, LOW, HIGH).filter(v => v.on).map(v => v.p - 21).sort((x, y) => x - y); return one.length < 4 ? {} : { mid: one[one.length >> 1], wide: Math.max(5, .75 * (one[Math.floor(one.length * .85)] - one[Math.floor(one.length * .15)])) };
}
function usual(F) {                          /* how probable is each note in this song, before we listen to one place? */
  const n = F.starts.length / 89, f = v => { const o = new Float32Array(89).fill(1e-4); v.forEach((x, i) => { o[i % 89] += Math.exp(x) / n; }); return o.map(Math.log); }; return { sounds: f(F.sounds), starts: f(F.starts) };
}
function loop(F, S, lo, hi, o, price, n = 1, usual, trust = 0) {   /* the best row of notes for S steps. It can repeat after 1, 2 or 4 bars: then all repeats are heard together, and each note has its price only once */
  let best = null; for (let L = 16; L <= S; L *= 2) {                /* n: F is already the sum of so many places. Then what is usual counts only once, not n times */
    const m = n * S / L, k = trust * (m - 1), G = { sounds: new Float32Array(L * 89), starts: new Float32Array(L * 89) }; for (let i = 0; i < S * 89; i++) { const x = i % (L * 89); G.sounds[x] += F.sounds[i]; G.starts[x] += F.starts[i]; } if (k) for (let i = 0; i < L * 89; i++) { G.sounds[i] -= k * usual.sounds[i % 89]; G.starts[i] -= k * usual.starts[i % 89]; }
    const r = follow(G, 0, L, lo, hi, o); let v = r.sum; for (const e of r) if (e.on) v -= price; if (!best || v > best.v) best = { v, r };
  } return best;
}
function harmony(C, n, like) {               /* one chord for each half bar; most changes are at the start of a bar. like: how much more probable each chord is */
  const K = 144, L = like || new Float32Array(K); let d = Float64Array.from(C.subarray(0, K), (v, k) => v + L[k]), P = [];
  for (let i = 1; i < n; i++) { const e = new Float64Array(K), q = new Uint8Array(K); let m = -1e9, r = 0; for (let k = 0; k < K; k++) if (d[k] > m) { m = d[k]; r = k; } const cost = i % 2 ? 2.2 : .7; for (let k = 0; k < K; k++) { const c = d[k], j = m - cost; if (j > c) { e[k] = j; q[k] = r; } else { e[k] = c; q[k] = k; } e[k] += C[i * K + k] + L[k]; } d = e; P.push(q); }
  let s = 0; for (let k = 0; k < K; k++) if (d[k] > d[s]) s = k; const o = [s], sum = d[s]; for (let i = n - 2; i >= 0; i--) o.unshift(s = P[i][s]); const row = o.map(k => ({ root: k / 12 | 0, type: k % 12 })); row.sum = sum; return row;
}
/* ---------- chords that a person writes or pastes: they correct what the page heard ---------- */
const NOTES = ['C', 'C#', 'D', 'Eb', 'E', 'F', 'F#', 'G', 'Ab', 'A', 'Bb', 'B'], KIND = ['1', '5', 'sus2', 'sus4', '', 'm', 'maj7', 'm7', '7', 'maj9', 'm9', 'dim7'], name = c => NOTES[c.root] + KIND[c.type];
function chordOf(t) {                        /* one word -> a chord, or null */
  const m = /^[([|]*([A-H])([#b\u266f\u266d]?)((?:maj|min|dim|aug|sus|add|[mM+\-\u00b0\u00f8\u0394#b]|1[13]|[24-79])*)(\/[A-H][#b\u266f\u266d]?)?[)\]|,.;:*]*$/.exec(t.replace(/[()]/g, '')); if (!m) return null;
  const root = ({ C: 0, D: 2, E: 4, F: 5, G: 7, A: 9, B: 11, H: 11 }[m[1]] + (/[#\u266f]/.test(m[2]) ? 1 : m[2] ? 11 : 0)) % 12, k = m[3], min = /^(m(?!aj)|min|-)/.test(k), big = /maj|M|\u0394/.test(k), n9 = /9|11|13/.test(k) && !/add/.test(k), type = /dim|\u00b0|\u00f8|m7b5/.test(k) ? 11 : /sus2/.test(k) ? 2 : /sus/.test(k) ? 3 : k === '5' ? 1 : min ? (n9 ? 10 : /7/.test(k) ? 7 : 5) : big && n9 ? 9 : big && /7/.test(k) ? 6 : /7|9|11|13/.test(k) && !/add/.test(k) ? 8 : 4;
  return { root, type };
}
function chordList(text) {                   /* only the chords: from lines of chords, and from [brackets] in lines of words */
  const o = []; for (const l of String(text).split(/\n/)) { const b = l.match(/\[[^\]\s]+\]/g)?.map(chordOf).filter(Boolean) || [], w = l.replace(/^\s*(verse|chorus|intro|outro|bridge|solo|part)[^:]*:/i, ' ').split(/[\s|,]+/).filter(t => t && !/^[-x\d().%~]+$/i.test(t)), c = w.map(chordOf); if (b.length && c.filter(Boolean).length < .6 * w.length) o.push(...b); else if (w.length && c.filter(Boolean).length >= .6 * w.length) o.push(...c.filter(Boolean)); } return o;
}
const FAMILY = [0, 0, 0, 0, 1, 2, 1, 2, 1, 1, 2, 3];
function fit(R, list) {                      /* the chords of the list become more probable, in the key in which they fit best */
  if (!list.length) return null; const own = new Set(list.map(c => c.root * 12 + c.type)); let best = null;
  for (let d = 0; d < 12; d++) { const like = new Float32Array(144); for (const v of own) { const r = ((v / 12 | 0) + d) % 12, t = v % 12; for (let k = 0; k < 12; k++) { const g = k === t ? 4 : FAMILY[k] === FAMILY[t] ? 3.2 : !FAMILY[k] || !FAMILY[t] ? 2 : 0; like[r * 12 + k] = Math.max(like[r * 12 + k], g); } } const row = harmony(R.C, R.bars * 2, like); if (d) row.sum -= 1; if (!best || row.sum > best.row.sum) best = { row, d, like }; }
  const near = c => { let q = null, m = 1e9; for (const v of own) { const r = ((v / 12 | 0) + best.d) % 12, t = v % 12; if (r !== c.root) continue; const e = t === c.type ? 0 : FAMILY[t] === FAMILY[c.type] ? 1 : !FAMILY[t] || !FAMILY[c.type] ? 2 : 3; if (e < m) { m = e; q = { root: r, type: t }; } } return q && m < 3 ? q : c; };
  R.near = near; R.like = best.like; R.notes = null; R.ch = best.row.map(near); R.chords = played(R); return best.d;
}
function where(R, t) {                       /* a moment of the recording, in seconds, as a place in the song, in sixteenth notes */
  const { st, S } = R, f = t / R.slow * FPS; let a = 0, b = S - 1; if (f <= st[0]) return (f - st[0]) / (st[1] - st[0]) - R.phase - 16 * R.from; if (f >= st[b]) return b + (f - st[b]) / (st[b] - st[b - 1]) - R.phase - 16 * R.from;
  while (b - a > 1) { const m = a + b >> 1; st[m] <= f ? a = m : b = m; } return a + (f - st[a]) / (st[b] - st[a]) - R.phase - 16 * R.from;
}
function when(R, x) {                       /* the other way: a place in the song as a moment of the recording */
  const { st, S } = R, i = x + R.phase + 16 * R.from, k = Math.max(0, Math.min(S - 2, Math.floor(i))); return (st[k] + (i - k) * (st[k + 1] - st[k])) / FPS * R.slow;
}
function moved(map, x) {                     /* a place of the full song in the short version, or null if this part is not there */
  if (!map) return x; for (const m of map) if (x >= m.a - m.pick && x < m.z - (m.away || 0)) return x - m.a + m.at; return null;
}
function lite(R) {                           /* what the history keeps of a recording: enough to choose other sections or other lyrics later */
  if (R.lite) return R; const small = v => Uint8Array.from(v, x => Math.round(Math.max(0, Math.min(1, x)) * 255)), { S, phase, bars, bpm, slow, swing, seconds, from, to, voices, sure, parts } = R;
  return { lite: true, S, phase, bars, bpm, slow, swing, seconds, from, to, voices, sure, parts, st: Float32Array.from(R.st), ear: { on: small(R.ear.on), go: small(R.ear.go), fps: R.ear.fps, seconds: R.ear.seconds }, look: { change: R.look.change }, notes: R.notes = R.notes || notes(R), text: chordText(R) };
}
function full(R) {                           /* the same again, ready for use */
  const big = v => v instanceof Uint8Array ? Float32Array.from(v, x => x / 255) : v; return R.lite ? { ...R, ear: { ...R.ear, on: big(R.ear.on), go: big(R.ear.go) } } : R;
}
function chordText(R) {                      /* what the page heard, one line for each different part */
  const o = []; for (let b = R.from; b < R.to; b += 8) { const c = []; for (let h = 0; h < 16; h++) { const i = (b * 2 + h), on = i < R.ch.length && R.chords.act[i] > .28 * R.chords.mid; c.push(on ? name(R.ch[i]) : ''); } let n = 16; for (const p of [4, 8]) if (n === 16 && c.every((v, i) => v === c[i % p])) n = p; const l = c.slice(0, n).filter((v, i, a) => v && v !== a[i - 1]); if (l.length > 1 && l[0] === l.at(-1) && n === 16) l.length = l.length; const t = l.join(' '); if (t && !o.includes(t)) o.push(t); } return o.join('\n');
}
const LOW = 22, HIGH = 80, AGAIN = .12;      /* the lowest and the highest note of a melody, from A0, and the price of the same note again */
const sig = v => 1 / (1 + Math.exp(-v));
function profile(D, F, Bs, phase, S) {       /* how a bar looks if it starts at this sixteenth note: 5 rows of 16 numbers */
  const o = new Float32Array(80), n = new Float32Array(16), no = novelty(F, S); for (let s = 0; s < S; s++) { const k = ((s - phase) % 16 + 16) % 16; n[k]++; o[k] += sig(D.kick[s]); o[16 + k] += sig(D.snare[s]); o[32 + k] += sig(D.hat[s]); o[48 + k] += no[s]; o[64 + k] += Bs[s]; } for (let i = 0; i < 80; i++) o[i] /= n[i % 16] || 1; return o;
}
function barStart(N, D, F, Bs, S) {          /* at which of the first 16 steps does a bar start? A small network has learned it from made-up songs, and from many usual ways to play the drums and the bass */
  const q = profile(D, F, Bs, 0, S), x = new Float32Array(80), H = N.ph_b.length; let top = -1e9, best = 0;
  for (let r = 0; r < 5; r++) { let m = 0, d = 0; for (let k = 0; k < 16; k++) m += q[r * 16 + k] / 16; for (let k = 0; k < 16; k++) d += (q[r * 16 + k] - m) ** 2 / 16; for (let k = 0; k < 16; k++) x[r * 16 + k] = (q[r * 16 + k] - m) / (Math.sqrt(d) + (r === 3 ? .004 : .06)); }
  for (let p = 0; p < 16; p++) { const y = x.map((_, i) => x[(i & 112) + ((i + p) & 15)]); let v = 0; for (let i = 0; i < 80; i++) v += y[i] * N.ph_l[i]; for (let h = 0; h < H; h++) { let u = N.ph_b[h]; for (let i = 0; i < 80; i++) u += y[i] * N.ph_a[i * H + h]; if (u > 0) v += u * N.ph_c[h]; } if (v > top) { top = v; best = p; } } return best;
}
function novelty(F, S) {                     /* how much the notes change at each step: one half bar before it, compared with one after it */
  const C = new Float32Array(S * 12), o = new Float32Array(S); for (let s = 0; s < S; s++) for (let k = 0; k < 60; k++) C[s * 12 + (k + 21) % 12] += F.a[s * 88 + k];
  for (let s = 0; s < S; s++) { const a = new Float32Array(12), b = new Float32Array(12); for (let i = 0; i < 8; i++) for (let k = 0; k < 12; k++) { if (s - 1 - i >= 0) a[k] += C[(s - 1 - i) * 12 + k]; if (s + i < S) b[k] += C[(s + i) * 12 + k]; } let x = 0, y = 0, z = 0; for (let k = 0; k < 12; k++) { x += a[k] * b[k]; y += a[k] * a[k]; z += b[k] * b[k]; } o[s] = y > .01 && z > .01 ? 1 - x / Math.sqrt(y * z) : 0; } return o;
}
function swing(pk, st) {                     /* are the second and the fourth sixteenth notes of a beat late? In parts of a step */
  let i = 0; const a = [[], []]; for (const [t, v] of pk) { while (i + 2 < st.length && st[i + 1] <= t) i++; const q = (t - st[i]) / (st[i + 1] - st[i]), k = Math.round(q); if (Math.abs(q) < 1.5 && v > 1) a[(i + k) & 1].push([q - k, v]); }
  const mid = l => { l.sort((x, y) => x[0] - y[0]); let w = 0, s = 0; for (const e of l) w += e[1]; for (const e of l) { s += e[1]; if (s >= w / 2) return e[0]; } return 0; }; if (a[1].length < 12 || a[1].length < .1 * a[0].length) return 0;
  const m = mid(a[1]), d = m - mid(a[0]); let near = 0, all = 0; for (const [q, v] of a[1]) { all += v; if (Math.abs(q - m) < .09) near += v; } return d > .08 && near > .55 * all ? Math.min(.4, d) : 0;
}
/* ---------- everything about one recording ---------- */
async function analyze(x, wasm, N, tell = async () => {}, heard, side) {   /* heard: what listen() gave before, for tests. side: half the difference of left and right */
  let slow = 1; if (wasm && !heard) { const { off, clear } = tuning(x, wasm); if (Math.abs(off) > .17 && clear > .12) { slow = 2 ** (-off / 12); x = stretch(x, slow); if (side) side = stretch(side, slow); } }   /* slow: one second of x is so many seconds of the recording */
  const B = bands(x); await tell(.04, 'beat'); const on = onsets(B), g = pulse(on.all), st = sixteenths(g), S = st.length, sw = swing(peaks(on.all), st); if (sw) for (let i = 1; i < S; i += 2) st[i] += sw * (i + 1 < S ? st[i + 1] - st[i - 1] : 0) / 2; await tell(.08, 'notes');
  const L = heard || await listen(x, wasm, v => tell(.08 + .84 * v, 'notes'), side, N.voice), D = drums(N, B, st), F = slices(L, st); await tell(.94, 'notes'); const bs = line(N, 'bass', F, 3, 45, D); await tell(.96, 'notes'); const Y = L.V && sung(L.V, st), ml = Y && N.mel_u ? melody(N, F, Y, LOW, HIGH) : line(N, 'mel', F, LOW, HIGH); if (Y && L.Q && N.ho_a) await held(N, ml, Y, L.Q, st, v => tell(.96 + .02 * v, 'notes')); await tell(.98, 'chords');
  const start = Float32Array.from({ length: S }, (_, i) => 1 - Math.exp(bs.starts[i * 89 + 88]));
  const phase = barStart(N, D, F, start, S), bars = Math.floor((S - phase) / 16), C = chords(N, F, phase, bars * 2), ch = harmony(C, bars * 2), bpm = 60 * FPS * (g.beats.length - 1) / (g.beats.at(-1) - g.beats[0]);
  const R = { x, N, slow, seconds: x.length / SR * slow, bpm: bpm / slow, one: g.one, st, S, phase, bars, D, F, bs, ml, C, ch, B, swing: Math.round(sw * 2000), bass: pick(bs, 0, S, 3, 45), way: habits(ml, 0, S) }; R.mel = pick(ml, 0, S, LOW, HIGH, { ...R.way, again: AGAIN }); R.sings = Float32Array.from({ length: S }, (_, i) => Y ? 1 - Y.Z[2 * i] : 0);
  if (L.V) { const { n, a, so } = L.V, on = new Float32Array(n), go = new Float32Array(2 * n); for (let t = 0; t < n; t++) on[t] = 1 - a[t * 46 + VK]; for (let t = 0; t < 2 * n; t++) for (let k = 0; k < VK; k++) if (so[t * VK + k] > go[t]) go[t] = so[t * VK + k]; R.ear = { on, go, fps: FPS / 4 / slow, seconds: R.seconds }; }   /* for the lyrics: how probable a singer is, and the start of a sung note, in the time of the recording */
  R.sure = sureOf(R);
  R.chords = played(R);
  const busy = b => { let n = 0; for (let i = phase + b * 16; i < phase + b * 16 + 16; i++) n += (D.kick[i] > 0) + (D.snare[i] > 0) + (D.hat[i] > 0) * .5 + (R.bass[i]?.on ? 1 : 0) + (R.mel[i]?.on ? 1 : 0); return n + (R.chords.act[b * 2] > .4 * R.chords.mid ? 1 : 0) > 1.5; }; let a = 0, z = bars; while (a < z - 1 && !busy(a)) a++; while (z > a + 1 && !busy(z - 1)) z--; R.from = a; R.to = z; R.voices = voices(R); R.look = look(R); return R;
}
function halver() { const h = new Float64Array(48); let sum = 0; for (let i = 0; i < 48; i++) { const t = i - 23.5, w = .42 + .5 * Math.cos(Math.PI * t / 24) + .08 * Math.cos(2 * Math.PI * t / 24); sum += h[i] = w * Math.sin(Math.PI * t * .47) / (Math.PI * t); } return h.map(v => v / sum); }
function half(x) {                           /* every second sample, and no sound above a quarter of the old rate */
  const h = halver(), o = new Float32Array(x.length >> 1); for (let i = 0; i < o.length; i++) { let v = 0; const a = 2 * i - 23; for (let k = 0; k < 48; k++) v += h[k] * (x[a + k] || 0); o[i] = v; } return o;
}
/* The page has taken the recording apart. small(c): one of the parts, 22050 samples in one second: the drums, the bass, the other instruments, the voice. The page hears most of them better without the others, so R gets new notes. What it heard in the full recording still counts, because the networks learned from full recordings */
function blend(S, a, b, g) {                 /* two opinions about the notes of a line become one. g: how much the second one counts */
  const o = {}; for (const k of ['sounds', 'starts']) { const x = o[k] = new Float32Array(S * 89); for (let s = 0; s < S; s++) { let m = -1e9, e = 0; for (let i = s * 89; i < s * 89 + 89; i++) { x[i] = a[k][i] * (1 - g) + b[k][i] * g; m = Math.max(m, x[i]); } for (let i = s * 89; i < s * 89 + 89; i++) e += Math.exp(x[i] - m); e = m + Math.log(e); for (let i = s * 89; i < s * 89 + 89; i++) x[i] -= e; } } return o;
}
async function apart(R, small, sung_, wasm, tell = async () => {}) {
  const { N, st, S } = R, part = c => { const x = small(c); return R.slow !== 1 ? stretch(x, R.slow) : x; }, plus = (a, b) => { for (let i = Math.min(a.length, b.length) - 1; i >= 0; i--) a[i] += b[i]; return a; };
  let x = part(0); const D = drums(N, bands(x), st), full = drums(N, bands(plus(plus(plus(x, part(1)), part(2)), part(3))), st); x = null; for (const k of ['kick', 'snare', 'hat']) R.D[k] = R.D[k].map((v, i) => (v + D[k][i]) / 2); await tell(.05);
  const F = slices(await listen(plus(part(1), part(2)), wasm, v => tell(.05 + .35 * v)), st); R.bs = blend(S, R.bs, line(N, 'bass', F, 3, 45, full), .7); R.bass = pick(R.bs, 0, S, 3, 45); { const C = chords(N, F, R.phase, R.bars * 2); R.C = R.C.map((v, i) => (v + C[i]) / 2); R.ch = harmony(R.C, R.bars * 2); }
  if (sung_) await alone(R, small(3), wasm, v => tell(.4 + .6 * v)); else if (N.mel_u) { const L = await listen(plus(part(2), part(3)), wasm, v => tell(.4 + .6 * v), undefined, N.voice); R.ml = blend(S, R.ml, melody(N, slices(L, st), sung(L.V, st), LOW, HIGH), .5); R.way = habits(R.ml, 0, S); R.mel = pick(R.ml, 0, S, LOW, HIGH, { ...R.way, again: AGAIN }); R.sure = sureOf(R); }
  R.chords = played(R); R.notes = null;
}
const sureOf = R => { let n = 0, v = 0; R.mel.forEach((q, i) => { if (q.p >= 0) { n++; v += Math.exp(R.ml.sounds[i * 89 + q.p - 21]); } }); return n ? v / n : 1; };   /* how sure the melody is, 0 to 1. It is low if somebody raps */
/* x: only the voice, 22050 samples in one second. Without the band around him, the page hears the singer better, so R gets new notes for the melody. Where nobody sings for 3 bars or more, the melody stays as it is: there another instrument plays it */
async function alone(R, x, wasm, tell = async () => {}) {
  const N = R.N, st = R.st, S = R.S; if (R.slow !== 1) x = stretch(x, R.slow); const L = await listen(x, wasm, v => tell(.9 * v), undefined, N.voice, true), F = slices(L, st), Y = L.V && sung(L.V, st); if (!Y || !N.mel_u) return false;
  const ml = melody(N, F, Y, LOW, HIGH); if (L.Q && N.ho_a) await held(N, ml, Y, L.Q, st, v => tell(.9 + .1 * v));
  const at = s => s < S ? st[Math.max(0, s)] * HOP : st[S - 1] * HOP + (s - S + 1) * (st[S - 1] - st[S - 17]) / 16 * HOP, rest = restBars(parts10(x, SR), SR, b => at(R.phase + 16 * b), R.bars), old = R.ml, sings = Float32Array.from({ length: S }, (_, i) => 1 - Y.Z[2 * i]);
  for (let s = 0; s < S; s++) { const b = Math.floor((s - R.phase) / 16); if (b >= 0 && b < R.bars ? !rest[b] : false) continue; for (const k of ['sounds', 'starts']) ml[k].set(old[k].subarray(s * 89, s * 89 + 89), s * 89); sings[s] = Math.min(sings[s], R.sings[s]); }
  const both = R.ml = blend(S, old, ml, .5); R.sings = sings; R.way = habits(both, 0, S); R.mel = pick(both, 0, S, LOW, HIGH, { ...R.way, again: AGAIN });   /* the song and the voice alone: together they are right more often, and more long notes stay whole */ R.sure = sureOf(R);
  if (R.sure >= .6 && R.mel.filter((v, i) => v.p >= 0 && sings[i] > .5).length > .5 * R.mel.filter(v => v.p >= 0).length) R.voices = { ...R.voices, mel: 6, sung: true }; R.notes = null; return true;
}
/* ---------- a Stemless song from it: the drums, the bass, the chords and the melody are the four sounds. Each part has 8 bars ---------- */
const REST = 127, FREE = 13, OWNR = 12, TAPE = 0x5354, NTAPE = 2040, PART = 128;   /* 2040: a long song has one page of the SP-1's memory */
const TONES = [0, 3, 4, 7, 10, 11];
function played(R) {                         /* how loud are the notes of the chord in each half bar, and where do they start? A small network says how probable a start is at each step */
  const F = R.F, N = R.N, n = R.ch.length, act = new Float32Array(n), go = new Float32Array(n * 8).fill(-9), H = N.hi_b.length, X = new Float32Array((n * 8 + 2) * 85), Z = [19, 31, 43, 55], D = [R.D.kick, R.D.snare, R.D.hat];
  for (let i = -1; i <= n * 8; i++) {        /* 85 numbers for each step: the starts and the new sounds in 3 zones x 12 notes above the root, the drums, 4 sums, and 6 sums of the zones */
    const s = R.phase + i, at = (i + 1) * 85, root = R.ch[Math.min(n - 1, Math.max(0, i >> 3))].root; if (s < 0 || s >= F.S) continue; let lo = 0, hi = 0, m = 0, u = 0;
    for (let k = 0; k < 88; k++) { const o = F.o[s * 88 + k], up = Math.max(0, F.a[s * 88 + k] - (s ? F.a[(s - 1) * 88 + k] : 0)); if (k < 19) lo = Math.max(lo, o); else if (k >= 55) hi = Math.max(hi, o); else { const z = k < Z[1] ? 0 : k < Z[2] ? 1 : 2, c = (k + 21 - root + 120) % 12; X[at + z * 12 + c] += o; X[at + 36 + z * 12 + c] += up; X[at + 79 + z] += o; X[at + 82 + z] += up; m += o; u += up; } }
    D.forEach((d, j) => { X[at + 72 + j] = Math.min(8, Math.max(-8, d[s])) / 8; }); X[at + 75] = lo; X[at + 76] = hi; X[at + 77] = m / 4; X[at + 78] = u / 4;
  }
  for (let i = 0; i < n * 8; i++) { const at = (i + 1) * 85, x = [...X.subarray(at, at + 79), ...X.subarray(at - 85 + 72, at - 85 + 79), ...X.subarray(at + 85 + 72, at + 85 + 79), ...X.subarray(at - 85 + 79, at), ...X.subarray(at + 85 + 79, at + 170)]; let r = N.hi_d[0]; for (let h = 0; h < H; h++) { let v = N.hi_b[h]; for (let k = 0; k < x.length; k++) v += x[k] * N.hi_a[k * H + h]; if (v > 0) r += v * N.hi_c[h]; } go[i] = r; }
  for (let h = 0; h < n; h++) for (let i = 0; i < 8; i++) { const s = R.phase + h * 8 + i; if (s >= F.S) break; for (let k = 28; k < 60; k++) if (TONES.includes((k + 21 - R.ch[h].root + 120) % 12) && k + 21 !== R.mel[s]?.p) act[h] += F.a[s * 88 + k] / 8; }
  const mid = [...act].sort((x, y) => x - y)[Math.floor(n * .6)] || 1; return { act, go, mid };
}
function loudAt(x, hz, at) {                 /* how loud is this frequency at this place? */
  const N = 2048, w = 2 * Math.PI * hz / SR; let a = 0, b = 0; for (let i = 0; i < N; i++) { const v = (x[at - N / 2 + i] || 0) * (.5 - .5 * Math.cos(2 * Math.PI * i / N)); a += v * Math.cos(w * i); b += v * Math.sin(w * i); } return Math.hypot(a, b);
}
function fades(R, list, late) {              /* [note, step]: what is left of a note after a while? The value in the middle of all */
  const o = []; for (const [p, s] of list.slice(0, 160)) { const f = 440 * 2 ** ((p - 69) / 12), t = Math.round(R.st[s] * HOP), v = q => loudAt(R.x, f, t + q * SR | 0) + (f < 2500 ? loudAt(R.x, 2 * f, t + q * SR | 0) : 0), a = Math.max(v(.05), v(.09)), b = v(late); if (a > 1e-4) o.push(b / a); } o.sort((x, y) => x - y); return o.length > 3 ? o[o.length >> 1] : 1;
}
function voices(R) {                         /* which of the sounds of Stemless are most like those of the recording? A singer can hold a note, so he gets a sound that can hold it too, if his notes are clear */
  const F = R.F, C = R.chords, long = [], tune = []; let hits = 0, bars = 0; for (let b = 0; b * 2 + 1 < C.act.length; b++) if (C.act[2 * b] > .4 * C.mid) { bars++; for (let i = 0; i < 16; i++) hits += C.go[b * 16 + i] > 0; }
  for (let h = 0; h < R.ch.length; h++) { const c = R.ch[h], s = R.phase + h * 8; if (C.act[h] < .5 * C.mid || s + 8 > R.S || h && R.ch[h - 1].root === c.root) continue; let q = -1, m = .3; for (let k = 28; k < 52; k++) if (TONES.includes((k + 21 - c.root + 120) % 12) && F.a[s * 88 + k] > m && k + 21 !== R.mel[s]?.p) { m = F.a[s * 88 + k]; q = k; } if (q >= 0) long.push([q + 21, s]); }
  const need = Math.ceil(.3 * R.bpm * R.slow / 15); R.mel.forEach((v, i) => { if (!v.on) return; let d = 1; while (R.mel[i + d]?.p === v.p && !R.mel[i + d].on) d++; if (d >= need) tune.push([v.p, i]); });
  const pad = fades(R, long, .42), stay = fades(R, tune, .28), many = bars ? hits / bars : 1, sung = R.sure >= .6 && R.mel.filter((v, i) => v.p >= 0 && R.sings?.[i] > .5).length > .5 * R.mel.filter(v => v.p >= 0).length;
  let e0 = 0, e1 = 0; const { o, T } = R.B; for (let s = 0; s < R.S; s++) if (R.D.snare[s] > 1) { const t = Math.round(R.st[s]); if (t + 12 < T) for (let b = 19; b < 31; b++) { e0 += o[(t + 1) * NB + b]; e1 += o[(t + 10) * NB + b]; } }
  return { bass: 0, ch: pad > .72 ? 5 : pad > .3 ? 2 : 1, mel: sung || stay > .75 ? 6 : stay > .38 ? 3 : 1, kit: e0 && e1 / e0 > .42 ? 7 : 4, pad, many, stay, sung };
}
function together(ev, plus, best) {          /* parts that come back: which windows of 8 bars are so alike that one row of notes explains them better than two? */
  const G = ev.map((e, i) => ({ e, w: [i], b: best(e, 1) })), pair = (a, b) => { const e = plus(a.e, b.e), q = best(e, a.w.length + b.w.length); return { a, b, e, q, gain: q.v - a.b.v - b.b.v }; }; let P = []; G.forEach((a, i) => G.slice(i + 1).forEach(b => P.push(pair(a, b))));
  for (;;) { let m = null; for (const p of P) if (p.gain > 0 && (!m || p.gain > m.gain)) m = p; if (!m) break; const g = { e: m.e, w: [...m.a.w, ...m.b.w], b: m.q }; G.splice(G.indexOf(m.a), 1); G.splice(G.indexOf(m.b), 1); P = P.filter(p => p.a !== m.a && p.b !== m.a && p.a !== m.b && p.b !== m.b); G.forEach(a => P.push(pair(a, g))); G.push(g); }
  const o = []; G.forEach(g => g.w.forEach(i => { o[i] = g; })); return o;
}
const sums = (a, b) => Float32Array.from(a, (v, i) => v + b[i]);
function shape(R, bars, tight = 1) {                    /* bars: where each part of 8 bars starts. What each of the four sounds does there */
  const price = 3 * tight, S = PART, from = bars.map(b => R.phase + b * 16), cut = (v, n, a, len) => { const o = new Float32Array(len * n); const x = v.subarray(Math.max(0, a * n), Math.max(0, (a + len) * n)); o.set(x, Math.max(0, -a * n)); return o; };
  const groups = (F, lo, hi, o, price, u = usual(F)) => together(from.map(a => ({ sounds: cut(F.sounds, 89, a, S), starts: cut(F.starts, 89, a, S) })), (a, b) => ({ sounds: sums(a.sounds, b.sounds), starts: sums(a.starts, b.starts) }), (e, n) => loop(e, S, lo, hi, o, price, n, u, o.trust));
  const T = R.tune || {}, notes = (F, lo, hi, same, o) => { const done = new Map(); return groups(F, lo, hi, same, (T.price ?? same.price ?? 1.5) * tight ** (same.price ? 2.6 : 1)).map(g => { if (!done.has(g)) { const L = g.b.r.length, at = g.w.flatMap(w => Array.from({ length: S / L }, (_, k) => from[w] + k * L)).filter(a => a + L > 0 && a < R.S); done.set(g, pick(pooled(F, at, L, T.sure ?? .3), 0, L, lo, hi, { ...o, ...T })); if (o.sung) done.set(g, joined(done.get(g), i => at.reduce((v, a) => v + (R.sings[a + i] || 0), 0) / at.length, o.sung)); } return done.get(g); }); };   /* parts that are alike have the same notes, and all of them together say which */
  const bass = notes(R.bs, 3, 45, { trust: .2 }, {}), mel = notes(R.ml, LOW, HIGH, { price: .1, trust: .4, sounds: .8, ...R.way }, { ...R.way, again: AGAIN, sung: R.sings && Math.max(1, Math.floor(.21 * R.bpm / 15)) });
  /* chords: 16 half bars, or a row of 2, 4 or 8 that repeats */
  const like = R.like, ch = together(bars.map(b => { const e = cut(R.C, 144, b * 2, 16); if (like) for (let i = 0; i < e.length; i++) e[i] += like[i % 144]; return e; }), sums, e => { let best = null; for (let L = 2; L <= 16; L *= 2) { const f = new Float32Array(L * 144); for (let i = 0; i < e.length; i++) f[i % f.length] += e[i]; const r = harmony(f, L); let v = r.sum; r.forEach((c, i) => { const q = r[(i || L) - 1]; if (c.root !== q.root || c.type !== q.type) v -= price; }); if (!best || v > best.v) best = { v, r }; } return best; });
  bars.forEach((b, w) => { for (let h = 0; h < 16 && b * 2 + h < R.ch.length; h++) R.ch[b * 2 + h] = ch[w].b.r[h % ch[w].b.r.length]; }); if (R.near) R.ch = R.ch.map(R.near); const C = R.chords = played(R);
  const chord = ch.map(g => { const act = new Float32Array(16), go = new Float32Array(16), n = new Float32Array(16), m = new Float32Array(16); for (const w of g.w) for (let h = 0; h < 16; h++) { const x = bars[w] * 2 + h; if (x >= R.ch.length) continue; act[h] += C.act[x]; n[h]++; if (C.act[x] > .28 * C.mid) for (let i = 0; i < 8; i++) { const k = (h % 2) * 8 + i; go[k] += C.go[x * 8 + i]; m[k]++; } } return { row: g.b.r.map(c => R.near ? R.near(c) : c), on: Array.from(act, (v, h) => n[h] > 0 && v / n[h] > .28 * C.mid), where: Array.from(go, (v, k) => m[k] > 0 && v / m[k] > -.6) }; });
  /* drums: the two bars of each part, and of all parts with the same beat */
  const D = [R.D.kick, R.D.snare, R.D.hat], beats = together(from.map(a => { const z = new Float32Array(193); for (let q = 0; q < S; q += 32) if (a + q + 32 <= R.S) { z[192]++; D.forEach((d, j) => { for (let i = 0; i < 32; i++) { const v = Math.min(8, Math.max(-8, d[a + q + i])); z[i * 3 + j] += v / 4; z[96 + i * 3 + j] += sig(v); } }); } return z; }), sums, z => { let v = 0; for (let i = 0; i < 96; i++) v += Math.max(0, 2 * z[i] - price); return { v }; });
  const done = new Map(), beat = beats.map(g => { if (!done.has(g)) done.set(g, beatOf(R.N, g.e)); return done.get(g); }); return bars.map((_, w) => ({ bass: bass[w], mel: mel[w], chord: chord[w], beat: beat[w] }));
}
function beatOf(N, z) {                      /* a small network that knows how beats usually look decides which drums are there. z: 192 sums, and how many times two bars they hold */
  const H = N.pt_b.length, o = new Array(32).fill(0); if (!z[192]) return o; const x = z.map(v => v / z[192]), y = Float32Array.from({ length: 96 }, (_, i) => x[i] * N.pt_s[i] + x[96 + i] * N.pt_u[i] + N.pt_d[i]); for (let h = 0; h < H; h++) { let v = N.pt_b[h]; for (let i = 0; i < 192; i++) v += x[i] * N.pt_a[i * H + h]; if (v > 0) for (let i = 0; i < 96; i++) y[i] += v * N.pt_c[h * 96 + i]; }
  for (let i = 0; i < 96; i++) if (y[i] > 0) o[i / 3 | 0] |= 1 << i % 3; let same = 0; for (let i = 0; i < 16; i++) same += o[i] === o[i + 16]; return same >= 15 ? o.slice(0, 16) : o;
}
function shorter(ev, S) {                    /* a loop that repeats after 1, 2 or 4 bars does not need all of it */
  for (let n = 16; n < S; n *= 2) { const key = i => ev.filter(e => e[0] >= i && e[0] < i + n).map(e => [e[0] - i, e[1]].join()).join(';'), k = key(0); let ok = true; for (let i = n; i < S && ok; i += n) ok = key(i) === k; if (ok) return [ev.filter(e => e[0] < n), n]; } return [ev, S];
}
function notesOf(row) {                      /* steps -> [step, value]: a new note, or REST where it ends */
  const o = []; let was = -1; row.forEach((v, i) => { if (v.p < 0) { if (was >= 0 || i === 0) o.push([i, REST]); was = -1; } else if (v.on || i === 0 || v.p !== was) { o.push([i, Math.min(103, Math.max(0, v.p - 24))]); was = v.p; } }); return o;
}
function part(q, max) {                      /* one part of 8 bars: the loops of the four sounds. q: from shape() */
  const len = new Array(16).fill(0), list = [[], [], [], []], put = (c, l, ev, n) => { if (!ev.length) return; const [e, k] = shorter(ev, n); e.forEach(([i, v]) => list[c].push([i, l, v])); len[c * 4 + l] = k; };
  put(0, 2, q.beat.map((m, i) => [i, 64 + m]).filter(e => e[1] > 64), q.beat.length); put(1, 0, notesOf(q.bass), q.bass.length);
  const { row, on, where } = q.chord, W = (h, i) => (where[h >> 1].length ? where[h >> 1] : where)[(h % 2) * 8 + i], rows = where[0].length ? where : [where], root = [], type = []; let last = 52, was = null, quiet = false;
  for (let h = 0; h < 16; h++) {
    const c = row[h % row.length]; if (!on[h]) { if (!quiet) root.push([h * 8, REST]); quiet = true; was = null; continue; }
    const m = [36, 48, 60].map(b => b + c.root).filter(m => m > 44 && m < 61).sort((x, y) => Math.abs(x - last) - Math.abs(y - last))[0], neu = !was || c.root !== was.root || c.type !== was.type; last = m; quiet = false;
    const many = rows[(h >> 1) % rows.length].filter(Boolean).length > 1, at = many ? [0, 1, 2, 3, 4, 5, 6, 7].filter(i => W(h, i)) : []; if (neu && (!at.length || at[0] > 3)) at.unshift(0); at.forEach(i => root.push([h * 8 + i, m - 24])); if (neu && (!type.length || type.at(-1)[1] !== c.type)) type.push([h * 8 + at[0], c.type]); was = c;
  }
  put(2, 0, root, PART); put(2, 1, type, PART); const m = q.mel, over = m.length < PART && m[0].p >= 0 && !m[0].on && m.at(-1).p === m[0].p, mel = over ? Array.from({ length: PART }, (_, i) => m[i % m.length]) : m; put(3, 0, notesOf(mel), mel.length);   /* over: a note goes on where the loop begins again. The synth starts it again there, so this loop is written out */
  /* not too many changes: first the drums get one bar, then the shortest notes go: first of the chords, then of the bass, and of the melody last */
  const all = () => list.reduce((q, l) => q + l.length, 0); if (all() > max && len[2] === 32) { list[0] = list[0].filter(e => e[0] < 16); len[2] = 16; }
  for (const c of [2, 1, 3]) while (all() > max && list[c].filter(e => !e[1]).length > 16) { let w = 1e9, j = -1; list[c].forEach((e, i) => { if (!i || e[1]) return; const next = list[c].slice(i + 1).find(x => !x[1]), v = c === 2 && !(e[0] % 8) ? 99 : e[2] === REST ? .5 : (next ? next[0] : len[c * 4]) - e[0]; if (v < w) { w = v; j = i; } }); list[c].splice(j, 1); }
  list.forEach(l => l.sort((x, y) => x[0] - y[0] || x[1] - y[1])); return { len, list };
}
const pit = v => [v % 12, (v / 12 | 0) + 1], numbers = q => q.list.flat().map(([s, l, v]) => s << 9 | l << 7 | v);
function song(R, opt = {}) {                 /* all of it, or only 8 bars from opt.bar */
  const bars = opt.bar === undefined ? Array.from({ length: Math.min(64, Math.max(1, Math.ceil((R.to - R.from - 2) / 8))) }, (_, k) => R.from + k * 8) : [opt.bar]; return tape(R, tight => shape(R, bars, tight), bars.length, opt);
}
function tape(R, planOf, n, opt = {}) {      /* planOf: what the four sounds do in each part of 8 bars. If it is too much for one page of the memory, more parts must be alike, and then the shortest notes go */
  const V = { ...R.voices, ...opt }, row = [], parts = [], keys = []; let plan, max = 178, size, tight = 1;
  do { if (max === 178) plan = planOf(tight); row.length = parts.length = keys.length = 0; size = 2 + n; for (let k = 0; k < n; k++) { const q = part(plan[k], max), key = JSON.stringify(q); let i = keys.indexOf(key); if (i < 0) { i = keys.push(key) - 1; parts.push(q); size += 15 + numbers(q).length; } row.push(i); } if (tight < 6 && size > NTAPE) tight *= 1.45; else max -= 12; } while (size > NTAPE && max > 40);
  const first = (c, l, d) => { for (const q of parts) { const e = q.list[c].find(e => e[1] === l && !(l === 0 && e[2] === REST)); if (e) return e[2]; } return d; }, has = c => parts.some(q => q.list[c].some(e => e[1] || e[2] !== REST) && q.list[c].length); const P = [[0, 2, V.kit, OWNR, 500, 8, 0, 1, 0, 0, has(0) ? 0 : 1, 780]];
  let [r, o] = pit(first(1, 0, 12)); P.push([r, o, 0, FREE, 460, V.bass, 0, 1, 0, 0, has(1) ? 0 : 1, 800]); [r, o] = pit(first(2, 0, 28)); P.push([r, o, first(2, 1, 4), FREE, 430, V.ch, 0, 1, 0, 0, has(2) ? 0 : 1, 560]); [r, o] = pit(first(3, 0, 48)); P.push([r, o, 0, FREE, 480, V.mel, 0, 1, 0, 0, has(3) ? 0 : 1, 700]);
  const pack = q => [15 + numbers(q).length, 0, 0, 0, 0, ...[0, 1, 2, 3, 4, 5, 6, 7].map(i => q.len[2 * i] | q.len[2 * i + 1] << 8), q.list[0].length | q.list[1].length << 8, q.list[2].length | q.list[3].length << 8, ...numbers(q)], q = parts[row[0]];
  return { p: P.flat(), g: [Math.min(180, Math.max(60, Math.round(R.bpm))), opt.swing ?? R.swing ?? 0, 200, 280, 0, 13, 0], r: [0, 0, 0, 0], s: [1, 2, 3, 4], m: [...q.len, ...q.list.map(l => l.length), ...numbers(q)], l: opt.bar === undefined ? [TAPE, n, ...row, ...parts.flatMap(pack)] : null, f: P.map(q => q[11] / 1000), parts: n, size, voices: V, row, plan: parts };
}
/* ---------- a MIDI file becomes a song. Its notes are exact, so the page does not listen: it only chooses which notes each of the four sounds gets ---------- */
function midiRead(b) {                       /* the notes of a MIDI file, in ticks: [{ t: start, d: length, n: note, v, ch: channel, tr: track }], and its tempos, time signatures, track names, programs and words. null = not such a file */
  const u32 = i => (b[i] << 24 | b[i + 1] << 16 | b[i + 2] << 8 | b[i + 3]) >>> 0, tag = (i, t) => [...t].every((c, k) => b[i + k] === c.charCodeAt(0)), text = d => String.fromCharCode(...d.subarray(0, 200)); let at = 0; while (at < 64 && !tag(at, 'MThd')) at++;   /* a RIFF file has its head a little later */
  if (!tag(at, 'MThd') || u32(at + 4) < 6) return null; const ppq = b[at + 12] << 8 | b[at + 13]; if (ppq & 0x8000 || !ppq) return null;   /* time in frames of a film: not for music with a beat */
  const notes = [], tempo = [], sig = [], names = [], prog = {}, words = []; let p = at + 8 + u32(at + 4), end = 0, tr = -1;
  while (p + 8 <= b.length) {
    const stop = Math.min(b.length, p + 8 + u32(p + 4)); if (!tag(p, 'MTrk')) { p = stop; continue; }
    let i = p + 8, t = 0, run = 0; const open = new Map(), num = () => { let v = 0, c; do { c = b[i++]; v = v * 128 + (c & 127); } while (c & 128 && i < stop); return v; }; tr++;
    while (i < stop) {
      t += num(); let st = b[i]; if (st & 128) i++; else st = run;                 /* no status byte: the same kind of message as the one before */
      if (st === 0xFF) { const type = b[i++], len = num(), d = b.subarray(i, i + len); i += len; if (type === 0x51 && len >= 3) tempo.push([t, d[0] << 16 | d[1] << 8 | d[2]]); else if (type === 0x58 && len >= 2) sig.push([t, d[0], 1 << d[1]]); else if (type === 3) names[tr] = names[tr] || text(d); else if (type === 5 || type === 1) words.push([t, text(d), type, tr]); else if (type === 0x2F) break; continue; }
      if (st === 0xF0 || st === 0xF7) { i += num(); continue; }
      if (st < 0x80 || st > 0xEF) break;                                          /* this track is broken from here */
      run = st; const k = st >> 4, ch = st & 15, a = b[i++] & 127, v = k === 12 || k === 13 ? 0 : b[i++] & 127, key = ch << 7 | a;
      if (k === 9 && v) { if (!open.has(key)) open.set(key, []); open.get(key).push(notes.push({ t, d: 0, n: a, v, ch, tr }) - 1); }
      else if (k === 8 || k === 9) { const l = open.get(key); if (l && l.length) { const o = notes[l.shift()]; o.d = t - o.t; } }
      else if (k === 12 && prog[tr + ',' + ch] === undefined) prog[tr + ',' + ch] = a;
    }
    for (const l of open.values()) for (const j of l) notes[j].d = t - notes[j].t;   /* a key that never comes up: until the end of its track */
    end = Math.max(end, t); p = stop;
  }
  return { ppq, notes: notes.filter(n => n.d > 0), tempo, sig, names, prog, words, end };
}
const CHORDS = [[0], [0, 7], [0, 2, 7], [0, 5, 7], [0, 4, 7], [0, 3, 7], [0, 4, 7, 11], [0, 3, 7, 10], [0, 4, 7, 10], [0, 2, 4, 11], [0, 2, 3, 10], [0, 3, 6, 9]];   /* the notes of the 12 chord types of the synth, see CHT in core.c */
const GM = [2, 3, 4, 1, 0, 5, 5, 6, 6, 3, 7, 5, 3, 1, 3, 7];   /* the 16 families of instruments in a MIDI file -> the sound of Stemless that is most like them */
function midi(b) {                           /* -> { q: the song as from tape(), end: its last step, name, words }, or null */
  const M = midiRead(b); if (!M || !M.notes.length) return null;
  /* one tempo: the one that lasts the longest time. The synth can play 60 to 180 beats in a minute, so a faster or slower file gets steps of another size */
  const tp = M.tempo.sort((x, y) => x[0] - y[0]); let us = 500000, most = tp.length ? tp[0][0] : 1; tp.forEach((q, i) => { const d = (i + 1 < tp.length ? tp[i + 1][0] : Math.max(M.end, q[0] + 1)) - q[0]; if (d > most) { most = d; us = q[1]; } });
  let bpm = us > 0 ? 6e7 / us : 120, spq = 4; while (bpm > 180 && spq > 1) { bpm /= 2; spq /= 2; } while (bpm < 60 && spq < 16) { bpm *= 2; spq *= 2; } bpm = Math.min(180, Math.max(60, bpm));   /* a tempo that no music has: the song is legal, and its speed is the nearest one */
  const S1 = t => Math.round(t * spq / M.ppq), sg = M.sig.find(q => q[0] === 0) || M.sig[0] || [0, 4, 4], bar0 = Math.round(sg[1] * 4 / sg[2] * spq), bar = bar0 >= 4 && bar0 <= 64 && !(bar0 & 3) ? bar0 : 16;   /* steps in one bar */
  const last = Math.max(...M.notes.map(n => S1(n.t + n.d))), end = Math.min(64 * PART, Math.ceil(Math.max(1, last) / bar) * bar), n = Math.ceil(end / PART), S = n * PART;
  /* the instruments: each track and channel is one. Which one is the bass, which one has the melody? All others make the chords */
  const G = new Map(); for (const o of M.notes) { if (o.ch === 9 || S1(o.t) >= S) continue; const k = o.tr + ',' + o.ch; if (!G.has(k)) G.set(k, { k, tr: o.tr, ch: o.ch, l: [], name: M.names[o.tr] || '' }); G.get(k).l.push(o); }
  for (const g of G.values()) { g.prog = M.prog[g.k] ?? Object.entries(M.prog).find(([k]) => +k.split(',')[1] === g.ch)?.[1] ?? 0; g.fam = g.prog >> 3; g.mean = g.l.reduce((a, o) => a + o.n, 0) / g.l.length; const e = g.l.flatMap(o => [[o.t, 1], [o.t + o.d, -1]]).sort((x, y) => x[0] - y[0] || x[1] - y[1]); let now = 0, sum = 0; for (const [, d] of e) { now += d; if (d > 0) sum += now; } g.poly = sum / g.l.length; }
  const all = [...G.values()], best = (l, f) => l.reduce((a, g) => !a || f(g) > f(a) ? g : a, null), count = g => g.l.length;
  const bass = best(all.filter(g => (g.fam === 4 || /bass/i.test(g.name)) && g.mean < 60), count) || best(all.filter(g => g.mean < 47 && g.poly < 1.35 && g.l.length >= 8), g => -g.mean);
  const tune = /melod|vocal|voice|lead|sing|vox|chant/i, mel = best(all.filter(g => g !== bass && tune.test(g.name)), count) || best(all.filter(g => g !== bass && g.poly <= 1.3 && g.l.length >= 12 && g.mean >= 52 && g.mean <= 90), g => g.l.length * ([6, 7, 8, 9, 10].includes(g.fam) || g.prog === 52 || g.prog === 53 || g.prog === 54 ? 1.6 : 1) * (g.ch === 3 ? 1.4 : 1) * (g.mean > 60 ? 1.2 : 1));
  const rest = all.filter(g => g !== bass && g !== mel), cn = rest.flatMap(g => g.l), fold = p => { while (p < 24) p += 12; while (p > 95) p -= 12; return p; };
  const mono = (l, high) => {                /* one note at a time: of the notes that start together, the highest one or the lowest one. A note sounds until its end or until the next note */
    const row = Array.from({ length: S }, () => ({ p: -1, on: false })), at = new Map(); for (const o of l) { const s = S1(o.t), c = at.get(s); if (!c || (high ? o.n > c.n : o.n < c.n) || (o.n === c.n && o.d > c.d)) at.set(s, o); }
    const k = [...at.keys()].sort((x, y) => x - y); k.forEach((s, i) => { const o = at.get(s), stop = Math.min(Math.max(s + 1, S1(o.t + o.d)), i + 1 < k.length ? k[i + 1] : S, S), p = fold(o.n); for (let x = s; x < stop; x++) row[x] = { p, on: x === s }; }); return row;
  };
  /* a file without a bass or without a melody, for example a piano alone: the lowest notes are the bass, and the highest ones are the melody */
  const bs = mono(bass ? bass.l : cn.filter(o => o.n < 52), false), top = cn.length ? cn.reduce((a, o) => a + o.n, 0) / cn.length : 60, ml = mono(mel ? mel.l : cn.filter(o => o.n >= Math.max(55, top)), true);
  /* the drums of channel 10, as the drum list of MIDI names them */
  const DR = k => k === 35 || k === 36 ? 1 : [37, 38, 40, 41, 43, 45, 47, 48, 50].includes(k) ? 2 : k === 39 ? 8 : [42, 44, 46, 51, 53, 54, 59, 69, 70, 82].includes(k) ? 4 : 0, beat = new Uint8Array(S); for (const o of M.notes) if (o.ch === 9 && S1(o.t) < S) beat[S1(o.t)] |= DR(o.n);
  const loopOf = (k, must) => {              /* the beat of one part: one bar or two bars that come again, if most of its hits are like that. Else all of it, or with must, the two bars that are nearest to it */
    const a = k * PART, hits = beat.subarray(a, a + PART).reduce((q, m) => q + [0, 1, 1, 2, 1, 2, 2, 3, 1, 2, 2, 3, 2, 3, 3, 4][m], 0); if (!hits) return new Array(16).fill(0); let o;
    for (const L of [bar, 2 * bar].filter(L => L <= 64)) { o = new Array(L).fill(0); let bad = 0; for (let i = 0; i < L; i++) for (let d = 0; d < 4; d++) { let yes = 0, all = 0; for (let x = a + i; x < a + PART; x += L) { all++; yes += beat[x] >> d & 1; } if (2 * yes > all) { o[i] |= 1 << d; bad += all - yes; } else bad += yes; } if (bad <= .12 * hits || (L === 2 * bar && bad <= .3 * hits)) return o; }
    return must ? o : Array.from(beat.subarray(a, a + PART));
  };
  /* the chords: for each half bar, the chord type whose notes are nearest to what the other instruments play. A note that is not in the chord costs more than a note of the chord that nobody plays */
  const H = S / 8, W = new Float32Array(H * 12), hit = new Uint8Array(S), low = new Int8Array(H).fill(-1); for (const o of cn) { const a = S1(o.t), z = Math.min(S, Math.max(a + 1, S1(o.t + o.d))); if (a >= S) continue; hit[a] = Math.min(9, hit[a] + 1); for (let h = a >> 3; h * 8 < z; h++) W[h * 12 + o.n % 12] += Math.min(z, h * 8 + 8) - Math.max(a, h * 8) + (a >= h * 8 ? 2 : 0); }
  for (let h = 0; h < H; h++) for (let x = h * 8; x < h * 8 + 8; x++) if (bs[x].p >= 0) { low[h] = bs[x].p % 12; break; }
  const ch = [], on = []; let was = null; for (let h = 0; h < H; h++) {
    const w = W.subarray(h * 12, h * 12 + 12), sum = w.reduce((a, v) => a + v, 0), big = Math.max(...w); if (sum < 2) { on.push(false); ch.push(was || { root: 0, type: 0 }); continue; }
    let top = -1e9, c = null; for (let r = 0; r < 12; r++) for (let t = 0; t < 12; t++) { let v = 0; const inn = CHORDS[t].map(i => (i + r) % 12); for (let q = 0; q < 12; q++) v += inn.includes(q) ? (w[q] > .15 * big ? w[q] : -.12 * big) : -1.1 * w[q]; v += w[r] * .3 + (low[h] === r ? .25 * big : 0) + (was && was.root === r && was.type === t ? .15 * big : 0) - .02 * big * t; if (v > top) { top = v; c = { root: r, type: t }; } }
    on.push(true); ch.push(c); was = c;
  }
  const exact = Array.from({ length: n }, (_, k) => { const a = k * PART, where = Array.from({ length: 8 }, (_, bb) => { const two = Array.from({ length: 16 }, (_, i) => hit[a + bb * 16 + i] >= 2), one = Array.from({ length: 16 }, (_, i) => hit[a + bb * 16 + i] >= 1 && !(i & 1)); return two.some(Boolean) ? two : one; });
    return { beat: loopOf(k), bass: bs.slice(a, a + PART), mel: ml.slice(a, a + PART), chord: { row: ch.slice(a / 8, a / 8 + 16), on: on.slice(a / 8, a / 8 + 16), where } }; });
  /* a song must fit in one page of the SP-1's memory. If it does not, parts that are nearly the same become the same: for example the second verse plays like the first one. tight: 1 = only exact copies, and more with each try */
  const alike = (x, y) => { let v = 0; for (let i = 0; i < PART; i++) v += 2 * (ml[x * PART + i].p === ml[y * PART + i].p) + (bs[x * PART + i].p === bs[y * PART + i].p) + .5 * (beat[x * PART + i] === beat[y * PART + i]) + .5 * (ch[x * 16 + (i >> 3)].root === ch[y * 16 + (i >> 3)].root && ch[x * 16 + (i >> 3)].type === ch[y * 16 + (i >> 3)].type); return v / (4 * PART); };   /* the melody counts the most: two parts with different melodies are never the same */
  const planOf = (tight, m = n) => { const need = tight <= 1 ? 2 : Math.max(.8, 1 - .04 * Math.round(Math.log(tight) / Math.log(1.45))), own = [], l = exact.slice(0, m).map((q, k) => tight > 1 && q.beat.length > 64 ? { ...q, beat: loopOf(k, true) } : q); return l.map((q, k) => { for (const j of own) if (alike(j, k) >= need) return l[j]; own.push(k); return q; }); };   /* and a beat that never comes again becomes two bars */
  const famOf = g => g ? GM[g.fam] : -1, chg = best(rest, g => g.l.reduce((a, o) => a + o.d, 0)), held = mel && (tune.test(mel.name) || [5, 6, 7, 8, 9, 10].includes(mel.fam));
  const voices = { kit: 4, bass: 0, ch: chg ? ([5, 6, 11].includes(chg.fam) ? 5 : chg.fam === 2 ? 4 : chg.fam === 0 ? 2 : [3, 13].includes(chg.fam) ? 1 : GM[chg.fam] || 2) : 2, mel: mel ? (held ? 6 : famOf(mel) || 3) : 3, sung: !!held };
  let m = n, q = tape({ voices, bpm, swing: 0 }, planOf, m, {}); while (q.size > NTAPE && m > 1) { m = Math.max(1, Math.floor(m * .85)); q = tape({ voices, bpm, swing: 0 }, t => planOf(t, m), m, {}); }   /* still too much: the song ends earlier */
  if (q.size > NTAPE) return null; return { q, end: Math.min(end, m * PART), cut: m < n, bar, bpm: Math.round(bpm), name: (M.names[0] || '').replace(/[^\x20-\x7e]/g, '').trim().slice(0, 60), roles: { bass: bass?.k, mel: mel?.k, chords: rest.map(g => g.k) }, words: M.words };
}
/* ---------- the sections of a song: the start, the verses, the chorus, the parts without singing, the end. All places are in bars from the first bar ---------- */
function look(R) {                           /* what each bar is like: how loud, the drums, the chords, the bass, a singer; and how much the music changes at its start, about 0 to 1 */
  const n = R.bars, S = R.S, at = b => R.phase + b * 16, tm = b => R.st[Math.min(S - 1, Math.max(0, at(b)))], o = { loud: new Float32Array(n), on: new Float32Array(n), like: new Float32Array(n * 120), change: new Float32Array(n + 1) }, tone = new Float32Array(n * NB), e = R.ear;
  for (let b = 0; b < n; b++) {
    const t0 = Math.round(tm(b)), t1 = Math.max(t0 + 1, Math.round(tm(b + 1))), T = o.like.subarray(b * 120, b * 120 + 120); let all = 0; for (let t = t0; t < t1; t++) for (let k = 0; k < NB; k++) { const v = R.B.o[t * NB + k] ** 2; tone[b * NB + k] += v; all += v; }
    for (let k = 0; k < NB; k++) tone[b * NB + k] = Math.log10(tone[b * NB + k] / (t1 - t0) + 1e-9); o.loud[b] = 10 * Math.log10(all / (t1 - t0) + 1e-9); [R.D.kick, R.D.snare, R.D.hat].forEach((d, j) => { for (let i = 0; i < 16; i++) T[j * 16 + i] = sig(d[at(b) + i] ?? -5); });
    for (let q = 0; q < 2; q++) for (let k = 0; k < 144; k++) T[48 + q * 12 + (k / 12 | 0)] += Math.exp(R.C[(b * 2 + q) * 144 + k] || -9); for (let i = 0; i < 16; i++) for (let p = 3; p < 46; p++) T[72 + (i >> 2) * 12 + (p + 9) % 12] += Math.exp(R.bs.sounds[(at(b) + i) * 89 + p] ?? -30) / 4;
    if (e) { const f = e.fps * R.slow / FPS, i = Math.round(t0 * f), j = Math.max(i + 1, Math.round(t1 * f)); for (let k = i; k < j; k++) o.on[b] += (e.on[k] || 0) / (j - i); }
  }
  for (const [X, w, a, z, g] of [[tone, NB, 0, NB, 1], [o.like, 120, 0, 48, 1.4], [o.like, 120, 48, 72, .7], [o.like, 120, 72, 120, .7]]) for (const far of [2, 4]) {   /* two and four bars before each place against the bars after it */
    const v = new Float32Array(n + 1), mean = (i, j) => { const m = new Float64Array(z - a); let c = 0; for (let b = Math.max(0, i); b < Math.min(n, j); b++) { c++; for (let k = a; k < z; k++) m[k - a] += X[b * w + k]; } return m.map(x => x / Math.max(1, c)); }; for (let b = 1; b < n; b++) { const x = mean(b - far, b), y = mean(b, b + far); let d = 0; for (let k = 0; k < x.length; k++) d += (x[k] - y[k]) ** 2; v[b] = Math.sqrt(d); }
    const l = Array.from(v).sort((x, y) => x - y), mid = l[n >> 1], top = l[Math.floor(n * .93)] - mid || 1; for (let b = 1; b < n; b++) o.change[b] += g * Math.max(-.5, Math.min(1.6, (v[b] - mid) / top)) / 7.6;
  } o.change[0] = o.change[n] = 1; return o;
}
const word = t => (t || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/['\u2018\u2019`\u00b4]/g, '').replace(/[^\p{L}\p{N}]+/gu, ' ').trim();
function blocks(L) {                         /* lines [{ x, e, text }] -> blocks of lines. back: the part of a block whose words come back at another place, as in a chorus */
  const n = L.length, key = L.map(l => word(l.text)), alike = (i, j) => { if (i < 0 || j < 0 || i >= n || j >= n || !key[i] || !key[j]) return false; if (key[i] === key[j]) return true; const a = new Set(key[i].split(' ')), b = new Set(key[j].split(' ')); let c = 0; for (const w of a) if (b.has(w)) c++; return a.size > 2 && c >= .7 * Math.max(a.size, b.size); };
  const M = key.map((k, i) => key.map((_, j) => j).filter(j => j !== i && Math.abs(L[i].x - L[j].x) > 5 && alike(i, j) && (alike(i - 1, j - 1) || alike(i + 1, j + 1) || k.split(' ').length > 3))), back = M.map(m => m.length > 0), first = M.map((m, i) => m.some(j => !alike(i - 1, j - 1))); let o = [], b = null;
  L.forEach((l, i) => { const p = L[i - 1]; if (!p || l.x - p.e > 2.4 || l.x - L[b.i].x > 2.5 && (back[i] !== back[i - 1] || back[i] && first[i])) o.push(b = { i, j: i }); b.j = i + 1; });
  for (let k = 0; k < o.length && o.length > 1; k++) { const q = o[k]; if (q.j - q.i > 1 && L[q.j - 1].e - L[q.i].x > 2.2) continue; const p = o[k - 1], z = o[k + 1], g0 = p ? L[q.i].x - L[p.j - 1].e : 99, g1 = z ? L[z.i].x - L[q.j - 1].e : 99; if (Math.min(g0, g1) > 4) continue; if (g0 <= g1) p.j = q.j; else z.i = q.i; o.splice(k--, 1); }   /* one short line goes to the block that is nearer */
  for (const q of o) { let r = 0, all = 0; for (let i = q.i; i < q.j; i++) { const d = L[i].e - L[i].x + .5; all += d; if (back[i]) r += d; } q.back = r / all; }
  for (let k = 1; k < o.length; k++) { const p = o[k - 1], q = o[k]; if (p.back < .5 || q.back < .5 || L[q.i].x - L[p.j - 1].e > 2.4 || L[q.j - 1].e - L[p.i].x > 17) continue; let same = 0; for (let i = q.i; i < q.j; i++) for (let j = p.i; j < p.j; j++) if (alike(i, j)) { same++; break; } if (same >= .5 * (q.j - q.i) && L[q.i].x - L[p.i].x > 6.5) continue; p.j = q.j; p.back = (p.back + q.back) / 2; o.splice(k--, 1); }   /* neighbours that both come back are one chorus, but not if the second one starts the first one again */
  return o.length > 2 ? o.filter(b => b.j - b.i > 1 || L[b.i].e - L[b.i].x > 1.1) : o;
}
const eights = d => { d = ((d % 8) + 8) % 8; return d === 0 ? 0 : d === 4 ? .12 : d % 2 ? .5 : .32; };   /* most sections have 8 bars, or 4 */
function sections(R, L) {                    /* L: the lines with their places in bars: { x, e, text } */
  const N = R.look.change, n = R.bars, from = R.from, to = R.to, o = blocks(L); if (!o.length) return []; const X = o.map(b => L[b.i].x), E = o.map(b => L[b.j - 1].e);
  /* the music of a block starts at the bar line near its first line, where the music changes, and 4 or 8 bars after the last one */
  let best = null; o.forEach((_, k) => { const lo = Math.max(from, Math.floor(Math.max(k ? E[k - 1] - .35 : from, X[k] - 2.5))), hi = Math.max(lo, Math.min(n - 1, Math.ceil(X[k] + .9))), c = []; for (let v = lo; v <= hi; v++) { const d = X[k] - v, cost = (d < -1.1 ? .9 : d < -.75 ? .4 : d < -.5 ? .15 : d <= .35 ? 0 : d <= 1.25 ? .2 : .36) - N[v]; let m = { v, s: cost + .5 * eights(v - from), p: null }; if (best) { m = null; for (const q of best) { const s = q.s + cost + (X[k] - E[k - 1] > 4 ? .5 : 1) * eights(v - q.v) + (v <= q.v ? 9 : 0); if (!m || s < m.s) m = { v, s, p: q }; } } c.push(m); } best = c; });
  let e = best.reduce((x, y) => y.s < x.s ? y : x); const st = [], out = [], add = (a, z, kind, i, j, of = -1) => { if (z > a) out.push({ a, z, kind, i, j, of }); }; while (e) { st.unshift(e.v); e = e.p; }
  { const d = o.map((b, k) => X[k] - st[k]), c = d.filter((_, k) => o[k].back > .5).sort((x, y) => x - y), mid = c[c.length >> 1]; if (c.length > 2) o.forEach((b, k) => { const v = Math.round(X[k] - mid); if (b.back > .5 && Math.abs(d[k] - mid) > .6 && v >= from && (!k || v > Math.max(st[k - 1] + 2, E[k - 1] - .5)) && (k + 1 === o.length || v < st[k + 1] - 1)) st[k] = v; }); }   /* all choruses start in the same way */
  add(from, st[0], 'start', 0, 0);
  o.forEach((b, k) => { const last = k + 1 === o.length, next = last ? Math.max(to, st[k] + 1) : st[k + 1], kind = b.back > .5 ? 'chorus' : 'verse'; let z = next;
    if (last || next - E[k] > 3.2) { let m = null; for (let v = Math.max(st[k] + 1, Math.ceil(E[k] - .25)); v <= Math.min(next, Math.ceil(E[k]) + 4); v++) { const s = eights(v - st[k]) - .6 * N[v] + .09 * (v - E[k]); if (!m || s < m.s) m = { v, s }; } if (m && (last || next - m.v >= 4)) z = m.v; }
    let p = st[k], i = b.i; while (z - p > 12) {   /* a long block: two or more pieces, at a multiple of 8 bars where a line starts */
      let m = null; for (let v = p + 7; v <= Math.min(z - 6, p + 17); v++) { let j = i + 1; while (j < b.j && L[j].x <= v - .9) j++; if (j >= b.j) continue; const d = L[j].x - v, s = eights(v - p) - .5 * N[v] + (Math.abs(d) > .85 ? .5 : 0) + (L[j - 1].e > v + .4 ? .8 : 0) + .03 * Math.abs(v - p - 8); if (s < .6 && (!m || s < m.s)) m = { v, j, s }; } if (!m) break; add(p, m.v, kind, i, m.j, k); p = m.v; i = m.j; }
    add(p, z, kind, i, b.j, k); if (next > z) add(z, next, last ? 'end' : 'play', b.j, b.j); });
  return out;
}
function sectionsByEar(R) {                 /* the same without lyrics: sections of about 8 bars that start where the music changes. If somebody sings in them, the loudest kind that comes back is the chorus */
  const { change, on, loud, like } = R.look, a = R.from, z = R.to, n = z - a, S = new Float64Array(n + 1).fill(-1e9), P = new Int16Array(n + 1), N = R.notes = R.notes || notes(R); S[0] = 0;
  for (let e = 2; e <= n; e++) for (let l = 2; l <= Math.min(20, e); l++) { const b = e - l, v = S[b] + (e < n ? change[a + e] : 0) - eights(l) - .05 * Math.abs(l - 8) - .22 - (l > 12 ? .3 : 0); if (v > S[e]) { S[e] = v; P[e] = b; } }
  const cut = [n]; while (cut[0] > 0) cut.unshift(P[cut[0]]); const o = cut.slice(1).map((e, k) => ({ a: a + cut[k], z: a + e, i: 0, j: 0, of: -1 })), mean = (v, s) => { let x = 0; for (let b = s.a; b < s.z; b++) x += v[b] || 0; return x / (s.z - s.a); };
  const all = Array.from(on.subarray(a, z)).sort((x, y) => x - y), hi = all[Math.floor(n * .8)] || 0, lo = all[Math.floor(n * .1)] || 0, th = Math.max(.3, lo + .5 * (hi - lo)); o.forEach(s => { s.on = mean(on, s); s.loud = mean(loud, s); s.sung = s.on > th; });
  /* how alike are two sections? The notes of the melody, and the chords and the bass */
  const pair = (x, y) => { const l = Math.min(x.z - x.a, y.z - y.a) * 16; let hit = 0, m = 0, c = 0, u = 1e-9, v = 1e-9; for (let i = 0; i < l; i++) { const p = N.mel[(x.a - a) * 16 + i] >> 1, q = N.mel[(y.a - a) * 16 + i] >> 1; if (p || q) m++; if (p && p === q) hit++; } for (let b = 0; b < l / 16; b++) for (let k = 48; k < 120; k++) { const p = like[(x.a + b) * 120 + k], q = like[(y.a + b) * 120 + k]; c += p * q; u += p * p; v += q * q; } return .6 * (m > 20 ? hit / m : 0) + .4 * c / Math.sqrt(u * v); };
  const V = o.filter(s => s.sung), G = []; for (const s of V) { let b = null; for (const g of G) { const v = Math.max(...g.map(t => pair(s, t))); if (v > .5 && (!b || v > b.v)) b = { v, g }; } if (b) b.g.push(s); else G.push([s]); }
  const back = G.filter(g => g.length > 1), rank = g => g.reduce((x, s) => x + s.loud, 0) / g.length + 1.2 * Math.min(4, g.length) + (g[0] === V[0] ? -2.5 : 0), best = back.length ? back.reduce((x, y) => rank(y) > rank(x) ? y : x) : null; if (V.length) V.forEach((s, k) => { s.i = k; s.j = k + 1; s.of = k; });
  const f = o.findIndex(s => s.sung), l = o.length - 1 - [...o].reverse().findIndex(s => s.sung); o.forEach((s, k) => { s.kind = s.sung ? best && best.includes(s) ? 'chorus' : 'verse' : k < f ? 'start' : k > l ? 'end' : 'play'; });
  const m = []; for (const s of o) { const p = m.at(-1); if (p && p.kind === s.kind && !s.sung) p.z = s.z; else m.push(s); } R.lines = V.map(s => ({ x: s.a, e: s.z - .3, text: '' })); return m;
}
/* ---------- the short version for karaoke ---------- */
function choose(R, list, want = 110) {       /* which sections stay, so that the song has about so many seconds? A short start, the first verse, the first chorus, the last chorus and the end. If there is time, more of them come back, the best ones first */
  const bar = 240 / R.bpm, sung = list.map((s, k) => k).filter(k => list[k].i < list[k].j), len = k => (list[k].z - list[k].a) * bar, keep = list.map(() => false), units = [], cho = sung.filter(k => list[k].kind === 'chorus'); if (!sung.length) return list.map(() => true);
  for (const k of cho) { const u = units.at(-1); if (u && u.at(-1) === k - 1 && (list[k].of === list[k - 1].of || (list[k - 1].z - list[u[0]].a) < 7)) u.push(k); else units.push([k]); }   /* a short chorus takes its neighbour */
  const c0 = units[0] || [], c1 = units.length > 1 ? units.at(-1) : [], v0 = sung.filter(k => !c0.length || k < c0[0]), rest = sung.filter(k => !v0.includes(k) && !c0.includes(k) && !c1.includes(k)); let total = head(R, list) * bar + 1.5 * bar; const take = l => l.forEach(k => { if (!keep[k]) { keep[k] = true; total += len(k); } });
  /* the first verse has its first lines and the lines before the chorus, about 40 seconds at most */
  if (list[0].kind === 'start') keep[0] = true; const most = Math.max(40, want * .36); if (v0.length) { take([v0[0]]); const l = [v0.at(-1), ...v0.slice(1, -1)]; let t = len(v0[0]); for (const k of l) if (!keep[k] && t + len(k) <= most) { take([k]); t += len(k); } }
  take(c0); if (c1.length) take(c1); else if (rest.length) take([rest.at(-1)]);
  const end = c1[0] ?? sung.at(-1) + 1, second = units[1] && units[1] !== c1 ? units[1][0] : end, between = rest.filter(k => list[k].kind === 'verse' && k > (c0.at(-1) ?? -1) && k < second), late = rest.filter(k => list[k].kind === 'verse' && k >= second && k < end);
  const more = [late.at(-1), between.at(-1), ...(units.length > 2 && units.at(-2).at(-1) === end - 1 ? units.at(-2) : []), ...between.slice(0, -1).reverse(), ...late.slice(0, -1).reverse(), ...units.slice(1, -1).reverse().flat(), ...v0, ...rest].filter(k => k !== undefined);
  for (const k of more) if (!keep[k] && total < want * .92 && total + len(k) < want * 1.28) take([k]); return keep;
}
function head(R, list) { return list[0].kind === 'start' ? Math.min(list[0].z - list[0].a, 240 / R.bpm > 2.3 ? 2 : 4) : 0; }   /* the bars of the start that stay */
function notes(R) {                          /* the full song step by step, as the four sounds play it. bass and mel: 0 = nothing, else 2 * (note + 1) + 1 if it starts here */
  const w = Array.from({ length: Math.min(64, Math.max(1, Math.ceil((R.to - R.from) / 8))) }, (_, k) => R.from + k * 8), plan = shape(R, w, 1), n = w.length * 8, o = { n, bass: new Uint8Array(n * 16), mel: new Uint8Array(n * 16), drum: new Uint8Array(n * 16), root: new Int8Array(n * 2).fill(-1), type: new Uint8Array(n * 2), hits: new Uint16Array(n) }, code = v => v.p < 0 ? 0 : 2 * (v.p + 1) + (v.on ? 1 : 0);
  plan.forEach((q, k) => { const at = k * PART; for (let i = 0; i < PART; i++) { o.bass[at + i] = code(q.bass[i % q.bass.length]); o.mel[at + i] = code(q.mel[i % q.mel.length]); o.drum[at + i] = q.beat[i % q.beat.length]; } for (let h = 0; h < 16; h++) if (q.chord.on[h]) { const c = q.chord.row[h % q.chord.row.length]; o.root[k * 16 + h] = c.root; o.type[k * 16 + h] = c.type; } let m = 0; q.chord.where.forEach((v, i) => { if (v) m |= 1 << i; }); for (let b = 0; b < 8; b++) o.hits[k * 8 + b] = m; }); return o;
}
function short(R, list, keep) {              /* a song from the sections that stay. map: [{ a, z, at, pick }]: these steps of the full song are at this step now, and the voice starts so many steps before it. end: where the song is over */
  const N = R.notes = R.notes || notes(R), from = R.from, L = R.lines || [], map = []; let at = 0; const first = keep.indexOf(true); if (first < 0) return null; const count = list[0].kind === 'start' && keep[0] ? 0 : 240 / R.bpm < 1.7 ? 2 : 1; at = count * 16;   /* no start: a hat counts one bar, or two */
  const pick = k => { const s = list[k], l = s && s.i < s.j && L[s.i]; return l && l.x < s.a ? Math.min(15, Math.ceil((s.a - l.x) * 16) + 1) : 0; };   /* the first words can come before the bar line */
  list.forEach((s, k) => { if (!keep[k]) return; const a = ((k || s.kind !== 'start' ? s.a : s.z - head(R, list)) - from) * 16, z = (s.z - from) * 16, p = map.at(-1); if (p && p.k === k - 1) { p.z = z; p.k = k; } else map.push({ a, z, at, pick: p || count ? pick(k) : 0, k }); at += z - a; });
  /* the last word, and one more bar line where the song ends */
  const last = map.at(-1), s = list[last.k], word_ = s.i < s.j ? (L[s.j - 1].e - from) * 16 : last.z, over = Math.ceil((word_ - 5) / 16) * 16; if (s.i < s.j && over > last.a + 16 && last.z - over >= 32) { at -= last.z - over; last.z = over; } const stop = last.z, end = at, total = Math.ceil((end + 28) / PART) * PART;
  const o = { bass: new Uint8Array(total), mel: new Uint8Array(total), drum: new Uint8Array(total), root: new Int8Array(total / 8).fill(-1), type: new Uint8Array(total / 8), hits: new Uint16Array(total / 16) }, S = N.n * 16;
  for (let i = 0; i < count * 4; i++) o.drum[i * 4] = 4;
  map.forEach((m, j) => { const next = map[j + 1], away = m.away = next ? pick(m.k + 1) : 0; for (let i = m.a; i < m.z && i < S; i++) { const t = m.at + i - m.a; o.bass[t] = N.bass[i] | (i === m.a && N.bass[i] ? 1 : 0); o.drum[t] = N.drum[i]; if (i < m.z - away) o.mel[t] = N.mel[i]; if (!(i % 8)) { o.root[t / 8] = N.root[i / 8]; o.type[t / 8] = N.type[i / 8]; } if (!(i % 16)) o.hits[t / 16] = N.hits[i / 16]; }
    if (m.pick) { let on = false; for (let i = m.a - m.pick; i < m.a; i++) { const v = i >= 0 ? N.mel[i] : 0, t = m.at + i - m.a; if (v & 1) on = true; if (t >= 0) o.mel[t] = on ? v : 0; } } else if (o.mel[m.at] && !(o.mel[m.at] & 1)) for (let t = m.at; t < total && o.mel[t] && !(o.mel[t] & 1); t++) o.mel[t] = 0; });   /* a note of another section does not go on here */
  /* the end: everything plays once more on the bar line, and the bass and the chord sound for one bar */
  const e = stop < S ? stop : last.a; o.drum[end] = 1; let b = 0; for (let i = e; i < Math.min(S, e + 8) && !b; i++) b = N.bass[i]; const root = N.root[Math.min(N.n * 2 - 1, e / 8)]; if (!b && root >= 0) b = 2 * (root + 36 + (root < 4 ? 12 : 0) + 1); for (let i = 0; i < 16; i++) o.bass[end + i] = b ? (b & 254) | (i ? 0 : 1) : 0; if (root >= 0) { for (let h = 0; h < 2; h++) { o.root[end / 8 + h] = root; o.type[end / 8 + h] = N.type[e / 8]; } o.hits[end / 16] = 1; }
  const line = (v, k) => Array.from(v.subarray(k * PART, k * PART + PART), c => ({ p: (c >> 1) - 1, on: !!(c & 1) })), plan = Array.from({ length: total / PART }, (_, k) => ({ bass: line(o.bass, k), mel: line(o.mel, k), beat: Array.from(o.drum.subarray(k * PART, k * PART + PART)), chord: { row: Array.from({ length: 16 }, (_, h) => ({ root: Math.max(0, o.root[k * 16 + h]), type: o.type[k * 16 + h] })), on: Array.from({ length: 16 }, (_, h) => o.root[k * 16 + h] >= 0), where: Array.from({ length: 8 }, (_, b) => Array.from({ length: 16 }, (_, i) => !!(o.hits[k * 8 + b] >> i & 1))) } }));
  const song = tape(R, () => plan, plan.length); return { ...song, map, end: end + 20, count };
}
/* ---------- real sounds: the recording of a sound becomes a file that the synth can play in time with the song. See "real sounds" in core.c ---------- */
const RL = 1240, RS = 48000, RBARS = 512, CHS = [0, 1, 2, 3];
const crc = b => { let c = ~0; for (let i = 0; i < b.length; i++) { c ^= b[i]; for (let k = 0; k < 8; k++) c = c >>> 1 ^ (c & 1 ? 0xEDB88320 : 0); } return ~c >>> 0; };
function cuts(map, steps) {                  /* the pieces of the recording that the song has: from this step of the song to that one, and the step of the recording is so many steps later */
  if (!map) return [{ from: 0, to: steps, by: 0 }]; let at = 0;
  return map.map((p, j) => { const n = map[j + 1], to = n ? p.at + p.z - p.a - Math.max(n.pick, p.away || 0) : Math.max(steps, at), o = { from: at, to, by: p.a - p.at }; at = to; return o; }).filter(o => o.to > o.from);
}
function timing(R, map, steps) {             /* where each step of the song is in the file, in samples, and where that is in the recording, in seconds */
  const time = i => when(R, i) / R.slow * RS, l = cuts(map, steps); let at = 0; for (const c of l) { c.at = at; c.t = time(c.from + c.by); at += time(c.to + c.by) - c.t; }
  const place = s => { const c = l.find(c => s < c.to) || l.at(-1); return c.at + time(s + c.by) - c.t; }; return { list: l, place, end: at };
}
function filter(step) {                      /* the numbers between two samples: 512 places with 32 samples each */
  const o = new Float32Array(513 * 32), cut = Math.min(1, 1 / step) * .96; for (let p = 0; p <= 512; p++) { let sum = 0; for (let j = 0; j < 32; j++) { const x = j - 15 - p / 512, w = Math.abs(x) >= 16 ? 0 : .42 + .5 * Math.cos(Math.PI * x / 16) + .08 * Math.cos(2 * Math.PI * x / 16), v = x === 0 ? cut : Math.sin(Math.PI * x * cut) / (Math.PI * x); sum += o[p * 32 + j] = v * w; } for (let j = 0; j < 32; j++) o[p * 32 + j] /= sum; } return o;
}
function tuned(x, rate, slow, wasm) {         /* a recording in the key of the synth, with 48000 samples in one second. Its start stays at the start */
  const e = wasm.exports || wasm, m = e.memory.buffer, I = new Float32Array(m, e.real_in(), 3 * RL + 64), X = new Float32Array(m, e.real_x(), RL), step = slow * rate / RS, o = new Float32Array(Math.floor(x.length / step)); new Float32Array(m, e.real_table(), 513 * 32).set(filter(step));
  for (let i = 0; i < o.length; i += RL) { const p = i * step, from = Math.floor(p) - 15, n = Math.ceil(RL * step) + 40, s = Math.max(0, from), t = Math.min(x.length, from + n); I.fill(0, 0, n); if (t > s) I.set(x.subarray(s, t), s - from); e.real_take(p - Math.floor(p), step); o.set(i + RL > o.length ? X.subarray(0, o.length - i) : X, i); }
  return o;
}
function inTime(R, map, steps, x) {          /* x, from tuned(), as the song has it: from its first bar, and only with its sections. Two pieces overlap for 10 ms */
  const T = timing(R, map, steps), o = new Float32Array(Math.ceil(T.place(16 * Math.ceil(steps / 16))) + 2400), F = 480;
  T.list.forEach((c, k) => {
    const more = k + 1 < T.list.length, a = Math.max(0, Math.round(c.at) - (k ? F : 0)), z = more ? Math.round(T.list[k + 1].at) : o.length, by = Math.round(c.t - c.at);
    for (let i = a; i < z; i++) { let v = x[i + by] || 0; if (k && i < a + F) v *= (i - a) / F; if (more && i >= z - F) v *= (z - i) / F; o[i] += v; }
  });
  return o;
}
const loudest = x => { let top = 1e-4; for (const v of x) if (v > top) top = v; else if (-v > top) top = -v; return top; };
function pack(x, wasm) {                     /* one recording in blocks of 512 bytes. The page keeps a voice like this */
  const e = wasm.exports || wasm, m = e.memory.buffer, X = new Float32Array(m, e.real_x(), RL), O = new Uint8Array(m, e.real_out(), 512), n = Math.ceil(x.length / RL), b = new Uint8Array(512 * n), scale = 31000 / loudest(x);
  e.real_start(); for (let i = 0; i < n; i++) { X.fill(0); X.set(x.subarray(i * RL, (i + 1) * RL)); if (e.real_pack(scale) < 0) { e.real_again(); e.real_pack(scale); } b.set(O, 512 * i); } return { b, n: x.length, scale };
}
function unpack({ b, n, scale, mask }, wasm, c = 3) {   /* c: which part, if there are more */
  const l = CHS.filter(c => (mask || 8) >> c & 1), k = l.length, j = Math.max(0, l.indexOf(c));
  const e = wasm.exports || wasm, m = e.memory.buffer, X = new Float32Array(m, e.real_x(), RL), O = new Uint8Array(m, e.real_out(), 512), o = new Float32Array(n); e.real_start();
  for (let i = 0; i * RL < n; i++) { const at = 512 * (i * k + j); O.set(b.subarray(at, at + 512)); e.real_unpack(); const z = Math.min(RL, n - i * RL); for (let q = 0; q < z; q++) o[i * RL + q] = X[q] / scale; } return o;
}
/* How loud is it for a person? The standard way (ITU-R BS.1770), one value for each tenth of a second */
function meter(rate) {                       /* for a sound that comes piece by piece */
  const K = Math.tan(Math.PI * 1681.974 / rate), V = 10 ** (3.999844 / 20), Q = .7071752, a = 1 + K / Q + K * K, W = Math.tan(Math.PI * 38.13547 / rate), q = .5003270, d = 1 + W / q + W * W, vb = V ** .4996668;
  const b0 = (V + vb * K / Q + K * K) / a, b1 = 2 * (K * K - V) / a, b2 = (V - vb * K / Q + K * K) / a, a1 = 2 * (K * K - 1) / a, a2 = (1 - K / Q + K * K) / a, c1 = 2 * (W * W - 1) / d, c2 = (1 - W / q + W * W) / d, n = Math.floor(rate / 10), o = [];
  let x1 = 0, x2 = 0, y1 = 0, y2 = 0, z1 = 0, z2 = 0, s = 0, j = 0; return { o, add(x) {
    let p1 = x1, p2 = x2, q1 = y1, q2 = y2, r1 = z1, r2 = z2, t = s, k = j; for (let i = 0; i < x.length; i++) { const u = x[i], y = b0 * u + b1 * p1 + b2 * p2 - a1 * q1 - a2 * q2, z = y - 2 * q1 + q2 - c1 * r1 - c2 * r2; p2 = p1; p1 = u; q2 = q1; q1 = y; r2 = r1; r1 = z; t += z * z; if (++k === n) { o.push(t / n); t = k = 0; } }
    x1 = p1; x2 = p2; y1 = q1; y2 = q2; z1 = r1; z2 = r2; s = t; j = k; } };
}
function parts10(x, rate) { const m = meter(rate); m.add(x); return Float32Array.from(m.o); }
const dB = v => 10 * Math.log10(v + 1e-12);
function loudness(p, when_) {                /* of these tenths; when_: only these ones. Quiet tenths do not count */
  let l = [...p].filter((v, i) => (!when_ || when_[i]) && v > 1e-7); const mean = l => l.reduce((s, v) => s + v, 0) / (l.length || 1); const m = mean(l) / 10; l = l.filter(v => v > m); return dB(mean(l));
}
function balance(voice, all, rate) {         /* how much louder than the band is the singer, where he sings? */
  const v = parts10(voice, rate), rest = new Float32Array(all.length); for (let i = 0; i < rest.length; i++) rest[i] = all[i] - voice[i]; const r = parts10(rest, rate), top = Math.max(...v) / 30, on = v.map(x => x > top ? 1 : 0); return loudness(v, on) - loudness(r, on);
}
function restBars(p, rate, start, n) {       /* p: how loud is the voice, from parts10(). start(b): where bar b begins, in samples. Which bars belong to a rest of 3 bars or more, where nobody sings? */
  const k = Math.floor(rate / 10), l = [...p].sort((a, b) => a - b), top = l[Math.floor(l.length * .95)] || 0, gate = Math.max(top / 500, 1e-9), o = new Uint8Array(n); if (!top) return o;
  const on = b => { let c = 0; for (let i = Math.floor(start(b) / k); i < Math.min(p.length, Math.ceil(start(b + 1) / k)); i++) if (p[i] > gate) c++; return c > 1; };   /* a tenth of a second can be a rest of the drums */
  for (let b = 0; b < n;) { if (on(b)) { b++; continue; } let e = b; while (e < n && !on(e)) e++; if (e - b > 2) o.fill(1, b, e); b = e; } return o;
}
/* The four parts of a recording come piece by piece, in their order: the drums, the bass, the other instruments, the voice. Each one gets the key of the synth and 48000 samples in one second, and goes into blocks: one block of each part, then the next ones. The page keeps them like this.
   n: how many samples the recording has, at this rate; top: its loudest one */
function taker({ n, rate, slow, top }, wasm) {
  const e = wasm.exports || wasm, m = e.memory.buffer, I = new Float32Array(m, e.real_in(), 3 * RL + 64), X = new Float32Array(m, e.real_x(), RL), O = new Uint8Array(m, e.real_out(), 512), step = slow * rate / RS, len = Math.floor(n / step), pieces = Math.ceil(len / RL);
  const b = new Uint8Array(2048 * pieces), most = Math.max(1.5 * top, 1e-4), scale = 31000 / most, table = filter(step), few = Math.ceil(RL * step) + 40, x = CHS.map(() => new Float32Array(0)), small = CHS.map(() => new Int16Array(n >> 1)), band = meter(RS), voice = meter(RS), h = halver(); let at = 0, i = 0, j = 0;
  for (const c of CHS) { e.real_track(c); e.real_start(); } e.real_track(0);
  return { add(list, last) {
    new Float32Array(m, e.real_table(), 513 * 32).set(table); for (const c of CHS) { const o = new Float32Array(x[c].length + list[c].length); o.set(x[c]); o.set(list[c], x[c].length); x[c] = o; } const have = at + x[0].length, rest = new Float32Array(RL);
    for (; i < pieces; i++) {
      const p = i * RL * step, from = Math.floor(p) - 15, s = Math.max(0, from), t = Math.min(have, from + few); if (!last && from + few > have) break; rest.fill(0);
      for (const c of CHS) { I.fill(0, 0, few); if (t > s) I.set(x[c].subarray(s - at, t - at), s - from); e.real_take(p - Math.floor(p), step); if ((i + 1) * RL > len) X.fill(0, len - i * RL); if (c === 3) voice.add(X); else for (let k = 0; k < RL; k++) rest[k] += X[k]; e.real_track(c); if (e.real_pack(scale) < 0) { e.real_again(); e.real_pack(scale); } b.set(O, 512 * (4 * i + c)); }
      band.add(rest);
    }
    const from = j, to = last ? n >> 1 : Math.max(j, Math.min(n >> 1, have - 24 >> 1)); for (const c of CHS) { const y = x[c], o = small[c], g = 32767 / most; for (let k = from; k < to; k++) { let v = 0; const a = 2 * k - 23 - at; for (let q = 0; q < 48; q++) v += h[q] * (y[a + q] || 0); v *= g; o[k] = v > 32767 ? 32767 : v < -32768 ? -32768 : Math.round(v); } } j = to;
    const keep = Math.max(at, Math.min(at + x[0].length, Math.floor(i * RL * step) - 15, 2 * j - 23)); for (const c of CHS) x[c] = x[c].slice(keep - at); at = keep; e.real_track(0);
  }, small: c => Float32Array.from(small[c], v => v * most / 32767), kept() {
    const o = { b, n: len, scale, mask: 15, band10: Float32Array.from(band.o), voice10: Float32Array.from(voice.o) }; if (levels(o).sung) return o;
    /* nobody sings: what is in the part of the voice belongs to the other instruments, and the file has three parts */
    const q = new Uint8Array(1536 * pieces), y = new Float32Array(RL); e.real_start(); for (let i = 0; i < pieces; i++) { O.set(b.subarray(2048 * i + 1024, 2048 * i + 1536)); e.real_unpack(); y.set(X); O.set(b.subarray(2048 * i + 1536, 2048 * i + 2048)); e.real_unpack(); for (let k = 0; k < RL; k++) X[k] += y[k]; if (e.real_pack(1) < 0) { e.real_again(); e.real_pack(1); } q.set(b.subarray(2048 * i, 2048 * i + 1024), 1536 * i); q.set(O, 1536 * i + 1024); }
    for (let i = 0; i < small[2].length; i++) small[2][i] = Math.max(-32768, Math.min(32767, small[2][i] + small[3][i])); small[3].fill(0); return { ...o, b: q, mask: 7 };
  } };
}
/* Is there a singer? And how loud is the band, if there is one: where he sings? From the tenths of a second of taker() */
function levels({ band10, voice10 }) {
  const top = Math.max(...voice10) / 30, on = voice10.map(v => v > top ? 1 : 0), v = loudness(voice10, on), b = loudness(band10, on), sung = v > -70 && v > b - 20; return { sung, band: sung ? b : loudness(band10) };
}
function seal(T, bars, first, blocks, tracks, o, rest) {   /* the first three blocks of a file. first: the sample where the song starts; tracks: [{ c: the channel, scale, gain, tone }]; o: { bpm, key } of the song; rest: the bars where the synth plays the notes of channel 4 */
  const f = new Uint8Array(1536), w = new Uint32Array(f.buffer, 0, 13), free = new Uint32Array(f.buffer, 64, RBARS / 32), late = new Int16Array(f.buffer, 512, RBARS), len = Math.round(T.place(16 * bars) / bars * 256), g = [0, 0, 0, 0], tone = [0, 0, 0, 0]; for (let b = 0; b <= bars; b++) late[b] = Math.max(-32768, Math.min(32767, Math.round((T.place(16 * b) - Math.floor(len * b / 256)) / 8)));
  for (const t of tracks) { g[t.c] = Math.min(65535, Math.round((t.gain ?? 1) * 32768 / t.scale * 4096)); tone[t.c] = t.tone ?? 0; } rest?.forEach((v, b) => { if (v) free[b >> 5] |= 1 << (b & 31); });
  w[0] = 0x31525353; w[2] = blocks.length / 512 / tracks.length; w[3] = first; w[4] = len; w[5] = bars | tracks.reduce((q, t) => q | 1 << t.c, 0) << 16; w[6] = o.bpm | (o.key & 255) << 16; w[7] = g[0] | g[1] << 16; w[8] = g[2] | g[3] << 16; w[9] = tone[0] | tone[1] << 16; w[10] = tone[2] | tone[3] << 16; w[12] = crc(f.subarray(64, 64 + RBARS / 8));
  let h = 0x811C9DC5; for (const l of [f.subarray(512), blocks, f.subarray(8, 44), f.subarray(48, 512)]) for (let i = 0; i < l.length; i++) h = Math.imul(h ^ l[i], 0x01000193);   /* the number of the file comes from all that is in it. The SP-1 counts it again when the file arrives, and the first block comes last */
  w[1] = h >>> 0 || 1; w[11] = (crc(f.subarray(0, 44)) ^ crc(f.subarray(512))) >>> 0; return f;
}
function real(R, map, steps, tracks, o, wasm, rest) {   /* the whole file, with new blocks. tracks: [{ c, x: what gives its sound, from inTime(), gain, tone }], rest: see seal(), or it comes from the voice */
  const e = wasm.exports || wasm, m = e.memory.buffer, X = new Float32Array(m, e.real_x(), RL), O = new Uint8Array(m, e.real_out(), 512), T = timing(R, map, steps), bars = Math.min(RBARS - 1, Math.ceil(steps / 16)), l = [...tracks].sort((a, b) => a.c - b.c); let blocks = null;
  l.forEach((t, k) => {
    const x = typeof t.x === 'function' ? t.x() : t.x, pieces = Math.ceil(x.length / RL); blocks ||= new Uint8Array(512 * pieces * l.length); t.scale = 31000 / loudest(x); if (t.c === 3) rest ||= restBars(parts10(x, RS), RS, b => T.place(16 * b), bars);
    e.real_start(); for (let i = 0; 512 * i * l.length < blocks.length; i++) { X.fill(0); X.set(x.subarray(i * RL, (i + 1) * RL)); if (e.real_pack(t.scale) < 0) { e.real_again(); e.real_pack(t.scale); } blocks.set(O, 512 * (i * l.length + k)); }
  });
  const f = new Uint8Array(1536 + blocks.length); f.set(seal(T, bars, 0, blocks, l, o, rest)); f.set(blocks, 1536); return f;
}
/* ---------- work for another thread, so that the page stays fast. The thread keeps the voice for the next job ---------- */
const jobs = {
  async read({ x, side, raw }, w, tell) {    /* a recording, and the song from it. raw: the numbers in nets.js */
    const R = await analyze(x, w, nets(raw), (v, what) => tell([v, what]), undefined, side), q = song(R); R.x = null; R.notes = notes(R); R.B = R.F.X = R.D.X = null; const { N, ...r } = R; return { q, R: r };
  },
  async parts({ start, list, last }, w, tell, own) {   /* the four parts of the recording, piece by piece. At the end: what the page keeps */
    if (start) own.take = taker(start, w); own.take.add(list, last); if (!last) return 0; const k = own.take.kept(); own.sung = k.mask === 15; return k;
  },
  /* the file for the synth, for one version of the song. band: how loud is the band of the synth, without channel 4; at: the levels of the faders. The full song uses the blocks as they are: then only the head is new, and the pieces from p0 to p1 belong to the file */
  async file({ R, map, steps, kept, band, at, tones, bpm, key }, w) {
    const l = CHS.filter(c => (kept.mask || 8) >> c & 1), one = c => at[c] ** 2 * .7 * (13 / 16) ** 2 * 1.15, near = g => Math.min(8, Math.max(.1, g)), T = timing(R, map, steps), bars = Math.min(RBARS - 1, Math.ceil(steps / 16)), o = { bpm, key };
    if (!kept.mask) { const x = inTime(R, map, steps, unpack(kept, w)); return { b: real(R, map, steps, [{ c: 3, x, gain: near(10 ** ((band + kept.over - loudness(parts10(x, RS))) / 20) / one(3)), tone: tones[3] }], o, w) }; }   /* a voice that version 24 of this page has kept */
    const L = levels(kept), tracks = l.map(c => ({ c, scale: kept.scale, gain: near(10 ** ((band - L.band) / 20) / one(c)), tone: tones[c] })), first = Math.round(T.list[0].t), all = new Uint8Array(bars).fill(1);
    if (map || first < 0) return { b: real(R, map, steps, tracks.map(t => ({ ...t, x: () => inTime(R, map, steps, unpack(kept, w, t.c)) })), o, w, L.sung ? null : all) };
    const p0 = Math.floor(first / RL), p1 = Math.min(Math.ceil(kept.n / RL), Math.ceil((first + T.place(16 * bars) + 2400) / RL)); return { p0, p1, head: seal(T, bars, first - p0 * RL, kept.b.subarray(512 * l.length * p0, 512 * l.length * p1), tracks, o, L.sung ? restBars(kept.voice10, RS, b => first + T.place(16 * b), bars) : all) };
  },
  async notes({ R }, w, tell, own) {         /* better notes, and the song with them. Its sounds stay */
    const v = R.voices; await apart(R, own.take.small, own.sung, w, tell); R.voices = v; const q = song(R); R.notes = notes(R); const { N, ...r } = R; return { q, R: r };
  }
};
function thread(bytes) {                     /* bytes: the program from notes.c. A browser without threads does the work in the page */
  const own = {}, wait = new Map(), start = () => WebAssembly.instantiate(bytes, { m: { log: Math.log, exp: Math.exp } }).then(w => w.instance); let one = null, url = '', n = 0, w = null, ends = null; const gone = new Promise((_, no) => { ends = no; }); gone.catch(() => {});
  try {
    url = URL.createObjectURL(new Blob([`const REC_CODE = ${REC_CODE};\nconst Rec = REC_CODE(), own = {}; let w = null; onmessage = async e => { const { id, name, d, bytes } = e.data; try { if (bytes) w = WebAssembly.instantiate(bytes, { m: { log: Math.log, exp: Math.exp } }); if (!name) return postMessage({ id }); const r = await Rec.jobs[name](d, (await w).instance, async p => postMessage({ id, p }), own), b = r && (r.b || r).buffer; postMessage({ id, r }, b ? [b] : []); } catch (x) { postMessage({ id, bad: String(x && x.message || x) }); } };`], { type: 'text/javascript' }));
    one = new Worker(url); one.onmessage = e => { const { id, p, r, bad } = e.data, q = wait.get(id); if (!q) return; if (p !== undefined) return q.tell?.(p); wait.delete(id); bad ? q.no(new Error(bad)) : q.ok(r); }; one.onerror = e => { e.preventDefault?.(); one = null; const l = [...wait.values()]; wait.clear(); l.forEach(q => q.no(new Error('thread'))); };
  } catch (e) { one = null; }
  const ask = (m, move, tell) => new Promise((ok, no) => { const id = ++n; wait.set(id, { ok, no, tell }); one.postMessage({ id, ...m }, move); });
  let first = one ? Promise.race([ask({ bytes }, []), new Promise((_, no) => setTimeout(() => no(new Error('late')), 8000))]).catch(() => { one?.terminate(); one = null; }) : null;
  return {
    async run(name, d, move = [], tell) { await first; if (one) return Promise.race([ask({ name, d }, move, tell), gone]); w ||= await start(); await new Promise(r => setTimeout(r, 20)); return jobs[name](d, w, async p => { tell?.(p); await new Promise(r => setTimeout(r)); }, own); },
    end() { one?.terminate(); one = null; if (url) URL.revokeObjectURL(url); ends(new Error('stopped')); }
  };
}
return { jobs, thread, half, alone, apart, taker, levels, meter, seal, restBars, tuned, inTime, pack, unpack, parts10, loudness, balance, real, timing, SR, HOP, FPS, NB, EDGE, fine, fresh, held, joined, spectrum, singer, tuning, stretch, sung, melody, swing, part, played, voices, fft, bands, onsets, tempo, tempos, beats, smooth, grid, peaks, caught, pulse, sixteenths, listen, nets, drums, slices, line, chords, follow, pick, pooled, habits, loop, harmony, chordOf, chordList, fit, chordText, where, when, moved, lite, full, profile, novelty, sig, analyze, song, tape, beatOf, shape, look, barStart, blocks, sections, sectionsByEar, choose, head, notes, short, midi, midiRead };
};
const Rec = REC_CODE();
if (typeof module !== 'undefined') module.exports = Rec;
