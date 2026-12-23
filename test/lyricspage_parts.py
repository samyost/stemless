"""Sound files with names in them, and the times in a lyrics file: for lyricspage.py and historypage.py"""
import struct
def named(f, out, **k):                                                            # the same sound with names in the file
    b = open(f, 'rb').read(); info = b'INFO' + b''.join(n + struct.pack('<I', len(v)) + v + b'\0' * (len(v) & 1) for n, v in ((n.encode(), v.encode()) for n, v in k.items())); b += b'LIST' + struct.pack('<I', len(info)) + info; open(out, 'wb').write(b[:4] + struct.pack('<I', len(b) - 8) + b[8:]); return out
stamp = lambda t: f"[{int(t // 60):02d}:{t % 60:05.2f}]"
