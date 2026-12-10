<!-- SPDX-License-Identifier: Apache-2.0 -->
# Building Debian-based system images

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=pfIXmIt9NP0 |
| Event and speaker | DebConf18, 30 July 2018 (from the archive address in the transcript header). A group discussion ("BoF"), led by a host addressed as Ben; no full name is stated. Several people from the audience speak. |
| Length | 40 minutes |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — a useful map of the image-building tools and three points that match our design, but it is an old, loose discussion with no decisions |

## The answer first

This is not a lecture. It is a room of Debian people comparing the tools they use to build disk images.
For OneMind it confirms three of our choices: build from a pinned snapshot of the Debian archive, control every random identifier so two builds are identical, and use RAUC with A/B slots for updates in the field.
The single most useful thing to do: check that our image build fixes the file system and partition identifiers (UUIDs), because the room names these as a reason two image builds differ.

## What the talk says

- [00:20] The host opens by saying this is a discussion, not a presentation. He is not an image-building expert. He wants people to share the good and bad points of each tool.
- [04:28] live-wrapper (a tool that builds live images, meaning systems that run from a USB stick) has been updated so it no longer depends on vmdebootstrap. vmdebootstrap (an older tool that builds a virtual machine disk image) is about to be removed from Debian.
- [05:06] A maintainer presents debos, a Go program made at Collabora. You describe the image in a YAML file (a plain text recipe): bootstrap a base system, add package sources, install packages, apply tweaks, write a bootloader at a fixed position. The result can be flashed to an SD card.
- [06:53] Someone recommends vmdb2, written by the same author as vmdebootstrap (the speaker says he is still new to it). It also uses a YAML recipe and is described as easy and expressive.
- [07:54] Other tools named: propellor (a configuration management tool that can also turn a host's description into an image), FAI (Fully Automatic Installation, about 18 years old, used by the Debian cloud team, builds disk images and chroot environments), and a tool that puts a whole system into an initial RAM disk (name unclear, see open questions).
- [10:32] The Debian cloud team describes its situation: several tools in use at once (bootstrap-vz, FAI, an OpenStack build script). The team agreed to move everything to FAI, because the cloud images are almost identical and FAI lets them share one base configuration with small per-provider changes. Automation with CI is still in progress. At that time the AWS images were built with FAI, Google's still with bootstrap-vz.
- [12:53] Packer is named as a tool that builds virtual machine images for many cloud providers.
- [14:14] One team explains why it wrote debos. Linaro used an "OS pack" (the general system as one archive) plus a "hardware pack" (board-specific parts) so many images share one base and save storage. live-build, which made the OS pack, became unmaintained. The other tools they tried did not allow enough customising, produced only one image, or needed root; propellor was set aside because it is written in Haskell, and FAI looked hard to customise. Their own tool builds inside a small KVM virtual machine so no root rights are needed.
- [18:20] A speaker gives his conclusion from an earlier talk: writing your own image tool is easy and feels good, which is why so many exist. Years later you collect more use cases and end up maintaining old code you no longer like.
- [19:14] Advice on choosing a tool: ask whether you need images for another processor type than the build machine (cross-building), and whether the tool can also produce just the file system tree for debugging.
- [20:33] A kernel developer wanted a one-command tool to make a Debian image for testing kernels in KVM. He used vmdebootstrap, reported a bug, and was told the tool is more or less dead.
- [21:33] Building without root. The hard part is creating device files (the mknod call) and loop-mounting disk images. libguestfs solves it by starting a small virtual machine behind the scenes; it is powerful but complex underneath. genext2fs can make a simple ext2 file system without root, but the speaker found no rootless way to set up ext4 or LVM in a plain image file.
- [25:04] Which tools also install on bare metal (real hardware)? FAI can, and one speaker says his own script used for official Debian images can too. The standard installer with preseeding (scripted answers) is mentioned.
- [27:29] Calamares and Ubiquity are named as installers you can add to a live image so it can install itself onto the device.
- [32:32] Calamares can only run with its graphical interface for now, not scripted; a session the next day plans a backend-only installer.
- [28:24] Reproducibility (same input gives a bit-for-bit identical image). Problems named: writing into a mounted ext file system is not repeatable, and file system and partition UUIDs are random by default. One person thinks mke2fs lets you set the UUID, but does not know of a tool that does this. At [33:17] another confirms gdisk lets you set GPT partition UUIDs. The claim that ext cannot be written reproducibly is disputed: an ext file system can be generated reproducibly if you do not mount and write into it.
- [30:37] Tails is given as a working example: it uses SquashFS (a compressed read-only file system), whose reproducibility is called mostly solved, and builds from snapshots of the Debian archive so the inputs are fixed. The build runs inside a Vagrant virtual machine whose own base image is not reproducible; they accept that.
- [31:51] Cross-building: debos runs its build on amd64 and is meant to produce images for any architecture; the team uses it for ARM.
- [34:36] Updates in the field. OSTree is explained as working like git for a root file system, with atomic updates and rollback; debos supports it. casync is named. The FAI speaker counters that for cloud and most embedded devices people simply rebuild and write the whole image. At [37:30] one person says many projects are slowly standardising on RAUC with A/B partitions, and that he thinks RAUC recently gained casync support.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Build from snapshots of the Debian archive so inputs are fixed | Take — we already do this | Image build (root file system) | Tails does the same to get identical images. Our base build pins snapshot.debian.org and has a reproducibility check. |
| Set file system and partition UUIDs explicitly in the image build (mke2fs UUID option, gdisk partition GUIDs) | Take — verify | Image assembly, installer image | The room names random UUIDs as a cause of non-identical images. (our note) Also fix the ext4 hash seed; check our release build script does both. |
| Keep RAUC A/B as the update engine | Take — we already do this | Updates | One audience member said in 2018 that many projects were converging on RAUC. (our note) It supports our decision. |
| Split the image into a shared base plus a per-board hardware layer | Adapt | Board support (x86, Raspberry Pi 5, Jetson) | The "OS pack plus hardware pack" idea keeps one tested base and small board parts. (our note) Keep our base identical across boards and put only board-specific parts in the per-board layer. |
| Produce the plain file system tree as a build output next to the disk image | Take | Image build, debugging | Makes it easy to inspect what went into an image without unpacking it. |
| Resist growing our own image tool beyond need | Watch | Image build scripts | The warning from the room: home-made tools are pleasant at first and a burden later. (our note) Compare our scripts with mmdebstrap plus systemd-repart or debos before adding large features. |
| Rootless image builds (libguestfs or a throwaway VM) | Watch | CI runners | Useful if CI runners must not run as root. Not urgent while we build in containers. |
| OSTree as update system | Not for us | Updates | (our note) We chose RAUC A/B with signed bundles; the talk gives no reason to change. |

## Debian packages, tools and commands named

- live-wrapper — builds live images — being updated; packaging status not stated
- vmdebootstrap — older VM image builder — said to be about to leave the archive
- vmdb2 — its successor, YAML recipes — presented as available
- debos — Go image builder with YAML recipes, from Collabora — not stated whether in Debian
- fakemachine (name not spoken clearly) — KVM helper debos uses to build without root — UNCERTAIN
- propellor — configuration management in Haskell that can build images — not stated
- FAI — Fully Automatic Installation; images and bare-metal installs — used by the Debian cloud team
- debirf — whole system in an initial RAM disk — UNCERTAIN, name was garbled
- bootstrap-vz — cloud image builder — said to be no longer developed
- OpenStack image build script — used for Debian OpenStack images — not stated
- Packer — VM images for many clouds — a speaker says he maintains the package
- live-build — live image builder — described as unmaintained at that time
- Linaro image tools — OS pack plus hardware pack — not stated
- xen-create-image — simple VM image maker — UNCERTAIN, name was garbled
- libguestfs — edit disk images without root — not stated
- genext2fs — make an ext2 file system without root — not stated
- mke2fs, gdisk — file system and partition tools that accept a chosen UUID — not stated
- debian-installer preseeding — scripted answers for the standard installer — Debian
- Calamares, Ubiquity — graphical installers for live images — not stated
- SquashFS, Vagrant, libvirt/KVM — used in the Tails build — not stated
- OSTree, casync, btrfs — update and snapshot techniques — not stated
- RAUC — A/B update tool — not stated

## Open questions and things to verify

- The discussion is from 2018. (our note) The tool landscape has moved: mmdebstrap and systemd-repart did not come up at all and are now common choices. Treat the tool list as history, not as a shopping list.
- UNCERTAIN: the tool that puts a whole system in an initial RAM disk sounded like debirf. The garbled name of the simple image maker at [26:25] is probably xen-create-image. The old build tool the Tails speaker mentions is probably live-build.
- UNCERTAIN: the debos presenter's name for the rootless helper was not clear; fakemachine is our best reading.
- The statement that RAUC gained casync support was given from memory by an audience member. (our note) Check current RAUC documentation before relying on any delta-update feature.
- Verify in our own build: are the root file system UUID, the partition GUIDs and the ext4 hash seed fixed values?
- Nobody answered clearly which tools can cross-build other than debos (which builds on amd64 using emulation).

## One line from the talk

"it's usually just easier to write your own tools"
