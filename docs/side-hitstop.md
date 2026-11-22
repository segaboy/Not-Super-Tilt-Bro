<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Copyright (C) 2026 Dean Howell. -->
# Side-tilt hitstop

When a grounded side tilt connects, both players hold their impact pose for
six gameplay ticks. The defender then travels under the existing knockback and
13-tick hitstun rules. A simultaneous trade starts one shared pause. A miss
and a neutral jab keep their existing timing. The title accepts mouse Start
and its existing two-player keyboard controls. Camera shake remains open.

## Build and replay

From the Tilt checkout, point `$tools` at the qualified native Windows
`m68k-unknown-elf` toolchain's `bin` directory and `$bh` at the BootHush
executable. The builder compiles the three C components from `guest/` and
checks their identities before assembling the ROM. Use fresh output paths.

```powershell
$tools = 'C:/Repos/.task-temp/m68k-windows-native-20261114-a/x-tools-v3-win/m68k-unknown-elf/bin'
$bh = 'C:/Repos/.task-temp/boothush-pc-visits-20261120-b/a/boothush-active.exe'
python -B scripts/build_mac_title.py --gameplay-from-source $tools --output out/hitstop.rom
python -B scripts/test_side_dash.py --hitstop --side-throw --boothush $bh --rom out/hitstop.rom --output out/hitstop-check
```

This shorter replay moves P2 into reach, then holds P1's direction and
presses attack. It captures the impact, the final paused frame and the first
frame of motion. The five reported bytes hold P1 stun, P2 stun, two pending
launch flags and the shared hitstop timer.

```powershell
& $bh --machine mac128k --rom out/hitstop.rom --cycles 9500000 --timeout-ms 20000 --mouse-button 2000000:1 --mouse-button 2400000:0 --key 3150000:4:1 --key 4800000:4:0 --key 5000000:0:1 --key 5300000:3:1 --key 5600000:3:0 --key 5900000:0:0 --capture-series out/hitstop-demo.pbmseq --capture-vbl 63 --capture-vbl 70 --capture-vbl 71 --capture-memory 0xb71:5
```

| Display frame (VBL) | Guest bytes | Observation |
| ---: | --- | --- |
| 63 | `000d000006` | Impact, six gameplay ticks of hitstop |
| 70 | `000d000000` | Last paused frame, defender still has 13 ticks of stun |
| 71 | `000c000000` | Both fighters resume, defender has 12 ticks of stun |

## Source and verification

The pinned Sinbad side-tilt hit routine halves the defender's hitstun and
caps the result at 16. The game loop services the screen-shake counter and
returns before advancing either fighter. For this port's 13-tick impact the
result is six PAL ticks. The local pacing advances on five of every six VBLs.
Keyboard polling continues throughout the pause. The unchanged framebuffer
holds the impact pose. [Sinbad hit routine](https://github.com/sgadrat/super-tilt-bro/blob/b132fd25add46f816e04be64c434386743b84b8b/game-mod/characters/sinbad/states.asm#L827-L838),
[duration cap](https://github.com/sgadrat/super-tilt-bro/blob/b132fd25add46f816e04be64c434386743b84b8b/game/constants.asm#L126),
[source game loop](https://github.com/sgadrat/super-tilt-bro/blob/b132fd25add46f816e04be64c434386743b84b8b/game/logic/game_states/game/game_logic.asm#L35-L67),
[source license](../third_party/super-tilt-bro-LICENSE.txt).

The 65,536-byte source build and the build using previously qualified
components both produced SHA-256 `782eafbf41f9c883a834f017b668775d02f24fc9a4ff71c8ca70d6ddad8b9d12`.
BootHush `c610ec966f39a30ff972e690bd6fb15c1735ab71`, executable SHA-256
`543767ae09f39d330803c05bd34311b3b3f485e53f00ec814c54c82d9c8a329f`, passed
11 combat scenarios covering both players, misses, jabs, held keys, recovery
jumps and a simultaneous trade. Including the stationary comparison, 19 runs
checked 564 full framebuffers with guest state and delivered key events.
Both players' physics and attack clocks held throughout hitstop, including
when jump and attack keys arrived mid-pause. The defender regained control
on VBL 86 in each mirrored single hit.

The existing aerial suite also passed on this ROM, covering 39 jump and
fast-fall scenarios and four defect controls. The hitstop countdown check
rejected both the previous side-throw ROM and a five-tick mutation.
The retained reports are `out/hitstop-20261122-b/report.json` and
`out/hitstop-jump-20261122-a/report.json`. Original hardware remains untested.
