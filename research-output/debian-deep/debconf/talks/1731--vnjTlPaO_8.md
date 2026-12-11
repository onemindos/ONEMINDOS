<!-- SPDX-License-Identifier: Apache-2.0 -->
# Crossbuilding on Debian for a derived distro

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=-vnjTlPaO_8 |
| Event and speaker | DebConf9 (2009), according to the archive link in the transcript header. The speaker is not named in the talk; he works on Emdebian cross toolchains and builds a small derived distribution for a speech device made by his company. |
| Length | 34 minutes |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a 2009 war story; the lasting lessons (one repo with paired "released" and "proposed" suites, version-bump checks, keep old releases rebuildable) are good practice, but the cross-building tools it describes are long replaced |

## The answer first

A developer explains how his small company builds its own Debian-based device OS for ARM on fast x86 machines, and keeps old releases rebuildable. Most of the tooling (Emdebian toolchains, apt-cross) is obsolete today; Debian now has cross compilers and multiarch built in.

The single most useful idea for OneMind: when we start our own apt repository, give every release two suites, one "released" and one "proposed", and move packages between them in batches. Testers then never see a version change under their feet.

## What the talk says

- [00:15] He names three ways to cross-build: build in the same root as your system, build inside a separate chroot (a sealed-off mini system in a folder), or the Scratchbox way, which hides the cross-build from the tools and runs foreign binaries through QEMU (an emulator).
- [01:17] Compilers are the easy part. Emdebian has shipped cross toolchains for all Debian architectures for years, and he expects them to enter normal Debian soon, now that build machines can handle "cross dependencies" (needing the target's C library).
- [03:16] The catch: because these toolchains are built outside the Debian archive, they lag behind and often will not install without forcing.
- [04:07] His product is a speaking aid for people who cannot speak: Linux, one main user-interface app, and a proprietary speech engine. About 15 packages come from their own code; the rest is Debian.
- [05:12] Their code lives in Subversion and builds with CMake. One server sends build jobs to chroots on i386 and amd64 machines.
- [05:51] Why cross-build at all: a native ARM build of the app took about an hour; a cross build takes five or six minutes. Fast feedback is the whole point.
- [06:34] He praises reprepro (a tool to run your own Debian package repository) and its author's fast bug fixes.
- [07:13] The old base system was Familiar, a tiny handheld distribution using ipkg packages (close to .deb, but not the same). reprepro's hook feature let them keep a .deb repository and an ipkg repository in sync on every upload.
- [10:04] Moving from old ARM to the newer "armel" ABI forced them to build on Debian lenny while still supporting old releases on etch, so the build system must pick the chroot by target architecture and release.
- [11:33] He believes he was among the first to cross-build CMake projects on Debian. A CMake "toolchain file" (names the target system, compiler and root path, and tells CMake to look only there, including for pkg-config) works for almost any clean CMake project. He was adding such files to dpkg-cross.
- [15:09] Version numbers: reprepro refuses a second upload with the same version but different contents, so his build script now checks at the start that someone ran "dch -i" (bump the changelog version) before wasting a 15-minute build.
- [16:51] Put everything in a repository, including build tools and developer scripts, so every machine runs the same versions.
- [17:59] They keep every old release in reprepro so old versions can be rebuilt. Each release has two suites: the released set that testers use and a "proposed updates" set; batches move across with a reprepro pull.
- [20:01] Old (Familiar-compatible) and new (proper Debian armel) packages needed two separate repositories because of small library naming differences.
- [23:54] The in-chroot build script plays the role of sbuild (Debian's standard package builder), which could not cross-build then. It runs over ssh; he warns you need "ssh -t" or the final upload step hangs.
- [26:39] Cross dependencies were installed with apt-cross; its dependency solver was weaker than apt's, so chroots needed many packages pre-installed. Chroots that are not wiped each time drift to wrong versions.
- [29:38] Cross builds linked libgcc differently from native builds, so they still do one native build before release. Nothing keeps architectures in sync automatically yet; reprepro's new "needs build" feature or wanna-build could.
- [27:41] To make a new release they branch the source, rename the changelog's target suite so uploads land in the right suite, and build a root filesystem that points at that suite, so devices pull updates from the matching repository.
- [30:53] He expects multiarch (installing libraries for several architectures side by side) to change cross dependencies completely. An audience member from a project heard as "Mare" (UNCERTAIN; possibly Maemo or Mer) recommends the openSUSE Build Service, which builds in VMs and QEMU chroots.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| When we stand up our own apt repo (planned, not built), use two suites per release: "released" and "proposed", promoted in batches | Adapt | Own .deb packages, apt repo, kits | Testers and lab boxes get a stable target; this matches Debian's own stable / proposed-updates split (our note) |
| Pick a Debian-native repo tool such as reprepro (or aptly) instead of hand scripts; use its upload hooks to trigger SBOM and signing steps | Take | Own apt repo, SBOM, signing | The talk shows hooks run a script per upload with full package details (our note: reprepro is in Debian) |
| Fail the build early if the package version was not bumped | Take | CI for our .deb packages | Saves CI time; a repo will refuse a same-version re-upload anyway |
| Keep every released suite in the repo so old images and packages can be rebuilt | Take | Reproducible image, snapshot pins | We already pin snapshot.debian.org for Debian packages; our own packages need the same history (our note) |
| Build our own packages in clean throwaway environments (sbuild or similar), never in long-lived chroots | Take | CI, self-hosted runners | The talk shows long-lived chroots silently drift to wrong versions |
| Use today's Debian cross support (multiarch, crossbuild-essential, dpkg-buildpackage -a) or native arm64 runners, not Scratchbox-style tricks | Adapt | arm64 images (Pi 5, Jetson) | We already build arm64 on arm64 runners and under qemu-user; the 2009 tools are obsolete (our note) |
| Emdebian toolchains, apt-cross, ipkg/Familiar | Not for us | — | Historical; replaced in Debian since |

## Debian packages, tools and commands named

- Emdebian (heard as "MDebian", UNCERTAIN) cross toolchains — prebuilt cross compilers; outside the Debian archive at the time, expected to enter Debian
- reprepro — tool to run a Debian package repository; in Debian (he uses it heavily)
- dpkg-cross — helper for cross-building; in Debian at the time; he was adding CMake toolchain files to it
- dpkg-buildpackage -a — build a package for another architecture
- dch -i — bump the changelog version (devscripts)
- dpkg-deb -x / -e — unpack a .deb's files / control part
- debootstrap — named only for its option-parsing shell code
- sbuild — Debian's standard package builder; could not cross-build then
- pbuilder (satisfydepends) — clean-chroot builder that reads build dependencies from the source
- apt-cross — installed cross dependencies; weaker solver than apt
- emdebuild (heard as "mbuild"/"MD build", UNCERTAIN) and emsource (heard as "msource", UNCERTAIN) — Emdebian build helpers
- wanna-build — Debian's build queue database
- Scratchbox, QEMU — emulation-based cross-build environment; not Debian-specific
- CMake, pkg-config, Subversion — build system, library lookup tool, version control
- ipkg / ipkg-build — the Familiar distribution's package format (not Debian)
- openSUSE Build Service — suggested by the audience; not Debian
- ssh -t — force a terminal over ssh

## Open questions and things to verify

- The speaker is not named in the talk. The device model he mentions (heard as "SL40") is UNCERTAIN.
- Everything about cross toolchains being outside Debian is 2009 state. Debian later shipped cross compilers and multiarch; the old Emdebian tools were retired (our note).
- reprepro's "needs build" option and the parameter details of its log hooks may have changed since 2009; check the current manual before relying on them.
- "Mare project" is heard in the audience question; it may be Maemo or Mer (UNCERTAIN).
- (our note) Decide whether our planned apt repo uses reprepro, aptly or plain apt-ftparchive, and how it fits our TUF-signed update metadata.

## One line from the talk

"The main reason we do cross building is because it is much, much faster."
