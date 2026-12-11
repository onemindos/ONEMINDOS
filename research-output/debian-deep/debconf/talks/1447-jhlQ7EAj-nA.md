<!-- SPDX-License-Identifier: Apache-2.0 -->
# buildd / wanna-build bof

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=jhlQ7EAj-nA |
| Event and speaker | DebConf13 (from the archive link in the transcript header); speaker not stated in the talk |
| Length | 41 min |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 1 — a 2013 discussion of how Debian runs its own build farm; little we can use for a single-image OS |

## The answer first
This is a "birds of a feather" (open discussion) about how Debian auto-builds packages for every architecture. It is about a large build farm, not about making one OS image.
The one useful lesson: build in a throwaway, clean root made from a tarball, and keep failure evidence for a short time.

## What the talk says
- [00:18] wanna-build is the central database that tracks, for each architecture, which packages still need building. It syncs with the archive about every 15 minutes. A build daemon ("buildd") on each machine picks work from it. Full build logs are public, except for security builds.
- [01:35] Building is a shared duty: maintainers and "porters" (people who adapt Debian to one architecture) both help when a build fails.
- [03:27] Builds happen in a clean "chroot" (a sealed copy of a system). The chroot holds only main and contrib packages, never non-free ones, which surprises people.
- [05:00] The team had moved to sbuild (the build tool) upstream version 0.64, with 18 small local patches. Their top goal is that it runs 24 hours a day without attention.
- [05:36] LVM snapshots (a disk trick to get a fresh chroot fast) froze machines, worst on ia64. Btrfs was worse. They switched to unpacking a tarball into a chroot each time, with a fast ext4 mode that risks data on a crash.
- [08:00] Multi-arch in buildds (needing a 32-bit package while building on 64-bit) was asked for. The answer was "send working patches". The worry: apt might pick the wrong architecture. Idea: allow it only for packages that ask for it in their source file.
- [26:00] Anyone can read the wanna-build database, and a "--simulate" mode lets you try the take-a-package step without changing anything, which helps debugging.
- [19:41] Before a build, installability of the build dependencies is checked by making a fake package list and asking whether it is installable; build-essential is assumed always installable so one broken upload does not stall every build.
- [32:57] Throwaway chroots cost disk space (about five gigabytes per build with an LVM snapshot), which is why failed-build evidence could not be kept long.
- [21:00] Someone asked to rebuild packages automatically when a "Built-Using" input changes. The team feared the extra load and said the release team owns that call.
- [30:32] A maintainer asked to keep artifacts from failed builds (core dumps, config logs, the preprocessed source after a compiler crash). The team agreed it makes sense but disks fill up; keeping them for days was floated.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Build the image in a fresh root made from a pinned tarball, discarded after each run | Adapt | Image build (mmdebstrap-style) | Same lesson the Debian team learned the hard way: throwaway tarball roots beat LVM/Btrfs snapshots |
| Keep failure evidence (logs, config logs) for a few days in CI | Adapt | CI on GitHub Actions | The talk shows flaky builds are hard to debug without saved artifacts |
| Run a wanna-build style farm | Not for us | none | We build one image, not tens of thousands of packages |

## Debian packages, tools and commands named
- sbuild, buildd, wanna-build (the build database)
- LVM snapshots, Btrfs, tarball chroots
- apt, aptitude, dpkg
- dose-builddebcheck (UNCERTAIN: "Edos build check", superseded by "libdose")
- Built-Using field, Multi-Arch

## One line from the talk
No direct quote used; the talk is an open discussion with no short quotable line.
