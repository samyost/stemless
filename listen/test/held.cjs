/* Notes that a singer holds: does the song hold them too? For each true note of at least 3 sixteenth notes and .35 s:
   whole = one note of the song covers at least 70 % of it, and no other note starts inside. starts = how many notes start inside it. sound = how much of its time the right note sounds (any octave).
   node held.cjs 300 301 ...   or, for a real recording, node held.cjs song.wav=notes.json, with [start, end, note] in seconds (EACH=1: also each song) */
const fs = require('fs'), R = require('../rec.js'), C = require('./common.cjs'), M = require('./melody.cjs'), N = R.nets(require('../nets.js'));
exports.judge = (a, T, G, min = .35) => {
  const step = (a.st.at(-1) - a.st[0]) / (a.S - 1) / R.FPS, tm = i => a.st[Math.min(a.S - 1, Math.max(0, i))] / R.FPS + (i > a.S - 1 ? i - a.S + 1 : Math.min(0, i)) * step, t0 = tm(a.phase + a.from * 16), t1 = tm(a.phase + a.to * 16), g = G.map(([i, j, p]) => [tm(i), tm(j), p]), r = { n: 0, whole: 0, starts: 0, sound: 0, any: 0, heard: 0, holes: 0, time: 0 };
  for (const [s, e, p] of T) {
    if (s < t0 || e > t1 || e - s < Math.max(min, 3 * step)) continue; r.n++; r.time += e - s; const near = g.filter(q => q[1] > s && q[0] < e), same = near.filter(q => (q[2] - p) % 12 === 0), over = q => Math.max(0, Math.min(e, q[1]) - Math.max(s, q[0]));
    const inside = near.filter(q => q[0] > s + 1.3 * step && q[0] < e - .7 * step), son = same.reduce((x, q) => x + over(q), 0), any = near.reduce((x, q) => x + over(q), 0); r.sound += son; r.any += any; if (son > .3 * (e - s)) { r.heard++; r.starts += inside.length; }
    if (!inside.length && same.some(q => over(q) > .7 * (e - s))) r.whole++;
    const l = near.filter(q => q[1] < e - .7 * step).filter(q => !near.some(z => z !== q && z[0] <= q[1] + .5 * step && z[1] > q[1])); if (l.some(q => near.some(z => z[0] > q[1]))) r.holes++;      /* silence in the middle, and then a note again */
  } return r;
};
exports.show = r => `held notes ${r.n} whole ${(r.whole / r.n).toFixed(2)} heard ${(r.heard / r.n).toFixed(2)} starts inside ${(r.starts / r.heard).toFixed(2)} with a hole ${(r.holes / r.n).toFixed(2)} right sound ${(r.sound / r.time).toFixed(2)} any sound ${(r.any / r.time).toFixed(2)}`;
if (require.main === module) (async () => {
  const w = await C.wasm(), sum = [{}, {}], add = (t, r) => { for (const k in r) t[k] = (t[k] || 0) + r[k]; };
  for (const f of process.argv.slice(2)) {
    const [file, ref] = f.split('='); let T; const [x, L] = await C.hear(R, N, file, w), a = await R.analyze(x, null, N, async () => {}, L); if (ref) T = JSON.parse(fs.readFileSync(ref)); else { const s = C.song(f), q = 60 / s.bpm / 4; T = s.mel.map(([t, l, p]) => [s.lead + t * q, s.lead + (t + l) * q, p]); }
    const b = R.song(a), r = [exports.judge(a, T, M.raw(a)), exports.judge(a, T, M.fin(a, b))]; r.forEach((v, i) => add(sum[i], v)); if (process.env.EACH) console.log(f.split('/').pop().slice(0, 6).padEnd(6), 'heard:', exports.show(r[0]), '\n       in the song:', exports.show(r[1]));
  }
  console.log('all    heard:', exports.show(sum[0]), '\n       in the song:', exports.show(sum[1]));
})();
