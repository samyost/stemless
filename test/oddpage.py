"""The page: files that have sound, but no music, and a sound file with broken samples. The page says what is wrong, and it makes no song from nothing."""
from look import *; import re, wave, struct, numpy as np; from recording import make
check = Check("the page with files that are not music"); SR = 22050; t = np.arange(9 * SR) / SR
def pcm(path, x):
    w = wave.open(path, 'wb'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((np.clip(x, -1, 1) * 32767).astype('<i2').tobytes()); w.close(); return path
def floats(path, y, rate):                        # a sound file with numbers of 32 bits, as some programs write it
    b = y.astype('<f4').tobytes(); ch = y.shape[1]; open(path, 'wb').write(b'RIFF' + struct.pack('<I', 36 + len(b)) + b'WAVEfmt ' + struct.pack('<IHHIIHH', 16, 3, ch, rate, rate * ch * 4, ch * 4, 32) + b'data' + struct.pack('<I', len(b)) + b); return path
FILES = [('a sound only at the end', pcm('/tmp/odd_end.wav', np.where(t > 8.9, .8 * np.sin(2 * np.pi * 500 * t), 0))), ('a steady level', pcm('/tmp/odd_level.wav', np.full(len(t), .5))), ('the highest tone', pcm('/tmp/odd_high.wav', np.where(np.arange(len(t)) & 1, 1., -1.)))]
with sync_playwright() as pw:
    v = Look(pw, 390, 744); errs = []; v.p.on('pageerror', lambda e: errs.append(str(e)[:300])); told = lambda: v.text('#recSaid'); v.new()
    for name, f in FILES:
        v.give(f); check(f"{name}: the page says that this is no music", told() == "no music in this file", told()); check("no song, and the button is there again", v.tabs() == [] and v.p.locator('#vNew').is_visible() and v.p.locator('#recGo').is_visible() and not v.p.locator('#vSong').is_visible(), v.tabs())
    # music, but with samples that are not numbers
    WAV, BPM, _ = make(); w = wave.open(WAV); y = np.frombuffer(w.readframes(w.getnframes()), '<i2').reshape(-1, 2) / 32768.; rate = w.getframerate(); w.close(); y = y.copy(); y[30000, 0] = np.nan; y[50000:50040, 1] = np.nan; y[90000, 0] = np.inf; y[90001, 1] = -np.inf
    v.give(floats('/tmp/odd_broken.wav', y, rate)); said = v.text('#songSaid'); check("a sound file with broken samples: the song is there, with its tempo", bool(re.fullmatch(rf"\d:\d\d, {BPM:g} bpm", said or '')) and v.p.locator('#vSong').is_visible(), said, told()); s = v.state(); check("and it has its notes", bool(s.get('l')) and s['g'][0] == BPM, s.get('g'))
    check("no fault on the page", not errs, errs[:3]); v.b.close()
check.end()
