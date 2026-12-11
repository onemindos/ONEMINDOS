<!-- SPDX-License-Identifier: Apache-2.0 -->
# Embedded Debian

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=mymaspBGOJQ |
| Event and speaker | Not stated in the talk. The archive link in the transcript header points to DebConf7 (2007). Several speakers share the stage and are not named clearly (a first name "Neil" is mentioned as the main implementer, UNCERTAIN) |
| Length | 58 min |
| Area | hw |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — the tools are long gone, but the size-trimming ideas (docs, locales, cross-build) match our small-box and arm64 goals |

## The answer first
This is a 2007 report on Emdebian, a Debian sub-project that tried to make Debian small enough for handheld and embedded devices, built by cross-compiling. The tools are obsolete (our note), but the lessons are still true: trim docs and translations, keep one source for packages, and cross-building needs package maintainers to cooperate.

## What the talk says
- [00:21] Goal: keep Debian's tools and packages (apt, dpkg, debhelper) but fit small devices. They use Debian source packages as their own upstream, and Debian's build logs help when a cross-build guesses wrong.
- [04:36] The project began around 2000 and restarted about twice. After roughly six approaches, they settled on a mix of earlier ideas. [31:42] At the time they had built 85 source packages, with only two or three needing source patches.
- [07:05] Obstacles: Debian assumes native builds, and release teams dislike cross-built packages in the archive. Space matters more than in Debian proper, so packages must be as small as possible.
- [11:40] Their rebuilt test packages were about 68% smaller. Savings come from dropping docs, man pages, changelogs, and copyright files, and from splitting out translations. [16:34] On the speaker's laptop, translations (about 291 MB) took more space than docs (about 250 MB).
- [12:29] Splitting translations into their own packages turned 80 source packages into near 1000 binary ones, which does not scale. [22:27] A better idea: have dpkg itself skip chosen paths at install time.
- [32:19] Asks for help from maintainers: pass build and host settings to configure, wrap "make check" in a no-check option (you cannot run cross-built code), and make builds repeatable. A new control file lists libraries needed for the target, separate from build tools.
- [39:39] A chroot builder (like pbuilder) does a cross-build and keeps the main machine clean. [46:26] Not fully usable yet: a GCC 4.2 build problem remained, and an ARM-compatible chroot made with debootstrap's "foreign" mode, where the Emdebian packages are then installed on an ARM device, was almost working. No emulator is named for it. Toolchain breaks during compiler transitions (GCC 4.2) were a big risk.
- [44:36] Libc choice: glibc now; uClibc usable only in the last weeks; whether it becomes a separate architecture was open. [48:42] A root filesystem under 15 MB was reached (using BusyBox in place of dpkg); [57:38] the biggest part was glibc, which he hoped to cut to near 5 MB.
- [09:51] Dependencies are trimmed and priorities lowered: Perl is not to be "essential" on the small system, so priority settings of Debian packages get downgraded [37:16]. Rebuilt packages get their own version suffix (and a patched changelog entry) so they never mix with normal Debian builds [26:08].
- [53:38] BusyBox is only needed for the root filesystem and first install; it can be replaced later by the full tools, and the speakers talk of two repositories (a BusyBox one and a near-full Debian one).

## What OneMind should do with it
| Action | Verdict | Which part of our OS | Why |
|---|---|---|---|
| Strip docs, man pages and unused locales from the image with dpkg path-exclude rules | Adapt | Image build, read-only root | The talk's size numbers show translations and docs are big; dpkg now supports this natively (our note) |
| Build arm64 packages with Debian's own cross-build support (multiarch, build profiles like nodoc and nocheck) | Adapt | Our .deb packages, Pi 5 and Jetson | The talk's wish for standard "nocheck" and "nodoc" switches now exists (our note) |
| Do not adopt any Emdebian tooling | Not for us | n/a | Project ended; Debian cross-building replaced it (our note) |

## Debian packages, tools and commands named
- dpkg, dpkg-cross, apt, apt-cross, debhelper, cdbs, pbuilder, pdebuild, debootstrap, dpatch, busybox, uClibc, glibc, gcc, QEMU, debian/control, DEB_BUILD_OPTIONS (heard as "no docs" and "no check"; Debian's real names are nodoc and nocheck), emdebian-tools.

## One line from the talk
"Small is good, tiny is best."
