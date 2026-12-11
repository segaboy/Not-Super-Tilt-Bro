#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean Howell.
"""Verify the accepted mouse press writes the title's transition state."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

from build_mac_title import STATE, move_byte


def observe(exe, rom, options):
    cmd = [str(exe), "--machine", "mac128k", "--rom", str(rom), "--cycles", "3000000",
           "--timeout-ms", "10000", "--inspect", f"{STATE}:1", *options]
    process = subprocess.run(cmd, capture_output=True, timeout=15)
    row = json.loads(process.stdout)
    if (row.get("status"), process.returncode) not in (("condition_met", 0), ("cycle_limit", 0), ("cycle_limit", 1)):
        raise ValueError("Unexpected BootHush stop")
    return row


def run(args):
    image = args.rom.read_bytes()
    identity = hashlib.sha256(image).hexdigest()
    store = move_byte(4, STATE)
    if identity != "4b1a61a0b99fed4e4818bad45f445eee0b5baf5aac5448e34e1feed323ad103e" or image.count(store) != 1:
        raise ValueError("Expected the qualified gameplay ROM and its unique transition store")
    pc = 0x400000 + image.index(store)
    click = ["--mouse-button", "2000000:1", "--mouse-button", "2400000:0"]
    until_store = ["--until-pc", str(pc)]
    no_click = observe(args.boothush, args.rom, until_store)
    before = observe(args.boothush, args.rom, [*click, *until_store])
    if (no_click["status"] != "cycle_limit" or no_click["memory"]["bytes"] != "01" or
            before["status"] != "condition_met" or before["memory"]["bytes"] != "01"):
        raise ValueError("Expected the idle title and the pre-transition state")
    options = [*click, "--until-pc-sequence", f"{pc}:{pc+len(store)}",
               "--mac-transfer-origin", str(before["cycles"]), "--mac-transfer-writes", "1"]
    after = observe(args.boothush, args.rom, options)
    trace = after["mac_transfer"]
    if (after["status"] != "condition_met" or after["pc"] != pc + len(store) or
            after["pc_sequence"]["cycles"] != [before["cycles"], after["cycles"]] or
            after["memory"]["bytes"] != "04" or trace["steps"] != 1 or trace["writes_dropped"] or
            trace["writes"] != [{"step": 1, "address": STATE, "width": 1}]):
        raise ValueError("Expected one byte write at the accepted title press")
    filtered = observe(args.boothush, args.rom, [*options, '--mac-transfer-memory', f'{STATE}:1'])
    filtered_trace = filtered.pop('mac_transfer')
    unfiltered = dict(after)
    unfiltered.pop('mac_transfer')
    if (filtered != unfiltered or filtered_trace.pop('memory_filter') != dict(address=STATE,length=1)
            or filtered_trace != trace):
        raise ValueError('Filtering the title byte changed execution or its exact write history')
    # Observe a longer window across the accepted press: unrelated polling and
    # stack traffic must not evict the title-state write from its 32-event ring.
    ready = observe(args.boothush, args.rom, ['--until', f'{STATE}:1:1'])
    longer = observe(args.boothush, args.rom, [*click, '--until-pc', str(pc+len(store)),
        '--mac-transfer-origin', str(ready['cycles']), '--mac-transfer-writes', '1',
        '--mac-transfer-memory', f'{STATE}:1'])
    history = longer['mac_transfer']
    if (ready['status'] != 'condition_met' or longer['status'] != 'condition_met' or
            longer['cycles'] != after['cycles'] or longer['memory']['bytes'] != '04' or
            history['writes_dropped'] or len(history['writes']) != 1 or
            history['writes'][0] != dict(step=history['steps'],address=STATE,width=1)):
        raise ValueError('Expected exactly one title-state write in the complete ready-to-press window')
    print(json.dumps(dict(status="pass", rom_sha256=identity, state_address=STATE,
                          executable_sha256=hashlib.sha256(args.boothush.read_bytes()).hexdigest(),
                          ready_cycle=ready['cycles'], filtered_steps=history['steps'],
                          before_cycle=before["cycles"], after_cycle=after["cycles"])))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("boothush", "rom"):
        parser.add_argument("--"+name, type=Path, required=True)
    run(parser.parse_args())
