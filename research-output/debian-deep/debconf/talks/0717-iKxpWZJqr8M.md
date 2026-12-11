<!-- SPDX-License-Identifier: Apache-2.0 -->
# ¿Puedo usar limpiamente Debian en las Raspberry Pi? (Can I use Debian cleanly on the Raspberry Pi?)

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=iKxpWZJqr8M |
| Event and speaker | DebConf20, Spanish-language track (the host names "DevConf 20"); speaker addressed as "Gunnar" by the host |
| Length | 45 |
| Area | hw |
| Transcript source | local speech-to-text (errors in names and terms are possible). Talk is in Spanish; summarised here in English |
| Worth for OneMind | 3 — clear background on how plain Debian boots a Pi (raspi-firmware, image-specs, vmdb2) and why real-board tests matter; Pi 5 is not covered |

## The answer first
The talk explains how Debian, not Raspbian, runs on every Raspberry Pi model of 2020, using one non-free firmware package and ready-made SD-card images built with vmdb2.
For OneMind it confirms our Pi route: stock Debian plus the raspi-firmware package, no Raspberry Pi OS.
Most useful lesson: QEMU cannot prove a Pi image boots, because the firmware hand-off is where things break. We need a real Pi on an automated test rig.

## What the talk says
- [00:56] Plan: what a Raspberry Pi is, eight years of history, how to get and use the Debian images, rebuilding them with vmdb2, and next steps.
- [02:04] History: Pi 1 (2012, about 30 dollars), Pi Zero W (8 dollars, adds wireless). Aimed at schools; many people use them as small home servers. The exposed GPIO pins (programmable pins for LEDs, motors, cameras) changed how people learn electronics.
- [05:14] Families: Pi 0/1 use an ARMv6 chip (Debian armel, the slow 32-bit port); Pi 2 is ARMv7 (Debian armhf); Pi 3 and 4 are ARMv8, 64-bit (Debian arm64). Pi 4 has up to 8 GB RAM, USB-C power and two micro-HDMI ports.
- [09:29] Most people use Raspbian (renamed Raspberry Pi OS): a Debian derivative with its own desktop, some non-free software, and no real "stable" promise, so updates can change behaviour. The speaker wanted Debian's stability for production.
- [11:04] Raspbian builds 32-bit armhf in a way that also runs on ARMv6. Debian cannot, so on Pi 0/1 Debian must use armel, which is much slower.
- [12:13] Why not Debian earlier: in 2012 the mainline Linux kernel did not support the chip; Raspbian used a patched kernel. Those patches slowly reached mainline.
- [14:32] The real obstacle: the Pi starts on its graphics processor, which needs a closed binary blob to hand control to the main CPU. Booting with non-free software kept many Debian people away.
- [16:53] In 2016 Michael Stapelberg started Pi support and the raspi3-firmware package (non-free section). The speaker renamed it raspi-firmware once it covered all families. Firmware can boot Linux directly or chain to U-Boot (a common ARM boot loader); he avoids U-Boot to cut complexity.
- [18:41] image-specs (started by Stapelberg, adopted by the speaker in 2018) holds vmdb2 recipes for minimal images: flash an SD card and boot to a plain Debian, no installer needed.
- [20:14] Status: all models supported with that one non-free package, except the 8 GB Pi 4, which waits for kernel 5.8 in unstable because its memory layout changed (USB and keyboard do not work yet).
- [21:50] Images are at raspi.debian.net. Daily images for each family (built on his own computer, unsigned, about 300 MB compressed) track Debian stable. "Tested" images are checked by hand from time to time (boots, HDMI, USB keyboard, wireless) and GPG-signed.
- [26:10] vmdb2 by Lars Wirzenius replaces his older vmdebootstrap. It is driven by a simple YAML file and builds ARM images on x86 using emulation; he uses it to make custom images for work.
- [28:43] Help wanted: automated tests and CI (LAVA, a board-lab tool, was mentioned at [29:14] but not pursued), reproducible image builds (hard today, [29:29]), and fixing slips such as a bug that once broke images on every kernel update ([29:49]).
- [35:40] Q&A: the Pi 4 image is stable with the kernel and firmware pinned from unstable (backports did not have them yet); he calls this a dirty workaround.
- [37:26] One image for all three architectures is not possible; a mixed one would lose much speed. At [40:20] non-free is enabled by default so the firmware package can update.
- [38:08] The 8 GB Pi 4 needs the device tree to present a different memory map to the kernel; he lacks the skill to do it himself and waits for a newer kernel.
- [39:49] He has no CI and no test bench yet.
- [43:36] Q&A: QEMU's Pi machine models take the kernel directly, so they skip the firmware step that usually fails; only real hardware proves a boot.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Use Debian's raspi-firmware layout for /boot/firmware, not Raspberry Pi OS | Take | Hardware: Pi 5 board build | (our note) The repo's Pi 5 assembler already mirrors what raspi-firmware's kernel hook copies; the talk only covers up to Pi 4 |
| Build a real-board test rig (SD or USB switch, power relay, serial console), for example with LAVA (our note) | Adapt | Testing, hardware lab | The talk shows QEMU cannot catch firmware hand-off failures; we have no real-board tests yet |
| Ship only signed, tested Pi images; keep dailies clearly marked unsigned | Take | Release, TUF, installer | Mirrors the daily-vs-verified split; our TUF signing already fits |
| Look at vmdb2 recipes in image-specs as a reference for Pi partition layout (our note) | Watch | Image build | We use mmdebstrap-style builds; image-specs is useful to compare, not to switch to |
| State openly that the Pi image needs non-free firmware (the talk enables non-free by default; limiting it to the Pi image is our note) | Take | Licence tracking, DFSG | The talk treats one non-free package as the honest minimum |
| Avoid pinning kernel/firmware from unstable; prefer backports when a board needs newer bits (our note) | Adapt | Hardware support, snapshot pins | The speaker calls his unstable pin a dirty workaround |

## Debian packages, tools and commands named
- raspi-firmware (earlier raspi3-firmware) — closed boot firmware for the Pi — in Debian non-free per the talk.
- image-specs — vmdb2 recipes for Debian Pi images — hosted on Debian's Salsa per the talk.
- vmdb2 — YAML-driven disk image builder — talk says actively maintained; packaging not stated.
- vmdebootstrap — older image builder, superseded by vmdb2 — still used in Debian tools per the talk.
- U-Boot — ARM boot loader — mentioned as an option.
- QEMU — emulator with Pi 2/3 machine models — mentioned.
- LAVA — automated board-lab test system — suggested, not used.
- Jekyll — static site tool for raspi.debian.net — mentioned.
- GPG — signs the tested images.
- Debian ports named: armel, armhf, arm64.

## Open questions and things to verify
- The talk is from 2020 and stops at the Pi 4; the Pi 5 is not covered. Check current raspi-firmware and kernel support for Pi 5 in Debian 13 (our note).
- Whether raspi.debian.net images are now built reproducibly or with CI is not stated (our note: check before citing).
- Kernel 5.8 for the 8 GB Pi 4 was pending at the time; long since solved (our note).
- Names heard as "Michael Staplberg" and "Lars Virgenius" are read as Michael Stapelberg and Lars Wirzenius; other contributors' names are UNCERTAIN.
- The "Gina / OctoPi" SD-flash test rig comment from IRC is UNCERTAIN in names and details.
- Whether QEMU's newer Pi models still skip the firmware step is worth checking; for Pi 5 we assume real hardware is needed (our note).

## Plain words
- Firmware blob: closed code from the chip maker that runs before Linux.
- armel / armhf / arm64: three Debian builds for older to newer ARM chips.
- vmdb2 recipe: a short YAML file that says how to build a disk image.

## One line from the talk
Not quoted: the talk is in Spanish; see the summary above.
