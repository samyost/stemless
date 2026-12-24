/* What the test programs share: the test songs with their truth, their sound, and what the networks hear in them (kept in /tmp, because this takes the longest) */
const fs = require('fs'), { execFileSync } = require('child_process'), { createHash } = require('crypto'); const D = __dirname + '/../train/data/';
exports.folder = D; exports.list = () => fs.readdirSync(D).filter(x => x.endsWith('.mp3')).sort().map(x => x.slice(0, 3)).filter(x => process.env.SING ? x >= '100' : x < '100');
exports.song = n => JSON.parse(fs.readFileSync(D + n + '.json'));
exports.audio = (f, ch = 1) => { const buf = execFileSync('ffmpeg', ['-v', 'error', '-i', f.includes('/') ? f : D + f + '.mp3', '-ac', String(ch), '-ar', '22050', '-f', 'f32le', '-'], { maxBuffer: 2e9 }); return new Float32Array(buf.buffer.slice(buf.byteOffset, buf.byteOffset + buf.length)); };
exports.f1 = (tp, fp, fn) => 2 * tp / (2 * tp + fp + fn || 1);
exports.wasm = async () => (await WebAssembly.instantiate(fs.readFileSync(__dirname + '/../notes.wasm'), { m: { log: Math.log, exp: Math.exp } })).instance;
exports.stereo = f => { const s = exports.audio(f, 2), n = s.length >> 1, x = new Float32Array(n), side = new Float32Array(n); for (let i = 0; i < n; i++) { x[i] = (s[2 * i] + s[2 * i + 1]) / 2; side[i] = (s[2 * i] - s[2 * i + 1]) / 2; } return [x, side]; };
const spectrum = (R, x, w, id) => { const f = `/tmp/heard_${id}.fine`; if (fs.existsSync(f)) return new Uint8Array(fs.readFileSync(f)); const Q = R.fine(x, w); fs.writeFileSync(f, Q); return Q; };
exports.hear = async (R, N, f, w) => {          /* the middle of the sound, and what the networks hear in it */
  const [x, side] = exports.stereo(f), T = Math.floor(x.length / 256) + 1, n = ((T + 1) >> 1) >> 1, id = createHash('md5').update(f).update(Buffer.from(N.voice.buffer, N.voice.byteOffset, N.voice.byteLength)).update(String(f.includes('/') ? 0 : fs.statSync(D + f + '.mp3').mtimeMs)).digest('hex').slice(0, 12), file = `/tmp/heard_${id}.bin`, size = [T * 88, T * 88, n * 46, n * 46, 2 * n * 45, 2 * n * 45];
  if (fs.existsSync(file)) { const b = fs.readFileSync(file), a = new Float32Array(b.buffer.slice(b.byteOffset, b.byteOffset + b.length)); let at = 0; const [A, O, s, l, so, lo] = size.map(k => a.subarray(at, at += k)); return [x, { T, A, O, Q: spectrum(R, x, w, id), V: { n, a: s, l, so, lo } }]; }
  const L = await R.listen(x, w, null, side, N.voice), V = L.V; fs.writeFileSync(file, Buffer.concat([L.A, L.O, V.a, V.l, V.so, V.lo].map(a => Buffer.from(a.buffer, a.byteOffset, a.byteLength)))); return [x, L];
};
