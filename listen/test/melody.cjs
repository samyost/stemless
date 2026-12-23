/* The melody alone: is there a note where a true one starts (at most 1.6 sixteenth notes beside it), at the same height? "time": how long the right note sounds while the true one does. node melody.cjs 300 301 ... (EACH=1: also each song) */
const R = require('../rec.js'), C = require('./common.cjs'), N = R.nets(require('../nets.js'));
exports.raw = a => { const o = []; a.mel.forEach((v, i) => { if (!v.on) return; let j = i + 1; while (a.mel[j]?.p === v.p && !a.mel[j].on) j++; o.push([i, j, v.p]); }); return o; };
exports.fin = (a, s) => { const o = [], i0 = a.phase + a.from * 16; s.row.forEach((p, k) => { const { len, list } = s.plan[p], ev = []; for (const [t0, l, v] of list[3]) for (let t = t0; t < 128; t += len[12]) ev.push([t, v]); ev.sort((x, y) => x[0] - y[0]); ev.forEach(([t, v], i) => { if (v !== 127) o.push([i0 + k * 128 + t, i0 + k * 128 + (ev[i + 1] ? ev[i + 1][0] : 128), v + 24]); }); }); return o; };
exports.judge = (a, T, G) => {                 /* T: the true notes in seconds. G: [first step, last step, note] */
  const step = (a.st.at(-1) - a.st[0]) / (a.S - 1) / R.FPS, tm = i => a.st[Math.min(a.S - 1, i)] / R.FPS + Math.max(0, i - a.S + 1) * step, near = 1.6 * step, t0 = tm(a.phase + a.from * 16) - step, t1 = tm(a.phase + a.to * 16), inside = v => v[0] >= t0 && v[0] < t1, M = T.filter(inside), g = G.map(([i, j, p]) => [tm(i), tm(i) + (j - i) * step, p]).filter(inside), used = new Set(), W = Math.ceil(t1 / .02) + 9, A = new Int16Array(W), B = new Int16Array(W), r = { hit: 0, n: g.length, m: M.length, on: 0, all: 0 };
  for (const [s, , p] of g) { let b = -1, d = near; M.forEach(([x, , z], i) => { if (!used.has(i) && z === p && Math.abs(s - x) <= d) { d = Math.abs(s - x); b = i; } }); if (b >= 0) { r.hit++; used.add(b); } }
  for (const [L, X] of [[M, A], [g, B]]) for (const [s, e, p] of L) for (let i = Math.round(s / .02); i < Math.round(e / .02) && i < W; i++) X[i] = p; for (let i = 0; i < W; i++) if (A[i]) { r.all++; if (B[i] === A[i]) r.on++; } return r;
};
exports.show = o => `right ${(o.hit / o.n || 0).toFixed(2)} found ${(o.hit / o.m || 0).toFixed(2)} F ${(2 * o.hit / (o.n + o.m) || 0).toFixed(3)} notes x${(o.n / o.m || 0).toFixed(2)} time ${(o.on / o.all || 0).toFixed(2)}`;
if (require.main === module) (async () => {
  const w = await C.wasm(), sum = [{}, {}], add = (t, r) => { for (const k in r) t[k] = (t[k] || 0) + r[k]; };
  for (const f of process.argv.slice(2)) { const s = C.song(f), [x, L] = await C.hear(R, N, f, w), a = await R.analyze(x, null, N, async () => {}, L), q = 60 / s.bpm / 4, T = s.mel.map(([t, l, p]) => [s.lead + t * q, s.lead + (t + l) * q, p]), b = R.song(a), r = [exports.judge(a, T, exports.raw(a)), exports.judge(a, T, exports.fin(a, b))]; r.forEach((v, i) => add(sum[i], v)); if (process.env.EACH) console.log(f, 'heard', exports.show(r[0]), '| in the song', exports.show(r[1]), '| numbers', b.size); }
  console.log('heard', exports.show(sum[0]), '| in the song', exports.show(sum[1]));
})();
