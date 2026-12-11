<!-- SPDX-License-Identifier: Apache-2.0 -->
# Multiarch in Debian: 6 months (or 6 years) on

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=pN9HIe_uYkE |
| Event and speaker | DebConf11 (named in the archive link of the transcript header and by the speaker: "July of 2011"); speaker Steve Langasek (spelled "Langashek" in the header) |
| Length | 47 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — explains the multiarch idea we now rely on for arm64 and x86 builds, and gives a good model for running a big change with a small written spec |

## The answer first
Multiarch lets one machine install libraries for several CPU types side by side. The talk tells how Debian got there and what a package author must do. For OneMind it is background for building arm64 (Pi 5, Jetson) and x86 images from one place, and a useful lesson in how to run a large change.

## What the talk says
- [00:42] The problem is old: Debian had a huge "ia32-libs" package to run 32-bit programs on 64-bit systems. Work on a real fix stalled for years and only moved after 2009.
- [02:09] Timeline: a written package-manager spec in May 2009; fixes to library paths in August 2010; the dpkg change landed in Ubuntu in early 2011 and Ubuntu 11.04 shipped it, off by default, with about a hundred converted libraries. By July 2011 all those patches were sent to Debian, and 135 packages in unstable were ready.
- [05:23] Lessons for any big change: write a spec so people remember what was agreed; cut the scope to one small deliverable (install two shared libraries side by side, nothing more); let others join in by publishing clear docs on a wiki instead of waiting for a committee; a temporary fix lives a long time.
- [11:17] What it gives: cheap emulation (emulate only the one foreign package, not a whole system), cross-building no longer special (a package builds the same way natively or for another CPU), "cross-grading" a machine from one CPU type to another, and cleaner support for binary-only non-free software.
- [20:30] How to convert a library: put files in a per-architecture subdirectory (the name comes from dpkg-architecture), move plug-ins too, split helper programs into their own package, and coordinate with "Breaks" in the package control file.
- [24:36] Three kinds of dependency: a library you link (must match the CPU), a program you run (any CPU will do) and a CPU-specific one. The package being depended on is marked: Multi-Arch same, or foreign (not a library interface, so any architecture can satisfy it).
- [28:29] A live demo cross-built a small package for ARM on an x86 laptop in less time than installing its build dependencies took. Open work: development packages and headers that differ by CPU, and getting the change into mainline dpkg.
- [30:37] Cross-building needs build dependencies split into those that must run on the build machine and those to link against; apt-get build-dep with an architecture option was added for this. The demo was rigged because the -dev packages were not yet marked multi-arch, and headers that differ by CPU still had to be sorted out (33:05).
- [40:27] Next questions are policy, not code: for example, whether a 64-bit image should reuse a 32-bit boot loader. Speaker's tip for newcomers: avoid maintaining libraries.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Build arm64 and x86 images from one pinned recipe and use multiarch cross-building for our own packages (our note: Debian 13 fully supports it) | Take | Image build, arm64 boards | The talk's "cross-build is no longer special" is now normal Debian |
| Mark our own library and helper packages with the right Multi-Arch field | Adapt | Our own .deb packages | Wrong or missing marking breaks installs on mixed-CPU systems |
| Run small spec-first changes: one page of agreed rules, one small deliverable | Take | How we plan big changes (RAUC, TUF, kits) | Direct lesson from the multiarch story (our note: where it applies to RAUC, TUF and kits) |
| Use QEMU user emulation for only the foreign piece when testing arm64 pieces | Watch | CI, no real-board tests yet | The talk's "emulate only what you need" idea; (our note) a cheap test path until we have board hardware |

## Debian packages, tools and commands named
- dpkg (multiarch support), dpkg-architecture, apt, apt-get build-dep with an architecture option
- Multi-Arch field values: same, foreign; Breaks field
- ia32-libs, libc6, libc6-dev, eglibc (glibc), gcc, cross compilers, cmake, pkg-config
- QEMU emulation, chroot, Debian porter machines
- Debian policy and the Filesystem Hierarchy Standard (FHS) exception for multiarch paths

## One line from the talk
"There's nothing so permanent as a temporary solution."
