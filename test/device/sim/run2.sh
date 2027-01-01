#!/bin/sh
# two test groups at a time, each result in /tmp/dev_NAME.txt
cd "$(dirname "$0")"; rm -f /tmp/dev_*.txt
printf '%s\n' ${*:-few modes lock midi keys idle first_start easy easy_load places versions samples held frames usb loops old_songs store_full buttons watchdog songs broken usb_power updater headphones battery faders power bluetooth bluetooth_faults} | xargs -P 2 -I N sh -c 'python3 device.py N > /tmp/dev_N.txt 2>&1; echo "exit $?" >> /tmp/dev_N.txt'
echo done > /tmp/dev_all.txt
