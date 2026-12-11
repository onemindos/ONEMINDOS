<!-- SPDX-License-Identifier: Apache-2.0 -->
# Liberating SBC's using Debian

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=3Y_hqQZEkvY |
| Event and speaker | MiniDebConf 2021 (said by the host; "India" comes from the archive link). Speaker introduced as a free software and open hardware enthusiast from Hyderabad, working at the Free Software Movement of India; name heard as "Yuvraj" (UNCERTAIN) |
| Length | 20 minutes |
| Area | hw |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 1 — a beginner introduction to single-board computers and flashing a ready Debian image; nothing we do not already know |

## The answer first
A short beginner talk: what a single-board computer (SBC) is, why Debian suits it, and a live demo of copying a prebuilt pure-Debian image ("Debian in a box") to an SD card for an Olimex A20 Lime 2 board. It gives OneMind almost nothing technical. The one idea worth keeping is the speaker's preference for open-hardware-certified boards (Olimex), which is a possible future angle for our "own your box" story on arm. Our arm64 path (Raspberry Pi 5, Jetson) is far beyond what this talk covers.

## What the talk says
- [00:00] The host introduces the session at MiniDebConf 2021 and frames it around open hardware such as Olimex, whose schematics and board designs are public.
- [01:31] An SBC is a complete computer on one small board: processor, memory, HDMI, SATA, network, USB.
- [02:12] Uses named: experiments, student projects, home automation, robotics, embedded systems and home network storage (NAS).
- [03:07] Low power is the main argument: about 5 volts input, so in places with frequent power cuts a power bank can keep it running instead of a UPS.
- [03:59] Boards listed: Raspberry Pi, Odroid, BeagleBone Black, Olimex (OSHW certified, meaning certified open hardware), Asus Tinker Board, Libre Computer Renegade, Banana Pi.
- [04:28] Operating system options for arm: Debian installer images, debootstrap (a tool that builds a Debian system into a folder or disk), and "Debian in a box" by Jonas Smedegaard (name and site heard as box.redpill.dk, UNCERTAIN). Also mentioned: Armbian and Raspbian (he lists them among Debian-based images), FreedomBox, RISC OS, Lakka, Arch-based systems, OpenWrt for routers.
- [06:45] Why Debian: fully free software, customizable, many derivatives (Ubuntu, Kali), stable/unstable/backports choices, thousands of packages, active IRC community. These are opinions, not measured claims.
- [07:46] Screenshots of LXDE and Xfce desktops running on an Olimex board with an ARMv7 Cortex-A7 processor (32-bit arm).
- [08:13] Mobian: Debian for phones, supporting the PinePhone and Librem 5, with a GNOME-like phone interface.
- [09:35] Demo: download the Lime 2 "buster" image, wipe the SD card's partition table, decompress with gunzip, copy the image straight to the raw device. He says not to use dd or a GUI flasher, just copy (a plain copy to the device does the same thing as dd).
- [12:38] The board boots with U-Boot (the bootloader used on many arm boards, he compares it to GRUB), warns about missing firmware, and reaches a login. Kernel is Linux 4.19; the default password must be changed at first login.
- [14:03] Result is a minimal Debian with no extra software; you add a desktop such as i3 or KDE yourself.
- [16:30] In the Q&A gap he mentions preseeding (an answer file that automates the Debian installer: partitions, mirror, packages).
- [17:28] Olimex boards are hard to get in India but he encourages open hardware; he ends with FreedomBox, Mobian, Purism and de-Googling phones.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep building arm images ourselves from pinned snapshot packages rather than shipping a third-party prebuilt image | Not for us (the talk's approach) | Image build, arm64 boards | Prebuilt images like the one demoed are not reproducible or signed to our standard; we already build our own (our note) |
| Note OSHW-certified boards (Olimex and similar) as a possible future "fully open" box option | Watch | Hardware, leaf role | Fits the ownership story; the demo board is old 32-bit armhf, so check for current arm64 open-hardware boards first (our note) |
| Use preseeding only for the signed installer, if at all | Watch | Installer image | Debian-native automation; our installer may already cover this, not checked |
| Plan for missing firmware messages on arm boards | Take | Firmware, boards | The demo shows a pure-main image warning about missing firmware; we already allow non-free firmware where needed |
| Look at Mobian as a reference for Debian on phone-class arm hardware | Not for us | n/a | We do not target phones |

## Debian packages, tools and commands named
- debootstrap — builds a minimal Debian system into a directory — Debian tool, named in the talk
- Debian installer / preseed — automated install answers — named as Debian features
- U-Boot — bootloader for arm boards — named; the talk does not say it is a Debian package
- gunzip — decompress the image — standard tool
- lsblk — list block devices — standard tool
- Debian in a box — prebuilt Debian images for boards by Jonas Smedegaard (name UNCERTAIN) — the talk does not say whether it is part of the Debian archive
- Mobian — Debian for phones — a separate project built on Debian
- FreedomBox — Debian-based personal server — named only in passing
- Armbian, Raspbian — other arm distributions — the speaker presents them as Debian-based; not checked
- LXDE, Xfce, i3, KDE — desktops — named as installable
- OpenWrt — router operating system — not Debian
- Lakka, RISC OS, Manjaro — other systems listed for arm boards — not Debian
- Mumble — voice chat, named as a FreedomBox-style service — the talk does not say it is in Debian

## Open questions and things to verify
- Speaker's name was heard as "Yuvraj" and "Yoraj"; UNCERTAIN.
- The "Debian in a box" site name is UNCERTAIN (heard as box.redpill.dk / box.redbill.dk).
- The talk is from 2021 and uses Debian 10 buster with kernel 4.19; everything shown is long out of date.
- The advice "don't use dd, just copy" is technically the same result; not a real difference (our note).
- Whether Olimex or other open-hardware boards now have good arm64 support in Debian 13 is not covered; would need checking before any hardware decision.
- The talk does not say whether the demo image uses the Debian kernel and Debian's U-Boot build or vendor versions; this matters for security updates (our note).
- No mention of secure boot, disk encryption or update strategy for SBCs; for our Raspberry Pi 5 target these are the hard parts and need other sources.
- The power claim (runs from a power bank) is anecdotal; real draw depends on board and attached disks. Our field "leaf" box should be measured, not assumed.
- Mobian and Purism status in 2021 has likely changed since; not relevant to us unless we ever target handhelds.
- Why the score is 1: the talk is an enthusiast introduction aimed at students.
- Its only hands-on content is copying an image to an SD card.
- It names useful projects (debootstrap, preseed, FreedomBox) but explains none of them in depth.
- The Debian-native pieces we rely on (mmdebstrap, snapshot pinning, RAUC, signed boot) are not touched.

## One line from the talk
"So like you name it, Debian got it."
