<!-- SPDX-License-Identifier: Apache-2.0 -->
# debci and the Debian Continuous Integration project

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=EuZfPcdmYqI |
| Event and speaker | Speaker not named in the talk (he describes himself as the person who started debci over a Christmas break). The archive link in the transcript header places it at DebConf14 (2014). Others named: Ian Jackson (created autopkgtest in 2006), Martin Pitt (autopkgtest maintainer at Canonical, debci team), Google Summer of Code students Brandon Fairchild (web interface; name as heard, also "Brendan", UNCERTAIN) and Lucas (fixing broken test suites). |
| Length | 33 minutes |
| Area | test |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — a short, practical tutorial on autopkgtest, Debian's standard way to test an installed package; directly usable for our own .debs and kits, even though the debci details are from 2014 |

## The answer first

autopkgtest is Debian's standard way to test a package after it is installed, on a clean system. debci is the service that runs those tests for the whole archive at ci.debian.net and re-runs them when a dependency changes. The talk explains both and gives a step-by-step guide to writing tests.

For OneMind the useful part is the tutorial. Our own .deb packages (daemon, CLI, gateway, kits) should each carry a `debian/tests/control` file, so the same Debian-native tool can test them in a clean chroot or VM in CI. That is the single action to take.

## What the talk says

- [00:00] History: autopkgtest (heard as "auto package test") was created by Ian Jackson in 2006 and is maintained by Martin Pitt. For years people hoped someone would run every package's tests all the time; the speaker started hacking a crude version over a Christmas break and showed it publicly in January.
- [01:09] Two Google Summer of Code students joined in April. Brandon Fairchild rebuilt the web interface so it works without JavaScript and handles many suites and architectures (it had been hard-wired to unstable/amd64). The front page shows news of packages that broke or got fixed, plus per-package history.
- [03:03] Growth: under 200 packages had autopkgtest tests when debci started; about eight months later, close to 600. The hope is to approach all of the roughly 20,000 source packages. Tests are per source package.
- [03:47] The second student, Lucas, found packages with broken test suites and fixed them: more than 20 bugs filed, 12 already closed. Goal: tests fail only when the package is really broken, not because the test is fragile.
- [04:27] Naming: debci is the software (packaged in Debian), which watches the archive and re-tests a package when it or its dependencies are uploaded. Debian CI is the instance of it at ci.debian.net. Some parts were still hard-wired to that instance.
- [05:36] How to help: bug reports, patches, fixing broken tests, adding tests, and donating hardware, especially non-x86, to be run by Debian's admin team (DSA).
- [06:28] Design: autopkgtest does the actual test running; debci only reads the archive, decides what to test, collects results and builds the web pages. Written in Ruby and shell, with its own test suite.
- [07:15] Current flow on one machine: `debci batch` runs every six hours, about three hours after each archive update ("dinstall"), lists what needs testing, runs `debci test` per package, stores results in an append-only store, and `debci generate-index` produces HTML and JSON files for automation.
- [08:25] Future: read freshly built packages from incoming.debian.org so tests run within minutes, not days; a controller node with a queue and many worker nodes; move the service into Debian infrastructure; add suites such as experimental, testing, stable plus backports and LTS; and functional upgrade tests (install on one release, upgrade, then run the package's tests). piuparts checks that the upgrade runs but not that the software still works afterwards.
- [11:08] Wishlist: email notifications (debated), per-maintainer news feeds; each package already has an RSS feed that only reports changes from pass to fail or back.
- [12:00] Tutorial, rule 1: test the package as installed. Do not use code from the source tree except the test suite itself. Rule 2: avoid tests that need a full package build, or the test machines get overloaded.
- [13:57] Format: a `debian/tests/control` file, paragraphs like `debian/control`. List test names; each is an executable in `debian/tests/` in any language. Or use a `Test-Command` line: exit code 0 passes, anything else fails.
- [15:00] Running tests: `sadt` from devscripts (quick, but behind on newer features), or `adt-run` from autopkgtest with no virtualisation (needs the package installed locally) or with a schroot for a clean system. Use an apt proxy so packages are not downloaded every time. Easiest clean setup: install debci and run `debci setup` as root to get the exact chroot the server uses, then join the debci group.
- [17:47] Dependencies: by default the test gets "@", meaning all binary packages from this source; or list exact extra needs such as an outside test runner. Restrictions: needs root, needs Recommends, allow output on standard error (by default any stderr output counts as failure, so either allow it or redirect it).
- [19:28] Common mistakes found: missing dependencies (always test in a clean chroot), assuming root (including PATH differences), silly typos, and locale assumptions (clean systems use the C locale; export UTF-8 if needed).
- [20:57] Example: ruby-ffi has a smoke test that binds a libc function from Ruby. A new gem2deb release adds autopkgtest support that moves the local Ruby code aside so tests use the installed files, enabling tests for about 500 Ruby packages with a rebuild.
- [23:04] Q&A: tests may bind network ports (fine unless something else holds them); notifying a library maintainer when reverse dependencies break is a good idea not yet done; email should go through the package tracking system; why not Jenkins: debci understands the Debian archive (packages and versions, not build IDs) and has a simpler interface; testing on architectures you lack (mipsel example) needs hardware first, perhaps via a special upload queue rather than a web upload form.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Add `debian/tests/control` with smoke tests to each of our own .debs (daemon, CLI, gateway, kits) | Take | Our .deb packages, kits, CI | Debian-native, tests the installed package exactly as a box gets it; (our note: no autopkgtest use found in the repo today) |
| Run autopkgtest in CI against a clean testbed (chroot or QEMU) built from the same pinned snapshot as the image | Adapt | CI on GitHub Actions, image build | Catches missing dependencies and "works on my machine" errors before an image is built (our note: modern command is `autopkgtest`, the talk's `adt-run` is the 2014 name) |
| Follow the talk's test rules: no root unless declared, no locale assumptions, use full paths, allow or redirect stderr | Take | Package tests, QEMU T1-T5 scripts | These are the failures the students found most often |
| Re-run a package's tests when any of its dependencies change in a new snapshot | Adapt | Snapshot bump process, CVE gate | Same idea as debci; a snapshot bump should trigger our package and kit tests |
| Add a functional upgrade test: install old image, update through RAUC, run the package tests after | Adapt | Updates, QEMU batteries | The talk notes "upgrade ran" is not "software still works"; our health-checked rollback needs the same proof |
| Run our own debci instance | Not for us | CI | Built for a whole archive; GitHub Actions plus autopkgtest is enough for a few dozen packages (our note) |
| Append-only result store with JSON output | Watch | CI dashboards | Simple way to keep test history across runs if we outgrow GitHub's logs |

## Debian packages, tools and commands named

- autopkgtest — runs a package's tests after install — talk says it is used by debci; Debian package
- debci — archive-aware CI that drives autopkgtest — talk says it is packaged in Debian
- ci.debian.net — Debian's debci instance — named
- adt-run — autopkgtest runner command (2014 name) — part of autopkgtest
- sadt — simple test runner — from devscripts
- schroot — clean chroot environments — named as a testbed
- debci batch, debci test, debci generate-index, debci setup — debci commands — named
- apt proxy (unnamed tool) — caches downloads — named in general
- piuparts — install/upgrade/remove tests — named
- incoming.debian.org — freshly built packages — named
- gem2deb — Ruby packaging helper — named, new version with autopkgtest support
- ruby-ffi — example package — named
- Jenkins — general CI server — named in Q&A, not as part of Debian
- PTS (package tracking system) — maintainer notifications — named in Q&A

## Open questions and things to verify

- The talk is from 2014 (per the archive link). `adt-run` was later replaced by the `autopkgtest` command, and debci moved to distributed workers; check current docs before copying any command.
- The package counts (under 200, close to 600, about 500 Ruby packages, about 20,000 source packages) are 2014 figures from the talk.
- The talk names testbeds as chroot, KVM, containers and SSH; which are current for Debian 13 needs checking (our note).
- Whether Debian now blocks testing migration on autopkgtest regressions is not covered here (our note: it later became part of migration rules; verify).
- The student "Lucas" surname is not given. "EDSA" in captions means DSA. "Weezy/Jesse" are wheezy and jessie.

## One line from the talk

"to test the packages as they are installed"
