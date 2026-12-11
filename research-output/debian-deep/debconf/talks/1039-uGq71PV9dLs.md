<!-- SPDX-License-Identifier: Apache-2.0 -->
# Building Embedded Debian Images with Isar

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=uGq71PV9dLs |
| Event and speaker | DebConf17 (from the archive link in the transcript header). Speakers introduce themselves as "Baurzhan" from a Munich company (heard as "EBS GmbH", UNCERTAIN) and Jan Kiszka from Siemens Corporate Technology (spelling UNCERTAIN); the demo is given by the first speaker (the other hands over to a name heard as "Aran"; UNCERTAIN). An audience member called "Neil" gives a long reply |
| Length | 46 |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — the Q&A gives a clear, Debian-native recipe for image building that matches and sharpens our own plan |

## The answer first
Isar is a build tool from industrial users that makes ready-to-flash Debian images for devices, using Yocto's task runner BitBake as glue but Debian's own binary packages underneath.
The talk itself is early-stage and the demo failed, but the audience reply is the gold: build each customisation once as a real .deb, publish it to a signed apt repository with reprepro, describe a product as one metapackage, and assemble the image with apt inside a throwaway VM or container.
The single most useful thing for OneMind: turn our own pieces (daemon, CLI, configs) into .debs in our planned reprepro repo, and add a "onemind-<role>" metapackage per box role so the image list is just "install this one package".

## What the talk says
- [00:39] Two speakers from industrial embedded Linux: one from a Munich software company, one with ten years at Siemens working on kernel, virtualisation and real-time.
- [01:49] Embedded devices differ from desktops: many kinds of hardware, custom boot, special kernels, size and speed tuning, changed packages, hardware workarounds.
- [03:24] They live very long: devices start with ten years of support, whole installations can run for decades (example: power plants). At the same time devices now look like enterprise systems: mostly x86 and ARM, more power, connectivity, security, containers.
- [05:14] The common answer today is to build the whole distribution from source (Yocto-style). They ask why rebuild 100% to customise perhaps 1-10%.
- [05:58] Why Debian: a well-tested binary package feed, broad hardware support, scales from small to large devices, long-term maintenance, and well-documented licences, which matters because shipping devices makes them a distributor of free software.
- [06:56] Requirements: ready-to-run images with no installer step, reproducible at least at image level, and layering so a product family shares common parts with per-device changes.
- [08:20] Isar ("integration system for automated root filesystem generation", named after a Munich river) uses BitBake (Yocto's task runner) to combine: building custom packages, bootstrapping the root filesystem and applying customisations, with layers that can append or override settings, and parallel builds for many targets.
- [09:29] Flow: from Debian's repositories make a build chroot (a separate mini-system folder), build your own .debs inside it with dpkg-buildpackage, bootstrap the target root with multistrap, add kernel and bootloader, install your packages. They build natively (not cross-compiled); for ARM targets this currently runs inside QEMU user emulation, which is slow but fine on big machines. The build chroot doubles as a developer SDK.
- [11:23] Demo: recipes (.bb files) and shared classes (.bbclass); a dpkg class hides "fetch, unpack, build package"; a template layer to copy for your product; an example Raspberry Pi machine config with partition layout. The live build did not complete during the talk (the speaker offered to show it afterwards).
- [21:09] Layers: platform, board and product directories, possibly in separate repos pulled with tools like repo or kas. Goal: the system state is fully described by the list of packages; the speaker prefers packaging every customisation so you can compare a running system against what was intended.
- [26:33] Future work: install custom packages through apt from a local repository instead of copying .debs and running dpkg (in a development branch); support Debian source packages; stop needing sudo; avoid repeating build dependencies that debian/control already states; make small source-package patches easy; version pinning without forking the distribution.
- [31:14] Summary: Isar is mostly Debian with a thin layer on top; they want to share image-building ideas between embedded and Debian communities and attract hardware vendors who now ship Yocto kits.
- [33:08] Audience reply ("Neil", who says he built a similar system and multistrap years ago): use standard Debian tools instead of BitBake. Build packages with git-buildpackage and sbuild, keep one prebuilt bootstrap per release, and stop rebuilding things repeatedly.
- [34:43] He calls removing sudo a red herring: run builds in a disposable VM or container with a real root. He warns that tools running as a normal user can, when they fail, wipe the host's /etc.
- [36:14] Build natively (cross-compile only when you truly must, such as a kernel), build once, publish into a proper repository (reprepro or similar, with signed Release files and suites), then chroot into the bootstrap and apt-install from your sources. Version pinning then becomes easy. His biggest worry: customising core packages so far that you can no longer take Debian's security updates, which long-lived devices badly need.
- [41:19] Reply: their apt branch already builds into a reprepro pool and installs with apt; BitBake is only kept to organise 20-50 customisation recipes. Neil suggests turning every customisation into a package and each product into a metapackage, so "apt install product-A1" is the whole recipe.
- [44:37] Another audience member: fakeroot-style tricks work until they suddenly fail; using autopkgtest's virtualisation backends (run root steps in a VM or container) worked well for him.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Ship our own pieces (Go daemon and CLI, gateway, configs, units) as real .debs in our signed reprepro repo, not files copied into the tree | Adapt | Image build, os/rootfs, planned own apt repo | Our plan already names a reprepro repo with a `+onemind` suffix; extending it to our own code makes "the package list is the system state" true, and SBOM/licence tracking simpler |
| Add one metapackage per role (for example onemind-hub, onemind-worker, onemind-leaf) with pinned Depends | Take | Image assembly, hub/worker/leaf roles | Neil's tip: the image recipe becomes one apt install; roles become reviewable package lists (our note: names are suggestions) |
| Keep using mmdebstrap from a pinned snapshot, never BitBake or a Yocto-style full rebuild | Take (we already do this) | Image build | Our Containerfile builds the tree with mmdebstrap from snapshot.debian.org; the talk confirms binary Debian beats rebuild-everything |
| Never fork a core Debian package unless we must; when we must, keep it in our repo with a version that Debian's security update replaces | Take | Our .deb packages, CVE gate | Neil's warning: heavy forks cut you off from Debian security updates on long-lived boxes |
| Run every root-needing build step in a throwaway VM or container, not on the build host with sudo or fakeroot | Take | CI, self-hosted runners, R530 lab | Protects runners from damage; matches advice from two audience members |
| Use sbuild (with a clean chroot) for our package rebuilds such as llama.cpp and whisper.cpp | Adapt | Own apt repo, local AI models | Debian's own way to build packages cleanly and reproducibly (our note) |
| Look at Isar today as a reference for board layers (Pi 5, Jetson partition layouts), not as our builder | Watch | Board support | Isar has grown since 2017 (our note); its board configs may help, but it adds BitBake we do not need |

## Debian packages, tools and commands named
- Isar — the image build tool presented — not stated as in Debian
- BitBake — Yocto's task runner used by Isar — talk does not say it is in Debian
- Yocto — build-from-source embedded distribution kit — named as the alternative
- multistrap — makes a root filesystem from several repositories — Debian tool, used by Isar then
- debootstrap — makes a minimal Debian root — Debian tool
- dpkg-buildpackage — builds a .deb from a source tree — Debian tool
- git-buildpackage — builds packages straight from git — Debian tool (audience)
- sbuild — builds packages in a clean chroot — Debian tool (audience)
- reprepro — makes and signs an apt repository — Debian tool, used in Isar's apt branch
- apt, dpkg — install packages with and without dependency resolution
- fakeroot — pretends to be root for builds — talk says it did not work well for them
- autopkgtest virtualisation backends — run steps as root in a VM or container — audience tip
- QEMU user emulation — run ARM programs on x86 for native-style builds
- repo, kas — tools to pull several layer repositories — named (kas spelling UNCERTAIN)
- Debian installer "tasks" — metapackage-like groups of packages

## Open questions and things to verify
- The talk is from 2017 (stretch era). Isar has changed a lot since; check its current state (sbuild use, apt repo, signing, reproducibility) before judging it (our note).
- The speakers' names and company were heard through speech-to-text ("Bauzhan", "Jan Kieska", "EBS GmbH", "Siemens Coop Technology"). UNCERTAIN.
- The audience member "Neil" is not fully named; he says he worked on multistrap. UNCERTAIN who.
- Does our image currently install our own binaries as files rather than .debs? If so, how much work is moving them into packages, and does RAUC A/B make this less needed? (our note)
- Should role metapackages pin exact versions, or let snapshot pinning do it? Decide with the update team (our note).
- How Isar handles multistrap was then current; multistrap is now rarely used and mmdebstrap is the usual choice (our note, verify).

## One line from the talk
"stick all the building in virtualization."
