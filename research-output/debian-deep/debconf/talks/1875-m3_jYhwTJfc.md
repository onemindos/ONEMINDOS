<!-- SPDX-License-Identifier: Apache-2.0 -->
# Automated Testing of Debian Packages: Status Update

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=m3_jYhwTJfc |
| Event and speaker | Speaker introduces himself as Luca Nussbaum (spelling UNCERTAIN, probably Lucas Nussbaum). Event: DebConf7 according to the archive link in the transcript header; not said in the talk itself |
| Length | 32 min |
| Area | test |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — old (2007) but shows why rebuilding and install-testing the whole archive finds real bugs; ideas still apply to our image tests |

## The answer first
This is a 2007 status report on quality checks across the whole Debian archive: rebuild every package, and test every install and removal. It gives OneMind background and a few habits worth copying, but no tools we do not already know. The tools it names are old, and Debian has newer ones now (our note).

## What the talk says
- [00:33] Before the "etch" release, the team rebuilt the whole archive several times and ran install tests on all of it. That gave about 200 release-critical bugs filed and fixed. The checks treat all packages alike. But they ran too late, so some packages missed the release.
- [02:24] Why rebuild: a package is built once on the uploader's machine and never again. Compilers change and build dependencies vanish. Anyone should be able to rebuild a package, for example to ship a security fix. Tools named: pbuilder and sbuild (both build inside a clean chroot, an isolated copy of a system).
- [03:57] piuparts: installs a package into a bare Debian system, then removes and upgrades it. It checks that maintainer scripts (the scripts that run on install) work and that nothing is left behind.
- [04:57] A full rebuild takes about 10 days on one computer. 90% of packages build in under 100 seconds, but OpenOffice takes about 10 hours and limits how much a big grid helps. He wants a standard way to ask a build to use several CPUs. A policy bug on this had stalled for years.
- [07:41] piuparts gives many false positives. Some packages ask questions during install, which breaks unattended installs. He suggests every package use debconf (Debian's question system) with a non-interactive mode.
- [10:20] 433 packages that were in unstable at the freeze did not make the release. In many cases the package was fine, but the maintainer forgot to ask for an "unblock". He proposes a monthly e-mail to maintainers only when something is badly wrong, for example open release-critical bugs, with opt-out. [17:20] His first trial list would mail 280 maintainers.
- [14:16] He argues for a shared QA team and a project (Collab QA) that keeps results over time. [21:11] A helper from the audience says reading build logs is easy to share: 3 to 4 minutes per log, done in spare half hours.
- [26:30] A speaker from the audience (not introduced) describes autopkgtest, a standard way for a package to ship a functional test; he plans to run the tests on the archive, probably testing. Only two packages used it so far, because nobody ran the tests yet.
- [30:19] Testing packages after they are built and in testing is still useful: it catches packages that break because something they depend on changed. [28:52] Adding build-time self-tests late can suddenly fail on some processor types and block a package from reaching testing.

## What OneMind should do with it
| Action | Verdict | Which part of our OS | Why |
|---|---|---|---|
| Install, remove and upgrade-test each of our own .deb packages with piuparts in CI | Adapt | Our own .deb packages, CI | Catches leftover files and broken maintainer scripts before a box does (our note: piuparts still exists in Debian) |
| Add autopkgtest tests to our own packages | Watch | Our .deb packages, QEMU batteries | Idea is right; the talk only shows it at its very start (our note: now widely used) |
| Rebuild the pinned package set from source on a schedule | Watch | Reproducible image build | Same reason as the talk: old builds rot when tools change |

## Debian packages, tools and commands named
- pbuilder, sbuild (schroot), piuparts, debconf, Lintian, Linda (older checker), autopkgtest (heard as "auto pickage test"), dpkg-shlibdeps, DDPO and the Package Tracking System (PTS), Collab QA.

## One line from the talk
"Let's make QA rock for Lenny."
