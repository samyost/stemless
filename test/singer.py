"""A made-up person at the microphone of the page: the recordings of mouth.py (in /tmp/mouth) and sung.py (in /tmp/sung) go into the page, in time with its music."""
import json, base64, os, subprocess
FAKE = """
{ const c = AudioNode.prototype.connect; AudioNode.prototype.connect = function (to, ...r) { if (to instanceof AudioDestinationNode && this instanceof AudioWorkletNode) { window.pageOut = this; const n = window.ana = this.context.createAnalyser(); n.fftSize = 8192; c.call(this, n); } return c.call(this, to, ...r); }; }
window.asked = 0; const real = navigator.mediaDevices; if (real) real.getUserMedia = async c => { window.asked++; window.wanted = c; if (window.slow) await new Promise(r => setTimeout(r, window.slow)); if (window.refuse) throw new DOMException('no', window.refuse); await window.fake?.a.close(); const a = new AudioContext(window.rate ? { sampleRate: window.rate } : {}); await a.resume(); const d = a.createMediaStreamDestination(); window.fake = { a, d };
  if (window.leak && window.pageOut) { const o = window.pageOut, b = o.context, m = b.createMediaStreamDestination(), g = b.createGain(), l = b.createDelay(1), h = b.createBiquadFilter(); h.type = 'highpass'; h.frequency.value = 300; g.gain.value = window.leak; l.delayTime.value = window.lateBy || .03; o.connect(h); h.connect(g); g.connect(l); l.connect(m); a.createMediaStreamSource(m.stream).connect(d); }   /* the microphone hears the speaker */
  return d.stream; };
window.singNow = (b, rate, at) => new Promise(ok => { const x = new Float32Array(Uint8Array.from(atob(b), c => c.charCodeAt(0)).buffer); const go = () => { const h = window.stemless.hum; if (h.on !== 'rec') return setTimeout(go, 2); const f = window.fake, u = f.a.createBuffer(1, x.length, rate); u.copyToChannel(x, 0); const s = f.a.createBufferSource(), F = window.F || 1; s.buffer = u; s.playbackRate.value = F; s.connect(f.d); const late = h.turn ? h.a.currentTime - h.turn.t - .02 - (window.lateBy || 0) : 0; h.turn ? late < 0 && at + late < 0 ? s.start(f.a.currentTime - (at + late) / F, 0) : s.start(0, Math.max(0, at + late)) : s.start(f.a.currentTime + .15); ok(h.turn ? h.turn.bar : null); }; go(); });
"""
# For a simulated SP-1 that is slower than a real one: the microphone of the page gets the same slow time. window.F = its speed, 1 = as fast as a real one
SLOW = """
{ const A = window.AudioContext, now = Object.getOwnPropertyDescriptor(BaseAudioContext.prototype, 'currentTime').get, rate = Object.getOwnPropertyDescriptor(BaseAudioContext.prototype, 'sampleRate').get, F = window.F = SPEED;
  window.AudioContext = class extends A { constructor(...o) { super(...o); if (!o.length) { Object.defineProperty(this, 'currentTime', { get: () => F * now.call(this) }); Object.defineProperty(this, 'sampleRate', { get: () => rate.call(this) / F }); } } };
  const N = window.AudioWorkletNode; window.AudioWorkletNode = class extends N { constructor(a, name, o) { super(a, name, o); if (name === 'stemless-ear') { const p = super.port; Object.defineProperty(this, 'port', { value: { set onmessage(f) { p.onmessage = m => f({ data: [m.data[0] * F, m.data[1]] }); } } }); } } };
}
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
