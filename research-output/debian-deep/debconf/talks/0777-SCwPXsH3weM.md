<!-- SPDX-License-Identifier: Apache-2.0 -->
# Finding the bits and pieces for RISC-V in Debian

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=SCwPXsH3weM |
| Event and speaker | DebConf19 (2019), per the archive link in the transcript header. The transcript gives the first speaker as "Vegar Cascadian" (likely Vagrant Cascadian, who is named in talk 807; UNCERTAIN) and the second as Hector Oron. |
| Length | 24 |
| Area | hw |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 1 — a 2019 status report on the riscv64 port; RISC-V is not one of our hardware targets |

## The answer first
This is a short, informal status update on Debian's RISC-V port from 2019.
It explains how a new architecture gets into Debian: cross-build first, then emulated builds in QEMU, then real boards.
OneMind does not target RISC-V, so there is almost nothing to build from it today.
The one useful idea: emulators (QEMU) are good enough to build and test a whole architecture before you own the hardware. We already lean on that for our boot tests.

## What the talk says
- [00:10] Two Debian developers present. One maintains a reproducible-builds build farm and U-Boot; the other is on several Debian core teams and worked on the ARM ports. They say they planned the talk the day before.
- [01:39] A "port" is Debian rebuilt for one CPU architecture. As of Buster they count 10 official and 11 unofficial ports. riscv64 is described as one of the newer ports still in progress (not stated to be official).
- [02:33] History: RISC-V came out of UC Berkeley around 2014 as an open instruction set (the list of commands a CPU understands). An older open design, OpenRISC (OR1K), lost momentum once RISC-V arrived. lowRISC and the RISC-V Foundation pushed it forward.
- [04:50] A Debian developer (Manuel Montecelo, name UNCERTAIN in spelling) started cross-compiling for RISC-V around 2014. GNU toolchain support landed only around 2017, delayed partly by copyright assignment paperwork.
- [05:52] The port began as a cross-built bootstrap (building on one CPU type for another). Later it moved to native builds, first under QEMU emulation, then on real boards from SiFive. Native builds needed more of the stack ported (build tools like CMake and Doxygen).
- [07:04] In April 2017 the work-in-progress repository was opened to the public so others had a starting point.
- [07:22] Build infrastructure: about 21 emulated QEMU build machines sponsored by universities, then in April 2019 a switch to real silicon: 5 boards (3 from SiFive, 2 from a VPN provider). The QEMU machines stay as backup.
- [08:46] Status: about 12,000 packages built, roughly 88% of the archive, comparable to m68k and a bit more than Alpha. About 1,200 wait on toolchain fixes, mainly LLVM and Rust.
- [10:02] Default target is RV64G (they mention floating point; the exact wording is UNCERTAIN). A GNOME desktop already runs on RISC-V hardware.
- [10:47] Firmware: OpenSBI (a small pre-boot firmware layer for RISC-V) is packaged in Debian, plus RISC-V U-Boot targets including one for QEMU. coreboot and EFI work was said to be in progress.
- [11:45] The Debian kernel builds a RISC-V flavour; with Linux 5.3 they expected no Debian-specific RISC-V patches to be needed.
- [12:10] Debian installer support was being enabled. The old boot method (BBL, the kernel wrapped as a payload) was being replaced by U-Boot booting a normal kernel. A u-boot-menu udeb lets the installer write a boot menu so you can fall back to an older working kernel.
- [13:38] After Buster's release, pending RISC-V patches could flow again for Bullseye.
- [14:10] QEMU in Buster can already run RISC-V; there is a wiki page, a mailing list and an IRC channel.
- [15:49] Q&A: real hardware was scarce and expensive (the HiFive Unleashed at about $1,000, roughly Raspberry Pi speed, but with 8 GB RAM; SD card support weak, so network storage is advised). Microcontroller-class RISC-V was already in products such as hard drives. Packages on riscv64 are built with test suites on. A cheaper board (PolarFire SoC "Icicle") was expected.
- [20:36] Suggestion: try a RISC-V VM with QEMU and qemu-user-static plus a bootstrap tool, following the wiki.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep riscv64 out of our supported hardware list for now | Not for us | Hardware targets | Our targets are x86 and arm64; the talk shows riscv64 was still unofficial in 2019 (our note: it became official only recently, check before reconsidering) |
| Use QEMU emulation to test foreign architectures before boards arrive | Take (we already do this for boot batteries) | Testing (QEMU T1-T5) | The talk shows QEMU builds carried a whole port until real silicon came |
| Use qemu-user-static plus binfmt to build arm64 images on x86 runners | Adapt | Image build / CI | Same trick the speakers suggest for RISC-V; useful for our Raspberry Pi 5 and Jetson images (our note) |
| Look at u-boot-menu for arm64 boards that boot via U-Boot | Watch | Boot on arm64 boards | It writes a boot menu with older kernels as fallback; we use GRUB plus RAUC A/B on UEFI, so only relevant if a board lacks UEFI (our note) |
| Build with test suites enabled on every architecture we ship | Take | Our .deb packages / CI | The speakers stress riscv64 builds run tests; we should not skip tests on arm64 |

## Debian packages, tools and commands named
- opensbi — RISC-V pre-boot firmware — talk says it is in the Debian archive (the speaker maintains it)
- u-boot — boot loader for boards — in Debian, with RISC-V targets added
- u-boot-menu — generates a U-Boot boot menu; a udeb for the installer — talk says it was put together for the installer
- linux (Debian kernel) — builds a RISC-V flavour — in Debian
- debian-installer — RISC-V support being enabled — work in progress at the time
- qemu / qemu-user-static — emulator; user-mode static build for running foreign binaries — talk says QEMU in Buster supports RISC-V
- gcc / binutils (GNU toolchain) — RISC-V support from about 2017 — in Debian
- llvm, rustc — toolchains still blocking packages at the time
- coreboot, EFI implementations — mentioned as in progress for RISC-V, not stated as packaged
- BBL (Berkeley Boot Loader) — old RISC-V boot method — not stated as in Debian
- A bootstrap tool for building a root filesystem — the transcript says "plain to bootstrap", likely debootstrap or mmdebstrap (UNCERTAIN)

## Open questions and things to verify
- This is a 2019 snapshot. All numbers (88% of the archive, 5 boards, kernel 5.0 in the archive) are long out of date.
- (our note) riscv64 is reported to be an official release architecture in Debian 13 trixie; verify before any decision.
- The bootstrap tool name was misheard ("plain to bootstrap"); UNCERTAIN which tool they meant.
- "RV64G by default, no floating point" sounds wrong as heard (G includes floating point); UNCERTAIN.
- The second sponsor of boards is described as an OpenVPN provider; its name is garbled ("Moolbad"), UNCERTAIN.
- Whether u-boot-menu changes landed in the kernel packaging as expected with Linux 5.3 is not confirmed in the talk.
- (our note) If arm64 support ever widens to RISC-V boards, the boot chain would be OpenSBI plus U-Boot or EFI, not GRUB on UEFI firmware alone; our Secure Boot design would need rework.
- The talk gives no detail on Secure Boot, signed boot or disk encryption on RISC-V.
- The live demo mentioned (U-Boot on QEMU) happened in an earlier session and is not in this recording.

## One line from the talk
"we'll believe it when we see it"
