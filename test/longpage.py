"""The page: a song from a recording shows how long each note is, and a note fades on the display like its sound."""
from look import *
check = Check("long notes on the display"); REST = 127
def song(sounds, notes=((0, 0), (10, 3), (14, None)), bpm=100):   # four sounds, each with the same notes: (step, semitones above the first one). None = a rest
    p = []; ev = []; n = []
    for c, (snd, root) in enumerate(zip(sounds, (36, 40, 43, 48))): p += [root % 12, root // 12 + 1, 0, 13, 480, snd, 0, 1, 0, 0, 0, 700]; e = [s << 9 | (REST if v is None else root + v) for s, v in notes]; ev += e; n.append(len(e))
    return dict(p=p, g=[bpm, 0, 0, 0, 0, 13, 0], r=[0] * 4, s=[1, 2, 3, 4], m=[16, 0, 0, 0] * 4 + n + ev, l=None, x=[None] * 4, w=[None] * 2, f=[.7] * 4)
# how bright is the brightest point of each quarter of the display in the row of this step? The display is still: step 0 is at the bottom, and it shows 15.4 steps
ROW = """q=>{const c=document.querySelector('#roll'),g=c.getContext('2d'),W=c.width,H=c.height,sh=(H/devicePixelRatio-2)/15.4*devicePixelRatio,y=Math.round(H-(q+.5)*sh),d=g.getImageData(0,Math.max(0,y),W,1).data,o=[0,0,0,0];for(let x=0;x<W;x++){const k=Math.min(3,x*4/W|0),v=Math.max(d[4*x],d[4*x+1],d[4*x+2])*d[4*x+3]/255;if(v>o[k])o[k]=v}return o.map(Math.round)}"""
with sync_playwright() as pw:
    v = Look(pw, 390, 744); v.down(1); v.wait(400); v.fader(1, .2); v.up(1); v.wait(1500); base = v.state()
    def put(q): v.p.evaluate("q=>{for(const e of ['beforeunload','pagehide'])addEventListener(e,()=>localStorage.setItem('four-chord-1',q))}", json.dumps({**base, **q})); v.reload(); v.wait(500); return lambda s: v.p.evaluate(ROW, s)
    row = put(song((1, 2, 4, 6))); check("the four sounds", v.names() == ['Pluck', 'Keys', 'Organ', 'Brass'], v.names()); a, b, c, d, e = (row(s) for s in (1, 4, 8, 11, 14.7))
    check("all notes start bright", min(a) > 70, a); check("organ and brass go on to the end of the note", c[2] > .42 * a[2] and c[3] > .42 * a[3], a, c); check("a pluck is gone long before that", c[0] < 12 and b[0] < .6 * b[3], b, c); check("keys fade slowly", c[0] < c[1] < .75 * c[3], c); check("the next note is bright again", d[0] > 25 and d[3] > 40, d); check("nothing after the rest", max(e) < 14, e)
    row = put(song((4, 4, 4, 4), ((0, 0), (4, None), (8, 5)))); a, b, c = row(2), row(6), row(12); check("a rest ends a note of the organ, too", min(a) > 70 and max(b) < 14 and min(c) > 25, a, b, c)
    v.tap(PLAY); v.wait(700); check("it plays", v.icon() == 'stop'); v.shot('longpage'); v.tap(PLAY); check("no errors", not v.errs, v.errs[:3]); v.close()
check.end()
