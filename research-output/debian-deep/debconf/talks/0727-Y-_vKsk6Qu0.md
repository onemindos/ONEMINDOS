<!-- SPDX-License-Identifier: Apache-2.0 -->
# Empaquetamiento de Debian: de novato a novato (Debian packaging, from beginner to beginner)

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=Y-_vKsk6Qu0 |
| Event and speaker | DebConf20 (from the archive address in the transcript header); speaker gives his name as Octavio Alvarez. Spoken in Spanish; summarised here in English |
| Length | 105 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — a clear first walk-through of making a .deb the Debian way; useful background for our own packages |

## The answer first
A hands-on beginner workshop: take a tiny C program from its author, add a "debian/" folder, build a .deb, then fix everything the checker complains about. It gives OneMind a practical checklist for packaging our own .debs properly (versions, copyright, patches, lintian). It does not touch image building, updates or security.

## What the talk says
- [03:48] Three roles to keep apart: "upstream" (the program's author), the package maintainer (adapts and maintains it for Debian), and the Debian archive. "Debianizing" means fitting the program to Debian's own rules.
- [05:14] A .deb made just for yourself is easy. A package meant for Debian must also fit its tooling, such as reproducible builds (the same source gives a bit-identical result).
- [10:44] A Debian version has two parts: the upstream version and a Debian revision after a dash (for example 3.7.9-4). Fixing only the packaging bumps the revision, not the upstream part. Native packages (made only for Debian) have no dash.
- [16:08] Version order matters for upgrades. A tilde sorts before everything, so it marks backports and betas; "+deb10u1" marks a security update. The command dpkg --compare-versions lets you test the order [18:55].
- [21:29] Basics explained: make (recipes with targets, file times decide what to rebuild) and diff/patch (a patch is a saved set of line changes).
- [29:53] Flow: unpack upstream source, run dh_make to create the debian/ folder, run dpkg-buildpackage, run lintian (a checker that reads the built packages), fix, rebuild, repeat [33:00]. Lintian errors mean Debian would refuse the package.
- [45:17] Walk through the debian/ files: changelog (version, target suite, the bug number being closed), control (source and binary stanzas, depends, description), copyright (machine-readable, SPDX licence names), rules (a makefile using debhelper "dh"), source/format 3.0 (quilt), watch (finds new upstream releases).
- [63:54] First failure: upstream installs into /usr/local. Three fixes shown: pass prefix=/usr in an override in rules, export the variable, or patch upstream. A patch is saved with dpkg-source --commit and documented with DEP-3 headers [73:26]; the speaker prefers the variable fix.
- [12:19] If upstream's source has something Debian cannot redistribute, the repacked source gets a "+dfsg" style suffix on its version, so it no longer equals upstream's release exactly.
- [61:00] dpkg-buildpackage produces several files, not just the .deb: a source package with its .dsc, a build-info file, a .changes file and a debug-symbols package [70:31]. The source and the binary both go to Debian.
- [43:41] Every new package goes to "unstable" first (only security and backports differ); the changelog suite stays "UNRELEASED" while working and is switched to unstable at the end, which is when signing is requested [80:35].
- [96:24] Lintian does not catch everything (a leftover template description slipped through). Test in a clean VM or with pbuilder, test other CPU types and install/remove/reinstall [98:19]. Q and A: the Debian Salsa forge may host any free code; be clear and respectful with sponsors and bug reporters [101:35].

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Make every onemind-* .deb pass lintian with no errors, using debhelper "dh", source format 3.0 (quilt) | Take | Our own .deb packages, CI | Cheap quality gate; fits Debian-native-first |
| Use correct version strings (tilde for pre-releases, +deb13uN style for fixes) and test with dpkg --compare-versions | Take | Package versions, RAUC and apt upgrades | Wrong ordering breaks upgrades silently |
| Keep a DEP-5 copyright file with SPDX names in each package | Adapt | Licence tracking, AGPL flag | Feeds our licence scan and SBOM (our note) |
| Install/remove/reinstall test of each .deb in a clean VM | Adapt | QEMU test batteries | Lintian misses this class of bug (our note: autopkgtest and piuparts do it) |

## Debian packages, tools and commands named
- dpkg-buildpackage, dpkg-source (--commit), dpkg --compare-versions, dpkg-deb (contents and control)
- dh_make (spoken "devmake"), debhelper (dh), dh_auto_build, dh_auto_install
- lintian (tag explanations with -i), pbuilder, debuild (spoken "dbbuild", UNCERTAIN)
- uscan and the debian/watch file
- GNU make, diff, patch, quilt format 3.0
- Debian Policy, DEP-3 (patch headers), DEP-5 (copyright format), SPDX licence names
- ITP (intent to package bug), Salsa (Debian's GitLab)
- The transcript often writes "AppStream" where the speaker means "upstream"; read it that way

## One line from the talk
"no es aceptado por Debian, así de sencillo" (Spanish: a package with a lintian error is not accepted by Debian)
