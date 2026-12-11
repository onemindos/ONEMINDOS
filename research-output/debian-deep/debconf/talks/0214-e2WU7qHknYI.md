<!-- SPDX-License-Identifier: Apache-2.0 -->
# A unified approach for intelligent deployments at the edge

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=e2WU7qHknYI |
| Event and speaker | Speaker Mark Asselstein (name as captioned, spelling UNCERTAIN), Principal Technologist in the open source group at Wind River. Event: DebConf24 (2024), from the archive link in the transcript header; the speaker says it is his first DebConf. |
| Length | 48 min |
| Area | update |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 4 — a company announces a Debian-derivative edge distro built with mmdebstrap, ostree-style updates and k3s; close to our own design and a useful comparison |

## The answer first
Wind River announces "Elixir", a Debian derivative for edge devices. It builds images from Debian packages with mmdebstrap driven by a manifest file, and demos a k3s image in under seven minutes. This is almost our own approach, so it is a good reference to compare against. The talk is part sales pitch, so the details are thin.

## What the talk says
- [03:44] Wind River's StarlingX cloud project had to leave CentOS after Red Hat changed CentOS in late 2020. The team picked Debian, ported missing packages and added OSTree (image-style atomic updates). It now runs on thousands of 5G radio nodes. [06:53] Only the user space comes from Debian; the kernel still comes from Yocto.
- [08:57] Edge device challenges: many CPU types and variants, little storage, RAM and power, cross-development from a laptop, updates that must never brick a device (A/B fallback), and vendor boot loaders with heavily patched kernels.
- [16:17] A home Wi-Fi router is the model: one whole firmware image is sent and swapped with A/B, not package by package.
- [17:20] Yocto (a source-based distro builder) fits these needs but has a steep learning curve, long builds and heavy compute. Mixed vendors also mean several SBOMs and CVE trackers [23:43]. [21:00] Meanwhile PowerPC and MIPS faded, new designs are 64-bit, UEFI or U-Boot is common, and ARM64 build machines exist.
- [23:20] SBOM (bill of materials) rules in the US and EU push companies toward one supplier and one SBOM trail.
- [24:42] Elixir: Debian with very few modified packages (mostly branding), built and maintained with GitLab CI. Changes are meant to go upstream. Its tools take a manifest naming the package source, architecture, package list, hooks, disk layout and formatting.
- [30:28] Demo: mmdebstrap builds the root filesystem, hooks partition the disk and install k3s, and the image boots in a VM with a single-node k3s running in about seven minutes.
- [36:30] They wrote apt-ostree, a rough equivalent of Red Hat's rpm-ostree, so a system can take image updates or package changes; they hope to give it to Debian. In Q&A: no LVM, usually one disk, and SBOM work in Debian is something they expect to join.
- [37:18] Elixir plans a first general release in September, with a bigger announcement at Open Source Summit. Its hook model is meant to let other update systems be added besides OSTree.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Compare Elixir's manifest-driven mmdebstrap build with our pinned-snapshot image build; watch for ideas on hooks and disk layout | Watch | Image build | Same shape as ours; their repo is public, so we can read it before building something new |
| Keep our RAUC A/B updates; do not adopt ostree or apt-ostree | Not for us | Updates | (our note) We already have A/B with signed metadata and health-checked rollback; a second update system adds risk |
| Note that a k3s-on-Debian image in minutes is now a standard demo; make our own image build time and a one-command VM boot a visible goal | Adapt | CI, QEMU boot tests | (our note) Fast build-boot loops help every train; the talk only shows the demo |
| Single-vendor SBOM argument supports one SBOM per image | Take | SBOM, CVE gate | (our note) The talk argues for one supplier and one SBOM trail; one SBOM per image is our choice |

## Debian packages, tools and commands named
- mmdebstrap, k3s, OSTree, apt-ostree (their own tool), rpm-ostree (Red Hat)
- Yocto / OpenEmbedded, StarlingX, Zephyr, GitLab CI, Salsa CI
- UEFI, U-Boot, SBOM, debian-cd (named as a place for SBOM work)
- musl vs glibc, sysvinit vs systemd (as edge customisation examples)

## One line from the talk
"Pretty much whatever you ship today is going to have bugs in it."
