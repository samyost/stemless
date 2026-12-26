"""The site gets a new version while the page is open. The open page must go on with its own parts: it makes a song from a recording, and it plays this song and not the first song of the synth.
Then the other way to get the wrong song: a sample song plays while the page listens to a recording, and the person pushes "play the song"."""
import os, re, shutil, sys, tempfile, threading, http.server
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE + '/..'); from look import *; import look; from recording import make
check = Check("a new version of the site, and the play button"); WAV, BPM, _ = make('/tmp/update.wav', bars=16); DOCS = HERE + '/../../docs/'; NEXT = tempfile.mkdtemp() + '/docs/'; shutil.copytree(DOCS, NEXT); now = {'d': DOCS}; asked = []; gate = threading.Event(); gate.set()
s = open(NEXT + 'index.html').read(); parts = re.findall(r'files/([\w-]+)-(\w{8})\.js', s)      # the next version: other names, and a synth that does not understand the open page
for n, k in set(parts):
    t = open(f'{NEXT}files/{n}-{k}.js', newline='').read(); open(f'{NEXT}files/{n}-11111111.js', 'w', newline='').write(t.replace('core_obj_now(', 'core_other_name(').replace('window.Rec = Rec', 'window.Rec = 0').replace('window.Ear = Ear', 'window.Ear = 0')); s = s.replace(f'files/{n}-{k}.js', f'files/{n}-11111111.js')
open(NEXT + 'index.html', 'w').write(s); open(NEXT + 'engine.js', 'w').write('throw 1')
class H(http.server.SimpleHTTPRequestHandler):
    def translate_path(s, p): return now['d'] + (p.split('?')[0].lstrip('/') or 'index.html')
    def do_GET(s): 'listen' in s.path and gate.wait(60); super().do_GET()      # the part that listens to a recording can come late
    def end_headers(s): s.send_header('Cache-Control', 'no-store'); super().end_headers()
    def log_message(s, *a): asked.append(s.path)
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start(); look.URL = f'http://127.0.0.1:{srv.server_address[1]}/index.html'
check('all parts have a number in their name', len(set(parts)) == 8 and not re.search(r'(src="|src = \'|addModule\(\')(?!files/)[\w-]+\.js', open(DOCS + 'index.html').read()), parts)
with sync_playwright() as pw:
    tempo = lambda v: v.p.evaluate("()=>stemless.look().patch.g[0]"); on = lambda v: v.p.locator('#recNew').get_attribute('aria-pressed') == 'true'
    for first in (False, True):
        now['d'] = DOCS; v = Look(pw, 390, 744, few=True, real=True); at = 'it played before' if first else 'no sound before'
        if first: v.tap(PLAY); v.wait(700); v.tap(PLAY); v.wait(300)
        now['d'] = NEXT; asked.clear(); v.new(); v.give(WAV); v.wait(400); v.p.locator('#recNew').tap(); v.wait(1500); check(f'{at}: play the song', v.say() == 'You hear update.' and abs(tempo(v) - BPM) < 1.1 and on(v), v.say(), tempo(v), asked); v.shut(); v.tap(PLAY); v.wait(500); check(f'{at}: Play stops it', v.say() == 'Your song stopped.', v.say()); v.tap(PLAY); v.wait(700); check(f'{at}: and Play starts it again', v.say() == 'You hear update.' and abs(tempo(v) - BPM) < 1.1, v.say(), tempo(v))
        check(f'{at}: it asks only for its own parts', all('11111111' not in p and p.startswith('/files/') for p in asked if p.endswith('.js')), asked); check('no errors', not v.errs, v.errs[:3]); v.close()
    # a sample song plays while the page listens, and its screen is open when the new song is ready
    now['d'] = DOCS; v = Look(pw, 390, 744, few=True, real=True); p = v.p; name = lambda: v.text('#name'); gate.clear(); v.new(); p.locator('#recFile').set_input_files(WAV); v.wait(200); p.locator('#shut').tap(); v.wait(250); v.tap(UP); v.wait(600); p.locator('#last .pair.now .tab').tap(); v.wait(300); check('a sample song plays while the page listens', v.say() == 'You hear Sodium lights.' and on(v) and name() == 'Sodium lights' and p.locator('#recBar').get_attribute('hidden') is None, v.say(), name()); gate.set()
    p.wait_for_function("()=>document.querySelector('#name').textContent==='update'", timeout=60000); v.wait(500); check('the song is ready, and the other one plays on', v.say() == 'You hear Sodium lights.' and not on(v), v.say(), on(v)); p.locator('#recNew').tap(); v.wait(1200); check('play the song: now this one plays', v.say() == 'You hear update.' and abs(tempo(v) - BPM) < 1.1 and on(v) and v.icon() == 'stop', v.say(), tempo(v), v.icon()); p.locator('#recNew').tap(); v.wait(500); check('again: it stops', v.icon() == 'play' and not on(v), v.icon()); p.locator('#recNew').tap(); v.wait(700); check('and once more: it plays', v.say() == 'You hear update.' and on(v), v.say()); check('no errors', not v.errs, v.errs[:3]); v.close()
check.end()
