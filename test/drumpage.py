"""The page: tap a beat, add to it, change the drums, record the faders without a held button."""
from look import *
check = Check("the page with drums"); SND, CH, RHY, MUTE = 5, 2, 3, 10; DRUMS = ["Kick", "Snare", "Hat", "Clap"]
with sync_playwright() as pw:
    v = Look(pw); now = lambda: v.p.evaluate("()=>performance.now()")
    # while the song plays: the fourth button, Function, rocker up, a beat of one bar at 116 BPM, Play
    v.tap(PLAY); v.wait(900); v.tap(3); v.wait(300); check("a sound is off", v.say() == "The glass sound is off." and v.small() == "Push Glass again to turn it on.", v.say(), v.small()); v.tap(FN); v.wait(200); check("the four songs show the way to the drums", v.say() == "Now save your song." and v.names() == ["Song 1", "Song 2", "Song 3", "Song 4"] and v.rock() == ["Drums", "Record"] and v.label('hp') == "Rhythm" and v.tone() == 'grey', v.say(), v.names(), v.rock()); v.shot("D0")
    v.tap(UP); v.wait(250); check("it says what to do", v.say() == "Now you play the drums." and v.small() == "Your first tap starts the beat. The drums take the place of the glass sound." and v.names() == DRUMS and v.has('board') and v.tone() == 3, v.say(), v.small(), v.names(), v.tone()); v.shot("D1")
    step = 60000 / 116 / 4; t0 = now(); plan = [(0, 0), (4, 1), (6, 2), (8, 0), (10, 0), (12, 1), (14, 2)]; said = []
    for st, d in plan: v.wait(st * step - (now() - t0)); v.tap(d, 30); said.append(v.say())
    v.shot("D2"); check("it says how long the beat is", said[-1].startswith("You record ") and v.small().startswith("Push (Play) at the end of your beat"), said, v.small()); v.wait(16 * step - (now() - t0)); v.tap(PLAY); v.wait(200); check("the beat repeats", v.say() == "Your beat repeats." and v.small() == "Each new tap adds a hit. Push (Play) when the beat is good." and v.icon() == 'ok', v.say(), v.small(), v.icon()); v.shot("D3")
    v.wait(1500); m = v.state(); q = m['p'][36:48]; check("the fourth sound is drums now, with a beat of one bar", q[SND] == 8 and q[RHY] == 12 and q[MUTE] == 0 and m['m'][14] == 16 and m['m'][19] == len(plan), q, m['m'][:20])
    v.tap(3); v.wait(150); v.tap(3); v.wait(1300); m2 = v.state(); count = lambda q: sum(bin(x & 15).count('1') for x in q['m'][20 + sum(q['m'][16:19]):]); check("two fast taps are two hits, not a take", count(m2) > count(m) and m2['m'][12:16] == [0, 0, 16, 0] and v.say() == "Your beat repeats.", count(m), count(m2), m2['m'][:20]); v.tap(UP); v.wait(250); check("rocker up: the next kit, and its name", v.say().startswith("The drums have the ") and v.say().endswith(" kit."), v.say()); v.wait(1100); check("it is another kit", v.state()['p'][36 + CH] // 3 == (q[CH] // 3 + 1) % 4); v.shot("D4")
    parts = lambda q: sum(1 for x in q['m'][20 + sum(q['m'][16:19]):] if x >> 4 & 3); a = v.state(); v.down(2); v.wait(800); check("hold a drum: it rolls", v.rock() == ["Faster", "Slower"] and v.say() == "This drum rolls in thirty-seconds.", v.rock(), v.say()); v.tap(DN, 40); v.wait(250); check("rocker down: slower", v.say() == "This drum rolls in triplets.", v.say()); v.shot("D4b"); v.up(2); v.wait(1300); z = v.state(); check("the beat has it, between the steps", parts(z) > parts(a) + 4 and count(z) > count(a) + 6, parts(a), parts(z), count(a), count(z)); check("the rocker is for the kit again", v.rock() == ["Next kit", "New beat"], v.rock())
    v.tap(PLAY); v.wait(200); check("Play: done, and it plays on", v.say() == "You hear your song." and v.icon() == 'stop' and v.names()[3] == "Drums", v.say(), v.names()); v.shot("D5")
    # hold the drums: the faders
    v.down(3); v.wait(500); check("the faders of the drums", v.heads() == ["Tuning", "Kit", "Beat", "Tone"] and v.say() == "Now you change the drums.", v.heads(), v.say()); v.shot("D6"); v.fader(3, .45); v.wait(200); x = v.say(); check("the third fader: a ready beat", x.startswith("The drums play ") and "your own" not in x, x); v.fader(3, 1); v.wait(200); check("at the top: your own beat", v.say() == "The drums play your own beat.", v.say()); v.fader(2, .1); v.wait(200); check("the second fader: the kit", v.say().startswith("The drums have the "), v.say()); v.fader(1, .9); v.wait(200); check("the first fader: the tuning", v.say().startswith("The drums are tuned to "), v.say()); v.up(3); v.wait(300); v.shot("D7")
    # undo until the glass melody is back
    said = []
    for _ in range(14):
        v.down(FN); v.wait(420); v.tap(MINUS); v.wait(120); said.append(v.say()); v.up(FN); v.wait(160)
        if v.names()[3] == "Glass": break
    check("undo says that the drums are gone", v.names()[3] == "Glass" and said[-1] == "You took back the drums.", v.names(), said); check("undo names the parts of the drums", {"You took back the beat.", "You took back the kit.", "You took back the tuning."} <= set(said), said)
    # record the faders without a held button
    v.tap(1); v.wait(400); v.tap(1); v.wait(500); v.tap(FN); v.wait(150); v.tap(DN); v.wait(250); check("rocker down: it waits for a fader", v.say() == "Now you record the strings." and v.small() == "Move one of the four faders to start." and v.tone() == 1 and v.looks() == ['black', 'held', 'black', 'black'], v.say(), v.small(), v.looks()); v.shot("D8")
    for x in (.2, .7, .4, .9, .1): v.fader(1, x); v.wait(330)
    check("it records", v.say().startswith("You record ") and v.icon() == 'loop', v.say()); v.shot("D9"); v.tap(PLAY); v.wait(250); check("Play: it repeats", v.say() == "The strings repeat what you did.", v.say()); v.wait(1300); m = v.state()['m']; check("the loop is in the page", m[4] >= 16 and m[17] > 2, m[:20]); check("the song plays on", v.icon() == 'stop')
    # the buttons stay down after one push: Function two times for the songs; the taps are hits
    v.guide(); v.p.locator("#lock").tap(); v.guide(False); v.tap(3); v.wait(600); v.tap(3); v.wait(300); v.tap(FN); v.wait(200); v.tap(FN); v.wait(200); check("the buttons stay down: Function two times opens the songs", v.names()[0] == "Song 1", v.names()); v.tap(UP); v.wait(200); check("and the drums", v.names() == DRUMS, v.names())
    for d in (0, 0, 1, 0): v.tap(d); v.wait(int(4 * step) - 50)
    v.tap(PLAY); v.wait(1500); m = v.state(); check("a beat", m['p'][36 + SND] == 8 and m['m'][19] == 4, m['m'][:20]); v.tap(PLAY); v.wait(200); check("done", v.names() != DRUMS, v.names()); check("no error", not v.errs, v.errs); v.close()
    # with the keyboard, and from silence
    v = Look(pw, 1200, 900, mobile=False); k = v.p.keyboard; k.press("4"); v.wait(300); k.press("f"); v.wait(150); k.press("ArrowUp"); v.wait(800); check("keys: it waits, no sound", v.names() == DRUMS and v.say() == "Now you play the drums.", v.names(), v.say())
    for x in "1213": k.press(x); v.wait(int(4 * step))
    k.press(" "); v.wait(200); check("keys: it repeats", v.say() == "Your beat repeats.", v.say()); k.press("f"); v.wait(200); check("keys: Function is done too", v.names()[3] == "Drums", v.names()); check("no error with keys", not v.errs, v.errs); v.close()
check.end()
