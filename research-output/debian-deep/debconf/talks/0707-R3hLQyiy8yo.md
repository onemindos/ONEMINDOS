<!-- SPDX-License-Identifier: Apache-2.0 -->
# status update on autopkgtest and friends

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=R3hLQyiy8yo |
| Event and speaker | The speakers do not name the event; the archive address in the transcript header points to DebConf20. Speakers: Paul (surname heard as "Albreus", UNCERTAIN), a maintainer of the ci.debian.net service who wired autopkgtest into Debian's migration software, and Antonio (surname not stated). |
| Length | 20 minutes |
| Area | test |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — a short, practical list of test labels and habits we can copy for our own .deb packages; no new tool to adopt beyond autopkgtest itself |

## The answer first

autopkgtest is Debian's standard way to test a package after it is installed, not just after it is built. This talk is a status update on the tool and on the Debian service that runs it for the whole archive.

The most useful thing for OneMind: the small set of test labels ("restrictions"). They let a test say "I am flaky", "I am only a smoke test", "I need the internet" or "skip me if the conditions are not right". Our own packages and kits should carry tests with these labels, and none of our tests should need the internet, because the box must work offline.

## What the talk says

- [00:45] The autopkgtest tool gained several restrictions in the past year. A restriction is a label on a test that tells the test runner how to treat it.
- [01:10] "flaky": the test sometimes fails without anything being seriously wrong. It still runs and its result is shown, but the migration software ignores it.
- [01:40] "superficial": the test is only a smoke test (a quick "does it start" check). A pass proves little. Britney, the software that decides when a package may move from unstable to testing, gives no speed-up for such a pass, but still counts a failure as a regression.
- [02:20] "needs-internet": the test needs real internet resources. Some test machines now sit behind a firewall, so such tests must be labelled and can be skipped there. Debian's archive managers also care about this.
- [03:15] "skip-not-installable": skip the test when its dependencies cannot be installed, for example a package that exists in one release but not another. The speaker admits it is not pretty.
- [03:55] "skippable": the test itself checks its conditions and exits with code 77 when they are not met. The result is then neutral: neither pass nor fail.
- [04:25] Salsa CI, a ready-made pipeline on Debian's GitLab since 2018, takes about three lines to enable. It runs autopkgtest and more (build, lintian, reproducibility checks) on every push, so problems show before upload. They strongly recommend it.
- [05:45] autodep8 generates test definitions automatically for whole families of packages (Perl, Ruby, R, Python and others). A per-package configuration file can now add extra test dependencies and extra restrictions; for Python, the module name used in the default import test can be set.
- [07:00] debci is the software behind ci.debian.net. It was heavily reworked since 2018. A self-service page, built by an Outreachy intern, lets logged-in users request a test of any package with dependencies taken from another suite, and see their past requests. Britney is simply one more user of that interface.
- [08:20] Result pages are now generated as soon as a result arrives, so they are no longer out of date. Infrastructure fixes made the service much more reliable.
- [09:25] Test machines exist for three processor types: amd64 (12 workers), arm64 and ppc64el (two workers). The first two are fully used to block packages that cause regressions on the way from unstable to testing. The third cannot keep up and is used only for stable update reviews.
- [10:55] The same checks run on proposed updates to the stable release and have already caught problems there.
- [11:30] Uploads to experimental are tested too. Nothing is blocked, but it shows what a big change would break before it reaches unstable. In the Q&A (about 15:30) they add that this suits a new library or interpreter version whose dependants are then tested against it, but works less well for C libraries, which need dependants rebuilt.
- [12:20] By mid-August, 1,136 bugs had been filed with the team's tag, mostly regressions in a package or in packages that depend on it.
- [14:30] Q&A: some tests were found downloading software from the internet and running it. This is not allowed; such packages will be blocked until fixed.
- [16:30] Q&A: full virtual-machine isolation for tests ("isolation-machine") is still on the to-do list. The amd64 workers run at a cloud provider without nested virtualisation, so QEMU would be slow. The missing resource is people's time, not money.
- [19:10] Q&A: on every upload the service schedules the tests of the packages that depend on it (reverse dependencies). This does not work perfectly during large transitions.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Give each of our own .deb packages a `debian/tests/control` file with at least one real installed-package test | Take | Our own .deb packages, kits | Debian-native way to prove a package works once installed. Our note: a search of the image and CI folders found no autopkgtest use yet. |
| Run those tests with autopkgtest's QEMU backend on our lab machines | Adapt | CI, lab (self-hosted runners) | Debian's own service lacked machine-level isolation at the time. We own hardware with virtualisation, so we can test services, kernel modules and reboots properly (our note). |
| Rule: no test may need the internet; label any exception "needs-internet" and keep it out of the gate | Take | CI, offline-first rule | Matches our offline-from-first-boot goal (our note) and what the speakers say Debian's archive managers prefer: self-contained tests. Never download and run code inside a test. |
| Use the exit-code-77 "skippable" pattern for tests that need hardware (TPM, GPU, GPS) | Take | QEMU batteries, future real-board tests | Gives an honest "skipped" result on machines without the device, not a false pass or false fail. The hardware examples are ours (our note). |
| Label smoke tests "superficial" and unreliable tests "flaky"; flaky tests are shown but never gate | Adapt | CI landing rules | Same idea as our rule that flakes are rerun and informational checks do not block. Never use the label to hide a real failure (our note). |
| Test the packages that depend on a changed package, not only the changed one | Adapt | CI for our package set | The 1,136 bugs were mostly regressions, either in the package itself or in the tests of packages that depend on it (the talk gives no split). Our note: when a Debian snapshot pin moves, rerun the tests of everything we build on top. |
| autodep8 for our Python and Go packages | Watch | Packaging | Cheap generated import tests. Only useful once our packages follow Debian naming rules (our note). |
| Run our own debci instance | Not for us | — | (our note) Too heavy for a small package set; GitHub Actions plus autopkgtest is enough. |

## Debian packages, tools and commands named

- autopkgtest — runs tests against installed packages — Debian tool
- restrictions: flaky, superficial, needs-internet, skip-not-installable, skippable (exit code 77), isolation-machine — labels in the test control file
- autodep8 — generates test control files for package families — Debian tool
- debci — software behind ci.debian.net — Debian tool
- ci.debian.net — Debian's continuous test service
- britney (heard as "Brittany") — Debian's migration software, unstable to testing
- Salsa CI pipeline — ready-made GitLab CI recipe for Debian packages
- lintian — package checker — named as part of Salsa CI
- qemu — virtual machine tool — named in Q&A
- pseudo-excuses page — where experimental test results appear (name as heard, UNCERTAIN)

## Open questions and things to verify

- The talk is from 2020 (DebConf20). More restrictions and more processor types may exist now; read the current autopkgtest documentation before writing our test files (our note).
- Whether ci.debian.net now offers machine-level isolation is not known from this talk.
- The first speaker's surname is garbled in the transcript (UNCERTAIN). The second speaker gives only a first name.
- The exact name and location of the autodep8 configuration file were garbled; the talk points to the manual page.
- Our note: our packages are built inside the image build, not as classic Debian source packages. Decide whether to give them proper `debian/` folders so these tools work unchanged; that is the precondition for most rows above.

## One line from the talk

"You should not do this."
