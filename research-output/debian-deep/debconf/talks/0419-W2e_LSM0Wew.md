<!-- SPDX-License-Identifier: Apache-2.0 -->
# spontaneous cross bulding bof

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=W2e_LSM0Wew |
| Event and speaker | DebConf22 (from the archive link in the transcript header); the session leader's name is not stated in the talk |
| Length | 48 |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — useful background, but we build arm64 natively and do not cross-build, so little of it is actionable (lowered from 3) |

## The answer first
A "cross build" means building software on one kind of computer (say a normal x86 PC) for another
kind (say an arm64 board). This open Q&A session explains Debian's cross-build terms and tools and
where it breaks. In 2022 about half of Debian's packages cross-built; C, C++ and Rust worked well,
Python and Perl mostly, Go packaging and Ruby did not. For OneMind, which ships arm64 images for
Raspberry Pi 5 and Jetson, the lesson is: keep building arm64 images on native arm64 runners (we
already do), and use cross-building only for our own small packages, checked first on crossqa.

## What the talk says
- [00:30] Debian terms: the "build" architecture is the machine you build on, the "host" architecture is where the result runs, "target" is rarely needed. Some upstream projects use these words differently, which confuses people.
- [01:42] If you have a native build setup you mostly already have a cross one: sbuild and pbuilder accept a flag for the host architecture.
- [02:07] crossqa.debian.net regularly tries to cross-build packages and shows results per source package. Salsa CI (Debian's GitLab pipelines) can also test cross-building. Questions go to the debian-cross mailing list or the bootstrap channel.
- [03:23] Architecture "all" packages (the same on every machine) are treated as the native architecture, so they can block cross-build dependencies. Marking them "Multi-Arch: foreign" (architecture does not matter) often fixes this, but is wrong if the package exposes architecture-specific behaviour. Do not add it blindly.
- [07:19] State by language: C/C++ basically work; Go cross-builds outside packaging somewhat, but Go package builds did not; Ruby did not work; Python and Perl work in principle (Perl extension modules should build-depend on perl-xs-dev); Rust works well thanks to its maintainers; Haskell: the compiler itself was cross-built, libraries probably do not work; Free Pascal does not work today (packages would need to pass the target to its compiler).
- [10:32] Python works mostly, especially with the automatic handling in debhelper and dh-python. Extensions need two build dependencies: the host-architecture libpython dev package and the python dev package in "any" or native form (the exact names were garbled; UNCERTAIN).
- [13:39] The "multi-arch interpreter problem": a pure Python/Perl/Ruby module that loads a C extension cannot pass the needed architecture down if it is "all". The workaround is to make it "any" (often with Multi-Arch: same) even though the files are identical everywhere.
- [16:16] GObject introspection (generates bindings by loading a library at build time) cannot cross-build, because the build machine cannot run host code. Other build systems such as Yocto and PTXdist use QEMU for this. Suggested route: a build profile that skips the bindings.
- [18:24] Build profiles: "nocheck" is added automatically when sbuild or pbuilder cross-build, because tests cannot run; a "cross" profile lets maintainers add dependencies needed only in cross builds.
- [20:55] Build dependencies resolve to the host architecture by default; Multi-Arch: foreign packages use the build architecture; adding ":native" forces the build architecture.
- [22:05] Why bother: about 300 source packages must cross-build to bootstrap a new architecture; it is faster and handy for embedded ports; and it uncovers tooling bugs. Cross-building slow 32-bit ports, then accepting results that pass autopkgtest, was floated as an idea.
- [25:40] Roughly 50% of packages cross-built; the biggest blocker is unsatisfiable dependencies. Big transitions (Qt5 to Qt6 is the example) break cross-building again, so the number plateaus.
- [28:00] A tool that needs itself at build time (for example a documentation generator): either build twice, as he says is done for PAM, or use a `cross` profile so the build uses the system copy of the tool. No debhelper support; it is the maintainer's job.
- [32:09] Native bootstrap (build everything from a tiny binary seed, as GNU Mes and Guix do) differs from cross bootstrap (jump to a new architecture using another one's binaries).
- [37:06] LLVM use as a build dependency does not work for cross builds, because llvm-config is incompatible and upstream declined to ship a pkg-config file.
- [40:03] Demo: on crossqa a typical failure is "exec format error": a helper tool was compiled for the host and then run on the build machine. Fix: compile helpers with CC_FOR_BUILD (autotools), `native: true` (Meson); CMake is harder.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Build arm64 images and run their tests on native arm64 runners | Take | Image build, CI | We already do this (arm64-efi and rpi5 on arm64 runners); avoids the cross-build gaps the talk lists |
| Build our own Go daemon and CLI with Go's own cross-compiling, outside Debian package builds | Adapt | Go daemon and CLI packaging | Talk says Go cross-building works "somewhat" outside packaging but package builds do not work (our note: our Makefile already builds static arm64 binaries this way) |
| If we cross-build any own .deb, use `sbuild --host=arm64`, which adds the nocheck profile, then run its tests natively | Adapt | Our own .deb packages (our note) | Tests are skipped in cross builds, so a native test step is still needed |
| Check crossqa.debian.net before adding a Debian package that we might need to rebuild for arm64 | Adapt | Package selection, real-time kernel variant (our note) | Shows quickly whether a rebuild for another architecture is realistic |
| Avoid GObject introspection and llvm-config in our own build-time dependencies | Watch | Wayland desktop, local AI (llama.cpp) (our note) | Both are named as cross-build blockers; matters only if we ever cross-build those parts |
| Use Multi-Arch fields correctly in our own packages | Take | Our own .deb packages (our note) | Wrong "foreign" or "all" breaks installs on mixed-architecture systems |

## Debian packages, tools and commands named
- dpkg — Debian's package tool; defines build, host and target architectures — in Debian.
- sbuild, pbuilder — clean package builders with a cross-build flag — in Debian.
- crossqa.debian.net — Debian's cross-build test service — Debian service.
- Salsa CI — Debian GitLab pipelines with a cross-build test — Debian service.
- gem2deb, ruby-bundler — Ruby packaging tools blocking Ruby cross builds — in Debian (transcript says "gem2dap" and "Bundler"; names UNCERTAIN).
- perl-xs-dev — virtual package proposed for Perl extension modules (transcript says "Perl-XS-Def"; name UNCERTAIN).
- debhelper, dh-python, libpython3.x-dev, python3.x-dev — Python build tools — in Debian.
- GObject introspection — library binding generator — in Debian; not cross-buildable.
- Build profiles: nocheck, cross, nogir — switches that change what a package builds — in Debian.
- QEMU — emulator used by Yocto and PTXdist for build-time steps — named.
- autopkgtest — Debian's package test runner — named as a possible acceptance check.
- popcon — popularity contest data, used to choose packages for cross QA — in Debian.
- LLVM, llvm-config, pkg-config — compiler suite and its config helpers — in Debian.
- CC_FOR_BUILD (autotools), Meson `native: true`, CMake — ways to compile build-machine helpers.
- libgcc-s1 — runtime library whose version skew blocked cross builds in the demo — in Debian.

## Open questions and things to verify
- The talk is from 2022. The 50% figure, Go and Ruby status, and the LLVM position may all have changed; check crossqa for current numbers.
- The leader is not named in the transcript. "Johannes" is credited with the Salsa CI cross-build job, and a name heard as "Grigora" with Perl work (UNCERTAIN).
- Example package names in the demo were garbled ("T world", "deal", "make count table"); UNCERTAIN.
- "nogir" as the profile name is inferred from the garbled "no GIR"; check the build profile spec page.
- (our note) If we ever cross-build our image root file system instead of building on arm64, mmdebstrap would need qemu-user and binfmt-support for maintainer scripts; confirm before choosing that path.

## One line from the talk
"target is the thing you never need unless you know what you're doing"
