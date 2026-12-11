<!-- SPDX-License-Identifier: Apache-2.0 -->
# Solving "How Can I Run Debian on My Chromebook?" For Good

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=Kd0Nftc98vE |
| Event and speaker | DebConf22 (from the archive link in the transcript header); speaker introduced as Alper Nebi Yasak, a Debian user from Turkey |
| Length | 52 |
| Area | hw |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — Chromebooks are not our hardware, but the A/B "try, then bless" boot pattern and kernel-hook wiring mirror ours |

## The answer first
This talk is about making Debian install and stay bootable on Chromebooks, which use Google's own
locked boot flow instead of UEFI. For OneMind the hardware is not a target. The useful part is the
pattern: keep two boot slots, try the new one a limited number of times, mark it "good" only after
a successful boot (hooked to systemd's `boot-complete.target`), and hook the boot-image rebuild into
Debian's standard kernel and initramfs hook folders. We already do the health-gated A/B part; the
one thing worth checking is that every kernel or initramfs change on our boxes triggers our boot
image rebuild through the same standard hook folders.

## What the talk says
- [01:07] The speaker owns an arm64 Chromebook, helped enable the graphical Debian installer on arm64, and came to Chromebooks out of interest in hardware freedom.
- [02:19] Chromebooks run Chrome OS (the transcript says "Gantt"; probably Gentoo, UNCERTAIN). The root file system is read-only and checked against hashes at boot, so no unapproved code can run.
- [04:19] The firmware is coreboot (open firmware) with a Google payload called depthcharge. Most of it is open source.
- [05:37] Boot is "verified boot": a read-only firmware part checks signatures on an updatable firmware part, which checks a special "Chrome OS kernel partition" on disk. Newer models add a Google security chip as root of trust.
- [06:49] Recovery mode can switch on "developer mode". It wipes the device first, shows a warning at every boot, and allows unsigned-by-Google images, USB/SD boot, and "legacy boot" (chain-loading another firmware payload; on arm there is no stock payload).
- [09:15] The kernel partition holds a signed header plus data. On arm the data is a U-Boot "flattened image tree" (FIT, a bundle of kernel, device tree and initramfs). There is a size limit from 8 MB to 512 MB depending on board age; his was 32 MB.
- [11:14] Step zero is a working Debian kernel: enable the needed drivers in the Debian kernel config, add modules to initramfs-tools, and add them to the installer's udeb lists (udeb: slim package used only inside debian-installer).
- [12:35] Manual install: partition with a Chrome OS kernel partition (he added that flag to GNU parted), debootstrap an arm64 system, build the image with mkimage and vbutil_kernel (from vboot-kernel-utils), write it, then set GPT flags with cgpt: priority, tries, successful. He compressed the kernel with LZ4 to fit.
- [16:00] Doing this by hand after every kernel, initramfs or command-line change is painful. flash-kernel almost fits, but lacked x86 support and his patch went unreviewed, so he wrote "depthcharge-tools" with a `depthchargectl` command (build, check, write, remove).
- [19:49] He wires it into Debian updates with the standard hook folders from the Debian Kernel Handbook: initramfs post-update hooks and kernel postinst/postrm hooks.
- [20:51] One kernel partition means one bad upgrade bricks boot. Chrome OS uses A/B partitions: boot A, write B, try B, mark B good if it works, otherwise fall back to A.
- [22:14] Firmware tells the OS which slot it chose through the kernel command line. Inspired by systemd-boot and `bootctl`, he added `bless`, one-shot boot, and `target` (pick the worst slot to overwrite), plus a unit copied from systemd-bless-boot that runs only after `boot-complete.target`.
- [29:44] Installer steps are udeb packages whose metadata sets order and visibility in the installer menu. His boot step declares the same role as the GRUB and flash-kernel steps, so when it succeeds those are skipped automatically. His tools were not in the archive, so an earlier step injects them into the installer.
- [25:13] Installer work: a new partman module ("partman-cros", copied from partman-prep) that offers the Chrome OS kernel partition and warns if it is missing, and a post-install udeb that runs `depthchargectl write`, offering to shrink the initramfs (only needed modules, xz compression) if it is too big.
- [36:23] Remaining gap: the arm64 netboot installer no longer fits a 32 MB limit, 32-bit arm is worse, and x86 Chromebooks have no known way to use an initramfs. Newer boards with 512 MB limits are fine.
- [38:38] Long-term fixes: build U-Boot as a Chrome OS kernel (needs arm64 image header magic and position independence, both U-Boot config options), replace the whole firmware (risky, needs disassembly), or put U-Boot in the legacy-boot slot so the device behaves like a normal UEFI arm64 machine. He prefers the last.
- [47:05] Q&A: he tests in QEMU by adding debconf settings that make the installer pretend to be a Chromebook board, then moves the USB disk to the real device. U-Boot as a UEFI provider is a likely path.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Mark a boot good only after `boot-complete.target`, with limited tries | Take | Update and rollback (RAUC health gate) | Same pattern as Chrome OS and systemd-bless-boot. We already do this: our health gate is ordered before `boot-complete.target` and runs `rauc status mark-good` |
| Rebuild the boot image from `/etc/kernel/postinst.d`, `postrm.d` and `/etc/initramfs/post-update.d` hooks | Adapt | Image build, UKI / GRUB route (our note) | Debian-native way to keep boot files in sync with any kernel or initramfs change; check our UKI path does not rely on a manual step |
| "Pretend to be board X" switch for QEMU tests | Adapt | QEMU batteries T1-T5, hardware lab | Cheap way to test board-specific install logic without the board; useful for Pi 5 / Jetson paths |
| Initramfs size control: `MODULES=dep` and xz/zstd compression in initramfs-tools | Watch | arm64 boards (our note) | Matters only if a board has a hard boot-image size limit |
| Supporting Chromebooks or depthcharge | Not for us | Hardware list | Not in our hardware plan; needs per-board work |
| U-Boot as UEFI provider on arm boards | Watch | arm64 boot (Pi 5, Jetson) (our note) | Gives a standard UEFI flow on boards that lack it, which fits our GRUB/Secure Boot design |

## Debian packages, tools and commands named
- debian-installer (d-i) — Debian's installer; built from udeb packages — in Debian.
- partman — d-i's partitioner, built on GNU parted — in Debian.
- partman-prep — existing partman module he copied from — in Debian.
- partman-cros — his new module for Chrome OS kernel partitions — his work; archive status not stated.
- parted / gparted / gnome-disk-utility — partition tools; he added the Chrome OS kernel flag to parted — in Debian.
- vboot-utils, vboot-kernel-utils — Google verified-boot tools (vbutil_kernel, cgpt) — said to be packaged in Debian.
- cgpt — sets GPT priority, tries and successful flags — packaged in Debian per the talk.
- mkimage (u-boot-tools) — builds a flattened image tree — from U-Boot; Debian package not named in the talk.
- debootstrap — builds a base Debian system — in Debian.
- initramfs-tools — makes the initramfs; compression and module policy settings — in Debian.
- flash-kernel — keeps boot files updated on U-Boot boards — in Debian.
- depthcharge-tools / depthchargectl — his tool suite — said not to be in the archive at the time.
- GRUB, systemd-boot, bootctl, systemd-bless-boot, boot-complete.target — referenced as models — in Debian.
- U-Boot, coreboot, TianoCore EDK2, Libreboot, shim — firmware and boot components mentioned — Debian status not stated. (The transcript also has "cBIOS" and "KXX", probably SeaBIOS and kexec; UNCERTAIN.)
- QEMU — used for installer testing — in Debian.

## Open questions and things to verify
- The talk is from 2022. Whether depthcharge-tools and partman-cros are now in the Debian archive is not stated; check before citing.
- The exact hook folder names were partly garbled ("H in the term of S post update"); they are most likely `/etc/initramfs/post-update.d` and `/etc/kernel/postinst.d` / `postrm.d` (UNCERTAIN on exact wording in the talk).
- "Mr. Chromebox" (MrChromebox) is a third-party firmware provider; spelling UNCERTAIN.
- The board named "Kevin" in Q&A is a Chromebook codename (UNCERTAIN spelling).
- (our note) Confirm our UKI build on the signed route regenerates on every kernel and initramfs change through these hooks, not only during image build.

## One line from the talk
"Chrome OS can do rollbacks and I thought I should do it as well."
