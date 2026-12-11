<!-- SPDX-License-Identifier: Apache-2.0 -->
# autopkgtest office hours

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=Cs3xPpfU7J4 |
| Event and speaker | DebConf22 (archive file name). Run by Paul Gevers ("elbrus") and Antonio Terceiro (first names said; surnames our identification, UNCERTAIN), Debian CI team |
| Length | 35 min |
| Area | test |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — clear rules for writing good package tests; useful once we ship our own .deb packages |

## The answer first
autopkgtest is Debian's standard way to test a package after it is installed, the way a user would get it. Debian's CI runs these tests for about 17,000 packages, and a failed test can hold a package back from release.
This session is a status update plus questions. The best lessons: test the installed binaries, not the source tree; do not add tests that only check "it installs"; do not match exact error-message text; watch out for tests that break on machines with very many cores.
Most useful for OneMind: give each of our own .deb packages a small autopkgtest that runs in our CI on QEMU.

## What the talk says
- [00:50] Infrastructure news: s390x is now fully supported and 32-bit ARM is close (heard as "RML"; armel or armhf, UNCERTAIN), making six release architectures covered. MIPS is missing because nobody provided hardware. RISC-V is being prototyped on six boards lent by a university lab.
- [01:38] Extra-archive support: a test job can add an outside package repository next to the official one. The security team already uses this to test security updates, including private tests for embargoed fixes (fixes kept secret until a set date).
- [03:04] Pre-testing transitions: a team can rebuild many packages against a new version in its own repository and test the archive against it before the change lands. Repositories must be enabled by name, because tests install arbitrary packages.
- [04:06] Website UI improved by an Outreachy intern. A help project on Salsa (Debian's GitLab) collects questions.
- [05:13] The autopkgtest tool itself got QEMU improvements, so arm VM images can now be built with autopkgtest-build-qemu, and a new unshare backend (runs tests in a lightweight namespace without root).
- [05:42] Some tests fail on huge machines: they use every core, and memory use grows with cores. One package assumed the core count was a power of two and broke on a 160-core host. Should the CI split hosts into smaller VMs? A remote participant said no: production may look like that, so finding the bug is good.
- [09:25] Debian CI does not provide an archive for transitions. Teams (Ruby, Perl, Python) keep their own repositories; the CI only tests what is in them, can be driven by script through the website API, and does not affect official testing migration. The aim is a rough size of the fallout (1, 10 or 100 packages), not per-package detail.
- [07:23] Numbers: more than 23 million tests since 2019; about 17,000 packages in unstable and 14,000 in stable have tests; over 2,400 bugs filed from what migration testing caught.
- [12:46] Ubuntu limits test machines to about one CPU and 1 GB RAM with an exception list for big tests. Debian would like to document the resources its testers use.
- [14:30] Running tests in full QEMU VMs on the official CI is still pending. Running VMs is easy; the hard part is choosing which package goes where and showing users which backend (QEMU or LXC containers) tested it. Some hosts are VMs and cannot run QEMU.
- [16:22] Ubuntu lets developers trigger a test against several new packages at once, which helps big transitions like adding a Python version. This is a release-team decision for Debian.
- [21:30] About half of source packages still have no autopkgtest. A maintainer asks for recipes, especially for graphical apps.
- [22:50] Advice: rerunning the build-time tests is often enough, but test the installed binaries, not the unbuilt tree. For GUIs, GNOME packages use the accessibility bus (the interface screen readers use) to press a few buttons; that also tests accessibility.
- [26:10] A test that only checks installability is now an RC bug (release-critical); the speakers say other infrastructure already checks installability. A tiny check like running a program with --help is fine if marked "superficial".
- [27:15] Calling the build's own test step from the autopkgtest probably runs against the source tree. Trick: move the source module away and see if the test still passes. Rebuilding the package inside autopkgtest wastes resources and should be avoided unless needed.
- [30:22] Fragile tests: do not match exact error or warning text, because lower layers change. By default any output on stderr fails the test; for ecosystems with deprecation warnings, turn those off or declare that you do not care about stderr (in autopkgtest this is the allow-stderr restriction; the name is our note, not said in the talk).

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Add a debian/tests/control with a real installed-package test to each of our own .deb packages (the repo shows no autopkgtest yet) (our note) | Take | Our .deb packages, CI | Standard Debian way; tests what the box actually gets |
| Run those tests with autopkgtest's QEMU backend (autopkgtest-build-qemu images) on our self-hosted runners, amd64 and arm64 (our note) | Adapt | CI, QEMU test batteries | Same tool Debian uses; covers both our CPU types |
| Use the extra-repository idea: test our kit and offline-pack repositories against the pinned Debian snapshot before publishing (our note) | Adapt | Kits, Market, update pipeline | Mirrors how Debian's security team tests updates before release |
| Write tests that check behaviour, not exact message text, and do not fail on harmless stderr | Take | Gateway, Go daemon and CLI tests | The talk's main quality lesson |
| Test on small boxes (1 CPU, 1 GB) and on big ones; catch "use every core" bugs (our note) | Take | Hardware lab, old x86 and Pi | Our boxes range from old PCs to big servers |
| For kiosk and desktop apps, drive a few buttons through the accessibility bus as a smoke test (our note) | Watch | Wayland desktop, kiosk | Cheap GUI test that also checks accessibility |

## Debian packages, tools and commands named
- autopkgtest — runs a package's installed-package tests — Debian package, the subject of the talk
- autopkgtest-build-qemu — builds VM images for the QEMU backend — part of autopkgtest
- autopkgtest unshare backend — runs tests in a namespace without root — new in autopkgtest at the time
- QEMU — machine emulator used as a test backend
- LXC — Linux containers, a backend used on Debian CI
- britney — Debian's testing-migration software (heard as "Brittany")
- piuparts — tests install, upgrade and removal of packages — not named in the talk (our note, related tool)
- debci / ci.debian.net — Debian's CI that runs autopkgtests (site named indirectly)
- dh_auto_test — debhelper step that runs build-time tests (heard as "DH auto test")
- fontconfig — font management library, mentioned for font packages
- Salsa — Debian's GitLab instance
- Vagrant — VM automation tool suggested by a listener (not Debian-specific)
- accessibility bus (AT-SPI) — interface screen readers use; GNOME packages drive GUI tests through it
- unshare — Linux namespace tool behind the new autopkgtest backend

## Open questions and things to verify
- From 2022. Check whether Debian CI now runs some tests in QEMU, and whether RISC-V workers became official (our note).
- Whether arm VM image building in autopkgtest-build-qemu works well for arm64 in Debian 13 (our note).
- The surname identifications of the hosts are UNCERTAIN; only "Paul", "elbrus" and "Antonio" are said.
- The name of the university lab lending RISC-V boards was not given.
- Whether our own .deb packages live in this repo or elsewhere; we found no packaging directory (our note).
- Which autopkgtest restrictions (for example isolation-machine, needs-root) our packages would need on a QEMU runner (our note).
- How the talk's Ubuntu limit (1 CPU, 1 GB) compares with our smallest leaf box; worth measuring (our note).

## One line from the talk
"Really try to test the binaries and not the tree."
