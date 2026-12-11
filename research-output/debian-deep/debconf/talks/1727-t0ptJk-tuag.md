<!-- SPDX-License-Identifier: Apache-2.0 -->
# Debian CD - what next?

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=t0ptJk-tuag |
| Event and speaker | Not stated in the talk (the archive link in the transcript header points to DebConf9, 2009). The host maintains the Debian CD software; no name is given. |
| Length | 54 minutes |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 1 — a 2009 discussion about CD and DVD sets; the only lasting lesson is how to size and lay out an image. |

## The answer first
This is an open discussion on how the official Debian CD and DVD images are built and what should change. Most of it is about disc sizes, Mac boot tricks and torrent servers, none of which we use. We ship one signed installer image, so only the size-checking idea and the "recommended packages" warning are worth keeping.

## What the talk says
- [00:38] The Debian CD team and its software make the official CDs and DVDs. Builds take very long because of the sheer amount of data moved and checksummed. Full sets are made but not all are shipped.
- [04:41] CD1 can no longer hold even a small desktop. The host says the main target must soon become DVDs. A participant says Ubuntu keeps CD images and uses a small tool to turn an ISO into a bootable USB stick.
- [09:19] "Business card" images (tiny net installers) are hardly used and break easily when the archive changes; the host asks whether to keep them and gets mixed answers. One participant installs all work machines from a net-install USB stick.
- [17:27] The CD builder ignores "recommended" packages when laying out discs, but apt installs them. The host says the only sensible fix is to treat them like hard dependencies, which will use more space and ruin any chance of a graphical desktop on CD1 ([20:59] and [36:48]).
- [29:52] How it fits packages: it builds a trial image, adds packages, re-measures, and undoes the last step when a disc overflows. The old method of fixed guess factors wasted whole weeks on point releases in the woody days. Exact sizes mean most discs are within a megabyte of full.
- [23:47] Late changes are the main risk: the CD tool is one of the last packages pushed before a release, and a derived project (simple-cdd) has to catch up in days.
- [26:19] The torrent tracker and seeders are described as unreliable. Torrents and zsync files are made for every build, and a Metalink wrapper was added for Windows downloaders.
- [39:10] jigdo (download a big image as small pieces from a mirror) is still valued; the host plans to port its generation code to a newer image tool.
- [43:40] HFS hybrid images for old Macs make PowerPC DVD builds about four times slower.
- [48:58] Firmware: the host would prefer a firmware section that the project agrees must fit on the first disc, but that has not happened. For now a small separate downloadable firmware bundle is used.
- [52:19] Compressing the .deb files with LZMA can be done selectively, but not across the board: it often saves little and needs care with memory use.
- [51:25] The two most common user problems are discs that look too small (bad download or a FAT32 file-size limit) and a 64-bit image booted on the wrong machine.

## What OneMind should do with it
| Action | Verdict | Part of our OS | Why |
|---|---|---|---|
| Check the final installer image size against a fixed limit in CI, and fail loudly | Adapt | Signed installer image | Exact measuring beat guessing in this talk. |
| Count recommended packages when sizing the image and its SBOM | Take | Image build and SBOM | The host expects recommends to increase disc size a lot. |
| Offer a checksum plus a torrent or zsync file for big downloads | Watch | Release publishing | (our note) Helps home users on slow links; low priority until first signed release. The talk found the tracker side unreliable. |
| Warn in our install guide about FAT32 and wrong-CPU images | Take | Signed installer image | The talk names these as the two most common user problems. (our note: write the guide text.) |
| Ignore HFS, Mac and multi-arch disc tricks | Not for us | Installer image | We target x86 PCs and arm64 boards. |

## Debian packages, tools and commands named
- debian-cd, debian-installer, tasksel, simple-cdd
- genisoimage, mkisofs (heard as "MacAizoFS", UNCERTAIN), cdrkit, libburn
- jigdo, zsync, BitTorrent, Metalink
- syslinux (gfxboot menus), El Torito boot images
- aptitude, apt (recommends handling), LZMA

## One line from the talk
"We're about to kill CD1." [36:48]
