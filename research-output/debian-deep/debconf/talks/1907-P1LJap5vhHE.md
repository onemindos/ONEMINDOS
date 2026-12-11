<!-- SPDX-License-Identifier: Apache-2.0 -->
# Debian Live

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=P1LJap5vhHE |
| Event and speaker | DebConf7 (2007) per the archive path in the transcript header; two speakers who give only the first names Daniel and Marco |
| Length | 46 min |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — good background on how a read-only, squashfs-based Debian image boots and is built; the tools named are 2007 versions |

## The answer first
This is the founding talk of Debian Live, the project that builds bootable Debian images from plain Debian packages. It confirms our design (read-only root, unchanged Debian kernel, staged build from plain Debian packages) but gives no new method, and its tools have since been replaced.

## What the talk says
- [02:24] Existing live systems of the day were built outside Debian, mixed releases, stripped docs, and used their own kernels. The speakers want an official one with unchanged packages and the stock Debian kernel, so that a successful boot of the live image shows Debian supports that hardware.
- [07:00] Boot path explained: BIOS, bootloader, kernel, then an initramfs (a small throwaway root that finds the real root). A live system adds a step: it finds a read-only compressed image and puts a RAM-backed writable layer on top (a union file system, so the base stays untouched).
- [10:00] The boot-time package (live-initramfs, a fork of Casper from Ubuntu) can boot from squashfs, a plain directory, USB, disk or network, optionally encrypted, and can pick one of several images on one medium.
- [12:25] Persistence: three ideas. Write changes straight to a USB stick, save a snapshot only when you choose, or store only the difference on top of the base image.
- [15:45] Live-helper is the build tool, a set of about 65 shell scripts run in four stages: bootstrap, chroot (install packages), binary (make ISO, USB or netboot image), and optionally a matching source image. Local .deb files, package lists and hook scripts go in a config folder.
- [24:20] Their bootstrap tools depend on the live Debian archive: if unstable is broken on build day, the whole build fails, and users kept reporting that as a Live Helper bug. Some applications also expected specific paths in /proc and needed fixes to run in a live system [21:17]. (For us: a reason to build from pinned snapshots, our note.)
- [17:20] Shipping a source image next to the binary image is the easy way to meet GPL source obligations when you redistribute.
- [18:00] An auto-builder rebuilds KDE, GNOME and Xfce images on a schedule using cron scripts shipped as examples; a web form lets non-experts order a custom image by email.
- [22:00] Demo: a default build needs root, takes the standard-priority package set, ends at about 80 MB squashfs, and boots in QEMU. Bootloader choices: syslinux by default, GRUB by flag. A "toram" option copies the whole image into memory for speed [36:00].

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep our read-only root plus a small writable layer for state; check we document how the writable layer is reset on boot | Adapt | Image and A/B update design | Same idea as the union layer here; how it ties to RAUC and LUKS is our note |
| Ship a source bundle next to every image to meet GPL/AGPL duties | Take | SBOM and licence tracking | The talk shows this is cheap if done in the build, not afterwards |
| Look at live-build (today's successor, our note) only for the kiosk or rescue stick | Watch | Installer and rescue image | We already use mmdebstrap-style builds, so no switch is needed (our note) |
| Config-folder pattern: local debs, package lists, hooks | Adapt | Kits and our own .deb packages | Matches how we add our packages to the image (our note) |

## Debian packages, tools and commands named
- live-helper (now live-build, our note), live-initramfs (a Casper fork), cdebootstrap, debootstrap
- squashfs, unionfs, syslinux, GRUB, QEMU, debian-installer (live installer udeb), debian-cd
- webconverger (a kiosk system built on Debian Live by an attendee)

## One line from the talk
"Debian Live is not a distribution, it's just a framework."
