<!-- SPDX-License-Identifier: Apache-2.0 -->
# Maintaining 8000 Packages - Large Scale Package QA in the PostgreSQL Ecosystem

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=ABtRj_tiKbI |
| Event and speaker | DebConf15 (from the archive link). Speaker not named in the talk; he maintains the PostgreSQL packages and the apt.postgresql.org repository. |
| Length | 38 min |
| Area | test |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 4 — a working model for our own add-on apt repository: one source, many targets, tests on installed packages, manual promotion |

## The answer first
The PostgreSQL team runs its own apt repository beside Debian. It builds the same unchanged Debian source for many Debian releases, versions and CPU types. Jenkins builds everything and autopkgtest checks it once installed. A person then promotes packages from a staging area to the live area.
That is almost exactly the shape OneMind needs for its own .debs and kits.
Most useful step: copy the pattern. Build from the same source, tag each target in the version string, test the installed package, and require a human step from staging to live.

## What the talk says
- [00:00] The title says 8,000, and he says it is now 9,000 packages; his later chart shows the repository at roughly 1,000 packages and just under 7 GB (the 8,000 to 9,000 count is not explained in the talk). The hard part is supporting several Debian releases and at least five PostgreSQL major versions at once.
- [01:06] PostgreSQL major versions store data in incompatible disk formats. So the packages are made co-installable, and postgresql-common (a Debian-made layer) manages several versions and their data side by side.
- [03:00] Debian ships only one PostgreSQL version per release. Users want newer or older ones, and want to upgrade the OS and the database separately.
- [03:39] Answer: apt.postgresql.org, a normal apt repository run with reprepro (a tool for running a Debian package repository). Backports was not enough, since it only carries what is in testing.
- [04:25] Packages are rebuilt from the very same source in a standard cowbuilder environment (a clean build chroot, a sealed mini-system used only for the build).
- [06:02] Six PostgreSQL versions, seven Debian and Ubuntu releases and two architectures (amd64, i386) make 84 build targets. About 130 source packages, near 7 GB.
- [08:05] A script called generate-pgdg adds a tag to the version number for each target distribution, like the "bpo" tag on backports. That keeps one source unique per target. Packages built per server version carry it in the package name.
- [10:01] Jenkins (a CI server, runs scripts on commits or timers) runs "matrix jobs": one source job, then a binary job for each release and architecture. It builds on a framework from another developer, Mika (jenkins-debian-glue, our reading, UNCERTAIN).
- [14:06] Built packages first go to a testing-like staging repository. A manual step promotes them to the live repository users see.
- [14:51] The tool pg_buildext loops over the supported server versions, writes debian/control to match, and runs the build for each. It hooks into a normal debhelper rules file. The same code builds once in Debian and many times for the add-on repository.
- [18:12] Build-time tests are good, but testing installed packages is better: it proves files land in the right place and the module really loads. That is autopkgtest's job. The postgresql-common suite runs about 1,300 tests, and also tests upgrades when several versions are installed.
- [21:53] Binary-only rebuilds (binNMUs) cannot change the set of packages a source makes, so a full source upload is needed.
- [23:06] Bugs found: a serious login-check bug in a pre-release (the check used the wrong name, so anyone claiming to be the postgres user could log in to a database running as that system user; found only by the postgresql-common test suite); a crash traced to hardening flags (PIE, position-independent code) with 32-bit address randomisation, solved by disabling PIE on 32-bit; query output that included timings, so tests could not be repeated; time zone data changes breaking tests.
- [30:29] Architecture-only bugs: PostgreSQL tests sometimes hang on MIPS; the ODBC driver breaks on unusual architectures. Many extensions only get ported after a new PostgreSQL ships, so Debian tests them first.
- [32:24] Bugs not caught: SSL broke after a TLS upgrade because a user had a very small RSA key; PostgreSQL failed inside a minimal chroot because it looked up the user database.
- [34:30] Still to do: tests for every package, fixing test suites that assume the author's machine, a way to trigger rebuilds when a new distribution or architecture is added, a web front end, and easier helper tools.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Run our own apt repository with a staging suite and a manual promotion to live (reprepro or aptly, our note) | Take | Our .deb packages and kits, Market | Our note: same human gate as our "AI never acts without approval" idea, applied to releases |
| Build from one unchanged source in a clean chroot (sbuild or cowbuilder, our note) and add a per-target version tag | Adapt | Package builds for amd64 and arm64, hub/worker/leaf | Avoids version clashes when the same source goes to several targets |
| Give every package an autopkgtest that tests the installed result, including upgrade from the last release | Take | Our .deb packages, QEMU T1-T5 batteries | Talk shows installed-package tests catch bugs build tests miss |
| Make tests repeatable: no timings or wall-clock dates in expected output | Take | All our test suites | A timing in output made one test fail every time |
| Test inside minimal environments (chroot, read-only root, no extra files) | Adapt | Read-only root image, kiosk | Talk shows a program failed in a minimal chroot nobody tested |
| Keep hardening flags, but test on every architecture we ship | Watch | arm64 boards, real-time kernel | Hardening plus one architecture caused a crash only tests found |
| Plan rebuild triggers for when we add a board or Debian point release | Watch | CI | Speaker names this as his biggest missing piece |

## Debian packages, tools and commands named
- postgresql-common — Debian layer that runs several PostgreSQL versions side by side — in Debian
- pg_buildext — helper in postgresql-common to build extensions for many server versions — in Debian (part of the standard packages, talk says)
- generate-pgdg — script that adds a per-distribution version tag — part of the add-on repository tooling
- reprepro — tool for running an apt repository — talk does not say
- cowbuilder — clean chroot builder — talk does not say
- jenkins — CI server running matrix jobs — talk does not say
- jenkins-debian-glue — Mika's Jenkins framework for Debian builds (name UNCERTAIN, our reading)
- autopkgtest — runs tests on installed packages — results visible on ci.debian.net, talk says
- debhelper (dh_installdocs) — standard packaging helper — Debian
- binNMU — binary-only rebuild — Debian practice
- tzdata — system time zone data — Debian uses it instead of PostgreSQL's own copy
- pgloader, orafce, psqlodbc, pgpool, pgadmin, check_postgres — PostgreSQL tools packaged in the repository

## Open questions and things to verify
- From 2015; version and release numbers are long out of date. Check current apt.postgresql.org tooling before copying (our note).
- Which repository tool fits our signed, offline kits best: reprepro, aptly, or our own TUF-signed layer on top (our note).
- The name of Mika's Jenkins framework is UNCERTAIN in the transcript.
- The PIE-on-32-bit fix applies to 32-bit only. OneMind targets 64-bit (amd64, arm64), so this likely does not hit us (our note).
- How a manual promotion step fits our review and release flow (our note).
- How many targets we really have (amd64, arm64, real-time kernel, boards) and whether a matrix build is needed yet (our note).
- Whether GitHub Actions matrix jobs can replace Jenkins matrix jobs for us (our note: likely yes).
- How to test GUI parts (kiosk, desktop) when the speaker admits he cannot test pgadmin.
- Whether the staging-to-live step should be signed by a YubiKey holder (our note).

## One line from the talk
"Testing installed packages is sometimes better."
