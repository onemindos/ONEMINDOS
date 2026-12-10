<!-- SPDX-License-Identifier: Apache-2.0 -->
# running autopkgtest for your package

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=7WabjKdP7do |
| Event and speaker | DebConf20 (from the archive link in the transcript header). A discussion session ("BoF") led by Paul Gevers and Antonio Terceiro of the Debian CI team (spelling of the second name corrected from the machine transcript, UNCERTAIN), with other Debian developers joining in |
| Length | 47 min |
| Area | test |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 4 — a practical recipe for testing our own .deb packages the Debian way, and a clear view of how Debian tests installed packages |

## The answer first

autopkgtest is Debian's standard way to test a package after it is installed, not just while it is
being built. This session is a question-and-answer hour with the two people who run Debian's CI. For
OneMind it gives a ready pattern for our own .deb packages: add a small test definition to each
package, run it in a throwaway container or VM, and treat a test that only prints "help" as weak. The
single most useful thing to do: give each OneMind .deb a debian/tests/control file and run autopkgtest
on it in CI against the pinned snapshot.

## What the talk says

- [00:46] Where to start: ci.debian.net has a documentation link with a tutorial, and earlier DebConf
  sessions were recorded. A good shortcut is to copy from a package similar to yours.
- [02:00] Many autopkgtests simply run the software's own test suite. The difference from a build-time
  test: the build test checks the freshly compiled code in the source tree, while autopkgtest must
  check the installed package. That sometimes needs small changes.
- [02:53] Tricks to force "installed" testing: for Ruby the runner moves the local library directory
  away; for Python you copy the tests to a temporary directory and run from there, so the source copy
  cannot be loaded by mistake.
- [03:27] The simplest possible test is to run the program with its help option. It proves the package
  installs and that the dynamic linker (the part that loads shared libraries at start) finds
  everything. Weak, but better than nothing.
- [04:23] Almost any package that does something, rather than only carrying data, can be tested.
- [06:15] For a library: build a tiny program against the installed library (for example through
  pkg-config, the tool that tells a compiler how to use a library) and make it call something. apt's
  own tests do this.
- [07:16] autodep8 is a helper that writes the test definition automatically for common package types.
  If you also add your own debian/tests/control file, both sets of tests run.
- [08:08] A test can be marked with the restriction "superficial". The software that decides when a
  package moves from unstable to testing then does not reward it with a shorter waiting time, but a
  sudden failure still signals a problem, so it is useful for catching breakage caused by other
  packages.
- [09:26] CMake projects: no special recipe. Build systems often assume tests run in the build tree;
  sometimes you must patch them to link against the installed library, or build the tests and delete
  the freshly built copy first.
- [15:02] The real value of autopkgtest over build tests: it catches the case where an update to some
  other package breaks yours. That is why it gates migration.
- [16:54] A helper script (heard as "dd-autopkgtest", UNCERTAIN) runs autopkgtest on Debian's porter
  machines (shared machines for unusual hardware) and over SSH in a chroot.
- [18:30] Running locally: run autopkgtest directly on your machine for small packages, or use the LXC
  runner (lightweight containers, the same as Debian CI uses) or a KVM/QEMU virtual machine. Installing
  the debci package and running "debci setup" recreates the Debian CI environment exactly.
- [21:19] "isolation-machine" tests (tests that need a whole virtual machine, for example to reboot or
  load kernel parts) are not yet run on ci.debian.net. The code is nearly ready; the blocker is worker
  hosts with nested virtualisation, and every worker of an architecture must support it or results
  become flaky.
- [26:07] Test-only programs do not need their own binary package: the whole source tree is unpacked
  for the test, so a test can build what it needs. GNOME installs tests under a libexec
  "installed-tests" directory; a proposal to add test locations to the file system standard was being
  discussed elsewhere.
- [29:40] Test data should travel with the source package where possible: tests that fetch data from
  the internet are discouraged, and a separate data package is hard to keep at a matching version.
- [31:50] What counts as superficial: only printing help or only checking that the package installs.
  Building a small program that actually exercises the library is not superficial. A test that is
  just the "true" command is a release-critical bug.
- [34:33] Graphical programs: run under xvfb-run (a fake screen in memory); GNOME tests through the
  accessibility interface, which also checks accessibility; dogtail and xdotool (UNCERTAIN) were
  named; Qt has built-in support.
- [35:56] Common patterns (checking a pkg-config file or a CMake package file works) should move into
  autodep8, which already covers Ruby, Perl, Python, DKMS, R and Go. autodep8 only knows which runner
  to call; each language team owns its runner.
- [38:40] Help wanted: autopkgtest is written in Python and debci in Ruby; the infrastructure is
  automated with Chef; many merge requests wait because the two maintainers did not write the original
  code. A cross-architecture testing patch used by Ubuntu for about a year was still unmerged.
- [40:24] Debian CI workers were dying often. Suggested fix: create a fresh VM for each test run and
  throw it away afterwards. autopkgtest supports this; the team wants to avoid being tied to one cloud
  provider.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Add debian/tests/control to each of our own .deb packages and run autopkgtest in CI | Take | Our .deb packages (daemon, CLI, gateway, desktop bits), CI | The repo has no autopkgtest today. It is the Debian-native answer to "does the installed package work", which fits our house rule |
| Run those tests in a clean QEMU VM or container built from our pinned snapshot | Take | CI runners, hardware lab | The talk's key point: test the installed package, in a clean system, so a missing dependency is caught. (our note) autopkgtest has a qemu runner; our lab already has KVM |
| Use "isolation-machine" tests for anything that needs a reboot, systemd units, or kernel features | Adapt | Boot and update tests alongside the T1-T5 battery | Debian CI could not run these in 2020, but we can, because we own VMs. Good fit for service start-up and A/B update checks of single packages |
| Start with a help or version smoke test per package, marked superficial, then add one real behaviour test | Adapt | All our packages | Cheap first step; the talk is clear it is only a start |
| When a snapshot bump is proposed, run the autopkgtests of our packages against the new snapshot | Take | Security-rebuild flow | This is exactly the "another package's update broke mine" case the talk says autopkgtest exists for |
| Test desktop and kiosk programs with a virtual display | Watch | Wayland desktop, kiosk | The talk names xvfb-run, which is X11 only. (our note) for Wayland a headless compositor is the equivalent; needs its own research |
| Run our own debci instance | Not for us | — | Built for tens of thousands of packages; our CI can call autopkgtest directly |

## Debian packages, tools and commands named

- autopkgtest — runs tests against installed packages; in Debian (written in Python).
- debci — the Debian CI system; in the archive but not in testing at the time (written in Ruby).
- debci setup — command that creates the same test container Debian CI uses.
- autodep8 — generates test definitions for common package types; a Debian tool.
- debian/tests/control — the file that declares a package's tests and their restrictions.
- superficial, isolation-machine — test restrictions named in the talk.
- LXC — container runner used by Debian CI.
- KVM/QEMU — virtual machine runner option.
- pkg-config, CMake — build helpers discussed as test subjects.
- xvfb-run — runs graphical programs on an in-memory screen.
- dogtail — GUI test tool using the accessibility interface.
- xdotool — GUI automation (UNCERTAIN, heard as "x2.2").
- bambam — package cited as a GUI test example.
- britney — the testing-migration software (heard as "Brittany").
- dd-autopkgtest (UNCERTAIN name) — helper script for porter machines, on Salsa.
- Chef — configuration tool running the CI infrastructure at the time.
- ci.debian.net — the Debian CI web service.

## Open questions and things to verify

- The session is from 2020. (our note) check whether ci.debian.net now runs isolation-machine tests
  and whether debci is in Debian 13.
- Whether the cross-architecture testing patch was merged is not known from the talk; it matters for
  testing arm64 packages from x86 runners.
- The proposal for standard test directories in the file system layout: outcome unknown.
- UNCERTAIN: the exact script name for porter machines, the GUI tool heard as "x2.2", and the cloud
  providers hosting CI workers.
- (our note) Our Go and Python packages may be able to use autodep8's ready-made runners; verify
  which of our packages match its naming rules before writing tests by hand.

## One line from the talk

"It's better than nothing"
