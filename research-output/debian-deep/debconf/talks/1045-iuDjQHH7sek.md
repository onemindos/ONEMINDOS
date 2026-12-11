<!-- SPDX-License-Identifier: Apache-2.0 -->
# Debian ARM BoF

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=iuDjQHH7sek |
| Event and speaker | DebConf17 (from the archive link in the transcript header); host is an Arm employee, addressed as "Steve" by the audience (surname not stated in the talk) |
| Length | 50 min |
| Area | hw |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — good plain facts on arm64 boot (UEFI over U-Boot), kernels and which boards are painful; no Pi 5 or Jetson Orin detail (talk is from the Stretch era) |

## The answer first
A BoF is an open meeting, not a lecture. The host reviews the Debian ARM ports and gives blunt buying advice. For OneMind the useful part is the arm64 advice: prefer boards that boot through UEFI, expect to need a newer kernel on new boards, and do not count on old 32-bit ARM.

## What the talk says
- [01:00] arm64 is the newest port, first released with Jessie. One kernel works for many machines thanks to device tree (a file that describes the board) and ACPI (the PC-style way, better for servers).
- [02:45] armhf (32-bit, ARMv7 hard float) is the shared baseline across big distros, so binaries often run on other distros. [03:26] It has a multi-platform kernel and an LPAE kernel for more than 4 GB RAM.
- [03:55] UEFI now works on 32-bit ARM, and U-Boot (the common small-board loader) can offer enough UEFI that a USB stick can boot a board, thanks to work by one SUSE developer.
- [05:00] armel (very old 32-bit ARM, ARMv4t and newer) is likely to be dropped from testing and not released with Buster, because big applications no longer care and nobody has volunteered to maintain it. Security support continues for Stretch.
- [11:00] Debian's build machines are mixed: the donated Marvell armhf boxes lack NEON (a vector unit), so builds whose tests need NEON fail there; one old single-core Freescale board is kept to debug NEON issues. [13:48] Debian wants to move to more arm64 server hardware, and [20:07] build machines can run in VMs for better separation and security.
- [14:31] Running 32-bit ARM code on 64-bit-only ARM chips can fail: old "CP15" memory-barrier instructions are emulated badly or loudly. Old embedded copies of the Boehm GC library are a known cause. On v7 it is emulated; on v8 it is still emulated but logs thousands of messages a second (21:13). [29:42] Some 64-bit-only chips (ThunderX) cannot run 32-bit code natively.
- [30:40] Host prefers official builds on machines Debian controls, especially if Secure Boot signing is planned, since signing code built on untrusted machines is only pretend security.
- [33:24] Board advice: cheap phone-chip boards have soldered, small RAM and weak I/O; the better "server demo" boards are costly (one Gigabyte board about 700 pounds).
- [36:22] Host says always choose UEFI firmware over U-Boot if you want the board to behave like a PC; U-Boot is fine on a dev board if it is a sane one. [38:13] A U-Boot maintainer in the audience said the trouble is in vendor forks, not mainline U-Boot.
- [41:25] Boards need kernels newer than Stretch to work fully (MACCHIATObin: PCIe broken); [42:36] some need a backports kernel or even an upstream one. [43:02] A listener said the Jetson TX1 needs a device-tree patch and an unmerged SATA patch.
- [27:02] A listener noted that reproducible builds would let Debian build on several providers and compare results. [44:37] ILP32 (32-bit pointers on arm64) will not go into Debian.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Prefer UEFI-booting arm64 hardware; for Pi and Jetson, plan on a vendor-aware boot path and test each | Adapt | arm64 images, GRUB and Secure Boot | The advice matches our GRUB/UEFI plan; boards with weird U-Boot cost us time (our note: Pi 5 and Jetson need their own checks) |
| Expect newer kernels on new boards; record which kernel each board needs | Adapt | Image build, real-time kernel variant, hardware lab | Talk says new boards need a kernel newer than stable, sometimes backports or upstream |
| Do not support 32-bit ARM | Take (our note) | Hardware list | The talk says armel is likely dropped after Stretch; that we skip armhf too is our own choice, since Pi 5 and Jetson are arm64 |
| Sign only what is built on machines we control | Take | Secure Boot, signed installer, CI runners | Same point the host makes about signing |

## Debian packages, tools and commands named
- U-Boot, UEFI, ACPI, device tree
- KVM (for splitting big ARM servers into VMs)
- Gobby (shared note editor used in the meeting)
- Architectures: arm64, armhf, armel; kernels armmp and armmp-lpae
- Boards named: Marvell Armada boxes, MACCHIATObin, ESPRESSObin, Pine64, Jetson TX1, Odroid C2, Gigabyte/APM Mustang, Cavium ThunderX

## One line from the talk
"Always, always UEFI."
