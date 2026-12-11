<!-- SPDX-License-Identifier: Apache-2.0 -->
# Build tools for applying Debian to Embedded Systems

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=TRECi5JnVbA |
| Event and speaker | Kazuhiro (family name not clear in the transcript), Toshiba Corporation, Japan; his first Debian conference talk. The archive link points to DebConf18 (2018); the talk does not name the event. |
| Length | 48 |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — confirms our "Debian binaries, not a Yocto-style rebuild" choice and lists what industrial users need; the tools themselves are 2018-era |

## The answer first
Toshiba builds products on Debian for 10+ years each. The talk lists what such products need (many CPU types, small images, reproducible builds, long-term security fixes, licence data, easy install) and compares two ways: rebuild everything from Debian source with Yocto's BitBake (their tool "Deby"), or use Debian's own binary packages. For the joint project with the other two teams, the speaker says to base it on Debian binary and source packages and Debian's own toolchain, so that quality testing and long-term support come from Debian, while still using BitBake for one-command builds. That is close to what OneMind already does with mmdebstrap from a pinned snapshot. The one useful thing: keep our changes as a thin layer on top of Debian, and track Debian LTS and the Civil Infrastructure Platform for long support.

## What the talk says
- [00:22] Goal: share what embedded product makers need, introduce tools that build Debian-based images, and describe a joint project with other companies.

- [01:46] Product needs: customise for the product, manage many sources and binaries, give customers an SDK (kit for building apps), flexible installers or ready SD card images, testing, long maintenance, and licence compliance.

- [04:26] Hardware needs: x86, ARM and PowerPC, 32 and 64 bit, tuning for specific CPUs, new chips early, and custom drivers. They rely on at least 500 Debian source packages across products.

- [05:57] Some products need an image under 100 MB, so features must be switched off to cut size, and urgent upstream fixes must be applied without waiting for the distribution.

- [09:03] Reproducible builds (same input gives byte-identical output) matter because they must patch images released 10 years earlier. Bug and security fixes are needed for more than 10 years.

- [10:42] Why Debian: well maintained, clear release cycle, many architectures, frequent security updates, Debian LTS (long-term support team), and machine-readable licence files (DEP-5, the debian/copyright format). Weak points: no integration tool for final images, and packages are hard to strip and rebuild.

- [12:10] The Yocto Project (a build-everything-from-source system using BitBake recipes) is easy to customise and loved by chip vendors, but slow (around 30 minutes even for a tiny BusyBox system) and weak on long-term support.

- [14:17] Three Debian-plus-image tools exist: Deby (Toshiba), Isar (ilbers) and ELBE (Linutronix). Their teams met at an Embedded Linux Conference and started working together. (Names corrected from the captions.)

- [15:23] Deby cross-builds Debian source packages with BitBake through a "meta-debian" layer. One command builds kernel, bootloader, root filesystem, SDK and SD card image. A minimal ARM 32-bit image is about 2.4 MB kernel and 5 MB root filesystem (libc plus BusyBox).

- [21:14] Customisations: split big packages into smaller ones, change defaults to drop dependencies, switch features such as X11 on or off with one variable, choose BusyBox init or systemd, and use the Civil Infrastructure Platform (CIP) super-long-term kernel.

- [23:27] Layer model: shared core layers at the bottom, board layers (for example Raspberry Pi) above, then one layer per product, plus virtual environments for developers without real boards.

- [25:37] Downsides of Deby: every package is hand-maintained as a recipe, everything rebuilds from scratch even when unchanged, and Debian's own quality testing is done on Debian's binaries, not on their cross-built ones.

- [28:30] The joint project's direction: base on Debian binary and source packages and Debian's toolchain so QA and long support come from Debian; use BitBake for one-command builds; sbuild (Debian's official clean package builder) for package builds; image generation still to do.

- [32:50] For Deby going forward: still offer a tiny-footprint system, but focus on core packages such as BusyBox, libc and the bootloader, whose longer-term maintenance is being discussed in the Civil Infrastructure Platform.

- [34:02] Related Debian work: CIP and Toshiba fund Debian LTS and send security patches to the LTS team. Cross-building (no need for native ARM machines, faster than builds on a VM) matters to them; at [36:26] Toshiba says it sent about 70 cross-build patches to Debian.

- [39:21] The base ("bootstrap") tree is over 200 MB and can be trimmed to about 100 MB by removing caches, man pages and locales; still too big for very small hardware.

- [40:24] Debian installer wishes: full automatic install, flexible partitioning, easier customisation. A discussion session noted the installer keeps a separate small world (BusyBox and udeb packages) and asked if a smaller normal root could replace it.

- [44:21] Q&A: meta-debian can replace upstream recipes in an existing Yocto project via variables; most Toshiba products use this tooling; code is on GitHub.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep using Debian binary packages from a pinned snapshot, not a from-source rebuild | Take (we already do this) | Image build (mmdebstrap) | The joint project's stated basis: Debian binary and source packages plus Debian's toolchain, so QA and long support come from Debian |
| Track Debian LTS (and later ELTS) dates for trixie in our support promise (our note) | Take | Release policy, docs | Products need 10+ years of fixes; LTS is where Debian provides it |
| Look at the CIP long-term kernel for field boxes that must run many years (our note) | Watch | Kernel, real-time variant | CIP offers super-long-term kernels; check arm64 and RT support first |
| Generate licence data from DEP-5 debian/copyright files into our SBOM | Adapt | SBOM, licence tracking | The talk names DEP-5 as Debian's machine-readable licence source |
| Trim the image by dropping docs, man pages, locales and apt caches (dpkg path-exclude) (our note) | Adapt | Read-only root image | The talk shows ~200 MB to ~100 MB this way; smaller images make A/B updates cheaper |
| Do not adopt Yocto/BitBake or Deby | Not for us | Build system | Slow, hand-maintained recipes, loses Debian QA; conflicts with our Debian-native rule |
| Compare Isar and ELBE with our own build scripts once (our note) | Watch | Image build, boards | Both are Debian-native image builders still active; may save work for Pi and Jetson images |

## Debian packages, tools and commands named
- Deby / meta-debian — Toshiba's BitBake layer that cross-builds Debian sources — outside Debian, on GitHub
- Yocto Project, Poky, OpenEmbedded-Core, BitBake — source-based embedded build system — not Debian
- Isar — Debian-based image builder from ilbers (heard as "Easer") — talk does not say if in Debian
- ELBE — Debian-based image builder from Linutronix (heard as "Airbay") — talk does not say if in Debian
- sbuild — Debian's official package builder — in Debian
- debootstrap — makes a base Debian tree — in Debian (UNCERTAIN: the speaker only says "bootstrap tree")
- Debian LTS — long-term security support team
- DEP-5 — machine-readable debian/copyright format
- CIP (Civil Infrastructure Platform) kernel — super-long-term Linux kernel, not a Debian package
- BusyBox, libc, systemd — init and base pieces in the minimal image
- Debian installer, partman, udeb, debian-cd — installer pieces discussed

## Open questions and things to verify
- The talk is from 2018. Deby's status today, and whether the joint project became part of Isar or something else, is not stated. (verify)
- The joint project's name is never said in the transcript. UNCERTAIN.
- The speaker's family name is not clear in the captions.
- The 2.4 MB kernel and 5 MB root filesystem figures are for ARM 32-bit with default config, from the speaker's own test.
- Whether trixie's LTS window and CIP's kernel line fit our real-time and Jetson needs. (our note)
- Debian installer changes since 2018 (for example in partitioning) are not covered.

## One line from the talk
"Debian is a well-maintained binary distribution."
