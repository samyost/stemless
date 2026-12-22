"""Is the sound of the simulated SP-1 the same as the sound of the core on this computer? Same calls in the same order, then compare each sample."""
import sys, os, ctypes as C, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from sp1sim import *
CORE = os.path.join(HERE, '../../core.so')
def replay(calls, song=None, frames=64):
    L = C.CDLL(CORE); f = C.c_float; L.core_init.argtypes = [f]; L.core_late.argtypes = [f]; L.core_anchor.argtypes = [C.c_int, f]; L.core_fader.argtypes = [C.c_int, f]; L.core_chance.argtypes = [C.c_uint]
    L.core_render.argtypes = [C.c_void_p, C.c_int]; L.core_globals.restype = C.POINTER(C.c_int32)
    out = []; where = []; gain = 0; buf = (C.c_int32 * (2 * frames))(); stop = None
    for n, r0, r1, s0 in calls:
        r0 = int(r0); r1 = int(r1); s0 = float(s0)
        if n == 'core_render':
            L.core_render(buf, frames); x = np.frombuffer(buf, np.int32).astype(np.int64).reshape(-1, 2).copy()
            g = np.minimum(gain + 8 * np.arange(frames), 32768); 
            x = x >> 8 if gain == 32768 else x * g[:, None] >> 23
            gain = min(gain + 8 * frames, 32768); out.append(x); where.append(r0)
        elif n in ('core_init', 'core_late'): getattr(L, n)(s0)
        elif n == 'core_chance': L.core_chance(r0)
        elif n in ('core_anchor', 'core_fader'): getattr(L, n)(r0, s0)
        elif n == 'core_button': L.core_button(r0, r1)
        elif n in ('core_boot', 'core_levels', 'core_live', 'core_work', 'core_off'): getattr(L, n)()
        elif n in ('core_catch', 'core_song_in'): getattr(L, n)(r0)
    return np.concatenate(out), where
def raw(path): return np.fromfile(path, np.int32).reshape(-1, 2)
def compare(sim, ref, name=''):
    """sim starts with 4 silent blocks"""
    sim = sim[256:]; n = min(len(sim), len(ref)); a = sim[:n].astype(float) / 2**23; b = ref[:n].astype(float) / 2**23; d = a - b
    db = lambda v: 20 * np.log10(max(v, 1e-12)); r = lambda v: np.sqrt(np.mean(v ** 2))
    print(f'{name}: {n / 48000:.2f} s, loudest sample {db(abs(a).max()):.1f} dBFS, mean {db(r(a)):.1f} dBFS, difference: mean {db(r(d)):.1f}, largest {db(abs(d).max()):.1f} dBFS'); return db(r(d)) - db(r(b)), d
