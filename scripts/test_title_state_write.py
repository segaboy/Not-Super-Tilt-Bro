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
    print(json.dumps(dict(status="pass", rom_sha256=identity, state_address=STATE,
                          before_cycle=before["cycles"], after_cycle=after["cycles"])))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("boothush", "rom"):
        parser.add_argument("--"+name, type=Path, required=True)
    run(parser.parse_args())
