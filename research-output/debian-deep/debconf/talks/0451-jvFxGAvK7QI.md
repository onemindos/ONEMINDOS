<!-- SPDX-License-Identifier: Apache-2.0 -->
# SystemReady IR for Debian installation on imx8m boards

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=jvFxGAvK7QI |
| Event and speaker | DebConf22 (from the archive link); speaker introduces himself as Paul, working for Linaro and a Debian contributor (heard as "DMP", probably Debian Maintainer, UNCERTAIN; surname not stated in the talk) |
| Length | 12 |
| Area | boot |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — confirms "buy ARM boards that boot like a PC" as a hardware rule; short, mostly a demo |

## The answer first
Arm's SystemReady certificate means an ARM board boots the same way a normal PC does: UEFI firmware, GRUB, the stock Debian installer from a USB stick.
For OneMind this is a buying rule for arm64 hardware: prefer SystemReady boards, because then our one arm64 UEFI image (with GRUB and Secure Boot) works without a custom per-board build.
The single most useful thing: add "SystemReady IR (or better), with UEFI capsule updates" to our list of what we look for in arm64 boards, and test our arm64-efi image on one such board.

## What the talk says
- [00:11] The talk is about Arm's SystemReady certification, mainly the "IR" class. SystemReady is a certification programme run by Arm; some boards on the market already have it.
- [00:47] There are four categories of the certificate. He explains why first.
- [01:30] On x86 PCs, a program you write runs on any brand of laptop or CPU vendor. You only worry about the operating system, not the hardware maker.
- [03:35] ARM is different: Arm sells designs to many chip makers (SoC vendors, "system on a chip"), and each chip boots its own way.
- [04:05] Usually you must use the board vendor's BSP (board support package: the vendor's own kernel and image), often built with a build tool such as Yocto/OpenEmbedded or one heard as "Beirut" (probably Buildroot, UNCERTAIN), not Debian. Your software and its libraries then need porting to that image.
- [04:56] You can build Debian yourself with debootstrap or live-build, but that is complicated per board.
- [05:22] Storage also differs: SD cards, soldered eMMC, NAND or NOR flash for firmware. Some boards need a vendor-only Windows tool to flash them.
- [06:18] A SystemReady board must boot through UEFI (the standard PC-style firmware), so GRUB runs as a UEFI program and you can set boot order, for example USB first, just like a PC.
- [06:54] It must also support UEFI capsule update: one standard way to update the firmware itself (for example U-Boot), wherever the board stores it.
- [07:43] IR and ES look the same to users. Difference: IR may describe hardware with a device tree (a file listing the board's hardware); ES requires ACPI (the PC way of describing hardware).
- [08:13] For IR, the device tree comes from the firmware, not shipped with the kernel as before.
- [08:27] A separate security certificate (he calls it SID; likely Arm's "Security Interface Extension", UNCERTAIN) adds UEFI Secure Boot key setup (PK, KEK, db keys) like on x86.
- [08:50] Live demo on an industrial ARM computer from CompuLab (i.MX8M based per the title): he boots the official Debian arm64 mini.iso from USB and reaches the normal Debian installer.
- [10:23] He then boots a Debian already installed on the board: GRUB menu, kernel choice, Debian runs.
- [11:10] Advice to board vendors: rebase the BSP on the latest upstream U-Boot (Linaro upstreamed features there), update TF-A (Trusted Firmware-A) and OP-TEE (secure-world OS), and run Arm's test suite to pass certification.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Add "SystemReady certified (IR or better) with UEFI capsule update" to our arm64 hardware buying list | Take | Hardware support list | Such boards boot our standard arm64-efi image with GRUB, no per-board image |
| Keep one generic arm64 UEFI image (we already have an arm64-efi board target) and test it on one SystemReady board | Adapt | Image build, test lab | Proves "one image for many ARM boxes" before we promise it (our note) |
| Check that the board's firmware lets us enrol our own Secure Boot keys (PK/KEK/db) | Take | Boot and trust, key ceremony | Our owner-key Secure Boot depends on this; IR alone does not guarantee it per the talk |
| Use UEFI capsule updates (fwupd in Debian, our note) for board firmware instead of vendor tools | Watch | Updates | Gives a standard firmware update path alongside RAUC for the OS |
| Treat Raspberry Pi 5 and Jetson as "special boards" with their own boot path, not SystemReady | Watch | Hardware: rpi5, jetson-orin | The talk implies non-certified boards need custom images; we already keep separate board folders for them (our note) |
| Ask board vendors whether their firmware is on recent upstream U-Boot, TF-A and OP-TEE | Take | Hardware selection | The speaker says these are what certification needs; old vendor forks are a warning sign |
| Do not build per-vendor BSP images ourselves | Take | House rule, Debian native first | Matches the talk: stock Debian installer and GRUB work on certified boards |

## Debian packages, tools and commands named
- debootstrap — builds a minimal Debian root file system — in Debian (talk calls it a Debian tool)
- live-build — builds Debian live images — in Debian (named as a Debian tool)
- GRUB — boot loader, built as a UEFI application — the talk boots Debian's GRUB
- Debian installer mini.iso for arm64 — small network installer image — downloaded from the official Debian site
- U-Boot — board firmware/boot loader that provides UEFI on these boards — Debian status not stated
- TF-A (Trusted Firmware-A) and OP-TEE — low-level secure firmware — Debian status not stated
- UEFI capsule update — standard firmware update method required by SystemReady — a UEFI feature, not a package
- device tree and ACPI — two ways firmware describes hardware to the kernel — general concepts
- Arm's SystemReady test suite (name not given; likely ACS, UNCERTAIN) — certification tests — not in Debian per the talk
- Buildroot (heard as "Beirut", UNCERTAIN), Yocto/OpenEmbedded — vendor image builders — not Debian

## Open questions and things to verify
- Which exact board was shown: "CompuLab" i.MX8M industrial PC; model not stated.
- The talk is from 2022. SystemReady classes have since been reorganised by Arm (our note; verify current names such as "SystemReady Devicetree").
- "SID certificate" for Secure Boot is UNCERTAIN; check Arm's current security certification name and whether it means custom-key enrolment is allowed.
- Whether the installed system used Debian's signed shim and GRUB with Secure Boot on was not shown.
- No network in the demo, so a full install was not shown.
- Does Raspberry Pi 5 have any SystemReady path (community UEFI firmware)? Not covered; verify before planning.
- Does the board firmware support a TPM for our LUKS2 TPM unlock? Not covered in the talk (our note).
- Arm's certification test suite is free to run; we could run it ourselves on candidate boards before buying in volume (our note, verify licence and availability).
- Does the device tree from firmware match what Debian's kernel expects across kernel updates? Not discussed.

## One line from the talk
"You only worry about the operating system."
