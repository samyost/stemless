#!/bin/sh
# makes web/core-wasm.js from core/core.c
set -e; cd "$(dirname "$0")"
clang --target=wasm32 -O3 -nostdlib -fno-builtin -fvisibility=hidden -Wno-unknown-pragmas -Wl,--no-entry -Wl,--export-dynamic -Wl,--strip-all -Wl,-z,stack-size=16384 -o core/core.wasm core/core.c
{ printf '/* The synth core as WebAssembly, made from core.c. Do not edit: change core.c and build it again. */\nconst CORE_WASM = "'; base64 -w0 core/core.wasm; printf '";\n'; } > web/core-wasm.js
gcc -O2 -Wall -Wextra -Wno-unused-function -Wno-unknown-pragmas -shared -fPIC -o test/core.so core/core.c
