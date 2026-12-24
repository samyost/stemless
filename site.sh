#!/bin/sh
# Makes the website in docs/ (the same page as on claude.ai, with usb.js and the firmware file), and the same page in one file, stemless-sp1.html.
set -e; cd "$(dirname "$0")"
BIN=firmware/build/zephyr/zephyr.bin; V=$(sed -n 's/^#define SL_VERSION.*"\(.*\)".*/\1/p' firmware/src/link.h)
[ -f "$BIN" ] || { echo "First build the firmware: firmware/build.sh"; exit 1; }
rm -rf docs; mkdir -p docs; install -m 644 "$BIN" docs/stemless-sp1.bin; cp web/engine.js web/core-wasm.js web/sounds.js web/samples.js web/lyrics.js web/listen.js web/ear.js docs/
sed -e "s/@VERSION@/$V/g" -e "s/'@SIZE@'/$(wc -c < "$BIN" | tr -d ' ')/" -e "s/@SHA@/$(sha256sum "$BIN" | cut -d' ' -f1)/" web/usb.js > docs/usb.js
touch docs/.nojekyll; cp web/picture.png web/easy.png web/lyrics.png web/voice.png docs/
python3 - <<'P'
import base64, re
s = open('web/index.html').read()
def change(a, b):                            # each text must be there exactly once
    global s; assert s.count(a) == 1, (s.count(a), a); s = s.replace(a, b)
change('<title>Stemless SP-1 emulator</title>', '<title>Stemless SP-1</title>')
change(re.search(r'<meta name="claude:search".*', s)[0], '''<meta name="description" content="Stemless makes the Teenage Engineering SP-1 a synth. You can play it in the browser, load it into an SP-1, and see live what you do.">
<meta property="og:title" content="Stemless makes the SP-1 a synth">
<meta property="og:description" content="It plays four sounds with chords, rhythms, arpeggios and drums, and it needs no recordings. You can play it in the browser or load it into an SP-1.">
<meta property="og:image" content="https://samyost.github.io/stemless/picture.png">''')
change('<h2>You can send your settings to the chat</h2>', '<h2>You can copy your settings</h2>')
change('<p>Copy them when you like a sound. If you paste them in the chat, they can become the new start.</p>', '<p>This copies all your settings as text, so you can keep them or send them to a friend.</p>')
change('\n</aside>\n</div>', '''
  <p>The <a href="https://github.com/samyost/stemless" style="color:inherit">source code</a> is open. It uses <a href="https://github.com/samyost/stemless/blob/main/NOTICE.md" style="color:inherit">the work of others</a>.</p>
</aside>
</div>''')
change('On the website, you can also send the song to a real SP-1.', 'If your SP-1 is connected, you can also put the song on it.')
change('\n</body>', '\n<script src="usb.js"></script>\n</body>')
open('docs/index.html', 'w').write(s)
r = lambda f: open('docs/' + f).read().replace('</script', '<\\/script')
change('<script src="core-wasm.js"></script>', '<script>' + r('core-wasm.js') + '</script>'); change('<script src="engine.js"></script>', '<script id="engine">' + r('engine.js') + '</script>')
for f in ('sounds.js', 'samples.js', 'lyrics.js'): change(f'<script src="{f}"></script>', '<script>' + r(f) + '</script>')
change('<script src="usb.js"></script>', '<script>window.FIRMWARE = "' + base64.b64encode(open('docs/stemless-sp1.bin', 'rb').read()).decode() + '";</script>\n<script id="listen" type="text/plain">' + r('listen.js') + '</script>\n<script id="ear" type="text/plain">' + r('ear.js') + '</script>\n<script>' + r('usb.js') + '</script>')
open('stemless-sp1.html', 'w').write(s); print('version', open('docs/usb.js').read().split("version: '")[1].split("'")[0], '| one file:', len(s), 'bytes | firmware:', len(open('docs/stemless-sp1.bin', 'rb').read()), 'bytes')
P
