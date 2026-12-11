<!-- SPDX-License-Identifier: Apache-2.0 -->
# Cross-Compiling Debian from Scratch

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=81Lv4REoKBk |
| Event and speaker | DebConf5 (2005), per the archive link in the transcript header; speaker Timo Savola of Movial, working on the Scratchbox project (spelling from speech-to-text, UNCERTAIN) |
| Length | 28 min |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — shows the old pain of building Debian for another CPU; Debian 13 now solves most of it natively |

## The answer first
In 2005 a team built a minimal Debian for ARM without using any ready-made ARM Debian binaries, using a tool called Scratchbox. It is a history lesson on bootstrapping a new CPU type. For OneMind it is background for our arm64 boards, not a method to copy.

## What the talk says
- [01:19] Small devices often use CPUs for which no fast build machine exists, so embedded teams cross-compile (build on one CPU type for another). The hard part is not the compiler but the "configure" scripts of each package.
- [03:44] Scratchbox is a contained build environment (a chroot) that hides the cross-compiler behind a normal-looking compiler name, so ordinary build systems work without cross-compile support. It also uses an emulator (QEMU) part of the time and has a patched dpkg.
- [04:55] Their first project, "Crocodile", built Debian for ARM by unpacking ready packages into root images and rebuilding on top. That works but is inflexible, for example for a soft-float toolchain or a C++ ABI change.
- [07:40] The new goal is to build Debian from scratch, in two combined problems: cross-compiling, and starting with no target binaries at all. This would also make it easier to bring up new CPU types.
- [08:44] Only 47 binary packages are needed to run bash, but the source packages behind them pull in a huge tree of build dependencies (X and more). Two tricks cut this: build-only tools stay in the build environment (patched dpkg knows about them), and the C library and compiler come from their own cross-toolchain built with Debian's patches.
- [12:42] Result: about 100 source packages instead of about 200, no circular dependencies, and on the Friday before the talk the essential system for ARM was built. Problems: some test suites fail, Perl needs two one-line fixes, and one database library insists on building Java bindings.
- [16:11] Wishes for Debian policy: a "no tests" build option for every package, possibly a "no docs" option (a Debian developer argues it is useless because of separate build-indep and binary-indep steps), and no Java bindings in core library packages. In Q&A [22:38] he says documentation tools pull the worst build dependencies; at [24:27] he confirms that passing nocheck through the build environment already works for them.
- [11:42] His rule of thumb: you are building "from scratch" if no binary on the target was installed without being built by you. At [21:28] an audience member suggests a framework that generates minimal "microdeb" packages (no docs or templates) for embedded use; the speaker replies that this is a different, easier thing than rebuilding a real Debian.
- [19:24] Future: a new Scratchbox that is not one big tarball and can reuse Debian cross-compilers and the planned multi-arch feature; an experimental port of only the base system to a very small CPU (CRIS, at [19:06]). In Q&A [26:14], big-endian ARM has not been tried; MIPS was tried but did not work yet.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Build arm64 images with native Debian arm64 packages, not a from-scratch bootstrap | Not for us | Image build for Pi 5 and Jetson | Debian 13 already ships arm64 and an official bootstrap path (our note) |
| Use the "nocheck" and "nodoc" build profiles when rebuilding our own .deb files | Adapt | Own .deb packages, CI build time | Same idea as the talk: skip tests to cut build dependencies. The talk doubts the docs option, so use "nodoc" only if it is proven to help (our note: DEB_BUILD_OPTIONS and build profiles) |
| Use the "nothing on the target that we did not build" rule of thumb as a test of how traceable an image is | Watch | Reproducible build, SBOM | Supports our pinned, traceable image story (our note) |

## Debian packages, tools and commands named
- scratchbox, crocodile (their ARM Debian project)
- dpkg, dpkg-buildpackage, DEB_BUILD_OPTIONS (nocheck, nodoc)
- debhelper, autoconf, gcc, glibc, perl, libdb
- qemu, udebs, microdebs, emdebian (heard as "mdebian", UNCERTAIN)
- multi-arch (planned feature at the time)

## One line from the talk
"you can't compile anything from scratch"
