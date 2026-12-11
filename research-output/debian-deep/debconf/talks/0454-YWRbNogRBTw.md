<!-- SPDX-License-Identifier: Apache-2.0 -->
# Lenovo Linux 2022

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=YWRbNogRBTw |
| Event and speaker | DebConf22 (from the archive link); speaker introduced as Mark Pearson, technical lead of Lenovo's Linux PC team |
| Length | 43 min |
| Area | hw |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — one real warning for our Secure Boot plan, plus useful background on laptop firmware, sleep and ARM boot |

## The answer first
A laptop vendor explains how it gets Linux running on new PCs and why it is slow. The part that matters to us is Secure Boot: new "Secured-core" PCs may ship with the Microsoft third-party signing key switched off, so a Linux installer stick may not boot until a BIOS setting is changed. Our owner-keys design needs a clear first-boot guide for this.

## What the talk says
- [03:00] Lenovo has 36+ Linux-supported platforms plus ThinkCentre desktops and a new ThinkEdge line that is "Linux first". Official Linux support is not given on the budget IdeaPad line [05:52]; its fix depends on product teams seeing buyer demand [06:42].
- [07:50] New hardware is hard: a fix must be found, accepted upstream, reach the Linux kernel tree, then reach distributions. Delays came from screen glitches, Wi-Fi chip swaps during shortages, Intel network and AMD sleep bugs, and NVIDIA driver power certification.
- [19:15] Secured-core PC (a Windows 11 hardware tier) turns off the Microsoft third-party UEFI certificate by default. That certificate is what signs "shim", the small first-stage loader most Linux distributions use under Secure Boot. Result: a Linux stick will not boot until you enable "allow third-party UEFI CA" in the BIOS. The talk says Lenovo is discussing this with Microsoft and gives no outcome.
- [24:40] A Debian UEFI team member points out that most people cannot even reach the BIOS on a modern Windows PC, and that the change came without warning to the shim maintainers.
- [29:20] The X13s ARM laptop (Qualcomm chip) is an unofficial proof of concept with Arm and Linaro, not a supported product: audio and Wi-Fi not working yet, boots from a modified Debian installer, uses device tree instead of ACPI, firmware not yet in linux-firmware.
- [35:20] The speaker (not a Debian developer or maintainer) updates the Debian audio firmware package needed by Intel platforms from Tiger Lake on, and his team sends kernel patches [35:47]. Lenovo ships firmware through LVFS (the Linux Vendor Firmware Service used by fwupd): 15 million downloads, 500+ devices [36:51]; battery, camera, Thunderbolt and dock firmware are there.
- [39:40] Sleep: laptops are dropping S3 (classic suspend) for S0ix (modern idle sleep), which is hard to debug. Intel has been S0ix-only since Tiger Lake and AMD only from this year; an Intel S0ix test tool helps [42:02].
- [13:07] Lenovo certifies its laptops with Ubuntu, and some with Red Hat and Fedora; Debian is not certified. Its support staff may insist on the Ubuntu preload [27:29].
- [28:09] A common support problem: an old kernel on brand-new hardware lacks the driver. Fixes travel from the maintainer to the upstream kernel tree to distributions [09:00], so a stable distribution kernel can lag new PCs.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Write a first-boot guide: if the installer does not boot, enable the third-party UEFI CA in the BIOS (the fix the talk gives) | Take | Signed installer, owner-key Secure Boot, recovery kit | Newer PCs may refuse shim-signed media by default. Our note: enrolling our own key also needs BIOS access, which many people cannot reach on a modern Windows PC [24:43] |
| Ship and test fwupd so BIOS and device firmware update through LVFS | Adapt | Hardware support, old x86 PCs | LVFS is the vendor's own firmware channel; older Lenovo models may not be on it (our note) |
| Add an S0ix/suspend check to hardware lab notes for laptops and mini PCs | Watch | Hardware lab, kiosk mode | Sleep bugs hit new Intel and AMD machines (our note: relevant if kiosk mode must sleep and wake) |
| ARM laptops: ignore for now | Not for us | arm64 boards | Device tree, missing firmware (from the talk); our targets are Pi 5 and Jetson (our note) |

## Debian packages, tools and commands named
- shim, Secure Boot, UEFI, TPM (PCR 7)
- fwupd, LVFS
- linux-firmware, Debian installer
- sof-firmware (UNCERTAIN: the talk only says "audio" firmware for Intel Tiger Lake onward)
- Linux kernel platform profiles, device tree vs ACPI

## One line from the talk
"We don't release if we've got issues."
