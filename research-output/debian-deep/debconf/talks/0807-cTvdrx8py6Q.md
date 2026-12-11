<!-- SPDX-License-Identifier: Apache-2.0 -->
# Cat-Herding Development Boards

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=cTvdrx8py6Q |
| Event and speaker | DebConf19 in Brazil (2019), per the archive link and the speaker's own remark; speaker introduced as Vagrant Cascadian |
| Length | 20 |
| Area | hw |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — practical view of how Debian supports ARM boards; confirms our "use Debian's generic kernel" path, little new to build |

## The answer first
The Debian maintainer of U-Boot explains what it takes to make an ARM board work in stock Debian: boot loader, generic kernel, flash-kernel, installer, and on arm64 Trusted Firmware-A.
For OneMind the main lesson is to stay on Debian's single generic, modular kernel for arm64 boards instead of vendor kernels, and to report missing module or config options upstream.
It also warns that testing many boards needs many people; we have no real-board tests yet, so we should keep our board list short and give each board a named tester.

## What the talk says
- [00:20] The speaker says this is his first DebConf in Brazil since 2004 (the Porto Alegre one, about 15 years earlier); he came to a DebConf in Brazil in 2004 and later became a Debian developer. A "development board" here mostly means a bare ARM computer board.
- [02:00] He took over Debian's U-Boot package (U-Boot: the boot loader most ARM boards use) in late 2013 after offering help in a bug report. Support grew from 18 to 89 boards.
- [03:10] U-Boot releases every two to three months, so one person cannot test every board. About 40 people are said to help test boards, though he does much of the testing himself; a status page records which board was tested with which version, plus notes.
- [04:02] He follows upstream through IRC and the patchwork web tool (a searchable patch tracker) instead of the flooding mailing lists, then pulls relevant patches into the package.
- [04:52] He runs a farm of about 20 boards rebuilding Debian constantly for reproducible builds (checking that the same source always produces identical binaries).
- [05:13] For the kernel he tracks mainline and stable Linux and merges them into Debian packaging. Debian aims for a few universal kernels that boot many boards.
- [06:17] Board developers usually build everything into one board-specific kernel. Making a modular kernel work means hunting down config values, and some drivers only break when built as modules. He works with upstream people to fix these.
- [07:12] flash-kernel (a Debian tool that writes boot scripts and copies device-tree files into /boot) is usually needed for a board. He recommends using it but dislikes its design and dreams of copying all device trees so one image boots many boards.
- [08:08] Once boot loader, kernel and flash-kernel support are upstream, adding a board to the Debian installer is often a one-line patch copied from a similar board.
- [09:21] Pain point: installer kernel-module udebs (small installer packages) are split very finely. Hidden dependencies, such as USB needing a voltage-regulator module, are not expressed by the kernel, and duplicate modules across udebs break the build.
- [10:43] Typical test: take the installer SD card image, join the firmware part and the partition image, write U-Boot to it for new boards, and boot. His workaround for missing modules: append all kernel modules to the initrd as an extra cpio archive.
- [12:04] He uses an arm64 Pinebook as his main laptop. arm64 boards need ARM Trusted Firmware (now Trusted Firmware-A), an early pre-boot layer that sets up RAM, virtualisation and similar. He maintains it in Debian; one package now serves several boards.
- [13:50] Most work is: build, hit a problem, ask on the right IRC channel (sunxi for Allwinner, Rockchip, Amlogic) and Debian ARM lists.
- [14:46] Kernel build hacks: turn off the RT (real-time) featureset to avoid building the kernel twice, turn off signing because he lacks the keys, and cross-build on x86 because it is much faster.
- [16:16] Q&A: an audience member explains TF-A is for Cortex-A and TF-M for Cortex-M. A Xen project member asks how to put ARM boards in a data centre for bare-metal CI; the answer is "sadly, not much"; server-grade arm64 hardware came up as a partial help, but dev boards stay annoying. A closing joke: cats like to sleep on warm boards.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Stay on Debian's generic arm64 kernel, not vendor kernels, where the board allows | Take | Kernel, arm64 boards | The talk's whole method is one universal modular kernel; it matches our Debian-native-first rule |
| Keep using Debian's raspi-firmware layout for the Raspberry Pi 5 boot slots | Take (we already do this) | Boot on Pi 5, RAUC slots | Our Pi 5 board code mirrors what raspi-firmware's kernel hook copies (our note) |
| For our real-time variant, use Debian's signed RT kernel package rather than rebuilding with the RT featureset | Take (we already do this on x86) | Real-time kernel variant | The talk shows rebuilding the RT featureset and handling signing keys is a burden; our boards file already lists Debian's linux-image-rt-amd64 (our note) |
| Keep a per-board "tested with version X" status table with a named tester | Adapt | Hardware lab / release process | The talk's status page is a cheap stand-in for automated board tests, which we lack |
| Check flash-kernel and Trusted Firmware-A packages before writing board glue for any new arm64 board | Watch | Board support, Jetson or other arm64 | Debian may already ship the boot pieces (our note: verify for each board) |
| Cross-build our own kernel or .deb packages on x86 runners when arm64 builds are slow | Adapt | CI | The speaker cross-builds because x86 is much faster |

## Debian packages, tools and commands named
- u-boot — ARM boot loader; Debian package the speaker maintains, about 89 boards — in Debian
- linux (Debian kernel packaging) — universal modular kernels, with an RT featureset — in Debian
- flash-kernel — writes boot scripts and copies device-tree files to /boot — in Debian
- debian-installer — installer with SD card images and kernel-module udebs — in Debian
- arm-trusted-firmware (Trusted Firmware-A) — arm64 pre-boot firmware — in Debian, maintained by the speaker
- cpio, initrd — archive format and early boot filesystem used in his module workaround
- patchwork — web patch tracker used by U-Boot and kernel upstreams — not a Debian package claim
- lintian — Debian package checker, mentioned in passing — in Debian
- Xen — hypervisor, mentioned by an audience member

## Open questions and things to verify
- The exact cross-build command line was on a slide and is not in the transcript.
- The talk is from 2019; board counts and the flash-kernel design may have changed. (our note) Check current flash-kernel and arm-trusted-firmware status in Debian 13.
- (our note) Does Debian 13 ship a suitable generic kernel for the Jetson boards, or do they still need vendor kernels? Not covered in the talk.
- The upstream U-Boot helper's name is garbled ("Maruk Vasut", likely Marek Vasut) — UNCERTAIN.
- IRC channel names (linux-sunxi, linux-rockchip, linux-amlogic) were reconstructed from garbled audio — UNCERTAIN.
- (our note) flash-kernel does not apply to boards that boot through UEFI and GRUB; it matters only for U-Boot-style boards.
- (our note) The talk does not cover Secure Boot or signed kernels on ARM boards; our owner-key Secure Boot plan is x86-first.
- The "one image boots many boards" idea for flash-kernel was a wish, not delivered work, at the time of the talk.
- The status page of tested boards is mentioned but not named; its current location is unknown.
- The speaker's farm of about 20 boards is for reproducible builds; whether it still runs is not stated.
- The audience comment on TF-A versus TF-M is given as heard; the speaker did not expand on it.

## One line from the talk
"a small number of kernels that can boot a large number of boards"
