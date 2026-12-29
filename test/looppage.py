"""The page: record a loop with two fingers, with one finger, and see it on the display."""
from look import *
check = Check("the page with loops")
with sync_playwright() as pw:
    v = Look(pw); v.shot("L0"); check("the first song", v.say() == "Stemless" and v.names() == ["Bass", "Strings", "Pluck", "Glass"] and v.small() == "a synth for the SP-1 (Play) play", v.say(), v.names(), v.small())
    v.tap(PLAY); v.wait(1200); check("it plays, and the first tip is there", v.say() == "Cold front" and v.small() == "hold Strings chord, rhythm, tone", v.say(), v.small()); v.shot("L1"); check("no error until here", not v.errs, v.errs)
    # two fingers: two fast pushes on the second button, the second one stays down; then the first fader
    v.tap(1, 70); v.wait(90); v.down(1); v.wait(250); check("it says that it records", v.say() == "Record Strings" and v.small() == "move a fader" and v.tone() == 1, v.say(), v.small()); said = []
    for x in (.15, .55, .35, .8, .3): v.fader(1, x); v.wait(330); said.append(v.say())
    check("it counts the bars", said[-1] in ("Recording 1 bar", "Recording 2 bars") and v.small() == "let go to loop", said, v.small()); v.shot("L2"); v.up(1); v.wait(200); check("it says what it did", v.say() == "Strings Loop" and v.small() == "hold Function + (minus) undo", v.say(), v.small()); v.shot("L3")
    v.wait(1500); m = v.state()['m']; n = m[4]; check("the loop is in the page", n in (16, 32) and m[17] >= 4, m[:20]); check("the other loops are still there", m[0] == 64 and m[12] == 128 and m[14] == 128, m[:20]); v.down(1); v.wait(450); check("hold the button: the display names the loops", v.say() == "Strings" and v.small() == "loop: root note, chord move its fader to stop", v.say(), v.small()); v.up(1); v.wait(200)
    v.down(FN); v.wait(450); v.tap(MINUS); v.wait(200); check("undo names it", v.say() == "Undo Loop" and v.small().startswith("Strings"), v.say(), v.small()); v.up(FN); v.wait(1300); m2 = v.state()['m']; check("the old loop is back", m2[4] == 64 and m2[17] == 7, m2[:20])
    # one finger: slide up, and the button stays down
    v.tap(2, 60); v.wait(80); v.slide(2, 200); check("two fast pushes and a slide up: it records, and the button stays down", v.held() == [2] and v.say() == "Record Pluck" and v.small() == "move a fader", v.held(), v.say(), v.small())
    for x in (.2, .7, .4, .9, .1): v.fader(2, x); v.wait(250)
    check("it counts here too", v.say().startswith("Recording ") and v.small() == "Pluck loop", v.say(), v.small()); v.tap(2); v.wait(200); check("push again: it repeats", v.say() == "Pluck Loop" and v.held() == [], v.say(), v.held()); v.wait(1200); m = v.state()['m']; check("a loop of chords", m[9] in (16, 32, 48), m[:20])
    # all buttons stay down after one push
    v.guide(); v.p.locator("#lock").tap(); v.guide(False); v.tap(2); v.wait(120); v.tap(2); v.wait(250); check("the buttons stay down: two fast pushes record", v.say() == "Record Pluck" and v.held() == [2], v.say(), v.held()); [(v.fader(2, x), v.wait(250)) for x in (.2, .7, .4, .9, .1)]; v.tap(2); v.wait(200); check("and one push ends it", v.say() == "Pluck Loop", v.say()); v.guide(); v.p.locator("#lock").tap(); v.guide(False); v.wait(1200)
    # save as song 1, open the page again, and go to it
    v.tap(FN); v.wait(200); v.down(0); v.wait(600); check("while you hold it", v.say() == "Hold to save Song A1", v.say()); v.wait(700); v.up(0); v.wait(200); check("saved", v.say() == "Song A1 Saved" and not v.small(), v.say(), v.small()); q = json.loads(v.p.evaluate("()=>localStorage.getItem('four-chord-songs')")); check("the song has its loops", q[0]['m'][:20] == v.state()['m'][:20], q[0].get('m'))
    v.reload(); check("the loops are still there when you open the page again", v.state()['m'] == q[0]['m']); v.tap(PLAY); v.wait(900); check("and it plays", v.icon() == 'stop' and v.say() == "Your song", v.say())
    v.start('Empty'); v.wait(1200); check("Empty has no loops", v.state()['m'] is None, v.state()['m']); v.start('Cold front'); v.wait(1500); check("the first song has them", v.state()['m'][0] == 64, v.state()['m'][:20])
    v.guide(); v.shot("L4"); v.p.locator("#guide .how li:has-text('loop, hands free')").scroll_into_view_if_needed(); v.wait(200); v.shot("L5"); check("no errors", not v.errs, v.errs); v.close()
check.end()
