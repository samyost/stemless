# Work of others in this project

SP-1 is a name of Teenage Engineering. Teenage Engineering did not make Stemless and does not support it.

The parts below come from other projects or use facts that they measured. Their authors keep their copyright.

| Project | Copyright | Used for |
|---|---|---|
| [SP-Mix](https://github.com/chillingartist/sp-mix) | (c) 2026 chillingartist | Copied with small changes: `firmware/src/safety.*`, `board_io.*`, `codec.*`, `inputs.*`, `fader.*`, the start of `usb.c`, and the board files in `firmware/boards`. Followed: the I2S set-up in `synth.c`, which part of the memory stays after an update, and the messages for the Bluetooth chip, their order and its pins in `bt.c`. |
| [SP-1-dev](https://github.com/timknapen/SP-1-dev) | (c) 2026 Tim Knapen | The pins of the SP-1, the start-up of the headphone chip, the rules of the bootloader. |
| [sp1-tape-looper](https://github.com/chattock/sp1-tape-looper) | (c) 2026 chattock | The levels of the button ladders, the set-up of the speaker chip, the way to turn off without a pop. |
| [Wakes](https://github.com/worldwave/wakes) | (c) 2026 Adara Barami, Worldwave | The safety rules, the battery divider, and how to use the memory chip: `firmware/src/emmc.c` follows its driver, which comes from sp1-tape-looper and SP-1-dev. |
| [feldd-sp1-firmware](https://github.com/bnjreece/feldd-sp1-firmware) | (c) 2026 Benjamin Reece | Through SP-Mix: the watchdog that the bootloader starts, and the power-up rules. |
| [rome](https://github.com/jackiscool123123121/rome) | (c) 2024 rome contributors | The packets of the updater and their check numbers, in `web/usb.js`. |

All six have the MIT License:

```
Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

The part of the page that listens to a recording uses this:

| Project | Copyright and licence |
|---|---|
| [Basic Pitch](https://github.com/spotify/basic-pitch) 0.4.0 | Copyright 2022 Spotify AB, Apache License 2.0. The licence and the notices are in `listen/basic-pitch-LICENSE.txt` and `listen/basic-pitch-NOTICE.txt`. |

`listen/weights.h` has the numbers of its network, rounded to 16 bits. `listen/notes.c` runs the network and is a new program in C. Both are also inside `web/listen.js`, `docs/listen.js` and `stemless-sp1.html`.

The part of the page that takes a recording apart uses this:

| Project | Copyright and licence |
|---|---|
| [SCNet](https://github.com/starrytong/SCNet), the network of the paper "SCNet: Sparse Compression Network for Music Source Separation" by W. Tong, J. Zhu, J. Chen, S. Kang, T. Jiang, Y. Li, Z. Wu and H. Meng, 2024 | Copyright (c) 2024 starrytong, MIT License, as above. The author says in [issue 35](https://github.com/starrytong/SCNet/issues/35) that this is also the licence of the trained numbers. |

`split/numbers.bin` has the numbers of this network, rounded to 8 and 16 bits. They come from the file `scnet.int8.onnx` of [audiojs](https://huggingface.co/audiojs/scnet). `split/split.c` runs the network and is a new program in C. Both are also inside `web/split.js`. The network learned from the songs of [MUSDB18-HQ](https://zenodo.org/records/3338373). No sound from them is in this project.

The original sounds of a song are packed in the way of the [Quite OK Audio format](https://qoaformat.org) by Dominic Szablewski, Copyright (c) 2023, MIT License. The two programs for this, in `core/core.c` and `listen/notes.c`, are new.

The other networks, in `listen/nets.js` and in `web/ear.js`, learned from music that the programs in `listen/train` made up. These programs used the sound fonts FluidR3 GM, TimGM6mb and MuseScore General, the voices of eSpeak NG, Flite and SVOX Pico, the singing engine Sinsy with the voice of the Nagoya Institute of Technology (CC BY 3.0), the 40 recordings of singers and their notes in [Vocadito](https://zenodo.org/record/5578807) by R. M. Bittner, K. Pasalo, J. J. Bosch, G. Meseguer-Brocal and D. Rubinstein (CC BY 4.0), and the WORLD vocoder. No sound from them is in this project.

The page can ask [LRCLIB](https://lrclib.net) for the lyrics of a recording. LRCLIB is a service of other people, and the lyrics belong to their authors and publishers. This project contains no lyrics. All words in the tests and in the pictures are made up.

The file `stemless-sp1.bin` also contains:

| Project | Copyright and licence |
|---|---|
| [Zephyr](https://github.com/zephyrproject-rtos/zephyr) 4.3.1 | (c) the Zephyr contributors, Apache License 2.0, <https://www.apache.org/licenses/LICENSE-2.0>. The build changes a copy of one file, the serial port of the USB cable: see `firmware/CMakeLists.txt` |
| [nrfx](https://github.com/NordicSemiconductor/nrfx) | (c) Nordic Semiconductor ASA, BSD 3-Clause |
| [CMSIS](https://github.com/ARM-software/CMSIS_6) | (c) Arm Limited, Apache License 2.0 |
| [picolibc](https://github.com/picolibc/picolibc) | (c) Keith Packard and others, BSD 3-Clause and similar licences |

The BSD 3-Clause licence of nrfx:

```
Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are met:

1. Redistributions of source code must retain the above copyright notice, this
   list of conditions and the following disclaimer.

2. Redistributions in binary form must reproduce the above copyright
   notice, this list of conditions and the following disclaimer in the
   documentation and/or other materials provided with the distribution.

3. Neither the name of the copyright holder nor the names of its
   contributors may be used to endorse or promote products derived from this
   software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE
ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE
LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR
CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF
SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS
INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN
CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE)
ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE
POSSIBILITY OF SUCH DAMAGE.
```
