#!/bin/sh
# Makes the website in docs/ (the same page as on claude.ai, with usb.js and the firmware file), and the same page in one file, stemless-sp1.html.
# The parts of the page are in docs/files, and each name has a number from its content. So a browser never mixes the parts of two versions, also when the site changes while the page is open.
# This program does not remove the parts of older versions, because such an open page can still ask for them. Remove them by hand after some weeks.
set -e; cd "$(dirname "$0")"
BIN=firmware/build/zephyr/zephyr.bin; V=$(sed -n 's/^#define SL_VERSION.*"\(.*\)".*/\1/p' firmware/src/link.h)
[ -f "$BIN" ] || { echo "First build the firmware: firmware/build.sh"; exit 1; }
mkdir -p docs/files; install -m 644 "$BIN" docs/stemless-sp1.bin; USB=$(mktemp); export USB
sed -e "s/@VERSION@/$V/g" -e "s/'@SIZE@'/$(wc -c < "$BIN" | tr -d ' ')/" -e "s/@SHA@/$(sha256sum "$BIN" | cut -d' ' -f1)/" web/usb.js > "$USB"
touch docs/.nojekyll; cp web/picture.png web/real.png web/lyrics.png web/voice.png docs/
python3 - <<'P'
import base64, hashlib, os, re
PART = {n: open(os.environ['USB'] if n == 'usb' else f'web/{n}.js', newline='').read() for n in ('core-wasm', 'engine', 'sounds', 'samples', 'lyrics', 'listen', 'ear', 'split', 'usb')}
s = open('web/index.html').read()
def change(a, b):                            # each text must be there exactly once
    global s; assert s.count(a) == 1, (s.count(a), a); s = s.replace(a, b)
change('<title>Stemless SP-1 emulator</title>', '<title>Stemless SP-1</title>')
change(re.search(r'<meta name="claude:search".*', s)[0], '''<meta name="description" content="Stemless makes the Teenage Engineering SP-1 a synth. You can play it in the browser, load it into an SP-1, and see live what you do.">
<meta property="og:title" content="Stemless makes the SP-1 a synth">
<meta property="og:description" content="Play four sounds in your browser, or give it a song and take the song apart. You can also load it into a real SP-1.">
<meta property="og:type" content="website"><meta property="og:url" content="https://samyost.github.io/stemless/">
<meta property="og:image" content="https://samyost.github.io/stemless/picture.png"><meta property="og:image:width" content="1600"><meta property="og:image:height" content="840"><meta property="og:image:alt" content="A drawn SP-1 with four colored faders. Notes fall into the faders."><meta name="twitter:card" content="summary_large_image">''')
change('some goofball did.</p>', 'some goofball did. the <a href="https://github.com/samyost/stemless" style="color:inherit">source code</a> is open, and it uses <a href="https://github.com/samyost/stemless/blob/main/NOTICE.md" style="color:inherit">the work of others</a>. if something does not work, <a href="https://github.com/samyost/stemless/issues/new?template=fault.yml" style="color:inherit">tell me</a>.</p>')
change('\n</body>', '\n<script src="usb.js"></script>\n</body>')
page = s
for n, t in PART.items():
    f = f"files/{n}-{hashlib.sha256(t.encode()).hexdigest()[:8]}.js"; open('docs/' + f, 'w', newline='').write(t); q = "'" if n in ('listen', 'ear', 'split') else '"'; change(f'src = {q}{n}.js{q}' if q == "'" else f'src="{n}.js"', f'src = {q}{f}{q}' if q == "'" else f'src="{f}"')
    if n == 'engine': change("addModule('engine.js')", f"addModule('{f}')")
open('docs/index.html', 'w').write(s); s = page; now = set(re.findall(r'files/[\w-]+\.js', open('docs/index.html').read())); print('parts of older versions:', ' '.join(sorted(f for f in os.listdir('docs/files') if 'files/' + f not in now)) or 'none')
split = next(f for f in now if '/split-' in f)
r = lambda f: PART[f[:-3]].replace('</script', '<\\/script')
change('<script src="core-wasm.js"></script>', '<script>' + r('core-wasm.js') + '</script>'); change('<script src="engine.js"></script>', '<script>' + r('engine.js') + '</script>')
for f in ('sounds.js', 'samples.js', 'lyrics.js'): change(f'<script src="{f}"></script>', '<script>' + r(f) + '</script>')
change('<script src="usb.js"></script>', '<script>window.FIRMWARE = "' + base64.b64encode(open('docs/stemless-sp1.bin', 'rb').read()).decode() + '";</script>\n<script id="listen" type="text/plain">' + r('listen.js') + '</script>\n<script id="ear" type="text/plain">' + r('ear.js') + '</script>\n<script>' + r('usb.js') + '</script>')
change("src = 'split.js'", f"src = 'https://samyost.github.io/stemless/{split}'")   # 14 MB: the one file gets this part from the website when somebody needs it
open('stemless-sp1.html', 'w').write(s); print('version', PART['usb'].split("version: '")[1].split("'")[0], '| one file:', len(s), 'bytes | firmware:', len(open('docs/stemless-sp1.bin', 'rb').read()), 'bytes')
P
