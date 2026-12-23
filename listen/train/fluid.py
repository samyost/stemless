"""FluidSynth without its program: the sound fonts stay in the memory, so a piece takes a tenth of a second."""
import ctypes, numpy as np, functools
F = ctypes.CDLL('libfluidsynth.so.3'); V, I, D, C, FP = ctypes.c_void_p, ctypes.c_int, ctypes.c_double, ctypes.c_char_p, ctypes.POINTER(ctypes.c_float)
for n, res, args in (('new_fluid_settings', V, []), ('fluid_settings_setnum', I, [V, C, D]), ('fluid_settings_setint', I, [V, C, I]), ('new_fluid_synth', V, [V]), ('fluid_synth_sfload', I, [V, C, I]), ('fluid_synth_system_reset', I, [V]), ('fluid_synth_noteon', I, [V, I, I, I]), ('fluid_synth_noteoff', I, [V, I, I]), ('fluid_synth_program_change', I, [V, I, I]), ('fluid_synth_cc', I, [V, I, I, I]), ('fluid_synth_write_float', I, [V, I, V, I, I, V, I, I]), ('fluid_synth_set_reverb_on', None, [V, I]), ('fluid_set_log_function', V, [I, V, V])):
    f = getattr(F, n); f.restype = res; f.argtypes = args
[F.fluid_set_log_function(k, None, None) for k in range(5)]
@functools.lru_cache(8)
def synth(sf, sr):
    s = F.new_fluid_settings(); F.fluid_settings_setnum(s, b'synth.sample-rate', sr); F.fluid_settings_setnum(s, b'synth.gain', .5); F.fluid_settings_setint(s, b'synth.dynamic-sample-loading', 1); F.fluid_settings_setint(s, b'synth.cpu-cores', 1); y = F.new_fluid_synth(s); assert F.fluid_synth_sfload(y, sf.encode(), 1) >= 0; return y
def play(ev, sf, sr=22050, reverb=True, tail=1.5):
    """ev: (time in seconds, bytes of one MIDI message), in order"""
    y = synth(sf, float(sr)); F.fluid_synth_system_reset(y); F.fluid_synth_set_reverb_on(y, int(reverb)); n = int((ev[-1][0] + tail) * sr) if ev else 0; o = np.zeros((2, n), np.float32); at = 0; p0, p1 = o[0].ctypes.data, o[1].ctypes.data
    def run(k): F.fluid_synth_write_float(y, k, p0 + 4 * at, 0, 1, p1 + 4 * at, 0, 1)
    for t, b in ev:
        k = min(n, int(t * sr)) - at
        if k > 0: run(k); at += k
        c, h = b[0] & 15, b[0] >> 4
        if h == 9: F.fluid_synth_noteon(y, c, b[1], b[2])
        elif h == 8: F.fluid_synth_noteoff(y, c, b[1])
        elif h == 12: F.fluid_synth_program_change(y, c, b[1])
        elif h == 11: F.fluid_synth_cc(y, c, b[1], b[2])
    if n > at: run(n - at)
    return o.T.copy()
