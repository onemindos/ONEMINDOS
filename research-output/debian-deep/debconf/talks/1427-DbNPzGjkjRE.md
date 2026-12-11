<!-- SPDX-License-Identifier: Apache-2.0 -->
# Cross compilers in Debian

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=DbNPzGjkjRE |
| Event and speaker | DebConf13 (from the archive link in the header); speaker not stated in the talk |
| Length | 47 min |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — explains how Debian builds code for another CPU type (cross-building); useful background for our arm64 images, but the 2013 plans are mostly outdated |

## The answer first
The talk is a working session on getting cross-compilers into the Debian archive and making cross-building a normal, supported way to build. It matters to OneMind only as background: we build arm64 and x86 images and may one day cross-build our own .deb packages. (Our note: today Debian handles most of this natively.)

## What the talk says
- [00:30] Plain terms: "build" is the machine you compile on, "host" is where the result will run, "target" is what a compiler produces code for. A normal compiler has all three the same.
- [02:04] Tools are named with a CPU prefix (for example an ARM-prefixed gcc) so the right program runs at the right time. This already worked everywhere in Debian.
- [05:19] Multi-arch lets one machine hold libraries for several CPU types. New dependency markers (":any", ":native") let a package say which CPU's version of a build tool it needs. A command to install build dependencies for another CPU was already in the stable release [06:46].
- [07:04] "Build profiles" (a way to say "build this package without feature X", needed to break circular dependencies when bringing up a new CPU type) were not yet usable; the syntax was still being agreed.
- [10:52] A meta-package (cross-build-essential) pulls in the C and C++ cross-compilers and C library for the target CPU, and the sbuild tool already knows to install it. Cross-compilers then lived outside Debian (a side archive, plus Ubuntu).
- [16:22] Two ways to build a cross-compiler: a long multi-step bootstrap (Ubuntu's approach, works on today's build machines) or a shorter one that builds the compiler against the target's ready-made libraries (needs multi-arch support in the build farm). The group debated uploading the Ubuntu-style packages now and switching later.
- [30:18] Questions: which pairs to support (download statistics show most people want x86-64 to ARM [32:23]), keeping the normal compiler separate from cross-compilers so one failure does not block uploads [30:42], and a build farm may have no network, so fetching extra source during a build is not allowed [27:04].
- [03:21] A gap: anything using GObject introspection (much of the GNOME/GTK stack) could not be cross-built yet, because no cross version of the scanner tool existed [03:24].
- [34:33] The Raspbian team asked for one place to change the compiler's default CPU settings, because they must rebuild the compiler and every package for an older ARM variant (ARMv6) [36:43].
- [42:37] Open problem: packages that build-depend on one specific compiler version cannot yet say which CPU's copy they need when cross-building; two fixes were floated (a translatable-name field, or a substitution variable), and the room disliked the second [44:14].
- [39:18] Multi-arch is great for building a whole distribution consistently, less good for building random upstream code, where a separate root folder (sysroot) is still best [41:19]. A cross-building mailing list was about to be created.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Build arm64 .debs for Pi 5 and Jetson on native arm64 runners or in QEMU, and use Debian's own cross-build support only where a package is slow | Watch | CI, own .deb packages, arm64 images | The talk shows cross-building works through sbuild and build-dep with an architecture option [11:35]; (our note: dpkg-buildpackage -a and sbuild --host are the current forms, and native builds are simpler and more reproducible) |
| Keep the image builder choosing the target architecture explicitly (one build recipe, one flag) | Adapt | Reproducible image build | (our note) same idea as "build vs host vs target" kept clear [00:30] |
| Archive-level cross-compiler packaging | Not for us | Image build | Debian maintainers' problem; we consume the result |

## Debian packages, tools and commands named
- gcc and binutils (cross versions), cross-build-essential, pkg-config (cross wrapper)
- dpkg, dpkg-cross, apt-get build-dep with an architecture option
- sbuild, buildd (the build farm)
- multi-arch, build profiles, emdebian (cross-toolchain archive)
- glibc (eglibc), LLVM, autoconf
- toolchain-base style cross-toolchain source package (Ubuntu; exact name UNCERTAIN, heard as "Toolchain Base Architecture")

## One line from the talk
"We don't have cross-compilers in the Debian Archive itself."
