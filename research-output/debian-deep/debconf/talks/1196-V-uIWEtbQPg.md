<!-- SPDX-License-Identifier: Apache-2.0 -->
# The Many ARMed Monster of Reproducibility

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=V-uIWEtbQPg |
| Event and speaker | DebConf16 (from the archive link in the transcript header); speaker introduces himself as Vagrant Cascadian (spelling UNCERTAIN in captions), U-Boot maintainer |
| Length | 21 min |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — a real, cheap ARM build farm that tests reproducible builds; proves our image idea but also shows how fragile boards are |

## The answer first
The speaker built a home farm of small ARM boards to rebuild Debian packages and check that the results are bit-for-bit identical. It shows that "reproducible" must be tested on more than one machine type, and it warns that cheap boards crash often. OneMind wants reproducible images, so the idea of an independent rebuild check is useful. The hardware advice is dated.

## What the talk says
- [00:13] Reproducible builds means the same source and the same toolchain give identical binaries. In practice they often do not, so the project hunts for causes of difference.
- [01:13] The speaker noticed U-Boot (the small boot loader on ARM boards) was marked reproducible, which seemed wrong, since the boot banner shows a build time with seconds. This pushed him to test on ARM.
- [02:40] He started with four boards in August, then grew to about 200 source packages a day. At that pace the full unstable archive (over 20,000 packages) would take over 100 days, so he added boards using Debian funds and donations.
- [05:40] By the end it reached roughly 1,400 to 1,600 builds a day (about 2,000 on a best day), enough to build unstable, testing and experimental in about a month and a half. The whole network drew under 180 watts.
- [08:00] Traffic was large: about 100 GB of source downloaded daily, over half a terabyte uploaded in June (each package is built twice and compared), and about five terabytes served by a caching proxy.
- [09:05] He chose many board types on purpose to create variation. Most were i.MX6 boards. Several vendor boards were unusable because they lack mainline kernel and U-Boot support, or need non-free blobs (Raspberry Pi and Odroid were named as bad on that point).
- [09:56] As a side effect he enabled Linux, U-Boot and Debian Installer support for a number of boards, some of them not yet on the market.
- [13:11] Future idea: build the architecture-independent packages on two architectures (ARM and amd64) and compare.
- [18:00] Reliability: with 21 boards, about one or two unexplained reboots a day, from kernel panics, USB dying with the root disk on USB, and unknown causes. Remote power switches that ping and reset boards were needed ([07:00]). The best-performing board (Odroid XU4) was also the one that rebooted most; a more stable board scored a little lower.
- [19:45] In Q&A he said sharing the boards for U-Boot testing in LAVA (a board-test framework) was possible, with scheduled downtime.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Rebuild each release image a second time on a different machine and compare checksums | Adapt | Image build, CI | Same idea as the talk, which builds twice and compares on varied hardware (our note: proves our "reproducible" claim) |
| Prefer boards with mainline kernel and U-Boot support | Take | Pi 5 and Jetson support | The talk shows vendor kernels make boards unusable |
| Keep a cache proxy for package downloads in CI | Adapt | CI runners | Cut bandwidth: the proxy served far more data than was fetched (our note: applies to our runners) |
| Use remote power control for any lab boards | Watch | Hardware lab | Boards crash daily without it (our note: needed for future real-board tests) |

## Debian packages, tools and commands named
- u-boot (Debian U-Boot packages), debian-installer
- reproducible builds infrastructure (reproducible-builds.org)
- an apt caching proxy (UNCERTAIN which one)
- LAVA (Linaro board validation framework)
- Boards: HummingBoard, BeagleBoard X15, Odroid XU4, Cubox-i (UNCERTAIN, captions say "QBox"), Raspberry Pi 2, Firefly, Orange Pi Plus 2

## One line from the talk
"The binaries, in a really ideal world, they should come out the same, identical."
