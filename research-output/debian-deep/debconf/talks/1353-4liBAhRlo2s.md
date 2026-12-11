<!-- SPDX-License-Identifier: Apache-2.0 -->
# State of the ARM

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=4liBAhRlo2s |
| Event and speaker | DebConf14 (named in the archive link of the transcript header); speakers are several Arm-employed Debian people, names not clearly stated in the talk |
| Length | 42 min |
| Area | hw |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 1 — a 2014 status chat about old ARM ports; only the arm64 and device-tree points still echo for us |

## The answer first
This is a 2014 open discussion ("BoF") about Debian's ARM ports. Most of it is history and hardware donations. For OneMind it gives little beyond two ideas that still hold: arm64 is a first-class port, and device trees let one kernel serve many boards.

## What the talk says
- [01:00] Debian had two 32-bit ARM ports then: "armel" (old chips, soft float) and "armhf" (newer v7 chips with hardware floating point). A port is a full build of Debian for one CPU family.
- [03:30] Moving armel from the oldest chip level (v4T) up to v5 was being discussed. Few other distros go below v5. Reason to keep it: cheap NAS and plug devices.
- [05:40] The ARM multi-platform kernel plus device trees (DTB, a data file that describes the board) means one kernel can run many boards. No new platform was accepted without device tree support.
- [06:40] Build machines were mostly dev boards. Marvell donated eight quad-core Armada XP machines, each about five times faster than the old ones. They overheated until the team fitted bigger fans.
- [09:40] arm64 had entered the unstable archive two weeks earlier. Two ARM Juno dev boards built about half the archive in two weeks. Plan: ship it in the next release (Jessie).
- [16:20] Bootstrapping a new architecture is hard because of build loops, where package A needs B to build and B needs A. Documentation tools often cause these loops.
- [22:20] Arm offered its DS5 debugger and profiler free to Debian developers. It is proprietary and not packaged as a .deb. The profiler (Streamline) was shown on a BeagleBone Black.
- [31:17] Raspbian (a separate Raspberry Pi rebuild, v6 chip) stays outside Debian. The Raspbian side saw no reason to change, and the speakers did not want a fourth ARM port, since others already question three.
- [33:32] Newer C++ needs atomic helpers that are slow on v4/v5 (the kernel supplies them), so armel may become the first partial port. Left open as a list discussion.
- [39:26] One speaker was working to make a few armhf boards run out of the box with the Debian installer (flash-kernel, kernel modules enabled), and meant to try a Jetson TK1 (heard as "Jets and TK1", UNCERTAIN). Debian also had a bare-metal ARM cross toolchain in the archive.

## What OneMind should do with it
| Action | Verdict | Part of our OS | Why |
|---|---|---|---|
| Treat arm64 as a real Debian architecture and test the Pi 5 and Jetson images on it | Take | Hardware support, arm64 images | Debian has had arm64 as a main port since this talk; no extra work to justify it |
| Rely on mainline kernel plus device tree, not per-board kernels | Adapt | Kernel choice for Pi 5 and Jetson | One generic kernel is cheaper to patch; (our note) Pi 5 and Jetson still need vendor pieces |
| Ignore armel, armhf and Raspbian questions | Not for us | Hardware list | (our note) We target arm64 and x86 only |

## Debian packages, tools and commands named
- armel, armhf and arm64 (Debian port names)
- Debian installer, flash-kernel (board boot support, mentioned loosely)
- GCC, GDB, binutils, LLVM, Eclipse
- Arm DS5 and Streamline (proprietary, not packaged)
- A bare-metal ARM cross toolchain in the archive

## One line from the talk
"Bootstrapping is bloody hard and really tedious."
