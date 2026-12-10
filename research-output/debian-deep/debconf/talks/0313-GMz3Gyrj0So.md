<!-- SPDX-License-Identifier: Apache-2.0 -->
# Isar - Building Images with the Power of Debian

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=GMz3Gyrj0So |
| Event and speaker | The archive link in the transcript header points to DebConf23. Two speakers: one introduced with a name heard as "Bogdan" (UNCERTAIN; company name garbled) and Tobias, who says he works for Siemens. |
| Length | 45 minutes |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — shows how industry builds Debian-based product images in layers with real-board tests; confirms our direction, but we should not switch build tools |

## The answer first

Isar is a tool that builds complete Debian-based product images: it compiles your own software into Debian packages, installs them with stock Debian packages into a root filesystem, and writes one flashable image. Siemens uses it for industrial products, with shared "layers" for hardware support, real-time kernels, updates and Secure Boot.

OneMind already has its own image pipeline, so we should not adopt Isar. The most useful thing to take is the shape: split the image recipe into reusable layers pinned by commit, always build our own software as real Debian packages in a clean builder, and copy the idea of testing images on real boards with LAVA.

## What the talk says

- [00:44] Isar was first shown at DebConf in 2017 and again in 2021. This talk is a refresh: what is new and what real projects look like.
- [02:07] What it is: an open-source project that uses BitBake (the task engine from the Yocto embedded-Linux project) with its own recipes to build Debian-based products. The flow: build source packages, build binary packages, put them in an apt repository, bootstrap a root filesystem, customise it, produce the image.
- [03:18] Why another tool: they need four steps in one place — compile, bootstrap, customise, create image — described in one language and run on demand.
- [04:36] Products are built by several teams or companies (chip vendor, module vendor, product team). Layers (stacked sets of recipes, each in its own repository) let each party add its part without copying the others.
- [07:46] Product families: many boards may share most of their code. The dependency system lets them share recipes, so a bug is fixed once.
- [08:44] Other image tools were reviewed. Most left out compiling and expected the user to bring a ready apt repository. The speakers see that as the point where repeatability is lost, so automated, checkable compiling was a hard requirement.
- [10:43] BitBake covered about 80% of their needs and many engineers already know it. They wrote classes for dpkg-buildpackage, sbuild and automatic "debianization" (wrapping a plain source tree as a Debian package). Its weakness: it does not understand Debian's package metadata by itself.
- [12:16] Images are written with wic (Yocto's disk-image tool). The core also archives the binary and source packages used, for later rebuilds and licence checks. Tests run on a GitLab server with the Avocado test framework (heard as "color", UNCERTAIN); Jenkins and Azure also work.
- [14:23] Their BitBake changes are upstream; they use it unpatched. Next goal: make BitBake understand Debian metadata natively. First step is to see inside apt's choices — which package, which version, why, from which index — probably by changing python-apt.
- [16:37] Uses: factory images flashed onto boards; VM and container images; developer VMs where build dependencies come from the product's own apt repository. IT users are rare because BitBake and Debian packaging both take time to learn.
- [21:27] Siemens view: Debian gives ready packages, community quality control and long-term security updates. On top they add kernel and boot loader patches, over-the-air updates, Secure Boot, product settings and closed applications.
- [24:22] A typical project: Isar at the bottom, two or three shared layers (board support, real-time kernel, update system), and a thin product layer on top. Base layers can sometimes be published as open source.
- [25:50] Open layers named: meta-isar (examples for QEMU and Raspberry Pi), xenomai-images (the Xenomai real-time kernel, with an advanced CI), isar-cip-core (Civil Infrastructure Platform, a Linux Foundation project: updates, Secure Boot, kernels supported up to 10 years), and the layer for the Siemens IOT2050 arm device, which integrates SWUpdate (an over-the-air update tool) and Secure Boot.
- [29:30] kas is a tool that reads one YAML file naming the distro, the target image, the machine, and each layer with its exact commit. kas-container runs the whole build inside a container, so the host only needs a container runtime. A CI build can be one command.
- [32:20] Caching: ccache for compiled code, and BitBake's shared-state cache for finished build steps. Scripts save and restore that cache between CI runs, for example in a cloud storage bucket.
- [34:31] The Xenomai CI builds several kernels and architectures in parallel on a scaled-out Kubernetes cluster, then deploys images to real hardware with LAVA (a system for automated tests on real boards).
- [35:27] Summary: Isar is a bridge for downstream changes until they can go upstream, plus a way to add proprietary parts.
- [36:36] What Debian could do better: "snapshot support" does not work well under load (UNCERTAIN: the service is not named; most likely snapshot.debian.org) and they are discussing how to help; Debian packaging is hard to learn and tutorials are partly out of date; a few times a year tightly linked packages (the example given is libgcc and glibc) are out of step for two or three days.
- [40:14] Asked for the main strength, the speakers say: it covers all four steps in one scripted, repeatable place, it scales from one image up to product families with several stable branches, and it relies on stock Debian wherever possible, building from source only where a change is needed.
- [43:17] Output: you choose the image type in the recipe. Usually one complete file (partition table, boot loader, device trees, kernel, root filesystem) to flash; also VM images, containers, or plain tarballs.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Do not switch our image build to Isar/BitBake | Not for us | Image build | We already have a pinned, reproducible pipeline. BitBake adds a second system to learn; the speakers themselves say the learning curve is steep. |
| Keep building our own software as real .deb packages in a clean builder (sbuild-style), published to our own apt repository, never copied in by hand | Take | Our .deb packages, kits | The talk's main point: skipping proper compile-and-package is where repeatability is lost. (our note) Some of our packages are made outside a clean Debian builder; worth checking each. |
| Keep the image recipe in layers (base, board, role, product) each pinned by commit in one manifest file | Adapt | Image assembly, board definitions, version lock file | We already have rootfs layers and a version lock. The kas idea adds: one small file that fully names a build target. |
| Plan for snapshot.debian.org being slow or down: keep our own mirror or cache of the pinned snapshot | Take | Image build inputs | The speakers report load problems with "snapshot support" (service not named; we read it as snapshot.debian.org). Our builds depend on it. (our note) A local caching proxy or a mirrored copy removes the risk. |
| Archive the exact binary and source packages of every release | Take | Release process, SBOM, licence tracking | Needed to rebuild later and to meet GPL source obligations. (our note) Verify we keep sources, not only binaries and the SBOM. |
| Look at LAVA for automated tests on real boards | Watch | Hardware lab, CI | We have no automated real-board tests yet. LAVA is the tool this industry uses. (our note) It is packaged in Debian. |
| Read isar-cip-core for how others wire Secure Boot, A/B updates and long-life kernels on Debian | Watch | Secure Boot, updates, real-time kernel | A public, working reference from a similar product class. They use SWUpdate; we use RAUC, so compare ideas, not code. |
| Run the whole image build inside a container so the host needs only a container runtime | Take | CI, self-hosted runners | The talk shows this makes CI a one-line job. (our note) Check that every one of our runners builds this way. |

## Debian packages, tools and commands named

- Isar — image build system on BitBake for Debian-based products — not said to be in Debian.
- BitBake — task engine from the Yocto project — not said to be in Debian.
- wic — Yocto tool that writes partitioned disk images — not said to be in Debian.
- apt, python-apt — Debian's package manager and its Python library — in Debian.
- debootstrap — creates a base Debian root filesystem (heard as "dbootstrap") — in Debian.
- dpkg-buildpackage, sbuild — package build tools — in Debian.
- kas, kas-container — configure and run BitBake builds, optionally in a container — not said to be in Debian.
- Avocado — test framework (UNCERTAIN hearing); the speakers helped maintain its Debian packaging.
- ccache — compiler cache — not stated.
- sstate (shared state cache) — BitBake's cache of finished steps — part of BitBake.
- SWUpdate — over-the-air update tool — not stated.
- Xenomai — real-time framework and kernel — not stated.
- LAVA — automated testing on real hardware — not stated.
- snapshot.debian.org — archive of past Debian package states — a Debian service.
- GitLab CI, Jenkins, Azure, GitHub Actions — CI systems mentioned.

## Open questions and things to verify

- First speaker's name and company are UNCERTAIN (garbled). (our note) Isar is maintained by ilbers GmbH and Siemens; check the DebConf23 schedule.
- "Moved from shell scripts to BitBake around 2011" — the year is UNCERTAIN in the transcript.
- The test framework name was heard as "color"; later "avocado" is said clearly. Treat as Avocado, UNCERTAIN.
- The speakers say only "snapshot support"; that this means snapshot.debian.org is our reading. The load problem is from 2023. Check the current state of snapshot.debian.org and whether a faster mirror exists.
- The talk does not show how Isar pins base packages for bit-for-bit repeatable images; unclear how it compares with our approach.
- About a minute near [06:20] is a technical pause; nothing lost that matters.

## One line from the talk

"Our goal should always be to get the things we do upstream."
