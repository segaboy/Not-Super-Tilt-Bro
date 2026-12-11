<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Copyright (C) 2026 Dean Howell. -->
# Sinbad's side tilt stops at the ledge

A side tilt that crosses either end of the local floor now drops its
horizontal speed to zero and places the fighter six pixels inside the edge.
The move's windup, strike and recovery timers continue. Holding the original
direction cannot restart the dash before recovery finishes.

The source character registers the same offground routine for all three
side-tilt states. That routine cancels horizontal momentum and restores
the fighter to an inset ledge position. This Mac adaptation uses the
prototype's fixed floor edges at x=16 and x=224. Moving platforms and
falling off a stage remain outside this slice.
[Character states](https://github.com/sgadrat/super-tilt-bro/blob/b132fd25add46f816e04be64c434386743b84b8b/game-mod/characters/sinbad/sinbad.json#L14465-L14496)
and [ledge behavior](https://github.com/sgadrat/super-tilt-bro/blob/b132fd25add46f816e04be64c434386743b84b8b/game-mod/characters/sinbad/states.asm#L449-L650).

## Reproduce

Set `$tools` to the directory containing the Windows-hosted
`m68k-unknown-elf-gcc.exe` and `$bh` to the BootHush executable. Use
fresh output paths.

```powershell
python -B scripts/build_mac_title.py --gameplay-from-source $tools --output out/ledge.rom
python -B scripts/test_side_dash.py --ledge-stop --hitstop --side-throw --boothush $bh --rom out/ledge.rom --output out/ledge-check
```

| Fighter | Edge crossed | Stop VBL | Resting x |
| --- | --- | ---: | ---: |
| P1 | Left | 92 | 22 |
| P1 | Right | 82 | 218 |
| P2 | Left | 114 | 22 |
| P2 | Right | 58 | 218 |

All four runs held the direction key through the edge crossing and checked
the fighter's position, speed and rendered frame. The previous ROM held P1
at x=16 with outward speed -682/256 pixels per tick on VBLs 92 and 96 under
the same input. On the new ROM P1 held x=22 with speed zero.

The 15-case suite checked 628 framebuffers and associated guest states
on BootHush. The 65,536-byte ROM SHA-256 is
`4b1a61a0b99fed4e4818bad45f445eee0b5baf5aac5448e34e1feed323ad103e`,
the BootHush executable SHA-256 is
`20c4e0e49372554e43c1409704ff51b54aca7f285cb93685dc5bb6c808905569`,
and the report SHA-256 is
`af1243bddc9b5baa74a752e710c489db9856b6d04e4e77cd7b64ae6358a6d99e`.
These observations cover modeled Macintosh execution. Physical Mac and
source-matched NES measurements remain open. [Source license](../third_party/super-tilt-bro-LICENSE.txt)

On November 24, the same ROM passed all 15 cases on BootHush commit
`4912e92b0c2d8f78a5b73da28334f36eb1435f47`, which adds an optional
Macintosh transfer observer. With the observer disabled for gameplay,
all 628 captured frames matched the prior run byte-for-byte, and all
compared gameplay states matched. BootHush executable SHA-256
`9615e7142b3e5e78a71090302dac8d8b09c638d21881f0d7c81677d2e27228a6`.
Report SHA-256 `13fa0607682f102537b2402f9b95001d8a7fff595517e41d58f052f41e0ecac6`.

On November 28, BootHush's optional write observer confirmed the
mouse-driven title transition in this ROM. After a press scheduled at
cycle 2,000,000, the ROM changed the state byte at `$0B49` from 1
(title ready) to 4 (accepted press) between cycles 2,000,864 and
2,000,884. The observer counted exactly one byte write. An idle title
remained in state 1 through three million cycles. Run
`scripts/test_title_state_write.py --boothush EXE --rom ROM` to repeat it.
All 628 gameplay rows across the 15 ledge, throw and hitstop cases also
matched the November 24 run. BootHush revision
`9f9b3e1b6f378af537406fba4e63067fd315ee6a`, gameplay report SHA-256
`9232e612cb0ca2427ef3f001cb4fb9e9cfe621d2e8f2be018e60422f128b34cf`.

On December 11, the title-state test also qualified BootHush's address-filtered
transfer history. The exact one-instruction observation matches the unfiltered
result. A second window starts at title readiness (cycle 495,984) and spans
114,838 CPU steps through cycle 2,000,884. Its independent 32-event write ring
retains exactly the one state-byte store at $0B49, with no matching writes
dropped. Polling and stack accesses do not evict that store. This is an observer
integration improvement; the gameplay ROM remains byte-identical.

With BootHush executable SHA-256
`b1bc722406ee0fb0d4eb62721f7d823a25fa37bee61b60e9c5a0c1287481a489`,
all 15 ledge, throw and hitstop scenarios passed again (628 checked frames).
Gameplay report SHA-256:
`1314965ee18518475e795b13934e9c3ae083f12517925850e27ef6a96578a501`.
The fresh Windows compiler build reproduces the ROM hash above. Evidence is
retained under `ports-20261211-a/tilt-gameplay` in the external task-output
directory. Run the title test as above using a BootHush build with
`--mac-transfer-memory`; the gameplay command remains unchanged. These are
BootHush-only software checks, with no new NES or physical validation.
