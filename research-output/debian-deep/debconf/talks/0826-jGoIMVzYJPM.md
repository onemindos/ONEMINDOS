<!-- SPDX-License-Identifier: Apache-2.0 -->
# How MariaDB packaging uses Salsa-CI to ensure smooth upgrades and avoid regressions

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=jGoIMVzYJPM |
| Event and speaker | DebConf19 (from the archive link in the transcript header). The speaker is not named; he says he works on the Debian MariaDB/MySQL packaging team. He credits "Augustin" (spelling UNCERTAIN) as author of the first Salsa CI pipeline |
| Length | 44 minutes |
| Area | test |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 4 — a clear, copyable recipe for testing package installs and upgrades on every commit, which our own .deb packages do not have yet |

## The answer first

The talk shows how a big, risky package (a database with many users) is tested on every push: build, install, run, then upgrade from every older release people might still have. The key idea is staging: cheap tests first, expensive upgrade tests only if the basics pass. It also shows why "the files installed" is not enough: you must check the service actually starts and answers.

The single most useful thing for OneMind: add a CI job for our own .deb packages that runs lintian, a fresh install, an upgrade from the last released version, and a "does the service start and respond" check, inside a clean Debian 13 container.

## What the talk says

- [00:56] Salsa is Debian's own GitLab server (a Git hosting site with built-in CI, meaning automatic test runs). Salsa CI is a ready-made test pipeline for Debian packages, run by a separate team. The MariaDB team moved all its repositories there in early 2018.
- [03:03] The standard Salsa CI pipeline builds the package, checks the build log for errors (a tool heard as "VLHC", likely blhc, the build log hardening checker, UNCERTAIN), runs reprotest (checks the build is reproducible), autopkgtest (the package's own tests after install), lintian (the package style and policy checker) and piuparts (install, remove and upgrade tests).
- [04:39] The benefit: you see problems before upload, not days after. Fewer fix-up uploads, better packages, and contributors who fork the repo get the same tests for their merge requests.
- [06:36] Setup is one small YAML file that includes the shared Salsa CI files. Per-branch variables tell it which release the branch targets. Because Debian packaging may only touch the debian/ folder, you must point GitLab at a non-default CI file path and enable a runner (the machine that executes jobs).
- [09:50] Results show as green, red or yellow marks per job, with a live build log and downloadable built .deb files as "artifacts". By default CI only gives feedback; it does not block bad commits unless you configure it to.
- [12:50] MariaDB is huge: about 13 million lines of code, about 150 files in its debian/ folder, 25 binary packages from one source. Many upstream versions live in parallel across Debian and Ubuntu releases, which is easy to get confused about.
- [16:27] A database upgrade must never break user configuration or user data, and environments vary widely. Roughly 30% of popularity-contest submitters have it installed, so a bad update hurts many people.
- [18:16] Their custom pipeline has 18 jobs in 5 stages. Stage 1 builds for the target release and also tries a backport build for the previous stable release.
- [19:41] Stage 2 tests the built packages: fresh install, autopkgtest (which starts the server, runs SQL and the upstream test suite), lintian, and a basic smoke test using Debian's real service files.
- [20:49] Stage 3 tests upgrades within the same release, in separate scenarios for server, client-only and libraries-only installs. Stage 4 tests upgrades from the current and older stable releases, including from the older MySQL package and from a renamed connector package.
- [23:13] Stage 5 holds lower-priority extras. Stages exist so a failed build or broken fresh install stops the run early and saves CI time.
- [25:23] Example tests: install the old client libraries, then the new ones one by one, and check pkg-config and ldconfig see sensible library names. Another test builds an unrelated consumer (the mysqlclient Python module, fetched with pip so it is compiled from source) against the new library, then imports it. This caught library-rename problems users had hit before.
- [31:17] Keeping tests as plain shell in the same repository means a behaviour change and its test change land in one commit, and anyone can rerun the exact same Docker image and commands locally to reproduce a failure.
- [34:02] Q&A: piuparts only checks files are left clean, not that the service starts or responds; small named tests also fail faster and point straight at the problem. When asked, he says green results here have matched the official Debian test results.
- [37:46] Practical hacks: enabling systemd services in Docker by changing the policy-rc.d file (UNCERTAIN detail), ccache to speed rebuilds (now upstreamed into Salsa CI), trimming logs to fit a 4 MB log limit, and a background "still alive" print every 10 minutes so the CI does not kill a silent build. Reproducibility results are not enforced yet because two storage engines do not build reproducibly. He considered a private fast runner but was unsure it was a good idea, since others could not reproduce its results. A Jessie upgrade test showed yellow because of an unrelated udev error, which he had not resolved.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Run lintian on every .deb we build (today CI only prints the package info with dpkg-deb) | Take | Our own .deb packages, CI | Cheap policy and packaging checks before anything ships (our note) |
| Add an upgrade test: install the last released version of each of our .debs, then upgrade to the new build, in a clean Debian 13 container | Adapt | Our .debs and kits | Upgrades are where real users get hurt; the talk tests every upgrade path people may have |
| After install or upgrade, check the systemd service actually starts and answers (for example the daemon's local API) | Take | Go daemon, capability gateway | piuparts-style checks miss "installed but not running"; we already have health-gate scripts we can reuse |
| Order CI as stages: build, then quick install checks, then slow upgrade and image tests | Adapt | GitHub Actions CI | Saves runner time and shows the first real failure, matching our "one full CI run per train" rule |
| Keep tests as plain shell next to the code and runnable locally in the same container image | Take | CI practice | Makes CI failures reproducible on a laptop or the lab server |
| Consider piuparts and autopkgtest for our .debs once they have maintainer scripts | Watch | Our .deb packages | Debian-native tools for install/remove/upgrade; follows our "Debian native first" rule (our note) |
| Use Salsa itself | Not for us | n/a | We host on GitHub; the ideas carry over, the platform does not |

## Debian packages, tools and commands named

- Salsa / Salsa CI — Debian's GitLab and its shared package test pipeline — Debian infrastructure
- GitLab CI — the CI system Salsa uses, configured with a YAML file
- blhc — build log hardening checker (heard as "VLHC", UNCERTAIN) — included in Salsa CI
- reprotest — checks builds are reproducible — included in Salsa CI
- autopkgtest — runs a package's tests after install; results also on ci.debian.net
- lintian — Debian package checker
- piuparts — install, remove and upgrade tester
- apt-get / apt — package install tool
- pkg-config, ldconfig — library discovery and linker cache tools used in their tests
- policy-rc.d — file that controls whether package installs start services (detail UNCERTAIN)
- ccache — compiler cache, upstreamed into Salsa CI
- pip — Python installer, used on purpose to compile a consumer from source
- Docker — container images the CI jobs run in
- MariaDB, MySQL, Galera, libmariadb3 (old name libmariadb18), mysqlclient Python module — packages under test

## Open questions and things to verify

- The talk is from 2019. Salsa CI's job list has changed since then; check its current documentation before copying names (our note).
- The build log checker name is unclear in the audio ("VLHC"); blhc is the likely match (UNCERTAIN).
- Exactly how they enabled services inside Docker via policy-rc.d is only sketched (UNCERTAIN).
- Our .debs: do any have maintainer scripts or config files that an upgrade could break? That decides how much upgrade testing we need (our note).
- On a read-only root with RAUC A/B updates, most system upgrades replace the whole image; package upgrade tests matter most for kits and add-ons installed on top (our note).

## One line from the talk

"This is just a feedback system, it's not the gatekeeper in any way."
