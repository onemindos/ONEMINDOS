<!-- SPDX-License-Identifier: Apache-2.0 -->
# Debian installer and images team BoF

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=fbAKQ8fpL6g |
| Event and speaker | DebConf22 (archive file name). Led by Steve McIntyre, with images-team helpers in the room; audience questions throughout |
| Length | 46 min |
| Area | inst |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — good background on how Debian makes and tests install images; a few concrete ideas (isohybrid, openQA, first-boot state) |

## The answer first
This is a discussion session (a "BoF", birds of a feather) about the Debian installer (d-i) and the official images, held before Bookworm.
The team says d-i still works but is hard to develop: tiny special packages, a painful partitioner, an old GTK front end. They plan to replace parts slowly, maybe with Python and mmdebstrap.
Most useful for OneMind: their pain points match ours. Use a raw-writable (isohybrid-style) image, automate screen-level install tests with openQA, and handle "first boot" state properly (new SSH keys, new machine ID) in the system, not by hand.

## What the talk says
- [02:01] Is d-i still relevant? Yes. It has been around for nearly 20 years and is good enough for now. People who say they could do better usually disappear.
- [02:53] udebs (tiny cut-down packages made only for the installer) are a pain. The shell comes from BusyBox (one small program that acts as many commands), and few libraries are available. This was designed for machines with 32 MB of RAM; today the smallest target has about half a gigabyte.
- [04:40] Plan: hollow d-i out bit by bit, rewriting pieces in Python. debootstrap (the tool that builds a base Debian system) is old and slow; mmdebstrap is one option they might be tempted to try (nothing decided).
- [06:10] Top priority before Bookworm: fix the GTK graphical front end of debconf (Debian's question-asking system). It relies on an old GTK and an abandoned terminal widget (VTE), which burdens the GNOME and release teams.
- [07:24] partman (the installer's disk partitioner) is the biggest headache. Guided layouts guess a desktop, so VM sizes come out wrong. UEFI boot with software RAID (so the box survives a dead boot disk) cannot be set up sensibly. A partitioning library from another developer is being considered (name heard as "GrowLite"; UNCERTAIN).
- [10:23] Wanted: installer images with backports (newer kernel, firmware, graphics drivers from a later release), maybe monthly. openQA (automated VM tests that compare screenshots of each step) was suggested for testing them.
- [11:38] Firmware: work was done before Bullseye so d-i runs on new laptops, including audio for blind users. More changes were coming with a separate firmware session.
- [12:26] Images today: a netinst image (installer plus base system, about CD size), a full DVD set (about 17 DVDs for amd64), 16 GB USB and Blu-ray sizes. Bigger "everything" images will not be made; run a local mirror instead. Too many choices confuse users.
- [15:11] amd64, i386 and arm64 images are isohybrid: the same file works burned to a disc or copied raw to a USB stick, no special tool. On Windows they recommend Rufus.
- [17:24] He wants to stop making i386 install images for Bookworm. Keep i386 as a second architecture for old 32-bit programs, but people should not install it on new machines.
- [18:43] A tool to merge several Debian ISOs into one bigger image was written by the author of xorriso and was due to ship in Bookworm, probably in debian-cd.
- [19:15] No live images for Bookworm yet; volunteers needed. An audience member argues one live image with the Calamares installer and the default desktop is enough. Steve prefers shipping only desktops whose team signs off.
- [22:59] The DVD set is mainly for offline or air-gapped installs (no network at all). Blu-ray sizes ship only as jigdo (a recipe to rebuild the ISO from mirror files).
- [24:02] Other images: Raspberry Pi images (details below), Windows Subsystem for Linux images, Debian Edu. How to help derivatives is still an open question for them.
- [25:39] Testing: openQA automation, plus manual tests on release day in VMs and on old ThinkPads, speech-only install tests for accessibility, Wi-Fi tests, and a small hardware farm of known machines.
- [27:04] Questions: a new download page promoting live+Calamares and netinst; auto-finding a local mirror via Avahi (local network discovery) or apt-auto-proxy (UNCERTAIN name); dropping the Windows loader because Secure Boot breaks it; rebuilding d-i on normal glibc instead of uClibc (a small C library) so it becomes an ordinary Debian system with a limited package set.
- [39:04] The Raspberry Pi image maintainer builds fresh images daily, uploads them by rsync, and keeps them "non-official" because they include firmware. He wants to build on Debian hardware. At 41:43 he says the images do not support disk encryption; at 42:29 he suggests the same vmdb2-based tooling could make amd64 live images.
- [40:17] UEFI HTTP(S) boot (the firmware downloads the installer from a URL) works on some hardware and network cards, but Debian has done nothing yet to support it.
- [43:00] Missing piece: an OEM-style first-boot step for images you copy to a disk. Today you must strip SSH host keys and other unique state by hand so they are made fresh on first boot. systemd has first-boot support, but Debian packaging does not use it widely.
- [44:17] Live-image tooling: the Bullseye live images were built with old Python 2 scripts in a Buster VM; that software is no longer in the archive, which is why Bookworm has no live images. Replacement candidates are live-build or vmdb2; the speakers note there are about 15 image-building tools.
- [37:11] Tasksel (the installer's package-group picker) became unusable when about 150 "blends" were added to it; its old technology is hard to change, so a second, newer picker is wanted.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Make our signed installer image isohybrid-style so it can be written raw to USB or disc, and tell Windows users to use Rufus (our note) | Take | Installer image | Debian's proven "no special tool" approach cuts support pain |
| Keep stripping unique state at build time and regenerating on first boot (we already do this: the image removes SSH host keys and empties machine-id, and our own first-boot unit runs) | Take | Image build, first boot | Exactly the OEM-image gap the talk names |
| Use openQA (or a similar screenshot-driven test) for our installer and kiosk screens on top of the QEMU batteries (our note) | Adapt | Testing (T1-T5) | Catches visible regressions that boot tests miss |
| Plan for UEFI boot surviving a dead disk (ESP on two disks) ourselves; d-i cannot do it well (our note) | Watch | Boot, hub role on multi-disk boxes | The talk says partman cannot plumb GRUB EFI with RAID |
| Do not depend on d-i or partman; build images directly (mmdebstrap-style) (our note) | Take | Image build | The team itself called d-i hard to develop and was thinking of Python parts and mmdebstrap, though nothing was decided |
| Offer an offline install pack for air-gapped field boxes instead of a huge "everything" image (our note) | Adapt | Kits and offline packs | The team's advice: offline needs a mirror-like pack, not giant ISOs |
| Look at UEFI HTTP boot for fleet installs later (our note) | Watch | Installer | Some new hardware supports it; no Debian support then |

## Debian packages, tools and commands named
- debian-installer (d-i) — Debian's installer — in Debian
- udeb — cut-down installer-only package format — in Debian
- busybox — one small binary that acts as many shell tools — in Debian
- debootstrap — builds a minimal Debian system — in Debian
- mmdebstrap — faster debootstrap alternative — talked about as a candidate
- debconf / cdebconf-gtk — question system and its GTK front end (UNCERTAIN exact package name)
- VTE — terminal widget used by the graphical installer; called abandoned in its old form
- partman — installer partitioning tool — in Debian
- tasksel — picks groups of packages ("tasks") during install — in Debian
- debian-cd — scripts that build Debian CD/DVD images — in Debian
- xorriso — ISO image writing tool (its author was named) — in Debian
- jigdo — rebuilds ISOs from mirror files — used for large images
- live-build — makes live images — named as a likely tool
- vmdb2 — image builder; the Pi maintainer's tooling is described as adaptable to it (the transcript does not state outright that Pi images use it; UNCERTAIN)
- Calamares — graphical installer used on live images — maintainer said it was fine for Bookworm
- openQA — screenshot-based automated install testing
- Rufus — Windows tool to write images to USB (not Debian)
- avahi — local network service discovery
- apt-auto-proxy — finds a local proxy/mirror automatically (UNCERTAIN name; may be auto-apt-proxy)
- win32-loader — Windows program to start d-i; proposed for removal
- uClibc and glibc (libc6) — small and standard C libraries
- systemd first-boot support — named without detail

## Open questions and things to verify
- From 2022. Check whether Trixie's d-i now uses mmdebstrap, Python parts or glibc, and whether i386 install images were dropped (our note).
- Whether official live images with Calamares shipped for Bookworm and Trixie (our note).
- Whether Raspberry Pi images became official after the non-free firmware vote (our note).
- The partitioning library name ("GrowLite") and the proxy tool name are UNCERTAIN.
- Whether openQA is packaged in Debian 13; the talk does not say (our note).

## One line from the talk
"It's amazing it works at all" (said of partman).
