<!-- SPDX-License-Identifier: Apache-2.0 -->
# Arm ports BoF

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=a_HRrS3SrfI |
| Event and speaker | DebConf15 (2015), per the archive link; led by "Steve", who says he works for Arm, is a Debian developer and is involved with Linaro (surname not stated) |
| Length | 41 |
| Area | hw |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — dated (2015), but its points on arm64 UEFI boot, QEMU limits and automated board labs (LAVA) bear on our real-board testing gap |

## The answer first
This is a 2015 status update on Debian's three Arm ports: armel (old), armhf (32-bit) and arm64 (64-bit).
For OneMind, three points still matter. arm64 was designed to boot like a PC (UEFI, one kernel plus a device tree), which is why one image per architecture is realistic.
QEMU user-mode emulation is not a substitute for real hardware.
And automated board testing needs a LAVA-style lab, with bootloader testing being the hard part. The most useful step is to plan a small LAVA (or similar) lab for our Pi 5 and Jetson boards.

## What the talk says
- [01:49] armel (32-bit Arm, software floating point, ARMv4T and up), first released with lenny, is still used on plug computers and NAS boxes, many of them Kirkwood based. The kernel team would like to drop it.
- [03:14] The audience argues for keeping armel at least through stretch. Its users mostly need just a kernel and network servers, FreedomBox included. Ideas raised: keep only some sub-architectures, or a reduced package set. The IXP4xx flavour was expected to go.
- [06:48] Toolchain support for old Arm will stay. Debian is described as about the only distribution that properly supports ARMv5 devices. Heavy desktop packages can simply be disabled on armel.
- [08:00] armhf (32-bit, hardware floating point, ARMv7) is the default 32-bit Arm port. Two "armmp" multi-platform kernels (with and without LPAE, large memory support) should boot any reasonable ARMv7 board, as long as the device tree files (DTBs, which describe the board's hardware) keep coming. Examples named: Pi 2, BeagleBone Black, Cubietruck.
- [09:32] He mentions a vendor that shipped a new ARMv7 chip with no floating point unit and still expected Debian to support it.
- [10:33] arm64 is described as working and "boring" in the good sense, though parts of the archive still do not build on it. Gaps remain in languages whose runtimes are written in themselves, such as SBCL and CLISP. Java works; Node.js depended on the right libv8. Free Pascal support was coming in a new upstream release.
- [13:15] Hardware was still scarce. Linaro's 96Boards were, in his blunt view, not very useful yet. Applied Micro X-Gene servers were sold by Gigabyte and Asus. An arm64 laptop prototype was shown.
- [17:35] arm64 was designed as a proper platform from the start: one kernel plus a DTB, ACPI required for servers, and mainline kernel support. The Debian installer boots with UEFI on arm64 and the machine looks like a PC to the user.
- [18:24] Debian's build machines were mostly dev boards (Marvell Armada, a Freescale i.MX53 kept as a porter box, Arm Juno, APM Mustang, AMD Seattle). Dev boards often do not come back after a power cut, so the sysadmin team wants real servers.
- [21:37] Building armhf on arm64 servers is limited: some old armhf binaries use outdated barrier and locking instructions that fail or crawl on ARMv8. Kernel trapping works but is very slow.
- [24:22] Q&A: if unit tests time out on slow Arm buildds (build machines), ask the buildd maintainers for a longer timeout, or check for a real deadlock. Missing architecture-specific optimisations can make tests take hours.
- [27:34] Device trees that are accepted into the mainline kernel are shipped by Debian, since they cost almost nothing. U-Boot (the usual Arm bootloader) setup, such as a framebuffer on Olimex boards or SD-card layout on Allwinner A10/A20, still causes pain.
- [30:09] On U-Boot (the usual Arm bootloader) for Allwinner boards, a speaker says a default environment is compiled into the binary, so the SD card needs no separate environment. A listener's A10 board did not boot that way and it was left to check later.
- [31:42] QEMU versus real hardware: plain userland code mostly behaves the same apart from speed, but qemu-user-static's threading support was weak at the time.
- [33:43] arm64 live images were coming, built with a tool heard as "Vm2Bootstrap", read as vmdebootstrap (UNCERTAIN), which can use QEMU to build foreign-architecture images. armhf live images are harder because boards vary so much.
- [35:09] A LAVA lab (Linaro's automated board-testing system) for Debian's supported boards was discussed. Testing a new U-Boot automatically was blocked because no reliable SD-card multiplexer (SD-mux, a device that switches the card between host and board) existed. Linaro offered LAVA access, and Debian has armhf and arm64 porter boxes for porting work.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Treat UEFI arm64 machines as "like a PC" and keep one generic arm64 kernel plus DTBs, with board-specific boot only where firmware forces it (Pi 5, Jetson) | Take | Boot, arm64 images | The talk confirms arm64 was designed for one kernel plus device tree, which keeps our image count low (our note) |
| Build a small automated board lab (LAVA or a simpler power-and-serial rig) for Pi 5 and Jetson | Adapt | Testing (hardware lab, CI) | We have no automated real-board tests; the talk shows Debian hit the same wall (our note) |
| Plan for bootloader and firmware testing to need extra hardware (SD-mux, USB power switching) | Watch | Testing, RAUC A/B updates | Rollback and boot-slot logic can only be fully proven on real boards (our note) |
| Do not rely on qemu-user-static results for threaded code such as Go, NATS or k3s; confirm on native arm64 | Take | CI, arm64 support | The talk flags QEMU user-mode threading as unreliable (it may have improved since) (our note) |
| Do not support armel or 32-bit armhf | Not for us | Hardware support | Our boards are arm64; the talk shows how costly old 32-bit ports are to maintain |
| Use real servers rather than dev boards for arm64 CI runners | Adapt | CI self-hosted runners | Dev boards do not recover cleanly from power loss, per the talk |

## Debian packages, tools and commands named
- armel, armhf, arm64 — Debian's three Arm ports — in Debian at the time of the talk
- armmp kernels (with and without LPAE) — multi-platform 32-bit Arm kernels — Debian kernel flavours, per the talk
- Device Tree Blobs (DTBs) — hardware descriptions shipped with the kernel — shipped by Debian
- debian-installer — UEFI boot on arm64 mentioned — Debian
- U-Boot — Arm bootloader — discussed as packaged in Debian, with board setup pain
- flash-kernel — installs kernel and DTB for Arm boards (heard as "flash candle") — UNCERTAIN wording; Debian tool
- vmdebootstrap — image builder for arm64 live images (heard as "Vm2Bootstrap"; UNCERTAIN) — Debian tool, per the talk
- qemu-user-static — user-mode emulation for foreign binaries — discussed, threading weak at the time
- LAVA — Linaro's automated hardware test framework — discussed as a possible Debian lab
- SBCL, CLISP, Free Pascal (fpc), Node.js, libv8, Java — language runtimes and their arm64 status — Debian packages, per the talk
- buildd, porter boxes — Debian build and porting machines — Debian infrastructure

## Open questions and things to verify
- This is from 2015. armel and armhf status has changed a lot since; check what Debian 13 still ships before citing any of it (our note).
- "Lucky" in the opening is probably Wookey (UNCERTAIN). The lead speaker's surname is not stated.
- "lava.levit.net" is read as a LAVA instance hostname (UNCERTAIN).
- vmdebootstrap has since been replaced in Debian's image work by other tools (our note); verify before using it.
- Is LAVA still packaged and maintained in Debian today, or would a simpler lab tool fit a small team better? (our note)
- Pi 5 and Jetson do not boot like generic UEFI arm64 out of the box; check our current boot path for each (our note).
- What would a minimum lab need for us: power switching, serial console, SD-mux or USB boot, one Pi 5 and one Jetson? (our note)
- Some audience remarks (Free Pascal timing, Mono status, the arm64 laptop) are partly inaudible in the transcript (UNCERTAIN).

## One line from the talk
"It looks just like a PC, it just isn't."
