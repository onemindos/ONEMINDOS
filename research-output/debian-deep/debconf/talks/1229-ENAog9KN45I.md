<!-- SPDX-License-Identifier: Apache-2.0 -->
# Debian CD discussion

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=ENAog9KN45I |
| Event and speaker | DebConf15 (from the archive link in the transcript header); the speaker gives only the first name Steve and says he has long worked on Debian CD images |
| Length | 34 minutes |
| Area | inst |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a 2015 status chat on Debian install images; the testing gap and the early Secure Boot plan are useful background, the rest is dated |

## The answer first
The talk is a status update and open discussion on how Debian builds its installer and live images. It gives OneMind little to build. It does confirm two habits we already have: test every image right after it is built, and treat non-free firmware as a separate, clearly labelled option. The Secure Boot plan it describes is old; today we use our own keys.

## What the talk says
- [01:07] The host runs through status: Debian publishes many CD, DVD and Blu-ray images, live images, an OpenStack cloud image, plus non-free images and non-free firmware bundles (tarballs, zip files and, newly, cpio images).
- [04:19] The Stretch installer alpha 2 build made 927 separate CD images; on amd64 the full CD set would need 88 blank discs, so full CD sets are being dropped.
- [03:17] Plan: stop making full installer CDs and keep only network-install CDs, DVDs and the live images. Old and current stable releases keep what they have. The download site gets a new, friendlier name, with the old name kept working.
- [06:37] Images with non-free firmware stay, but will be better linked and explained, because people with hardware that needs firmware struggle to find them.
- [08:07] More image types are welcome, especially cloud images (OpenStack already exists). Debian wants to build and sign them on its own machines, from a script the providers supply. A cloud provider asked for cloud-init support so one image fits all.
- [11:20] Live images for non-x86 and UEFI variants are being worked on (so far live images exist only for i386 and amd64).
- [13:26] There are ten or eleven different image-building tools in Debian and more outside it, which the speaker calls scary; sharing ideas and code is encouraged.
- [14:42] One disc can hold several architectures if their boot sectors do not clash. A combined 32-bit and 64-bit Intel network-install disc exists and its auto-detect is being repaired.
- [18:56] Cloud images are hardly tested before release; only size and a rough boot check. Ideas: boot and reach the network as a smoke test, an installer test suite not yet wired in, and Packer for automated click-through tests. Third-party tests must be published so anyone can run them.
- [27:48] A new Debian EFI team was formed. Secure Boot support is planned: a signed shim, signed GRUB, signed kernels and modules, with Debian's own offline key and the shim sent to Microsoft for signing. The mode is meant to be user selectable (boot only signed kernels and modules), still under debate; ARM64 has no central signing authority yet.
- [23:23] Packer can drive automated click-through installs on QEMU, VirtualBox and cloud platforms, but it is not packaged in Debian yet, so the speakers asked for a volunteer to package it.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Run a smoke test on every built image (boots, gets network) before publishing | Take | Signed installer image, QEMU boot batteries | The speakers admit their image checks are minimal; ours should not be. |
| Keep non-free firmware images separate and clearly labelled | Take | Hardware support, licence tracking | Matches how Debian handles it and keeps DFSG and AGPL tracking clean. |
| Use the Debian signed shim for Secure Boot instead of only our own chain | Watch | Secure Boot with owner keys | Debian 13 ships signed shim and GRUB now; the plan in this talk became real. (our note) |
| Packer-style automated install tests | Watch | Hardware lab VMs | Could drive installs in VMs on the lab server, but needs packaging. (our note) |

## Debian packages, tools and commands named
- debian-cd (the image builder); debian-installer (DI)
- shim, grub, syslinux (auto-detect of 32/64-bit)
- cloud-init, Packer
- isolinux/El Torito, UEFI boot of CDs
- LAVA (board-farm test system, mentioned in passing)
- BTS pseudo-package for the CD image site

## One line from the talk
"we're not going to be making installer CDs anymore apart from the Netinsts"
