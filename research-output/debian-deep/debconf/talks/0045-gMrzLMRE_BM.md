<!-- SPDX-License-Identifier: Apache-2.0 -->
# Future of archive-wide testing

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=gMrzLMRE_BM |
| Event and speaker | DebConf25 (the archive link names it). Led by Lucas Nussbaum, introduced as a former Debian Project Leader who runs archive-wide tests such as mass rebuilds of unstable; it is a discussion session (BoF), with many unnamed speakers from the room |
| Length | 45 minutes |
| Area | test |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — a map of Debian's quality-check tools; several (Lintian, piuparts, dose-distcheck, blhc) are cheap checks we could add for our own .debs and apt repo |

## The answer first

This is an open discussion, not a lecture: Debian's quality-assurance people list the test tools Debian already has and what is missing.
The value for OneMind is the list itself. It names ready-made Debian tools that check a package's rules, install/upgrade/remove behaviour, dependency installability and compiler hardening.
The single most useful step: run Lintian, piuparts and dose-distcheck on our own .deb packages and our own apt repository in CI, against Debian 13. Checking the repo, we found no use of these tools in our build scripts today.

## What the talk says

- [00:47] Debian tests at three levels: per package while a maintainer works (the Salsa CI pipeline on Debian's GitLab), across the whole distribution by long-running services (piuparts.debian.org is the example), and dashboards that show results to maintainers (the package tracker, UDD the Ultimate Debian Database, and DDPO the developer package overview).
- [01:43] A fourth level, experiments that ask what would break if a package were upgraded, is the weakest today; debusine (Debian's newer task and build platform) is named as the place for this.
- [02:44] Goal of the session: agree on what exists, find gaps, and build a shared to-do list for the next release cycle (heard as "four key", probably forky, Debian 14; UNCERTAIN). He had just reorganised the QA wiki page listing all tools.
- [03:58] Tour of the list: dashboards (tracker, the old PTS, DDPO, UDD, maintainer dashboard, Portfolio); build tools (reproducible-builds, cloud mass-rebuild tooling, cross-build QA); install/upgrade/removal and dependency tools (dose tools and distcheck, piuparts, botch for deeper dependency analysis, and a formal-verification project for maintainer scripts heard as "Colis").
- [06:11] Linting and checking tools named include Lintian (the standard package rule checker), dh_auto_test, debci, the watch-file checker, Repology, duplicate checks, multi-arch hints, ABI checks, vcswatch, a static-analysis effort, adequate and others. Automated fixers: Debian Janitor, lintian-brush, the config-model editor and routine-update.
- [07:43] The URL checker "duck" had stopped running; he re-implemented its checks inside UDD, which now tests every upstream link found in source packages on a schedule.
- [10:41] First big gap: install and upgrade testing. The piuparts tool and service both need more care; for example there was no regular test of bookworm-to-trixie upgrades. A participant (unnamed) adds that more test data could feed testing-migration decisions, for example ABI-diff results to catch accidental library breaks before packages migrate.
- [13:43] A debusine developer says the gap is testing before upload: results only exist once a package is in unstable or experimental. They invite anyone running a scheduler or collector to join.
- [15:27] trends.debian.net is driven by an old Lintian version on purpose. A new UDD importer scans every Salsa project for branches and CI settings, useful for team-wide consistency, but without history.
- [18:13] The older ABI compliance checker looks dead upstream; Abigail is named as the more modern tool.
- [18:20] Request: a Lintian-style checker for build logs that flags compiler warnings, missing build flags, failed documentation builds or deprecated Python setup.py use. blhc (build-log hardening check) already runs in Salsa CI; an old build-log scanner is marked defunct. Checking logs outside the build lets you re-scan old logs when the checker improves.
- [24:28] Ideas: structured build logs (tagging each message with the build phase, like a journal), and collecting TAP test output (Test Anything Protocol), which is hard because test runners often swallow it [26:20].
- [34:50] A missing middle layer: a service that runs a given tool on every source or binary package. Today each tool does this ad hoc, some on top of UDD (which was meant only to aggregate data); debusine may provide it, ideally as a generic "run this command on every package" job, also for build logs and compiled output [37:35].
- [36:14] Request (from someone who did it for Ubuntu): record build time, parallelism and peak memory per build, and list the memory-hungry commands, in sbuild or dpkg, so builders can be sized and hogs found.
- [27:24] On Lintian: one new Debian developer calls it the most useful tool against mistakes; others note it is under-maintained and was long run in an old version by the archive team. debputy's language server (editor feedback on packaging files) is mentioned.
- [32:06] Missing runtime dependencies are best caught by even trivial autopkgtests, such as running a program with --help or importing a Python module.
- [33:30] With PPA-like personal repositories expected in Debian, archive-level checks matter. One participant reports dose tools are easy: point them at a Packages file and they check that everything installs. britney (the testing-migration tool) is harder to set up.
- [40:05] Each service invents its own JSON format; JUnit XML is suggested so CI systems such as GitLab can show results. The UDD maintainer prefers SQL plus small export scripts.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Run dose-distcheck over our own apt repo's Packages file plus Debian 13 | Take | Own apt repo, CI | Proves every one of our .debs and kits can be installed against the pinned snapshot; the talk says it is easy to set up |
| Run Lintian on every .deb we build | Take | Our .deb packages, CI | Catches packaging mistakes early; a participant calls it the most useful Debian tool for avoiding mistakes (our note: applying it to our .debs) |
| Run piuparts on our .debs (install, upgrade, remove, purge) | Take | Our .deb packages, kits | Our kits are installed and removed on boxes; piuparts tests exactly that (our note) |
| Give each .deb a trivial autopkgtest (--help, import) | Take | Our .deb packages, QEMU battery | The session's cheapest fix for missing runtime dependencies |
| Check our compiled .debs with blhc for hardening flags | Adapt | Go daemon / C parts, CI | Go binaries need a different check than blhc's C flags (our note) |
| Emit JUnit XML from test batteries | Adapt | QEMU T1-T5, GitHub Actions | The talk says JUnit output lets GitLab CI show summaries; GitHub Actions has a similar use (our note) |
| Watch debusine for pre-upload "what breaks" experiments | Watch | CI, snapshot bumps | Could one day test our snapshot bumps against Debian's own data (our note) |

## Debian packages, tools and commands named

- Salsa CI — Debian's GitLab CI pipeline for packages — Debian service
- piuparts — tests install, upgrade and removal — Debian package and service (piuparts.debian.org)
- dose tools / dose-distcheck — checks whether packages can be installed — named as dose tools; the transcript heard "depth check", so the distcheck name is UNCERTAIN
- botch — bootstrap and dependency analysis — named
- Lintian, lintian-brush — package rule checker and automatic fixer — Debian tools
- debci, autopkgtest, dh_auto_test — package test runner and service; debhelper test step
- blhc — checks build logs for hardening flags — runs in Salsa CI
- Abigail — library ABI comparison — named as the modern ABI tool
- ABI compliance checker — older ABI tool, said dead upstream
- debusine — Debian task and build platform — Debian project
- UDD, DDPO, tracker.debian.org, PTS, trends.debian.net, Repology, vcswatch, duck — dashboards and data services
- Debian Janitor, config-model editor, routine-update — automated packaging fixes
- reproducible-builds, sbuild, dpkg, britney, adequate, debputy, dgit, openQA, Jenkins — also named
- debian/gbp.conf — git-buildpackage config file read by the new UDD importer (heard as "dbndbp.conf", UNCERTAIN)

## Open questions and things to verify

- "Brittany" in the transcript is probably britney; "Bastian" (who raised ABI checks) is a first name only. Several other tool names were garbled: "Colis" (formal verification of maintainer scripts), "Daka/Daka2" (likely Debian static-analysis efforts), "Ditto" (an old image test service), "BLS" (old build-log scanner). All UNCERTAIN.
- Whether regular bookworm-to-trixie (and trixie-to-forky) piuparts runs were restored after the session is not stated.
- The talk gives no outcome; the to-do list lived in a shared notes pad not included here.
- (our note) Check whether dose-distcheck, piuparts and Lintian are all usable on our CI runners in Debian 13 versions before wiring them in.
- (our note) Our Go binaries are not covered by blhc; a separate hardening check may be needed.

## One line from the talk

"It was the most useful tool in Debian."
