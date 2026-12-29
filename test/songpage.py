"""The page: four songs, your own rhythm, and the songs on another device."""
from look import *
check = Check("the page with songs")
FAKE = """(()=>{const K='fake-db',rd=()=>JSON.parse(localStorage.getItem(K)||'{}'),subs=[];const snap=()=>{const o=rd();return {metadata:{fromCache:false,hasPendingWrites:false},docs:Object.keys(o).sort().map(id=>({id,exists:true,data:()=>Object.freeze(o[id]),metadata:{fromCache:false}}))}};
const db={doc:p=>({set:async v=>{await new Promise(r=>setTimeout(r,60));const o=rd();o[p.split('/')[1]]=JSON.parse(JSON.stringify(v));localStorage.setItem(K,JSON.stringify(o));window.__writes=(window.__writes||0)+1;subs.forEach(f=>f(snap()))}}),collection:()=>({onSnapshot:f=>{subs.push(f);setTimeout(()=>f(snap()),150);return()=>{}}})};
window.claude={use:async n=>n==='db'?(await new Promise(r=>setTimeout(r,120)),db):null}})()"""
SONGS = ["A1", "A2", "A3", "A4"]
with sync_playwright() as pw:
    v = Look(pw, 390, 700); hold = lambda n, ms: (v.down(n), v.wait(ms), v.up(n), v.wait(100)); v.tap(PLAY); v.wait(500); v.tap(FN); v.wait(250); check("the four songs are empty", v.names() == SONGS and v.looks() == ['empty'] * 4 and v.say() == "All empty Songs" and v.small() == "hold to save", v.names(), v.looks(), v.say()); v.shot("s_a")
    v.tap(2); v.wait(200); check("an empty place", v.say() == "Song A3 Empty" and v.small() == "hold to save", v.say(), v.small()); a = v.say(); hold(0, 1150); check("saved", v.say() == "Song A1 Saved", a, v.say()); v.tap(FN); v.wait(200); check("the first one is full now", v.looks() == ['black', 'empty', 'empty', 'empty'] and v.say() == "Push to open Songs" and v.small() == "hold to save", v.looks(), v.say(), v.small()); v.tap(FN); v.wait(200); v.tap(FN) if v.names() == SONGS else None; v.wait(150)
    # another song, with a change; one finger: slide up
    v.slide(1); v.tap(PLUS); v.tap(1); v.wait(300); v.tap(FN); v.wait(200); check("the songs again", v.names() == SONGS, v.names()); hold(1, 1150); check("song 2", v.say() == "Song A2 Saved", v.say())
    v.tap(FN); v.wait(150); v.tap(0); v.wait(150); check("the next bar", v.say() == "Next bar Song A1", v.say()); v.wait(2700); check("song 1 plays", v.say() == "Song A1 Cold front" and v.small() == "hold Function + (minus) undo", v.say(), v.small())
    # tap a rhythm
    v.tap(FN); v.wait(200); v.tap(PLAY); v.wait(200); check("tap a rhythm", v.say() == "Tap a rhythm" and v.small() == "on one button (Play) done" and v.looks() == ['white'] * 4 and v.icon() == 'ok' and v.tone() == 'grey', v.say(), v.small(), v.looks(), v.icon())
    for _ in range(5): v.tap(2); v.wait(300)
    check("it plays your rhythm", v.say() == "Pluck Your rhythm" and v.tone() == 2, v.say(), v.tone()); v.shot("s_b"); v.tap(PLAY); v.wait(200); check("done", v.icon() == 'stop', v.icon()); v.wait(1300); r1 = v.state()['r']; check("it is in the settings", any(r1), r1); v.down(2); v.wait(450); v.fader(3, 1); v.wait(150); check("at the top of the third fader", v.say() == "Rhythm Your rhythm", v.say()); v.up(2)
    v.wait(1500); v.reload(); check("open the page again: the rhythm is still there", v.state()['r'] == r1); v.tap(PLAY); v.wait(400); v.tap(FN); v.wait(200); check("and the two songs", v.looks() == ['black', 'black', 'empty', 'empty'], v.looks()); check("no error", not v.errs, v.errs); v.close()
    # with the store of the page: save on one device, then open it on another one
    v = Look(pw, 390, 700, init=FAKE); v.tap(PLAY); v.wait(400); v.tap(FN); v.wait(150); hold(3, 1150); v.wait(400); d = v.p.evaluate("()=>localStorage.getItem('fake-db')"); check("the store has song 4", len(json.loads(d)) == 1 and v.p.evaluate("()=>window.__writes") == 1, list(json.loads(d))); check("no error", not v.errs, v.errs); v.close()
    v = Look(pw, 390, 700, init=FAKE.replace("(()=>{", "(()=>{if(!localStorage.getItem('fake-db'))localStorage.setItem('fake-db',%s);" % json.dumps(d), 1)); v.tap(PLAY); v.wait(500); v.tap(FN); v.wait(200); check("the other device has it", v.looks() == ['empty'] * 3 + ['black'] and not v.p.evaluate("()=>window.__writes||0"), v.looks()); check("no error", not v.errs, v.errs); v.close()
check.end()
