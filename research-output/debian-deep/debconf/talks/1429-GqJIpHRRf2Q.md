<!-- SPDX-License-Identifier: Apache-2.0 -->
# Embedded ARM development in Debian

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=GqJIpHRRf2Q |
| Event and speaker | Event: DebConf13 (from the archive link in the transcript header). Speaker: not stated in the talk (a discussion session led by one developer, with many voices from the room) |
| Length | 39 min |
| Area | hw |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 1 — About tiny microcontrollers (Cortex-M) that run no Linux; our boards run full Debian, so little applies |

## The answer first
This is a discussion about building programs for tiny chips (Cortex-M0 and M3) that cannot run Linux. Debian is only the build machine. OneMind boxes (x86, Pi 5, Jetson) run full Debian, so almost nothing here changes what we build. It is background on cross-compilers.

## What the talk says
- [00:40] The speaker builds small devices with Cortex-M3 and M0 chips. These have very little memory (up to 128 KB of flash) and run no operating system. Debian would only be the place where the code is built.
- [01:55] Their toolchain (compiler and linker set) came from a community script that builds upstream sources, installed under /opt because it is not a Debian package. It works on M3 but gives wrong code for M0. A newer Linaro toolchain works on both.
- [03:13] For the small C library they use a tiny public-domain one. It is easy to port but wasteful (its number printing uses a lot of stack). The usual alternative, newlib, is large; uClibc is too Linux-bound.
- [07:21] Main question: package the toolchain as a .deb, or reuse Debian's own GCC source as a build input, as the MinGW (Windows cross-compiler) packages do.
- [09:43] Is this "multiarch" (Debian's way to install libraries for several CPU types side by side)? The speaker and one Debian developer agreed it does not fit. Others in the room argued it would be more consistent, but at [19:28] the view was that multiarch gives little for bare metal, since there is no native side to share builds with.
- [16:36] A Debian cross-compiler aimed at Linux does not work well for bare metal. The helper library libgcc is tied to the C library and CPU mode, and one attempt produced ARM-mode code that the Cortex-M chip refuses.
- [28:19] Suggested plan: do not ask the GCC maintainer; build a new compiler setup (a GCC "spec file" plus a swapped-in libgcc) from the existing Debian GCC source. Where to install it was left open at the end: one developer advised a traditional cross-compiler path (an "arm-none" style directory), because the multiarch directories belong to real Debian architectures [37:13].
- [29:18] Idea raised: split libgcc out of the compiler build so the right one can be dropped in per target, instead of the large matrix of multilib options. Nobody had built it yet.
- [32:52] For debugging, the speaker uses ST-Link's own small tool on M3 and OpenOCD on M0. OpenOCD is flexible but its config files are hard to get right.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Ignore the bare-metal toolchain work | Not for us | Image build | Our targets run full Debian; no Cortex-M firmware is planned |
| Remember that Debian now ships a bare-metal ARM toolchain (our note) | Watch | Future hardware kits | If we ever add a sensor or radio dongle with its own firmware, use Debian's gcc-arm-none-eabi first (house rule) |
| Use OpenOCD only when a board needs debugging (our note) | Watch | Hardware lab | Could help if we debug Pi or Jetson boot with a JTAG probe; no automated board tests exist yet |

## Debian packages, tools and commands named
- gcc, binutils, gdb, libgcc, newlib, uClibc (C libraries and toolchain parts)
- Linaro Cortex-M toolchain; summon-arm-toolchain (script); crosstool-NG
- PDCLib (public domain C library); CMSIS (ARM's hardware abstraction library)
- gcc-avr, sdcc, MinGW (comparison cross-compilers)
- OpenOCD, ST-Link tool (debug probes)
- multiarch, sysroot, multilib, GCC spec file, dpkg architectures
- UNCERTAIN: "Slind" (an old embedded Debian project); "Doko" is a Debian developer named in the room; his role is not stated in the talk

## One line from the talk
"It's a cross-build environment solely. There's no multi-arch stuff here."
