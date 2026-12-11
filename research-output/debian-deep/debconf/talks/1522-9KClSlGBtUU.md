<!-- SPDX-License-Identifier: Apache-2.0 -->
# Integrating Emdebian into Debian

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=9KClSlGBtUU |
| Event and speaker | DebConf12 (from the archive link in the transcript header); speaker thanked at the end as "Neil" (UNCERTAIN, surname not stated) |
| Length | 44 min |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a slimmed-down Debian idea that is old and aimed at tiny devices; only the lessons about trimming are useful |

## The answer first
The talk is about Emdebian, a project that makes a smaller Debian for single-purpose devices. It is mostly a status and plans talk from 2012. For OneMind it is background: it shows what shrinking Debian costs. Its main lesson is to avoid forking packages: Grip keeps the Debian sources unchanged and only trims files, and the talk says Crush-style deeper changes cost too much effort.

## What the talk says
- [00:34] Emdebian has two levels. "Grip" is the light one: same binaries, but about 40% of the files inside packages are removed (docs, translations, man pages). Nothing is recompiled.
- [02:39] The target is locked-in, single-purpose devices (a speech aid, a factory controller, a car charging point). The user never sees Debian's own interface.
- [07:30] Plan: run Grip as a parallel set of suites inside the main Debian archive (sid-grip, wheezy-grip). A build box reacts to each upload, unpacks, trims, repacks and uploads it with an "em1" version suffix. Sources stay untouched, so the signatures stay valid.
- [11:54] Only a selected set of packages is included (about 10% of the archive). Required and important packages go in; others are added on request. Not every binary from a source package is taken, to keep dependency chains short.
- [19:14] Mixing Grip and full Debian works, but the Grip version always wins by version number. This causes churn on unstable; using testing as the base avoids it.
- [28:44] "Crush" is the heavier level: it changes the binaries (fewer features, BusyBox, no Perl). The first release was ARM-only and took a lot of work. It is not going into the main archive as a first step; maybe later.
- [32:35] Swapping coreutils for BusyBox or removing Perl breaks Debian maintainer scripts that expect particular options, so the number of packages to patch and cross-build explodes. The old Crush for Lenny reached about 24 MB without X and about 38 MB with X on a small board.
- [35:34] Audience advice: stay focused on Grip, because there are now many other ways to build small systems.
- [29:56] Build profiles (a way to build a package with fewer dependencies) were proposed as the clean Debian mechanism for reduced builds.
- [16:00] Memory use of apt/dpkg on small-RAM boards was raised; the answer was that little has been done and the main help is a shorter package list.
- [11:09] Bugs seen in a Grip system are first sent to the Emdebian build site, to rule out side effects of the removed files (none found so far).
- [42:48] The integration missed the wheezy release; the goal moved to the release after it.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Use Debian build profiles instead of forking packages when we need leaner builds | Adapt | Our own .deb packages, image build | The talk proposes profiles for reduced builds and keeps sources identical to Debian; applying it to our .debs is (our note) |
| Trim docs, man pages and translations from the read-only root | Adapt | Image build, leaf role on small boards | Cheap size saving, no recompiling; keep copyright files (talk stresses this) |
| Do not chase a Crush-style stripped system (BusyBox, no Perl) | Not for us | Image | Huge effort and breakage in maintainer scripts; we have ample disk |
| Be aware that mixing a custom suite and Debian causes version churn | Watch | Pinned snapshot repo, Market kits | Our pinned snapshots already avoid this (our note) |

## Debian packages, tools and commands named
- dak (Debian Archive Kit), buildd, wanna-build
- dpkg, apt, lintian, reportbug
- busybox, coreutils, perl
- LXDE, Xfce (light desktops)
- build profiles, multiarch cross toolchains

## One line from the talk
"Is it still Debian?"
