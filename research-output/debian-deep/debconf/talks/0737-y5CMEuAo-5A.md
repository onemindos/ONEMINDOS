<!-- SPDX-License-Identifier: Apache-2.0 -->
# BoF: running autopkgtest for your package

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=y5CMEuAo-5A |
| Event and speaker | DebConf20 (2020), per the archive link in the transcript header. Hosts introduced as Paul Gevers and Antonio Terceiro (surname heard as "D'Essero"; corrected from Debian knowledge, UNCERTAIN), with questions from a shared pad and IRC |
| Length | 44 min |
| Area | test |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — practical rules for testing installed packages the Debian way; directly usable for our own .debs and kits, though it changes no big decision |

## The answer first
autopkgtest is Debian's standard way to test a package after it is installed, not just after it is compiled.
This open Q&A gives practical answers: start small, test the installed files rather than the source tree, mark thin tests "superficial", use autodep8 for common languages, and test GUIs with a virtual screen.
For OneMind, the most useful step is to give each of our own .deb packages a debian/tests/control file and run autopkgtest on it in CI inside a throwaway VM, before the package goes into an image.
That catches breakage caused by a Debian update to something our package depends on.

## What the talk says
- [00:46] Where to start: ci.debian.net has a documentation link with a tutorial, and earlier DebConf sessions were recorded. Copy the tests of a similar package (for example another Python library).

- [02:00] Many autopkgtests just run the upstream test suite. The catch: at build time tests run against the freshly built code, but autopkgtest must run against the installed package. Ruby's test runner moves the local library folder away; for Python you can copy the tests to a temporary folder so they load the installed code.

- [03:27] The simplest test is running the program with --help. It is thin, but it proves the program installs and the dynamic linker (the part that loads shared libraries at start-up) finds everything.

- [04:23] Nearly every package that does something (not pure data) can be tested somehow.

- [05:15] Go library packages ship source only, so their tests just rebuild the code and rerun upstream tests; the speakers are unsure that is worth much.

- [06:15] For any library package, a useful test is to build a small program against the installed library. The apt package does this with pkg-config to check its .pc file is right, and another speaker did the same for a library.

- [07:31] autodep8 (a tool that generates standard tests for packages of a known type, such as Python, Perl, Ruby or Go) can be combined with your own debian/tests/control file: both sets run.

- [08:17] A test that only does --help should carry the "superficial" restriction (a flag in the control file). Then the release tooling still uses it to spot breakage but does not give the package a faster move into testing for passing it.

- [09:29] CMake and similar: ideally tests run against installed binaries; sometimes upstream build systems assume the build path and need patching.

- [15:02] The main value of autopkgtest over build-time tests: it catches breakage that other packages cause in yours, which matters for migration to testing.

- [16:54] A helper script by "Michael Bank" (surname as heard, UNCERTAIN) called dd-autopkgtest runs tests on Debian porter boxes (shared machines of other CPU types) and in local chroots.

- [18:30] On your own machine you can run autopkgtest directly, or use the lxc runner (the same one ci.debian.net used) or a KVM virtual machine. Installing the debci package and running debci setup gives you the same container setup as the real service.

- [21:19] Support for the isolation-machine restriction (tests that need a full VM, for example to reboot or load kernel modules) on ci.debian.net was close but needed worker hosts with nested virtualisation. Mixing VM and non-VM workers would make tests flaky, so all workers of one architecture must support it or none.

- [26:15] Test-only programs do not need their own binary package: the whole source tree is available during the test, so build test helpers there. Separate data-only test packages can make versions drift apart. Tests should avoid needing the internet.

- [27:24] Some GNOME packages ship test programs in a libexec "installed-tests" folder, and someone is proposing to extend the filesystem standard (FHS) with test locations; neither is settled.

- [31:50] What counts as superficial: --help is; building an app against a library and actually exercising its API is not. A test that is just `true` is a release-critical bug.

- [34:33] GUI testing: many tests use xvfb-run (a virtual X screen); GNOME tests through the accessibility bus, which also checks accessibility; dogtail is another option, and Qt has built-in support.

- [35:56] Common test patterns (for CMake or pkg-config) should go into autodep8, which only generates the control file; each language team owns its own test runner.

- [38:40] Help is wanted: autopkgtest is Python, debci is Ruby, infrastructure is managed with Chef. Throwaway cloud VMs per test were discussed, but must not lock Debian into one provider. Many open merge requests (including cross-architecture testing from Ubuntu) wait for reviewers.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Add a debian/tests/control to each of our own .deb packages (Go daemon, CLI, gateway) with at least one real test that exercises installed files (our note: the repo shows no autopkgtest use yet) | Take | Our own .deb packages, CI | Debian's standard way to prove a package works once installed |
| Run autopkgtest with the qemu runner (autopkgtest-virt-qemu, image from autopkgtest-build-qemu) on our self-hosted CI runners, against our pinned trixie snapshot (our note) | Adapt | CI, QEMU batteries | Full VM gives the isolation-machine level, so tests can touch systemd and reboot, like our T1-T5 batteries |
| Mark --help-only tests "superficial" and never ship a test that only runs `true` | Take | Packaging rules | Keeps our test counts honest, same rule as Debian's release team |
| Rerun our packages' autopkgtests whenever the nightly security pipeline picks a newer snapshot (our note) | Adapt | os/update security pipeline | The talk's main point: other packages' updates break yours; this is when it happens |
| For desktop and kiosk checks, look at dogtail and the accessibility bus rather than screenshots (our note: we use Wayland, so xvfb-run fits X11 apps only; check a headless Wayland compositor) | Watch | Wayland desktop, greetd, kiosk mode | Tests the UI and its accessibility at once |
| Run the full debci service ourselves (our note) | Not for us | CI | Too much for our size; plain autopkgtest in GitHub Actions is enough |

## Debian packages, tools and commands named
- autopkgtest — runs installed-package tests (written in Python) — in Debian
- debian/tests/control — the file listing a package's tests and restrictions — Debian standard
- autodep8 — generates standard tests for known package types — in Debian
- debci — the software behind ci.debian.net (written in Ruby); `debci setup` — in the archive, but the talk says not in testing at that time
- ci.debian.net — Debian's CI service for autopkgtest
- Restrictions named: superficial, isolation-machine
- lxc runner, KVM/qemu — test environments for autopkgtest — named
- dd-autopkgtest — helper script for porter boxes, on Salsa — not stated to be a Debian package
- pkg-config — tool reporting compiler flags for libraries — in Debian
- xvfb-run — virtual X display for GUI tests — named
- dogtail — GUI test tool using accessibility — named
- Chef — configuration tool used for the CI infrastructure — named
- Britney — Debian's testing-migration software (heard "Brittany") — named

## Open questions and things to verify
- This is a 2020 snapshot. Whether ci.debian.net now supports isolation-machine and cross-architecture tests is not covered (our note: check current docs).
- The "x2.2" tool mentioned for GUI tests in the Bambam example is unclear. UNCERTAIN.
- The proposed FHS test locations (such as a tests folder under /usr) were only a proposal at the time.
- How our own .debs are currently built (debhelper source packages or a simpler packer) decides how easily autopkgtest fits (our note: verify in the repo).
- Names heard: "Antonio D'Essero", "Michael Bank", "Pino", "Samuel", "Simon", "Ian and Martin". Treat surnames as UNCERTAIN.

## One line from the talk
"just having bin true as your test, that's RC"
