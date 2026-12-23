const fs = require('fs'), { execFileSync } = require('child_process'); const D = __dirname + '/../train/data/';
exports.list = () => fs.readdirSync(D).filter(x => x.endsWith('.mp3')).sort().map(x => x.slice(0, 3)).filter(x => process.env.SING ? x >= '100' : x < '100');
exports.song = n => JSON.parse(fs.readFileSync(D + n + '.json'));
exports.audio = (f, ch = 1) => { const buf = execFileSync('ffmpeg', ['-v', 'error', '-i', f.includes('/') ? f : D + f + '.mp3', '-ac', String(ch), '-ar', '22050', '-f', 'f32le', '-'], { maxBuffer: 2e9 }); return new Float32Array(buf.buffer.slice(buf.byteOffset, buf.byteOffset + buf.length)); };
exports.f1 = (tp, fp, fn) => 2 * tp / (2 * tp + fp + fn || 1);
