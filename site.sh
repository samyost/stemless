#!/bin/sh
# Makes the website in docs/ (the same page as on claude.ai, with usb.js and the firmware file), and the same page in one file, stemless-sp1.html.
set -e; cd "$(dirname "$0")"
BIN=firmware/build/zephyr/zephyr.bin; V=$(sed -n 's/^#define SL_VERSION.*"\(.*\)".*/\1/p' firmware/src/link.h)
[ -f "$BIN" ] || { echo "First build the firmware: firmware/build.sh"; exit 1; }
rm -rf docs; mkdir -p docs; install -m 644 "$BIN" docs/stemless-sp1.bin; cp web/engine.js web/core-wasm.js docs/
sed -e "s/@VERSION@/$V/g" -e "s/'@SIZE@'/$(wc -c < "$BIN" | tr -d ' ')/" -e "s/@SHA@/$(sha256sum "$BIN" | cut -d' ' -f1)/" web/usb.js > docs/usb.js
sed -e 's#<title>.*</title>#<title>Stemless SP-1</title>#' -e 's#<meta name="claude:search".*#<meta name="description" content="A synth firmware for the Teenage Engineering SP-1. Play it in the browser, load it into an SP-1, and see live what you do.">\n<meta property="og:title" content="Stemless: a synth for the SP-1">\n<meta property="og:description" content="Four channels of chords, rhythms and arpeggios, without recordings. Play it in the browser or load it into an SP-1.">\n<meta property="og:image" content="https://samyost.github.io/stemless/picture.png">#' -e 's#<h2>Send your settings to the chat</h2>#<h2>Copy your settings</h2>#' -e 's#<p>Copy them when you like a sound. Paste them in the chat, and they can become the new start.</p>#<p>This copies all settings as text, to keep them or to send them to a friend.</p>#' -e 's#^</aside>#  <p>The <a href="https://github.com/samyost/stemless" style="color:inherit">source code</a> is open. It uses <a href="https://github.com/samyost/stemless/blob/main/NOTICE.md" style="color:inherit">the work of others</a>.</p>\n</aside>#' -e 's#^</body>#<script src="usb.js"></script>\n</body>#' web/index.html > docs/index.html
touch docs/.nojekyll; [ -f web/picture.png ] && cp web/picture.png docs/ || true
python3 - <<'P'
import base64
s = open('docs/index.html').read(); r = lambda f: open('docs/' + f).read().replace('</script', '<\\/script')
for a, b in (('<script src="core-wasm.js"></script>', '<script>' + r('core-wasm.js') + '</script>'), ('<script src="engine.js"></script>', '<script id="engine">' + r('engine.js') + '</script>'),
             ('<script src="usb.js"></script>', '<script>window.FIRMWARE = "' + base64.b64encode(open('docs/stemless-sp1.bin', 'rb').read()).decode() + '";</script>\n<script>' + r('usb.js') + '</script>')):
    assert s.count(a) == 1, a; s = s.replace(a, b)
open('stemless-sp1.html', 'w').write(s); print('version', open('docs/usb.js').read().split("version: '")[1].split("'")[0], '| one file:', len(s), 'bytes | firmware:', len(open('docs/stemless-sp1.bin', 'rb').read()), 'bytes')
P
