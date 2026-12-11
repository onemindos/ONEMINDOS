<!-- SPDX-License-Identifier: Apache-2.0 -->
# Debian riscv64 port update

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=GdiDXJfiO-Y |
| Event and speaker | DebConf24 (from the archive link in the transcript header); speaker introduced as Bo Yu |
| Length | 22 min |
| Area | hw |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 1 — status of a CPU family we do not target; only background and one useful image pointer |

## The answer first
This talk reports how Debian got a RISC-V (riscv64) port. It is mostly history and a thin status update. It gives OneMind little: we target x86 and arm64, not RISC-V. One useful fact: Debian publishes daily RISC-V VM images.

## What the talk says
- [00:44] RISC-V is an open standard for how a CPU speaks (an "instruction set"). The speaker likes it for four reasons: simple, modular, scalable, and open.
- [02:16] It is modular: a base set plus optional extras (multiply, atomic, float, vector). Hardware makers pick what they need.
- [04:07] It scales from tiny controllers to server-class chips, with 32, 64 and 128 bit variants.
- [08:11] Debian work started around 2016 per the mailing list. A bootstrap phase followed, then a QEMU-based build machine hosted at a university open-source lab.
- [10:00] By about 2019 real RISC-V boards were used to build packages, but there were very few of them and they were slow.
- [11:04] In June 2022 new boards (heard as "unmatched"; the audio is garbled, UNCERTAIN) reached Debian and helped the build machines and CI. The port went online in November 2022.
- [13:00] In July 2023 riscv64 became an official architecture after the archive team (FTP team) accepted it. It missed the Bookworm release and is aimed at Trixie.
- [16:41] About 97 percent of packages build on riscv64 (the speaker warns the number changes). Hardware is still slow and kernel support for new boards lags. [20:07] From the floor: the cloud team builds RISC-V VM images daily for Sid and Trixie.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep riscv64 off our hardware list | Not for us | Hardware targets | Our boxes are x86 and arm64; RISC-V boards are slow and kernel support is young |
| Re-check riscv64 after Trixie is stable | Watch | Hardware targets, image builds | It is an official Debian 13 architecture (our note), so a future leaf board may be possible without our own port |
| Use the daily riscv64 cloud images only if we ever test it | Watch | QEMU test batteries | Free ready-made images exist (our note: we would still build our own) |

## Debian packages, tools and commands named
- riscv64 (architecture name)
- buildd (Debian package build machines)
- QEMU (emulated builders)
- FTP team (archive acceptance)
- Debian cloud images (VM images from cloud.debian.org)

## One line from the talk
"the cloud team is publishing VM images for RISC-V"
