/* the numbers that the small network of the microphone sees, for all melodies of a folder: node micfeats.cjs /tmp/mic/train 0 2600 out */
const fs = require('fs'), Ear = require('../../web/ear.js'), [dir, a, b, out] = process.argv.slice(2), F = [], P = [], I = []; let at = 0;
for (let k = +a; k < +b; k++) {
  if (!fs.existsSync(`${dir}/${k}.json`)) continue; const t = JSON.parse(fs.readFileSync(`${dir}/${k}.json`)), f = fs.readFileSync(`${dir}/${k}.i16`), i = new Int16Array(f.buffer, f.byteOffset, f.length / 2), x = Float32Array.from(i, v => v / 32768), y = Ear.down(x, t.rate), v = Ear.pitch(y), s = Ear.sight(x, t.rate, v);
  F.push(Buffer.from(s.buffer)); P.push(Buffer.from(Float32Array.from(v.p, q => q === q ? q : 0).buffer)); I.push({ k, at, n: v.T, times: t.times, ends: t.ends, notes: t.notes, voice: t.voice }); at += v.T;
}
fs.writeFileSync(out + '.f32', Buffer.concat(F)); fs.writeFileSync(out + '.p32', Buffer.concat(P)); fs.writeFileSync(out + '.json', JSON.stringify(I)); console.log(I.length, 'melodies', at, 'frames');
