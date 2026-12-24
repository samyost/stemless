"""A made-up person at the microphone of the page: the recordings of mouth.py (in /tmp/mouth) and sung.py (in /tmp/sung) go into the page, in time with its music."""
import json, base64, os, subprocess
FAKE = """
window.asked = 0; const real = navigator.mediaDevices; if (real) real.getUserMedia = async c => { window.asked++; window.wanted = c; if (window.slow) await new Promise(r => setTimeout(r, window.slow)); if (window.refuse) throw new DOMException('no', window.refuse); await window.fake?.a.close(); const a = new AudioContext(window.rate ? { sampleRate: window.rate } : {}); await a.resume(); const d = a.createMediaStreamDestination(); window.fake = { a, d }; return d.stream; };
window.singNow = (b, rate, at) => new Promise(ok => { const x = new Float32Array(Uint8Array.from(atob(b), c => c.charCodeAt(0)).buffer); const go = () => { const h = window.stemless.hum; if (h.on !== 'rec') return setTimeout(go, 2); const f = window.fake, u = f.a.createBuffer(1, x.length, rate); u.copyToChannel(x, 0); const s = f.a.createBufferSource(); s.buffer = u; s.connect(f.d); const late = h.turn ? h.a.currentTime - h.turn.t - .02 : 0; h.turn ? s.start(0, Math.max(0, at + late)) : s.start(f.a.currentTime + .15); ok(h.turn ? h.turn.bar : null); }; go(); });
"""
def rec(kind, k): f = f'/tmp/{kind}/{k}'; t = json.loads(open(f + '.json').read()); return t, base64.b64encode(open(f + '.f32', 'rb').read()).decode()
def wanted(k, bpm):                         # what the listener makes from the recording alone: how many bars, and the hits [step, drum]
    js = f"const Ear=require('{os.path.dirname(os.path.dirname(os.path.abspath(__file__)))}/web/ear.js'),fs=require('fs'),t=JSON.parse(fs.readFileSync('/tmp/mouth/{k}.json')),f=fs.readFileSync('/tmp/mouth/{k}.f32');const r=Ear.beat(new Float32Array(f.buffer,f.byteOffset,f.length/4),t.rate,{{bpm:{bpm},at:t.at||0,end:t.end}});console.log(JSON.stringify([r.bars,r.hits.map(h=>[h.w/6|0,h.d])]))"
    return json.loads(subprocess.run(['node', '-e', js], capture_output=True, text=True, check=True).stdout)
def played(m, c, bar):                       # the hits of button c in the loops m of the song, from the bar in which the recording started
    at = 20 + sum(m[16:16 + c]); L = m[4 * c + 2]; return L, {(((e >> 9) - 16 * bar) % L, k) for e in m[at:at + m[16 + c]] if (e >> 7 & 3) == 2 for k in range(4) if e >> k & 1}
def alike(k, bpm, m, c, bar):                # does the song play nearly the same beat, at the same place? Returns also the numbers
    L, got = played(m, c, bar); n, hits = wanted(k, bpm); w = {(s % L, d) for s, d in hits}; same = len(got & w); return same >= .75 * max(len(got), len(w)), (k, L, n, same, len(got), len(w))
in_time = lambda: [k for k in range(60) if (t := rec('mouth', k)[0])['song'] and t['bars'] < 5]   # people who make a beat in the tempo of a song
