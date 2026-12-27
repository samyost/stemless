# SPDX-License-Identifier: MIT

cmake_minimum_required(VERSION 3.20.0)

# The board definition of the SP-1 is in this folder
list(APPEND BOARD_ROOT ${CMAKE_CURRENT_SOURCE_DIR})

find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(stemless)

target_sources(app PRIVATE
  src/main.c
  src/control.c
  src/synth.c
  ../core/core.c
  src/store.c
  src/real.c
  src/emmc.c
  src/bt.c
  src/link.c
  src/usb.c
  src/buttons.c
  src/fader.c
  src/leds.c
  src/inputs.c
  src/codec.c
  src/board_io.c
  src/safety.c
)
target_include_directories(app PRIVATE src ../core)

# The synth core: the same file as in the browser. Without fused multiply-add:
# VFMA takes 3 cycles on the Cortex-M4F, a VMUL and a VADD together 2. With
# all data in one section the compiler needs fewer loads for addresses. The C
# library clears memory byte by byte, so the core must not call memset.
set_source_files_properties(../core/core.c PROPERTIES COMPILE_OPTIONS
  "-DSP1;-O2;-ffast-math;-ffp-contract=off;-fno-data-sections;-fno-tree-loop-distribute-patterns;-fno-math-errno;-Wno-unused-function;-Wno-unused-variable")
