"""A voice of the singing engine Sinsy, with the voice model of the Nagoya Institute of Technology (CC BY 3.0): it learned from 70 songs of a real singer, so it starts, slides and shakes like one."""
import numpy as np, tempfile, os, pysinsy
from scipy.signal import resample_poly
SY = 'あ か さ た な は ま や ら わ が ざ だ ば い き し ち に ひ み り ぎ う く す つ ぬ ふ む ゆ る え け せ て ね へ め れ で お こ そ と の ほ も よ ろ ご ど'.split(); STEP = [('C', 0), ('C', 1), ('D', 0), ('D', 1), ('E', 0), ('F', 0), ('F', 1), ('G', 0), ('G', 1), ('A', 0), ('A', 1), ('B', 0)]
VOICE = os.path.join(os.path.dirname(pysinsy.__file__), 'htsvoice', 'nitech_jp_song070_f001.htsvoice')
def xml(r, notes, bpm, n):
    """notes: (step, steps, note), in sixteenth notes without overlaps. n: all steps. Each measure has 16 steps, and a long note is tied over the bar line"""
    ev = []; at = 0
    for s, l, p in notes:
        if s < at: continue
        if s > at: ev.append((at, s - at, None, None))
        ev.append((s, l, p, str(r.choice(SY)))); at = s + l
    if at < n: ev.append((at, n - at, None, None))
    out = []; m = -1
    for s, l, p, y in ev:
        first = True
        while l > 0:
            if s // 16 != m:
                if m >= 0: out.append('</measure>')
                m = s // 16; out.append(f'<measure number="{m + 1}">'); 
                if m == 0: out.append(f'<attributes><divisions>4</divisions><key><fifths>0</fifths></key><time><beats>4</beats><beat-type>4</beat-type></time><clef><sign>G</sign><line>2</line></clef></attributes><direction><sound tempo="{bpm:.3f}"/></direction>')
            d = min(l, 16 - s % 16); last = d == l
            if p is None: out.append(f'<note><rest/><duration>{d}</duration><voice>1</voice></note>')
            else:
                a, al = STEP[p % 12]; tie = ('' if first else '<tie type="stop"/>') + ('' if last else '<tie type="start"/>'); nt = '' if first and last else '<notations>' + ('' if first else '<tied type="stop"/>') + ('' if last else '<tied type="start"/>') + '</notations>'
                out.append(f'<note><pitch><step>{a}</step>{"<alter>1</alter>" if al else ""}<octave>{p // 12 - 1}</octave></pitch><duration>{d}</duration>{tie}<voice>1</voice>{nt}' + (f'<lyric><text>{y}</text></lyric>' if first else '') + '</note>')
            s += d; l -= d; first = False
    out.append('</measure>'); return '<?xml version="1.0" encoding="UTF-8"?><!DOCTYPE score-partwise PUBLIC "-//Recordare//DTD MusicXML 2.0 Partwise//EN" "http://www.musicxml.org/dtds/partwise.dtd"><score-partwise version="2.0"><part-list><score-part id="P1"><part-name>M</part-name></score-part></part-list><part id="P1">' + ''.join(out) + '</part></score-partwise>'
def sing(r, notes, bpm, n, sr=22050):
    s = pysinsy.sinsy.Sinsy(); assert s.setLanguages('j', pysinsy.get_default_dic_dir()); assert s.loadVoices(VOICE); f = tempfile.mktemp('.xml'); open(f, 'w', encoding='utf-8').write(xml(r, notes, bpm, n))
    try: assert s.loadScoreFromMusicXML(f); w, sr0 = s.synthesize(); w = np.asarray(w, np.float64); s.clearScore(); assert sr0 == 48000, sr0
    finally: os.remove(f)
    return resample_poly(w / 32768 if np.abs(w).max() > 4 else w, 147, 320).astype(np.float32)          # 48,000 -> 22,050
if __name__ == '__main__':
    import time, pyworld as pw; r = np.random.default_rng(1); notes = [(4, 2, 67), (6, 2, 69), (8, 4, 71), (12, 2, 71), (14, 6, 69), (24, 2, 64), (26, 2, 64), (28, 2, 67), (30, 1, 69), (31, 1, 67), (32, 12, 74), (50, 4, 60), (54, 4, 62)]; t = time.time(); y = sing(r, notes, 110, 64); print('seconds', len(y) / 22050, 'expected', 64 * 60 / 110 / 4, 'time', round(time.time() - t, 2), 'level', np.abs(y).max())
    f0, tt = pw.harvest(y.astype(np.float64), 22050, f0_floor=100, f0_ceil=900, frame_period=5); m = np.where(f0 > 0, 69 + 12 * np.log2(np.maximum(f0, 1) / 440), 0); st = 60 / 110 / 4
    for s, l, p in notes: a, b = int(s * st * 200), int((s + l) * st * 200); print(p, 'sung', ' '.join(f'{v:.1f}' for v in m[a:b][::max(1, (b - a) // 8)]))
