<!-- SPDX-License-Identifier: Apache-2.0 -->
# piuparts.d.o: testing that .deb packages behave

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=2qRFcwUPwNE |
| Event and speaker | DebConf13 (from the archive path of the recording); speaker introduced as Holger, piuparts maintainer since about 2006-2007 |
| Length | 22 |
| Area | test |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 4 — piuparts tests exactly what our own .debs and kits must survive: install, upgrade, remove, purge |

## The answer first
piuparts installs a package in a clean chroot, upgrades it, removes and purges it, and checks the
system is left clean. Lintian only reads the package; piuparts actually runs it. The talk says it
can test against your own extra archive next to Debian's. For OneMind this is a ready Debian tool
for our own .deb packages and add-on kits: one CI job per package that runs piuparts against our
pinned trixie snapshot plus our own repo. Today our CI only does a single install smoke test.

## What the talk says
- [00:21] The speaker introduces piuparts and its status. He has maintained it since 2006-2007.
- [01:12] Debian Policy defines what packages must do. Lintian looks at the package files; piuparts
  installs the package and finds problems that only show at install time.
- [02:21] piuparts stands for package installation, upgrading and removal testing suite.
- [02:31] It now also runs adequate after installation. adequate (by Jakub Wilk) checks an installed
  package for problems such as wrongly linked libraries and a missing copyright file.
- [03:04] piuparts.debian.org has a master and worker ("slave") design. On new hardware it is 15 to 20
  times faster: a full suite takes about four days instead of two weeks.
- [03:49] It tests sid, testing, stable and upgrade paths between releases, including to backports.
- [04:29] Numbers stated: about one million tests in four years, almost 2000 bugs filed with about 300
  still open, almost 1400 release-critical bugs, about 0.86 RC bugs per day since 2009.
- [05:19] For the then-testing release (jessie), about 37,000 packages pass and 43 fail; nearly all
  failures already have bugs filed, mostly by Andreas Beckmann.
- [06:49] Using it is easy: run it against a .deb or a .changes file. It now supports mixing packages
  from your own local archive with the Debian archive.
- [07:36] Original author was Lars Wirzenius (heard "Wetsenius"); few committers since 2010. Code is in git
  with master for releases and develop for daily work.
- [08:02] Easy wishlist items: a test that packages work with `/usr/local` not writable, like the existing
  test for read-only `/usr/share/doc`. Also wanted: revive the unit tests, keep a set of known-good and
  known-bad packages to confirm it still catches failures, and run without root via schroot.
- [11:45] Ideas: run piuparts before a package is accepted into the archive, or block testing migration
  on failures. Only amd64 is tested now.
- [13:05] The community, not the tool maintainers, should decide which issues count as failures.
- [14:15] Q&A: no built-in hook to run piuparts after every build yet (unlike lintian in devscripts).
  autopkgtest is a separate tool for package tests that may damage the system; piuparts stays in a chroot.
- [11:00] The author has not added cowbuilder or LVM snapshot support because running the chroot on a
  RAM-backed temporary filesystem is fast enough for him.
- [17:51] Lintian and piuparts overlap a little but work differently; a check that lintian can do is
  better in lintian because more people run it and it is faster. piuparts failures should always mean
  a real, at least important, problem.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Run piuparts on each of our own .debs (CLI, daemon, kit packages) in CI: install, purge, and upgrade from the last released version | Take | CI, our own .deb packages, kits | Finds leftover files, broken maintainer scripts and failed purges. Today we only smoke-test one install. |
| Point piuparts at our pinned trixie snapshot plus our own package repo | Adapt | CI, reproducibility | The talk says mixing a local archive with Debian's is supported; matches our snapshot pinning (our note on the snapshot part). |
| Run adequate inside our QEMU first-boot battery on the finished image | Adapt | Testing (T1-T5) | (our note) Catches broken library links and missing copyright files in the real image, not just one package. |
| Add a read-only test like piuparts' `/usr/share/doc` one: our packages must not write outside `/etc`, `/var`, `/data` at install or run time | Adapt | Read-only root, our own packages | (our note) Our root is read-only; piuparts already has the idea of testing unwritable paths. |
| Keep lintian (static) and piuparts (install-time) as two separate gates | Take | CI | The talk's advice: each tool does one job; put a check in lintian when possible. |
| Use autopkgtest, not piuparts, for tests that need a running system (services, network) | Watch | Testing | Talk keeps the scopes apart; autopkgtest can use QEMU (our note). |

## Debian packages, tools and commands named
- piuparts — install, upgrade, remove and purge tester — in Debian; public results at piuparts.debian.org.
- adequate — post-install checker for an installed package — in Debian, by Jakub Wilk.
- lintian — static package checker — in Debian.
- devscripts (debuild) — can run lintian after each build — in Debian.
- autopkgtest — runs a package's own tests — in Debian (heard "auto package test").
- schroot — chroot manager, allows non-root use — in Debian (heard "SCH root").
- cowbuilder, LVM snapshots — alternative chroot backends, not prioritised — named.
- Jenkins — CI server, judged a poor fit for piuparts — named.
- PTS, UDD — Debian package tracker and data warehouse showing results — Debian services.

## Open questions and things to verify
- This is a 2013 status report. Numbers, test suites and hardware are long out of date (our note).
- Whether current piuparts runs fully without root, and with which backends, needs checking (our note).
- How well piuparts handles packages that ship systemd services which expect to start, since it runs
  in a chroot (our note).
- Whether piuparts' upgrade test makes sense for packages that live inside our read-only image (updated by
  RAUC, not apt) versus kits installed on top (our note).
- Names heard as "Holger", "Lars Wetsenius", "Andreas Beckmann", "Dave Steele" may be misspelt (UNCERTAIN).

## One line from the talk
"always a real, at least important problem" (about a piuparts failure)
