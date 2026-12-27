#!/bin/sh
# Makes web/split.js: the part of the page that takes the voice out of a song. The page loads it only for this.
# numbers.bin comes from the network: python3 numbers.py scnet.int8.onnx numbers.bin (the file is at huggingface.co/audiojs/scnet)
set -e; cd "$(dirname "$0")"
F="--target=wasm32 -O3 -ffast-math -nostdlib -ffreestanding -msimd128 -fvisibility=hidden -Wl,--no-entry -Wl,--export-dynamic -Wl,--strip-all -Wl,-z,stack-size=262144"
clang $F -mrelaxed-simd -DRELAX -o fast.wasm split.c; clang $F -o plain.wasm split.c
{ cat split.js; printf 'Split.fast = "'; base64 -w0 fast.wasm; printf '";\nSplit.plain = "'; base64 -w0 plain.wasm; printf '";\nSplit.numbers = "'; base64 -w0 numbers.bin; printf '";\nwindow.Split = Split;\n'; } > ../web/split.js; ls -la ../web/split.js | cut -c20-60
