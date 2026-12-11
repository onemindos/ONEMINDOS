<!-- SPDX-License-Identifier: Apache-2.0 -->
# Debian padrão para dispositivos embarcados (Stock Debian on embedded devices)

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=FL1cnSOu4H0 |
| Event and speaker | MiniDebConf Belo Horizonte 2024 (from the archive link in the transcript header). Speaker introduces himself as Iago, a kernel engineer at Toradex (surname not stated in the talk). |
| Length | 46 minutes |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible). The talk is in Portuguese. |
| Worth for OneMind | 3 — a clear map of how ARM boards boot and why stock Debian often fails on them; lowered from 4 because the boards shown are NXP i.MX ones, none of our targets, and x86 is our main path. The lessons (mainline first, device tree, U-Boot) still carry over to Pi 5 and Jetson. |

## The answer first
Stock Debian installer images mostly do not run on ARM boards without work. The reasons are the boot chain, the hardware description (device tree), and kernel drivers that exist only in the chip vendor's kernel, not in the mainline kernel Debian uses. OneMind should check mainline support before choosing any board.

## What the talk says
- [02:48] The ARM boot chain: a closed boot ROM inside the chip starts the CPU, loads a small second stage (SPL) into tiny internal RAM, SPL sets up the main RAM, then loads U-Boot, which loads the kernel.
- [08:26] ARM has no way to discover its hardware, unlike x86 BIOS. The "device tree" file describes it to Linux. A wrong one can make Linux misjudge the CPU count. "Overlays" let you patch part of it.
- [12:10] Debian's kernel is a copy of the mainline kernel with a few patches, so a board must be supported in mainline to work in Debian.
- [16:25] On a 32-bit board he booted the Debian installer over the network (TFTP) using a U-Boot script Debian provides. Debian 12 hung on that board, Debian 11 worked, even with a device tree for a sister board.
- [22:54] On the 64-bit board, Debian expects UEFI. U-Boot can offer UEFI if built with the right options. The Debian ARM64 image ships no device trees; it takes the one U-Boot already holds.
- [26:10] Debian 12 installed fine on the 64-bit board but failed to boot, because chip vendors ship drivers in their own kernel for years before mainline accepts them. Mainline review is slow, with a release every three to four months.
- [29:10] A teammate sent a PCIe fix to the Debian kernel and it was accepted. Booting was still not fixed at the time of the talk.
- [29:48] You cannot run the stock Debian installer directly on a Raspberry Pi; people end up with a modified Debian such as Raspberry Pi OS. [30:11] Another route is building the whole image on a PC with debootstrap and copying it to the board; he did not try it and expects the same kernel problem. [31:32] Armbian swaps in the vendor kernel. A boot-by-hand demo with a Debian kernel and initrd from U-Boot is shown at [31:58].
- [38:39] Debian does not support device-tree overlays, so that support may need adding for embedded boards. Other open problems: proprietary drivers and firmware, and some crashes still not investigated.
- [31:00] The Debian kernel accepts only mainline code, so a board whose kernel exists only from a vendor (his RISC-V example) can never run stock Debian.
- [40:14] Q&A: upstreaming gives long-term kernel support, and vendors vary in how much they help. Vendor kernels are open (GPLv2) but drift too far from mainline to merge easily.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Before adding a board, check that its SoC is in the mainline kernel Debian ships | Take | arm64 boards (Raspberry Pi 5, Jetson) | If it is not, stock Debian will not boot it; this decides scope. |
| Build ARM images with mmdebstrap and write them to the board, not run the installer on it | Adapt | Image build | The speaker names building an image on a PC (debootstrap) but did not try it; that it fits our read-only image approach is our note. |
| Plan for UEFI-capable U-Boot or a board-specific boot path in the RAUC A/B layout | Watch | Boot and update (GRUB, RAUC) | Our x86 flow uses GRUB and UEFI; ARM may need U-Boot (our note). |
| Keep vendor-kernel variants out of the "Debian native first" core | Adapt | Hardware support, Jetson | Vendor kernels break the rule; isolate them as an optional kit (our note). |

## Debian packages, tools and commands named
- Debian Installer, Debian kernel (linux source in Debian's Salsa), debootstrap (named as the alternative; mmdebstrap is our note)
- U-Boot, SPL, device tree and overlays, UEFI, TFTP, tftpboot script from Debian's installer files
- Linux kernel build: make defconfig, make menuconfig; initrd, vmlinuz, bootz
- Armbian, Raspberry Pi OS, Torizon (the speaker's company distribution), NXP UUU flashing tool

## One line from the talk
"Eles não têm um modo de detectar o hardware." (They have no way to detect the hardware.)
