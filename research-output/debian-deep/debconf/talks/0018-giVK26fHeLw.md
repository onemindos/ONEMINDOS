<!-- SPDX-License-Identifier: Apache-2.0 -->
# How Embedded C/C++ Toolchains Work

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=giVK26fHeLw |
| Event and speaker | DebConf25, last day (named by the session chair); speaker introduced as Keith Packard |
| Length | 39 min |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 1 — about compilers for tiny chips with no Linux; our boxes all run Linux, so it is background only |

## The answer first
The talk is a maintainer's open questions about the eight "bare metal" compiler toolchains in Debian (ARM, AVR, RISC-V and others). It is about programs that run on small chips with no operating system. OneMind builds Linux images, so we need none of it today. It would only matter if we ever ship firmware for a small microcontroller.

## What the talk says
- [00:41] An "embedded toolchain" is a compiler plus a C library for systems without a Linux interface. That includes real-time systems such as FreeRTOS and Zephyr, and bare chips such as Arduino.
- [01:44] A "freestanding" build means the compiler assumes no C library. The speaker warns against using that flag when a full C library exists, because GCC and Clang then skip many checks and speed-ups. All of Debian's embedded toolchains are "hosted" (they ship a C library) [03:25].
- [05:04] Debian has about eight such toolchains, and each is packaged differently. Examples: ARM (built from ARM's own sources, about 30 library variants called multilibs), AVR (recently updated to GCC 14.2), H8/300, MSP430 (aging out of the unstable branch), OpenRISC, RISC-V, SuperH and Xtensa (ESP8266).
- [05:48] Two small C libraries are in play: newlib (the default, about 2,000 installs on the popularity contest) and picolibc (about 200 installs). The speaker prefers picolibc and plans to make it the ARM default [35:41].
- [19:20] The naming scheme for toolchains ("triplets" like arm-none-eabi) no longer follows its own rules. The group leaned toward matching the chip vendor's upstream names so Debian packages drop in as replacements [22:14].
- [23:50] GRUB and U-Boot, which Debian ships, carry their own private copies of C library parts. The speaker thinks they should stop doing that.
- [29:07] Building a toolchain is a two-pass job because the C++ library needs the C library. The speaker suggests packaging crosstool-NG or a shared build recipe so each toolchain does not need its own copy of the rules [31:26].
- [26:14] Vendors carry private GCC patches mostly because getting changes accepted upstream is slow and uneven, not out of ill will [28:50].
- [13:08] Packaging lesson: the RISC-V toolchain package copies the GCC source because Debian's GCC 14.2 source package sat out of testing for about six months, which dragged dependent packages out too. Rebuilding on Debian's GCC source package also meant rewriting rules files at each major GCC version [37:02].
- [33:34] His proposed standard toolchain: binutils, GCC, picolibc and libstdc++, with multilib builds for both size and speed (today Debian's are all size-optimised) [32:59].

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep using Debian's own cross-compilers only if we ever add microcontroller firmware | Watch | Hardware: leaf devices, ESP-type boards (our note) | Nothing in our current plan needs a bare-metal toolchain |
| Note that GRUB and U-Boot are the "embedded" parts of our boot chain and come from Debian unchanged | Not for us | Boot chain (GRUB, Secure Boot) | We take Debian's builds; no action from this talk (our note) |

## Debian packages, tools and commands named
- arm-none-eabi toolchain, AVR toolchain, avr-libc, binutils (exact Debian package names are not stated in the talk)
- newlib, picolibc, libstdc++ (embedded builds), libgcc
- crosstool-NG, Clang, compiler-rt, libc++
- GRUB, U-Boot, Zephyr, FreeRTOS
- popularity-contest (popcon)
- GCC flag -ffreestanding

## One line from the talk
"Don't lie to the C compiler."
