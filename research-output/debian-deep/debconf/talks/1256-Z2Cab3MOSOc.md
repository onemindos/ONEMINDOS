<!-- SPDX-License-Identifier: Apache-2.0 -->
# Creating bootable Debian images

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=Z2Cab3MOSOc |
| Event and speaker | DebConf15 (from the archive link in the transcript header). Riku Voipio, who works at Linaro in a team that builds distribution images for ARM boards. |
| Length | 47 min |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 4 — the tool survey is dated, but the list of mistakes image builders make is a ready-made review checklist for our own image |

## The answer first

A disk image is a file holding everything a disk would hold: partitions, file systems, the boot code and the system. You copy it to a drive and boot.
The talk surveys about a dozen Debian tools that make such images and then lists what they commonly get wrong.
OneMind builds its own image, so the tools matter little. The mistake list matters a lot: default passwords, shared secrets, no first-boot resize, a kernel that cannot be updated, builds that leak the build machine into the image, and no record of how the image was made. Turn that list into tests in our boot battery.

## What the talk says

- [00:30] What a disk image is, and Linaro's own tool: it merges a generic root file system with a per-board "hardware pack" (kernel, boot loader, board-specific bits). The idea was to avoid shipping one image per board per distribution.
- [02:23] Users did not want to run a tool. They wanted a finished image to copy onto an SD card. So Linaro ended up hosting many ready images anyway.
- [02:52] The tool aged: its authors left, new boards needed code changes nobody wanted to make, and the hope of one kernel for all boards was not reached because new hardware always needs its own kernel first.
- [04:11] Who installs from images instead of the installer: cloud servers, nearly every embedded board, factory pre-installs, workplaces that clone disks, and live systems. Almost everyone in the room had.
- [05:57] Why: speed on a factory line, convenience, and because adding a new board to the Debian installer is a lot of work.
- [07:05] What every tool does, in order: make a big empty file, partition it, format it, run debootstrap (the tool that installs a minimal Debian into a folder), add packages, add a user or key, run customisation scripts, install a kernel and boot loader. On ARM the boot loader is often proprietary and may not be legal to redistribute.
- [09:02] The shared helper tools: one makes a file look like a disk, one edits partitions, one maps the partitions inside an image so they can be mounted, an emulator lets an x86 machine build ARM images, and a converter turns images into virtual-machine formats.
- [10:45] cloud-init: a program that configures a generic image on first boot (keys, passwords) from data the network or boot line provides. It had become the usual way for cloud images.
- [11:23] Option one, the Debian installer with "preseeding" (a file with every answer filled in), run inside a virtual machine. About 14 minutes per image. Weak points: it must boot, odd boards need installer work, anything outside the answer file means building a custom installer, and it does not strip per-machine identity, so every copy would share the same SSH host key and machine ID.
- [16:06] Option two, live-build, which makes the official live images. It works in a chroot (a folder treated as the system root), can build for other CPU types, and is customised by hook scripts. More hooks means less like Debian and more confusion. It targets read-only compressed images and does remove per-machine identity.
- [18:28] Option three, bootstrap-vz: Python, plugins, tests, a YAML description per target. The speaker says it builds the official Amazon and Google cloud images; the Debian package lagged behind the upstream code.
- [20:43] Option four, vmdebootstrap: a wrapper around debootstrap, command-line only, with explicit support for building ARM images under emulation and a customisation script at the end.
- [22:28] Many more: two OpenStack tools, xen-tools, rootstrap and grml-debootstrap. From the audience: multistrap (the speaker answers it is closer to debootstrap with several package sources than a disk image tool), LTSP, a small appliance builder, and installing by hand in a virtual machine and converting the result. A speaker for another project (heard as "five", probably FAI, UNCERTAIN) says it had no disk image builder yet, only plans. Outside Debian: the Raspberry Pi image builder (hard to trace from image back to scripts), an OMAP board builder, Armbian, and others.
- [30:40] Why so many: each author is the main user and knows their own tool. A replacement would have to be clearly better to win them over.
- [32:01] The common mistakes: a default password baked in; hard-coded choices (one network card name, one partition layout); no way to change things on first boot; a kernel and boot loader that normal package upgrades cannot replace; copying files from the build machine instead of from the package archive, so results depend on the builder; no resize to fill the real disk on first boot; no documentation.
- [37:28] An audience member wants more structure than a single customisation script, such as plugins or classes for different image types. [38:35] Discussion ideas: ship customisations as packages, so every tool can install them and a bad one can be fixed by a normal update instead of a new image; record in or beside every image which tool and configuration built it; keep official images as close as possible to what the installer produces.
- [44:20] More from the floor: install scripts should separate install-time work from first-boot work; there is no standard first-boot prompt asking for a user name and password; kernels get hard-wired because the board is not supported by Debian's kernel-flashing helper; most tools need root only to create device files, and rootless options exist.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Add boot-battery tests that prove the image holds no baked-in password, SSH host key or machine ID, and that two fresh boxes get different ones | Take | QEMU boot batteries, first boot | The talk's worst mistake. We already create host keys and the machine ID per box at first boot; the test stops a regression from shipping a shared secret. |
| Keep growing the data area to fill the real disk on first boot | Take — we already do this | First boot, storage | The repo has first-boot services that extend the data partition. Add a battery case with a larger virtual disk if none exists. |
| Record inside every image the source commit, snapshot date, board and build tool version, and show it in the `onemind` CLI and diagnostics | Take | Image build, os-release, diagnostics bundle | The "backlink" idea. Anyone holding an image can find exactly how it was made. Pairs with our SBOM. |
| Ship customisations as our own .deb packages and kits, not as build-time shell hooks | Take | Our .deb packages, kits, image layers | A hook can only be fixed by a new image; a package has a version, an owner and shows in the SBOM. Review the image tree for hook-style edits that should be packages. |
| Build only from the pinned archive, never from the build machine's own files | Take — we already do this | Image build (pinned snapshot, mmdebstrap) | Our reproducible build already works this way; the talk explains why it must stay so. |
| Keep the split "generic system plus per-board layer", but publish finished per-board images | Adapt — we already split by board | Board definitions, release artifacts | Linaro's lesson: users want a ready image, not a tool to run. |
| Make sure kernel and boot loader are always replaced through the normal update path on every board | Adapt | RAUC A/B updates, arm64 boards | The talk names the kernel and boot loader that cannot be upgraded as a common image mistake. (our note) Our A/B slots cover this on x86. On Pi and Jetson, vendor boot pieces sit outside the slots; decide and document how each is updated. |
| Build images without root where possible | Adapt | CI runners, image build | (our note) mmdebstrap has an unprivileged mode; fewer root steps on self-hosted runners is safer. |
| Preseeded installer, live-build, bootstrap-vz, vmdebootstrap and the other surveyed tools | Not for us | — | We have our own pinned, reproducible build. (our note) Several of these tools have since been retired from Debian. |

## Debian packages, tools and commands named

- linaro-image-tools (linaro-media-create) — Linaro's image merger — the talk says it is in Debian
- debootstrap — installs a minimal Debian into a folder — in Debian
- losetup — makes a file act as a disk
- parted, fdisk — partition editors
- kpartx — maps the partitions inside an image file
- qemu (user emulation), qemu-img — cross-architecture building and image format conversion
- cloud-init — first-boot configuration for generic images
- debian-installer with preseed files — automated installer runs
- virt-install (virtinst), libvirt — run the installer in a virtual machine
- live-build (`lb config`, `lb build`) — builds Debian live images — in Debian
- bootstrap-vz — cloud image builder — in Debian but behind upstream at the time
- vmdebootstrap — debootstrap wrapper for disk images — in Debian
- openstack-debian-images, diskimage-builder — OpenStack image tools — in Debian
- xen-tools — makes Xen guest images (partition images, per an audience correction) — in Debian
- rootstrap — older tool, described as forgotten — in Debian
- grml-debootstrap — debootstrap wrapper, also usable on plain Debian — in Debian
- multistrap, polystrap — debootstrap-like tools; polystrap named as needing no root
- LTSP — thin-client system whose network image has also been tried on disk
- FAI — automated installer; named later for its "classes" used to build many live images nightly; its disk image builder was only planned (name heard unclearly, UNCERTAIN)
- supermin (formerly febootstrap) — small appliance builder (heard unclearly, UNCERTAIN)
- flash-kernel — installs kernels on boards Debian supports
- extlinux, GRUB, squashfs — boot loaders and compressed file system named in passing
- Outside Debian: spindle, omap-image-builder, Armbian, kameleon, vmbuilder

## Open questions and things to verify

- (our note) The survey is from 2015. Check today's Debian-native image tools (mmdebstrap, systemd-repart, the Debian cloud team's builder) before drawing tool conclusions from it.
- Do we have, today, a test that fails if a password hash or host key appears in the built image? Verify before writing a new one.
- How are the Raspberry Pi and Jetson boot files updated on a running box? The talk shows this is where images usually become un-upgradable.
- The talk proposes a standard first-boot prompt but nobody had built one. Our setup flow fills that gap; no Debian standard to follow was named.
- UNCERTAIN: the disk-cloning tool heard as a garbled name (probably Clonezilla); board names heard as "QBox" and "HewingBoard"; the claim about which tool builds Raspberry Pi images, which the speaker himself marks as unchecked.

## One line from the talk

"The more you customize, the less like Debian it is."
