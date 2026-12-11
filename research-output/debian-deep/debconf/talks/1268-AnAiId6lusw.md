<!-- SPDX-License-Identifier: Apache-2.0 -->
# ARM ports BoF

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=AnAiId6lusw |
| Event and speaker | DebConf15 (from the archive link in the transcript header). The speaker introduces himself as Steve, a Debian developer who works for ARM and calls in to Linaro; a second speaker is mentioned but his name is unclear. It is a discussion session (BoF) |
| Length | 41 min |
| Area | hw |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — good background on how Debian treats arm64 and 32-bit ARM, board boot problems and hardware testing, which matches our Pi 5 and Jetson plans |

## The answer first
The talk is a status update on Debian's three ARM ports (armel, armhf, arm64) and a chat about hardware. The most useful parts for OneMind are: arm64 boots from UEFI like a PC with one kernel plus a device-tree file, board-level bootloader testing cannot be automated well, and dev boards are flaky for build and test work.

## What the talk says
- [01:49] armel is the oldest ARM port (soft-float, for old ARMv4T and up). Mostly used on NAS boxes and plug computers. The kernel maintainer would like it gone, but users in the room argued for keeping it at least one more release, possibly with fewer sub-platforms and a reduced package set.
- [07:57] If a big desktop package breaks on armel and nobody fixes it, the team can simply turn it off there. armhf (ARMv7 and up) is the default 32-bit port, with two generic kernels (one with large-memory support) that work across boards when device-tree files are kept current.
- [09:25] Some chip makers still ship new ARMv7 chips without floating-point hardware, which Debian does not support well.
- [10:33] arm64 is in the archive and mostly works. Gaps remain in languages that need their own runtime ported (Java is done, Node.js and some others lag). A porting contest was mentioned.
- [13:15] Real arm64 hardware is arriving: 96Boards dev boards (not yet with fully upstream support), X-Gene servers from several vendors, and a laptop prototype shown in the room.
- [17:35] arm64 was designed as a proper platform: one kernel plus a device tree, ACPI for servers, mainline kernel, and the Debian installer boots through UEFI just like a PC.
- [18:24] Debian's build machines on dev boards are slow and fall over after power cuts; the admins want real servers instead. Some armhf software had been built with very old locking and barrier instructions and crashed on ARMv8 hardware; the kernel can trap such instructions but about a thousand times slower, so ARMv8 servers cannot sensibly build the oldest 32-bit (ARMv4T-era) packages [21:46].
- [24:20] Tests that time out on slow ARM builders may be a real deadlock; ask the build admins for longer timeouts. A DTB (device tree) goes into the kernel if it is in mainline. U-Boot setup for Olimex boards was discussed. QEMU user mode was weak at threading.
- [33:43] Live images for arm64 were being prepared with vmdebootstrap (name UNCERTAIN, heard as "VM2 bootstrap"), which can also build cross images using QEMU. Testing: a LAVA lab (automated board test farm) exists at Linaro, but testing a new U-Boot build automatically is blocked because no reliable SD-card switching hardware exists [36:00].
- [29:37] A user could not boot a hand-written SD card for an Olimex A10 board; the answer was that U-Boot has a default environment compiled in, so it should boot once the binary is written to the right place. Not resolved in the session.
- [37:24] Linaro offered LAVA access to Debian people for ARM testing, and Debian has several armhf and two arm64 porting boxes for trying software on real hardware [38:38].

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Treat Pi 5 and Jetson images as board-specific (firmware, bootloader) on top of a generic arm64 image | Adapt | Image build, arm64 targets | The talk shows UEFI arm64 is PC-like, while small boards fight with U-Boot and SD setup; applying that to Pi 5 and Jetson is (our note) |
| Consider a small LAVA-style board test rig later; plan for a power-switch and SD-card swap problem | Watch | Hardware lab, "no automated board tests yet" | Same blockers the talk describes (our note) |
| Do not support 32-bit ARM (armel/armhf) | Not for us | Hardware matrix | Our targets are arm64 and x86 only (our note) |
| Use flaky-board lessons: do not rely on dev boards for CI builds | Take | Self-hosted runners | Power loss and slowness hit Debian's own builders |

## Debian packages, tools and commands named
- armel (heard as "REL", UNCERTAIN), armhf, arm64 (ports); device tree (DTB); U-Boot; UEFI
- debian-installer, vmdebootstrap (heard as "VM2 bootstrap", UNCERTAIN)
- qemu (qemu-user static)
- LAVA (Linaro test lab), porting boxes, buildd
- Node.js, Java, Free Pascal (heard as "FreeFastCal", UNCERTAIN)

## One line from the talk
"ARM64 is the other platform where our installer will UEFI boot and just work."
