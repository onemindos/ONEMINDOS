<!-- SPDX-License-Identifier: Apache-2.0 -->
# Test Driven Development in Debian BoF

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=8lRthg_qKls |
| Event and speaker | DebConf11 (named in the archive link of the transcript header); a BoF (open discussion session) led by Ian Jackson, Tom Marble and Stefano Zacchiroli |
| Length | 45 min |
| Area | test |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — shows where Debian's package testing (autopkgtest) comes from and what it can and cannot test; the boot-testing gap matches our own work |

## The answer first
This is the early story of autopkgtest, Debian's way to test a package after it is installed, plus a call for system-wide tests. For OneMind it is background: it explains why "build succeeds" is not enough and why booting a real VM is the only honest test of a bootloader, which is exactly what our QEMU boot batteries do.

## What the talk says
- [02:28] What Debian tests today: every package is built by the maintainer, and the whole archive is rebuilt regularly to prove it builds from source. The lint tool (Lintian) can reject an upload, and a second tool (piuparts) is run regularly to test that packages install and remove cleanly.
- [04:33] Other checks: some packages run the upstream test suite during the build, co-installability checks between packages, and a new project for running code-analysis tools across the archive.
- [07:30] Why more tests: confidence for people who touch packages they do not own, safe archive-wide changes (for example the multi-arch work), and proof that a release goal is met.
- [09:20] Idea of system tests: a shared suite tied to Debian "tasks" (a server install, a desktop install) that checks basics, such as being able to log in over SSH. Users could add a test whenever an install report shows a break.
- [12:56] The autopkgtest idea: a small control file in the source package lists tests to run against the installed .deb, not the build tree. This catches files in the wrong place, missing plug-ins and broken libraries. The runner builds, installs on a throwaway test bed (chroot or virtual machine that is reset each time) and reports by log and exit code.
- [19:21] A test can declare it "breaks the test bed"; it then runs only on a test bed that can be safely thrown away.
- [21:51] Status then: the code was about four years old and barely used; no Debian package declared such tests yet. A written standard (DEP-8) existed but was only a readme. Tests live in the source package but can be run against another version of the binaries.
- [26:48] Practical points: debhelper already runs "make check" style targets; the nocheck build option must switch tests off (important for cross builds); test time should be small against build time; and tests of bootloaders need a VM that installs, then boots (30:24).
- [06:08] A participant had tested a full release upgrade (Lenny to Squeeze) by building the old install in a chroot and upgrading it, with both apt and aptitude, and found a handful of bugs. Another checked boot-script ordering across the whole archive.
- [33:40] Results reporting: the tool then only emailed pass or fail, and the speaker wanted results on each package's QA page. Auto-filing bugs is risky: if libc breaks, every package would get a bug (35:36). One idea (36:09): test top of the dependency tree first and stop if it fails.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Give each of our own .deb packages an autopkgtest (debian/tests) that checks the installed package, not just the build | Adapt | Our own packages, CI | Same problem the talk names: build passes, installed result is broken |
| Keep boot-and-check in a VM as the test for GRUB, Secure Boot and A/B rollback changes | Take | QEMU boot batteries T1-T5 | The talk says a bootloader can only be tested by booting a VM |
| Write role checks (hub, worker, leaf: SSH login, k3s up, NATS up) as a shared suite, like the "task tests" idea | Adapt | Image tests per role | A system-wide suite per role is the talk's own proposal |
| Report test results on one status page, not by email | Watch | CI on GitHub Actions | (our note) The talk says the tool only emailed results and that a web page was wanted |
| Test a release-to-release upgrade of an old image in a throwaway root before shipping | Adapt | RAUC A/B updates, QEMU batteries | (our note) Follows the participant's upgrade-in-chroot test, which found real bugs |

## Debian packages, tools and commands named
- autopkgtest (called "auto-pkg-test", runner adt-run), DEP-8, debian/tests/control
- lintian, piuparts, debhelper (dh_auto_test), debuild, pbuilder
- DEB_BUILD_OPTIONS=nocheck, chroot, Xen virtual machine as test bed
- Debian Automated Code Analysis (DACA), EDOS tools, Debian Test (old rsync-era test package)
- SysTest (Python library by "Lars", surname not stated, UNCERTAIN spelling), QA page and PTS, mock (example package)

## One line from the talk
"test the .deb that you were producing"
