<!-- SPDX-License-Identifier: Apache-2.0 -->
# Debian-CD

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=1uPi5YJXz6k |
| Event and speaker | DebConf12 (from the archive link in the transcript header); speaker Steve McIntyre, named in the introduction |
| Length | 37 min |
| Area | inst |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 1 — a 2012 discussion of CD sizes and image sets; only a few ideas (UEFI testing, xz, hybrid images) still matter |

## The answer first
This is an open discussion about how Debian builds its install discs: which sizes to keep, which to drop, and how to boot on UEFI machines. It is old (the Wheezy era) and about physical discs. It gives OneMind little, apart from a reminder to test UEFI boot on many real machines.

## What the talk says
- [00:23] Debian-CD is the large Perl and shell tool that builds the official install images. The speaker wants the room to join in, not just listen.
- [01:00] CD-sized images no longer fit a usable desktop. The speaker asks if anyone really needs a single first CD, and finds that nobody can measure it. Debian has almost no download statistics.
- [06:43] Since the Squeeze release, installer and live images are "hybrid": the same file can be written to a CD or copied straight to a USB stick (on PC hardware).
- [07:33] The first DVD image is deliberately capped at 4 GB so it fits a 4 GB USB stick. Ideas floated: a 1 GB or 2 GB first image instead of CD size.
- [16:56] A user asks for a small image that gets a dead machine on the network with SSH, and nothing more. The speaker notes the tiny "business card" images break most often, because they must match the archive exactly, and proposes dropping them.
- [19:16] The Wheezy build for AMD64 had 73 CD images and about 11 DVDs. For the other architectures Debian already ships only the first three CD ISOs and the first DVD ISO, with the rest through jigdo (a tool that rebuilds an ISO from the mirrors). For Wheezy the speaker considers a reduced set for the main architectures too; a listener asked that source DVD ISOs stay, and he agreed.
- [23:20] Using xz instead of gzip for packages would save roughly 20 percent. Compressing is very slow, unpacking is fast and light. Worry: some tools outside Debian cannot read xz yet.
- [26:51] UEFI boot must work before Wheezy ships. Real-hardware testing is needed because every firmware has quirks. Emulators help but do not replace it. A single disc that boots both BIOS and UEFI needs extra tricks; a listener said Fedora has done it and Debian should look at that work.
- [22:38] Release day was input/output bound, about half a terabyte of images. A big fast sponsored build machine cut the build from roughly 24 hours to 6 or 7.
- [33:03] Regular Debian Live images are planned alongside the install images, first as weekly builds, later for point releases.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Test the installer image on several real UEFI brands, not only QEMU | Adapt | Signed installer image, QEMU boot batteries T1-T5, hardware lab | The talk says emulation is not enough because firmware quirks differ per vendor |
| Write the installer as one hybrid image that works from a USB stick | Take | Signed installer image | Matches the talk's point that USB is the common medium; we likely already do this (our note) |
| Keep an offline, self-contained install path with no network needed | Watch | Recovery kit, offline packs | The "boot with no network" request is the same need as field boxes |
| Disc-size and jigdo debates | Not for us | none | We ship one image, not a disc set |

## Debian packages, tools and commands named
- debian-cd (the image build tool)
- debian-installer (called "DI" in the talk)
- jigdo
- popcon (the opt-in usage survey)
- xz-utils, gzip, bzip2
- debootstrap (heard as "bootstrap")
- Debian Live (live-build, UNCERTAIN)

## One line from the talk
"Download statistics are possibly the biggest thing we're missing in Debian."
