#!/bin/sh
# Makes web/listen.js: the part of the page that turns a recording into a song. The page loads it only when a person chooses a recording.
set -e; cd "$(dirname "$0")"
clang --target=wasm32 -O3 -msimd128 -ffast-math -nostdlib -fno-builtin -fvisibility=hidden -Wl,--no-entry -Wl,--export-dynamic -Wl,--strip-all -Wl,-z,stack-size=65536 -o notes.wasm notes.c
[ "$1" = test ] && gcc -O3 -march=native -ffast-math -shared -fPIC -o notes.so notes.c -lm
{ cat nets.js; printf 'const REC_NOTES = "'; base64 -w0 notes.wasm; printf '";\n'; cat rec.js; echo 'window.Rec = Rec; window.REC_NETS = REC_NETS; window.REC_NOTES = REC_NOTES;'; } | sed "s/^if (typeof module .*//" > ../web/listen.js; ls -la ../web/listen.js | cut -c20-60
