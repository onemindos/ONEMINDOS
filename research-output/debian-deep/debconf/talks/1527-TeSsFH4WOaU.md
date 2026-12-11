<!-- SPDX-License-Identifier: Apache-2.0 -->
# Multiarch packaging workshop

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=TeSsFH4WOaU |
| Event and speaker | Steve Langasek (named by the host at the start); the archive link files it under DebConf12 (2012) |
| Length | 47 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — explains the Multi-Arch field well; useful when we package our own .debs for both x86 and arm64, but mostly 2012 transition detail |

## The answer first
Multiarch is how Debian lets packages from more than one CPU type (for example amd64 and arm64) live on one system without clashing.
For OneMind it matters in two places: our own .deb packages should carry a correct `Multi-Arch:` line, and our build machines can use multiarch to cross-build arm64 packages on x86.
The single most useful lesson: `Multi-Arch: same` means "one copy per CPU type can sit side by side" (libraries); `Multi-Arch: foreign` means "any one copy serves everyone" (command-line tools).
Most of the rest (pre-dependencies, compat level 9, squeeze/wheezy upgrades) is history.

## What the talk says
- [00:15] The speaker says multiarch is not hard, it only breaks old assumptions. He walks through the Debian wiki page on multiarch implementation rather than slides.
- [01:39] Multiarch means installing packages of several architectures (CPU types) on one system. Each architecture gets its own library folder (a "triplet" path such as lib/x86_64-linux-gnu), so everything agrees where files live. Uses include cross-compiling (building for another CPU) and emulation, not just 64-bit plus 32-bit PCs.
- [03:56] The Multi-Arch field names were not user-tested and confuse people. `same`: the package is co-installable and satisfies dependencies only of packages of the same architecture. `foreign`: one copy satisfies dependencies of packages of any architecture.
- [05:13] Example: a library like libpng is `same`, because a program must load the library built for its own CPU. rsync is `foreign`, because callers just run the program and do not care which CPU it was built for; this helps cross-building the kernel, which needs rsync.
- [09:03] `foreign` packages still have an architecture (unlike Architecture: all, which has no compiled code). Packages can be converted in any order, which made the work "massively parallel": patches were sent to the bug tracker and things started working once enough landed. He says this let ia32-libs (a big bundle of 32-bit libraries) go away.
- [13:50] `same` packages are co-installable (one per architecture, files in separate folders); a `foreign` package is not, so only one copy is ever installed. He notes a `foreign` package is usually the one you never install a foreign copy of.
- [14:19] `Multi-Arch: allowed` exists in the spec but, at the time, the archive could not make real use of it.
- [15:10] For a program package: ask whether its interface is architecture-neutral and whether anything depends on it; if yes, add `Multi-Arch: foreign`. Example: a PAM helper package (`-bin`) split out for this reason.
- [16:45] For libraries, the easiest path is debhelper's `dh` with compat level 9, which puts libraries in the multiarch folder for autotools builds. Steps: raise compat, add a pre-dependency (multiarch-support, an upgrade safety net), fix .install files, use dh-exec where a target path needs the architecture name.
- [19:01] An audience member says CMake "just works" because Debian's CMake package carries that knowledge. He explains why the change was not made automatic: it moves files one folder deeper and breaks existing .install globs.
- [23:09] In debian/rules, replace hard-coded usr/lib with DEB_HOST_MULTIARCH and make sure that variable is set; an audience member points to dpkg's architecture.mk include, which he personally dislikes as an interface.
- [25:00] An odd rule: an Architecture: all package that should satisfy foreign dependencies must still be marked `foreign` explicitly, because packages like `python` hide architecture-specific parts behind an "all" package.
- [28:41] Surprise side effect: build systems that search the disk for libraries (he names PHP and Python build systems) broke when libraries moved, so conversions need rebuild checks of reverse dependencies.
- [30:25] Real example: his freetype packaging shows only small multiarch changes; the -dev package was not yet `same` because of freetype-config. At [35:42] the demo programs are not marked `foreign` because nothing depends on them, and at [36:21] he installs the i386 demos on amd64 to show that leaf packages need no changes (only the packages being depended on need annotating).
- [32:53] The pre-dependency is a debhelper variable that expands to multiarch-support, a small transitional glibc package; he expects it to be phased out after wheezy releases [34:32].
- [37:51] Installer udebs (small packages for the Debian installer) generally do not use multiarch paths.
- [40:13] Questions: plug-ins such as LD_PRELOAD libraries, PAM and NSS modules should ideally install for every active architecture, and multiarch had no answer yet. At [42:17] he says backports to older releases need the multiarch changes taken out of the .install files. Identical config files shared by two architectures are reference-counted by dpkg; differing ones need architecture-specific paths.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Add a correct `Multi-Arch:` line to each of our own .deb packages: `foreign` for CLI/daemon packages that others depend on, `same` for any shared library | Take | Our .deb packages | Lets apt mix architectures cleanly, for example in cross-build roots; lintian and multiarch hinters flag missing fields (our note) |
| (our note) Cross-build arm64 .debs on x86 CI with `dpkg --add-architecture arm64` and `apt-get build-dep -a arm64` when a native runner is not available | Watch | CI, arm64 images (Pi 5, Jetson) | Multiarch is what makes Debian cross-building work; we may prefer native arm64 runners for speed and accuracy (our note) |
| Never hard-code usr/lib in our packaging; use DEB_HOST_MULTIARCH | Take | Our .deb packages | Keeps one packaging recipe correct on both x86 and arm64 |
| Do not enable foreign architectures on the box itself | Adapt | Read-only root image | A box needs only its native architecture; extra architectures grow the image and the SBOM for no gain (our note) |
| Pre-dependency on multiarch-support, compat 9, squeeze backport steps | Not for us | — | 2012 transition detail; modern debhelper handles it (our note) |

## Debian packages, tools and commands named
- dpkg — Debian's low-level package tool; implements multiarch and file reference counting — in Debian
- apt (apt-get install pkg:arch) — package manager; resolves cross-architecture dependencies — in Debian
- debhelper (dh, compat level 9) — standard packaging helper — in Debian
- dh-exec — lets .install files substitute values like the architecture name — talk says you can build-depend on it
- multiarch-support — transitional package from glibc used as a pre-dependency — talk describes it in the archive at the time
- dpkg-buildflags, architecture.mk (from dpkg) — build flag and architecture variable helpers — in Debian
- DEB_HOST_MULTIARCH — build variable holding the triplet path name
- libpng, rsync, freetype (libfreetype6, libfreetype6-dev, freetype2-demos), PAM, python, ksplice — examples used
- ia32-libs — old bundle of 32-bit libraries that multiarch replaced
- cdbs, autotools, CMake — build helpers/systems discussed
- mklibs — installer tool that may have had trouble with multiarch paths (speaker unsure)
- authbind — LD_PRELOAD helper raised in questions

## Open questions and things to verify
- All release details (squeeze, wheezy, compat 9, pre-depends) are from 2012; since then debhelper compat levels have moved on and multiarch-support was retired (our note). Check current debhelper docs before acting.
- Has the plug-in problem (PAM/NSS modules for all active architectures) been solved since? The talk says it was open.
- Does our CI build arm64 .debs natively or by cross-building? This decides whether multiarch cross-build setup matters to us (our note; not checked in the repo).
- "Wookie" was heard as the person who asked for the workshop; likely Wookey, a Debian cross-building developer. UNCERTAIN.
- "Buxy" / "Rafael" was heard in a comment about makefile snippets; likely Raphaël Hertzog. UNCERTAIN.
- The demo failed to install some foreign packages (rsync:i386, a ksplice package) because their dependencies were not yet converted; this shows conversion was still partial in 2012.
- Do any of our own packages ship plug-ins (for example PAM or NSS modules)? If so, the open plug-in problem from the talk may matter (our note).
- The speaker referenced a talk the hour before on cross-building and freetype-config; that talk is not part of this transcript.

## One line from the talk
"It just completely flies in the face of everything we thought we knew."
