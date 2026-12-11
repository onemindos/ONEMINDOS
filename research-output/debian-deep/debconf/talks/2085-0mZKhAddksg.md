<!-- SPDX-License-Identifier: Apache-2.0 -->
# Multiarch - A proposal and an implementation

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=0mZKhAddksg |
| Event and speaker | The archive link points to DebConf5 (2005) and names the speaker as Tollef Fog Heen; the talk itself only says he did this work as his master's thesis and gave a similar talk a year earlier. |
| Length | 35 minutes |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — good history of why Debian puts libraries in per-architecture folders; the feature is long finished and we only use it indirectly |

## The answer first

This talk is the early design of "multiarch": letting one Debian system install libraries for two or more processor types side by side (for example 32-bit and 64-bit PC, or PC and ARM). It was a proposal with patches in 2005; it later became standard Debian.
For OneMind it explains two things we rely on: the `/usr/lib/<arch-triplet>` folder layout, and the ability to install arm64 libraries on an x86 build machine for cross-building. The single useful action: when we need cross-building or a foreign-architecture library on a box, use Debian's multiarch (`dpkg --add-architecture`) instead of a home-made "compat" bundle.

## What the talk says

- [00:00] The speaker has worked on multiarch as his master's degree and says it has moved well beyond where it was a year earlier.
- [01:06] Definition: multiarch means programs for several architectures (processor types) installed and working at once. The main case is an AMD64 PC running a 32-bit browser with a 32-bit Flash plugin while normal tools stay 64-bit.
- [01:39] Scope: only library packages need to be installable side by side. Programs like `ls` or `sed` do not; some exceptions are compilers (GCC), maybe Perl, and things with plugins.
- [02:34] Two parts: a file layout standard and a packaging-system change. Libraries go to folders like `/usr/lib/i386-linux` and headers to `/usr/include/i386-linux` (the form later standardised was the "triplet", e.g. `i386-linux-gnu`; our note).
- [03:09] dpkg (Debian's low-level package tool) normally cannot have two packages with the same name installed. A new control-file field, heard as "Multi-Arch: yes", tells it two architecture versions of the same package can coexist.
- [04:03] A related proposal by the dpkg maintainer (named only as Scott) for "feature dependencies": depend on a named feature instead of a version number, because derivatives (Ubuntu, Progeny) fix things in different versions. No code existed yet. The system itself would also "provide" an arch-OS pair such as i386 Linux.
- [07:12] Audience concern: features add scalability problems, and RPM's mix of version, feature and file dependencies is cited as making dependency solvers (like apt's) very hard.
- [09:18] Sub-architectures (i486, i586, i686) are not targeted; real speed gains are rare except for a few packages such as an optimised libc.
- [10:42] Why bother (security point at 17:18): ia32-libs, a bundle of 32-bit libraries for 64-bit systems, had become one of the biggest source packages, was full of hacks (diversions, misplaced symlinks, FHS breaks), and was not rebuilt for security fixes, so it carried stale vulnerable code.
- [12:31] Other uses: cross-compiling (install ARM libraries on a PC to build against them), running foreign binaries through QEMU (an emulator) hooked into the package system, proprietary plugins, and slimming odd ports. The QEMU path existed in the framework but was untested.
- [16:45] An audience member notes multiarch would also allow slow migrations from one architecture to another, keeping old binaries running meanwhile.
- [17:12] Costs: changes in dpkg, apt, aptitude and the archive tools (dak, the Debian archive software); new user-interface questions with five times as many installable packages; cross-architecture dependencies for things like `sed` where any architecture would do.
- [19:43] Toolchain status: GCC 4 was fixed to pick the right include folder per `-m32`/`-m64`; a glibc patch existed but may not have reached Sarge; binutils and GCC patches were under about ten lines.
- [21:03] Headers need per-arch folders too, because generated files like `config.h` from autoconf differ per architecture. Arch-independent headers stay in `/usr/include`.
- [22:59] Backward compatibility is essential: existing dependency fields must keep their meaning, or a 32-bit libc could be installed on a 64-bit system and break it.
- [27:14] Shared files such as copyright notices: a small dpkg change to reference-count identical files owned by several packages, like directories today, to avoid many extra "-common" packages.
- [23:39] Debate: an audience member asks if a runtime-only fix (teach the dynamic linker `ld.so` where to look) would be simpler. The speaker answers that it breaks with libtool `.la` files and that the file layout is the easy part; dpkg and dependency handling are the hard part.
- [28:27] Status: toolchain mostly ready, maintainers accepting changes, the speaker ran a mixed system all spring without big trouble. LSB and FHS were watching to see how Debian fared. He says the `lib64` approach breaks once more than two ABIs are involved (29:33).
- [32:36] Rollout would need about two release cycles: first upgrade dpkg/apt/libc so they understand the new syntax, then move files. Older dpkg versions might choke on the new field, which he had still to test.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| For any cross-build of arm64 packages on x86, use `dpkg --add-architecture arm64` plus `crossbuild-essential-arm64` (our note) | Take | our own .deb packages, CI | This is the finished form of the talk's cross-compiling use case; Debian native first. (our note) Our CI may build arm64 on an arm64 runner, which is also fine. |
| Never ship a home-made bundle of foreign-arch libraries on the box | Take | image build, Market kits | The ia32-libs story: bundles miss security updates and break the file layout. |
| Make our own .deb library packages (if any) put shared objects under `/usr/lib/<triplet>` and mark them `Multi-Arch: same` (our note) | Adapt | our own .deb packages | Lets lintian pass and keeps cross-building possible. |
| Use `qemu-user-static`/binfmt only in build containers, not on the box image (our note) | Watch | CI, image build | The talk's QEMU idea works but is slow; our board images should stay single-arch. |
| Keep our SBOM and Trivy scan aware of foreign-arch packages if we ever add one | Watch | SBOM, CVE gate | Mixed-arch systems double the package list the scanners must cover. |

## Debian packages, tools and commands named

- dpkg — Debian's low-level package installer — in Debian; the talk proposes changes to it.
- apt, aptitude — dependency-resolving package front ends — in Debian.
- Multi-Arch control field — marks co-installable packages — proposed in the talk (the later real values are `same`, `foreign`, `allowed`; our note).
- ia32-libs — bundle of 32-bit libraries for 64-bit systems — in Debian at the time; the talk's main motivation.
- GCC, binutils, glibc (libc6), ld.so — compiler, linker tools, C library and dynamic loader — in Debian; small patches needed.
- dpkg-shlibdeps (heard as "dpackage shlibs") — computes library dependencies at build time — in Debian.
- debhelper (heard as "deb helper") — packaging helper — named as an example of feature dependencies.
- autoconf, libtool — build configuration tools — mentioned for `config.h` and `.la` files.
- QEMU — CPU emulator — mentioned for running foreign binaries.
- dak — Debian archive software — needs changes (heard as "DAC").
- RPM — Red Hat's package format — compared unfavourably.

## Open questions and things to verify

- The talk is from 2005 (per the archive link). Multiarch actually shipped years later with a different syntax (triplet paths such as `x86_64-linux-gnu`, field values `same`/`foreign`/`allowed`); do not copy the talk's syntax.
- "Feature dependencies" as described were a proposal with no code; we believe they never landed in that form (our note, verify).
- Whether the glibc patch reached Sarge: the speaker was unsure.
- The speaker's name comes only from the archive filename; "Tone" at the end is probably a mishearing of his first name. UNCERTAIN.
- "Progeny" (a Debian-based company of the time) and "Port Porte Legere" (likely Porto Alegre, DebConf4) are best guesses. UNCERTAIN.

## One line from the talk

"Actually getting the file system right is not the hard part, it's the package."
