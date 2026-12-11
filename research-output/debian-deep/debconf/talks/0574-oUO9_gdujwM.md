<!-- SPDX-License-Identifier: Apache-2.0 -->
# Debian on a Chromebook

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=oUO9_gdujwM |
| Event and speaker | MiniDebConf India 2021 (named in the archive link of the header). Speaker introduced by first name only, Kapil, a mathematics professor and former Debian developer |
| Length | 44 min |
| Area | hw |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a hands-on story of booting a plain Debian kernel on a locked-down arm laptop; useful as a warning list for our arm64 boards, not a recipe |

## The answer first
The speaker replaced ChromeOS with Debian on an old arm Chromebook. The hard parts were the vendor's signed boot format, a kernel without an initrd (the first-boot RAM disk), and a small disk and memory. OneMind gets a checklist of what goes wrong on locked arm hardware, but no tool we should adopt.

## What the talk says
- [01:30] A Chromebook is a laptop with a locked Linux. Good news: the source is public (except some firmware blobs) and there is a documented way to unlock it, called developer mode.
- [04:00] Developer mode wipes the internal storage and needs a key press on every boot. Before trying anything, make a recovery USB stick from the vendor's recovery image so you cannot lock yourself out.
- [08:30] The easy path is Crouton: Debian in a chroot (a separate folder tree run beside ChromeOS), made with debootstrap. Limits [12:15]: you cannot change the kernel, ChromeOS uses upstart not systemd [15:03], and its kernel lacks features for containers.
- [13:30] Reasons to go further: take full ownership of the machine, avoid the heavy browser, and keep going when vendor updates stop after about six years.
- [16:30] Boot chain: the vendor's "verified boot" uses U-Boot and a signed kernel image bundle (kernel, device tree, initrd, command line, signature). Google's tools for this are free software and packaged in Debian.
- [21:00] Disk layout: a special partition table (cgpt) with two small kernel partitions (A and B, so different kernels can be tested) and a root partition. Priority, tries and success flags pick which kernel boots [24:00] (our note: this resembles an A/B update scheme).
- [25:00] Debian's stock kernel did not boot: its initrd was too big for the small device. He built his own kernel from the Debian source with the running ChromeOS kernel's config, then turned on console and display drivers and turned off module signing and debug info.
- [29:30] Extras: copy firmware blobs from the machine (the touchscreen needs them [35:40]), install network software in the root first [30:37], and add a kernel option so Linux reads the backup partition table when installing to the internal disk. Linux 5.4 worked, 5.10 did not yet [32:04]. The screen rotation sensor did not work [35:48].
- [32:20] ChromeOS keeps one kernel per device; Debian will not keep an old kernel (4.19) alive for bullseye, so the speaker has to do the kernel work himself. He ran a plain mainline Debian kernel using the vendor's config [40:10].
- [38:40] Ready-made images for other distros exist for this board, but each arm image is tied to the device; only the kernel is device-specific, the rest of Debian is generic [39:09].

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Learn from the A/B kernel slots with tries and success flags | Watch | RAUC A/B updates on arm64 boards | Same idea we use; shows the vendor already did it at boot level (our note: RAUC supports U-Boot as well as GRUB) |
| Check early whether a board's kernel can boot without a big initrd and whether firmware blobs are needed | Take | Pi 5 and Jetson support, non-free firmware | These were two of the problems the speaker hit (initrd too big, touchscreen needing blobs) |
| Chromebook support | Not for us | Hardware list | (our note) Vendor signing, no Secure Boot with our own keys, and arm laptops are outside our box roles |

## Debian packages, tools and commands named
- crouton, debootstrap, u-boot-tools (mkimage)
- vboot-utils (futility, vbutil_kernel), cgpt
- fdisk and sfdisk, dd, linux source package, scripts/config, make oldconfig
- network-manager, sway (Wayland compositor)
- ChromeOS tools: sommelier, Crostini (Google's own Debian container)

## One line from the talk
"You may want to completely take ownership of your machine."
