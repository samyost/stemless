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
  src/midi.c
  src/buttons.c
  src/fader.c
  src/leds.c
  src/inputs.c
  src/codec.c
  src/board_io.c
  src/safety.c
  src/fast.c
)
target_include_directories(app PRIVATE src ../core)

# See __wrap_nrfx_clock_irq_handler() in src/usb.c
zephyr_ld_options(-Wl,--wrap=nrfx_clock_irq_handler)

# The synth core: the same file as in the browser. Without fused multiply-add:
# VFMA takes 3 cycles on the Cortex-M4F, a VMUL and a VADD together 2. With
# all data in one section the compiler needs fewer loads for addresses. The C
# library clears memory byte by byte, so the core must not call memset.
set_source_files_properties(../core/core.c PROPERTIES COMPILE_OPTIONS
  "-DSP1;-O2;-ffast-math;-ffp-contract=off;-fno-data-sections;-fno-tree-loop-distribute-patterns;-fno-math-errno;-Wno-unused-function;-Wno-unused-variable")

# This file is memcpy(), so the compiler must not make a call of memcpy() from its loops
set_source_files_properties(src/fast.c PROPERTIES COMPILE_OPTIONS
  "-O2;-fno-builtin;-fno-tree-loop-distribute-patterns")

# The cable: Zephyr takes one packet of 64 bytes from the computer at a time, and each one needs some work of four threads. While a file comes,
# link_ahead() in src/link.c lets it take eight packets at once. For this, the build changes a copy of Zephyr's file at two places. It stops if
# Zephyr has another version of these lines.
set(cdc_file ${ZEPHYR_BASE}/subsys/usb/device_next/class/usbd_cdc_acm.c)
file(READ ${cdc_file} cdc)
macro(cdc_change from to)
  string(FIND "${cdc}" "${from}" cdc_at)
  if(cdc_at EQUAL -1)
    message(FATAL_ERROR "usbd_cdc_acm.c of this Zephyr has no line like this: ${from}")
  endif()
  string(REPLACE "${from}" "${to}" cdc "${cdc}")
endmacro()
cdc_change("static void cdc_acm_rx_fifo_handler(struct k_work *work)\n{"
  "uint32_t link_ahead(void);\n\nstatic void cdc_acm_rx_fifo_handler(struct k_work *work)\n{\n\tuint32_t most = link_ahead();\n")
cdc_change("	buf = cdc_acm_buf_alloc(c_data, cdc_acm_get_bulk_out(c_data));\n	if (buf == NULL) {"
  "	most = most > 64U && ring_buf_space_get(data->rx_fifo.rb) >= most ? most : 64U;\n	buf = usbd_ep_buf_alloc(c_data, cdc_acm_get_bulk_out(c_data), most);\n	if (buf == NULL) {\n		buf = cdc_acm_buf_alloc(c_data, cdc_acm_get_bulk_out(c_data));\n	}\n	if (buf == NULL) {\n		atomic_clear_bit(&data->state, CDC_ACM_RX_FIFO_BUSY);")
cdc_change("	buf->size = MIN(cdc_acm_get_bulk_mps(c_data), buf->size);" "	buf->size = MIN(buf->size, MAX(most, 64U));")
file(CONFIGURE OUTPUT ${CMAKE_CURRENT_BINARY_DIR}/usbd_cdc_acm.c CONTENT "${cdc}" @ONLY)
get_target_property(cdc_sources subsys__usb__device_next SOURCES)
list(FILTER cdc_sources EXCLUDE REGEX "usbd_cdc_acm\\.c$")
set_target_properties(subsys__usb__device_next PROPERTIES SOURCES "${cdc_sources};${CMAKE_CURRENT_BINARY_DIR}/usbd_cdc_acm.c")
