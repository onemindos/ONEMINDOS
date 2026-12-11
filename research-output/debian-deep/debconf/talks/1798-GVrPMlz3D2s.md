<!-- SPDX-License-Identifier: Apache-2.0 -->
# Emdebian update

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=GVrPMlz3D2s |
| Event and speaker | DebConf8 (per the transcript header archive link, 2008). Speaker: Neil Williams, introduced by the session host. |
| Length | 52 min |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — good ideas on cross-building and slim images, but the tooling is from 2008 and Debian has moved on |

## The answer first
Emdebian was a project to shrink Debian for small devices by cross-building packages (compiling on a big PC for an ARM device) and by trimming dependencies. For OneMind it is background for our arm64 boards (Raspberry Pi 5, Jetson). Do not adopt the tools; the ideas about checking installability and keeping the final install step small are still sound.

## What the talk says
- [00:33] Emdebian aims to bring Debian to much smaller systems by making the code smaller, not by going back in time. It follows the Debian release of that day ("Lenny") and cross-builds those packages.
- [03:23] Size is cut by turning off optional library features, dropping Perl, dropping the "essential" package list, removing a lot of documentation. A full small-screen desktop fits in about 75 MB and a basic system in about 24 MB; the goal of 64 MB needs stripping glibc's gconv and time zone data (21:36). Compare Debian on the same board at roughly 400 MB.
- [07:50] Cross-building means compiling for another CPU on a PC. Tools named: dpkg-cross puts the other CPU's libraries in the right place, apt-cross fetches them. Two home-made auto-builders exist: one builds the cross-compilers, one builds the target packages.
- [11:19] The root filesystem is built on the big PC, one stage beyond debootstrap's foreign mode. A special unpack (15:57) skips the packages' install scripts, which would run wrong-CPU programs. Only "dpkg --configure -a" runs on the device itself (16:36), just before first reboot. Running the scripts in a chroot was tried and gave bad results (19:37).
- [12:56] Every package set must pass edos-debcheck (a tool that proves packages can be installed together) before upload.
- [27:12] Lintian (Debian's package linter) problems are treated as fatal, including a check that an ARM package holds no x86 binaries.
- [16:48] Machine and variant settings choose the package list. BusyBox replaces the core utilities. Priorities are not enforced.
- [23:31] Debian packaging files often block cross-building even when the upstream code cross-builds fine. A long-running mass bug filing sends small patches to Debian.
- [33:38] Versus OpenEmbedded (another embedded build system): Emdebian keeps dpkg and apt, Debian security updates flow in (34:48), and you can mix in normal Debian packages (35:14).
- [18:23] Kernels are not provided, only pre-built user-space binaries; the live demo touchscreen failed (11:57).
- [35:47] A fake package made with equivs can satisfy a dependency (for example adduser, which needs Perl in Debian) when BusyBox supplies the function, so the package itself need not change.
- [25:53] The YAFFS flash file system skipped its checkpoint, adding 15 to 25 seconds to boot; with checkpointing the boot time halved (39:22).

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Run an installability check on every image package list before release (modern equivalent: apt dry-run or dose tools in CI) | Adapt (our note) | Image build gate | Same idea as the pre-upload debcheck rule |
| Treat "wrong CPU binary in an arm64 package" as a hard build failure | Adapt (our note) | Our own .deb packages, arm64 images | Cheap check that catches real mistakes |
| Use Emdebian tools, BusyBox base, dropping Perl | Not for us | none | Debian 13 supports multiarch cross-building natively; our images are not size-starved (our note: Emdebian itself was later abandoned; verify before citing) |

## Debian packages, tools and commands named
- debootstrap (foreign mode)
- dpkg-cross, apt-cross
- dpkg (dpkg --configure -a; the planned "variants/classes" idea, our note: this later became build profiles)
- equivs (fake packages for dependencies)
- edos-debcheck
- lintian
- debhelper (patches needed)
- busybox
- sbuild (named as a possible future base for the auto-builders)
- uclibc (alternative C library, not in Debian then)
- GPE desktop, Matchbox window manager
- emsetup, emsource, emrecent, embug, emchain (Emdebian helper tools; spellings UNCERTAIN)
- debian-installer (hoped-for final-stage use)
- YAFFS, JFFS2 (flash file systems)

## One line from the talk
"We don't put any barriers in the way. Essential is gone."
