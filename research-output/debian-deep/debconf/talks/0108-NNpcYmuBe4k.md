<!-- SPDX-License-Identifier: Apache-2.0 -->
# Cross building

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=NNpcYmuBe4k |
| Event and speaker | MiniDebConf Toulouse 2024; speaker introduced as a Debian developer of about 10 years who works on cross-building (first name garbled, UNCERTAIN), funded in part by an employer (name garbled in captions, UNCERTAIN) |
| Length | 31 min |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — useful for building arm64 packages from an x86 builder, with clear do and do-not rules |

## The answer first
Cross-building means compiling on one kind of machine for another. Debian's normal tools do it with one flag, and about half the archive builds this way. For OneMind, this is the path for our own .deb packages on arm64 (Pi 5, Jetson) without needing arm64 builders. It is not a way to test, though, since the result cannot be run.

## What the talk says
- [01:28] Cross-building means building on one CPU type for another. Main uses: a fast machine builds for a slow one, bootstrapping a new Debian architecture (about once a year), and avoiding compiler memory limits on 32-bit.
- [02:51] Debian terms: "build" is where you compile, "host" is where the result runs. "Target" only matters for compilers.
- [03:34] No special chroot is needed. Pass the host architecture flag to dpkg-buildpackage, sbuild or pbuilder and it usually works.
- [04:08] About 60% of packages have installable cross-build dependencies and about 50% of the archive actually cross-builds. A website lets you check a given source package.
- [05:50] Works well: autotools, CMake, debhelper's dh_auto steps, Meson, pkg-config, Rust crates. Poor: Clang/LLVM and Go (target chosen at run time), Haskell, and anything using help2man or running tools during the build.
- [11:10] Do not cross-build when a native build is easy: configure checks guess, and results can differ. You also cannot run the test suite.
- [11:57] Fixes: drop unused build dependencies; move documentation-only tools to Build-Depends-Indep; mark test-only dependencies with the nocheck profile; use the :any form for Python; mark helper packages Multi-Arch foreign; use the cross-aware pkg-config and compiler variables.
- [14:16] libtool-bin does not work for cross builds, because it ships a ready-made libtool for the build machine. Avoid configure checks that run a test program (AC_RUN_IFELSE); there are usually compile-only alternatives ([16:55]).
- [22:39] Q and A on man pages made by help2man: record the output once and ship it (fine for architecture-all packages), or build twice ([25:50]), or depend on yourself under the cross profile ([26:35]).
- [30:19] A new wrapper package (cross-exe-wrapper, name UNCERTAIN) runs foreign binaries through QEMU user mode during a cross build and passes through on native builds.
- [27:48] An audience member says the hard part is often co-installability of build dependencies for both architectures, and that Debian is a good base for embedded build environments.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Build our own arm64 .debs by cross-building with sbuild on x86 CI (our note) | Adapt | Own .deb packages, CI | Saves needing arm64 runners (our note); no real-board tests exist yet anyway |
| Write our packaging to cross-build: use dh_auto steps, no help2man at build time, doc tools in Build-Depends-Indep (all from the talk) | Take | Packaging of capability gateway and Go daemon kits | Keeps both architectures buildable from one source |
| Still run native arm64 builds for final release packages (our note; the talk says prefer native when easy) | Adapt | Release pipeline | Cross builds cannot run tests |

## Debian packages, tools and commands named
- dpkg-buildpackage, sbuild, pbuilder
- debhelper (dh_auto_configure and friends); a dpkg makefile include that sets up cross compiler and pkg-config variables (exact file name not stated, UNCERTAIN)
- pkg-config, autoconf, CMake, Meson, libtool and libtool-bin
- help2man, GTK-Doc, Sphinx, Doxygen
- Build profiles: nocheck, cross, and a profile that skips GObject introspection (name garbled, UNCERTAIN); Multi-Arch: foreign
- qemu-user, cross-exe-wrapper (name UNCERTAIN)
- tracker.debian.org, codesearch, bug tracker

## One line from the talk
"It's a matter of passing the right flag." (the caption garbles the sentence before it, which is about ordinary chroots working)
