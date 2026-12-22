#!/bin/sh
# Builds build/zephyr/zephyr.bin, the file for the SP-1.
# Needs Zephyr 4.3.1 (ZEPHYR_BASE) and its SDK 0.17.4 (ZEPHYR_SDK_INSTALL_DIR). In a normal west workspace, "west build -b sp1 firmware" does the same.
# Without west: MODULES is the folder with cmsis, cmsis_6 and hal_nordic, and VENV has the Python packages of Zephyr. local.env can set all these.
set -e; cd "$(dirname "$0")"
[ -f local.env ] && . ./local.env
: "${ZEPHYR_BASE:?set it to the folder zephyr}"; export ZEPHYR_BASE ZEPHYR_TOOLCHAIN_VARIANT=zephyr
[ -n "$ZEPHYR_SDK_INSTALL_DIR" ] && export ZEPHYR_SDK_INSTALL_DIR
[ -n "$VENV" ] && export PATH="$VENV/bin:$PATH"
[ -f build/build.ninja ] || cmake -GNinja -B build -S . -DBOARD=sp1 ${MODULES:+-DZEPHYR_MODULES="$MODULES/cmsis;$MODULES/cmsis_6;$MODULES/hal_nordic"} "$@"
ninja -C build
