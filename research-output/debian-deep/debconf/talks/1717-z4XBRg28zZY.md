<!-- SPDX-License-Identifier: Apache-2.0 -->
# Building Debian from Debian

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=z4XBRg28zZY |
| Event and speaker | Not stated in the talk (the archive link in the transcript header points to DebConf9, 2009). Speaker not named. |
| Length | 40 minutes |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — an open discussion that names the same image-building problems we have, but it ends with no design and no decisions. |

## The answer first
This is a free-form meeting (a "BoF", an open discussion), not a presentation. The host asks why so many Debian image-building tools repeat the same work. The group finds no answer and agrees only to write a wiki page. For OneMind it is background: it confirms that the build is split into small stages, and that cross-installing is a weak spot in Debian.

## What the talk says
- [00:20] The host lists tools that build a Debian system: chroot makers, live-CD builders, VM and diskless-client tools. Most start from debootstrap or cdebootstrap (tools that create a minimal Debian in a folder).
- [04:15] They all share the same steps: make a chroot, add extra packages, apply settings, and optionally cut an image. Package sets are chosen with tasks (tasksel) or tags (debtags).
- [09:27] A speaker asks that each step be its own command, in the Unix style: one tool builds the chroot, one customises it, one makes the image.
- [10:11] The weakest point: cross-installing (building for another CPU type). Debian cannot run package install scripts "over there" from the host. The second stage must run on the device or under QEMU.
- [11:53] Idea: split package dependencies and scripts into "needed to unpack files" and "needed when running on the real box". Today they are mixed.
- [14:28] multistrap is mentioned: it points apt at several repositories at once and lets apt work out what is needed.
- [22:41] A multistrap user adds that it does not leave all the .deb files inside the image (debootstrap unpacks them twice, so the image is about twice as big as needed). They unpack everything themselves and skip only the configure step, which cannot be done off-device.
- [24:52] A cross-install tool author (the tool is heard as "mSandbox", UNCERTAIN) admits to copying code out of maintainer scripts by hand, because Debian has no metadata saying which parts are safe to run elsewhere.
- [17:21] Build an image from scratch from configuration files each time, not by hand-editing a mounted old image. One FAI user says a live-CD maker moved to this and now also does all customisation and the final image through it.
- [18:54] A live CD and a diskless-client setup both use a read-only root file system with a writable layer laid over it.
- [27:25] The debhelper "override" idea is suggested as a model: ship sensible defaults and let each project write down only its differences. FAI (a fully automatic installer) says it has similar hooks. The group ends by agreeing to start a wiki page; no design is agreed.

## What OneMind should do with it
| Action | Verdict | Part of our OS | Why |
|---|---|---|---|
| Keep the image build as separate stages (bootstrap, customise, pack), each a plain Debian tool | Take | Image build | The talk backs this; it keeps stages swappable and testable. |
| Write down only our differences from stock Debian, not whole replacement scripts | Adapt | Image build and our .deb packages | The "override" idea keeps us close to Debian. (our note: this also makes rebasing easier.) |
| Build every image fresh from pinned configuration, never by editing an old image | Take | Image build | The talk's live-CD example moved to from-scratch builds. (our note: this fits our reproducible-build goal.) |
| Plan for arm64 builds under QEMU, with the second stage run on the target or emulated | Watch | Raspberry Pi 5 and Jetson images | The talk says the second stage runs on the device or under QEMU. (our note: mmdebstrap, not in this 2009 talk, now handles much of this.) |

## Debian packages, tools and commands named
- debootstrap, cdebootstrap, multistrap
- debhelper (override targets), tasksel, debtags
- FAI, LTSP, simple-cdd, debian-cd, debian-installer, debian-live
- pbuilder, cowbuilder, schroot, QEMU, libvirt
- apt-cacher, apt-proxy, aprox, reprepro, apt-ftparchive
- debirf, xen-tools, live-helper

## One line from the talk
"We should have a separate command for each task."
