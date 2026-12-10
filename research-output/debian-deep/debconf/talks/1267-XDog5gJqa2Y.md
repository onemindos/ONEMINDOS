<!-- SPDX-License-Identifier: Apache-2.0 -->
# Tutorial: functional testing of Debian packages

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=XDog5gJqa2Y |
| Event and speaker | DebConf15 (from the archive address in the transcript header; the speaker also dates the talk to mid-2015). Speaker: Antonio Terceiro, introduced as a Debian Ruby developer and the person who started Debian Continuous Integration. |
| Length | 44 minutes |
| Area | test |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 4 — a ready-made, Debian-native way to test our own packages "as installed" inside a throwaway VM; we have nothing like it for our .debs today |

## The answer first

Debian has a standard way to say "here is how to test this package after it is installed": a small file plus a few scripts inside the package source, run by a tool called autopkgtest. The tool starts a clean container or virtual machine, installs the package, runs the scripts and reports pass or fail.

The single most useful thing for OneMind: give each of our own .deb packages two or three such "smoke tests" (does the command start, does the service answer) and run them in a QEMU machine in CI. This is the Debian-native way, so it fits our house rule.

## What the talk says

- [00:56] Automated tests do not replace manual testing, but they are a safety net that frees time for the things only a person can check.
- [02:10] autopkgtest (the tool) dates from 2006. In 2012 its rules were written down as DEP-8 (a Debian design document; heard as "DEPH" in the transcript). It describes a standard way for a package to declare its tests.
- [03:12] The key idea: these are not build-time tests. They test the package as installed on a real system, with programs and libraries in their final places, which is what the user actually runs.
- [04:03] In January 2014 the speaker got Debian Continuous Integration (debci, the site ci.debian.net) working: it runs these tests for the whole Debian archive. Two summer students later improved the web pages and the bug fixing.
- [05:16] The news feed only reports a package when it changes state (pass to fail or back). Always-passing and always-failing packages stay silent, so the feed is quiet and worth reading. Ubuntu runs the same kind of service and uses the results to decide which packages may move forward.
- [06:43] Numbers given: about 190 packages tested at the start, about 4,300 at the time of the talk, roughly 18.5% of source packages. A big jump came from switching on shared test recipes for whole families of Ruby and Perl packages. At the time only the amd64 architecture was tested.
- [10:12] How to declare tests: one header line in the package's main control file saying it has a test suite, and a file `debian/tests/control` that lists the tests. Each test is an executable file (usually a shell script). Exit code zero means pass, anything else means fail. A one-line test can be written directly as a "Test-Command".
- [12:20] Each test can list what it needs installed ("Depends"). The default is all the packages built from this source. A test can also ask for the build-time dependencies, for example to run the upstream project's own test suite.
- [13:37] "Restrictions" are extra requirements or warnings: the test breaks the test machine (so it gets a fresh one, and is skipped on a real system), needs root, is allowed to write to the error stream, needs a container or a full virtual machine (for restarting services or loading kernel modules), or needs the "recommended" packages too.
- [16:43] A common trap: by default any output on the error stream counts as a failure. Either declare that it is allowed or redirect it inside the script.
- [18:07] Tools: `sadt` (in devscripts) is the quick, limited runner from inside the source folder. `adt-run` (in autopkgtest) is the full one: you give it a source folder, a source package or a freshly built set of packages, then choose where to run — on your own machine, in a chroot (a walled-off folder), an LXC container, a QEMU virtual machine, or over SSH. Docker and pbuilder back ends were only wishes at the time.
- [21:46] Worked examples. A slide program: make a PDF and check the file really is a PDF. Rails: create a new empty app and run its tests, which catches breakage anywhere in a long dependency chain. Redmine: one script run several times with different databases and web-server modules, ending by fetching the web page and failing on an error page; about seven minutes in total.
- [22:40] Tips: shunit2 is a small test framework for shell scripts. [26:20] The tool gives each test a private temporary folder (the ADTTMP variable). [33:20] Copy tests out of the source tree before running so they cannot load code from the source by mistake.
- [24:46] A trap when running on your own machine without root: the runner cannot install anything, so it tests whatever version is already installed. The speaker's live demo failed at [32:00] for exactly this reason (an old installed version). For a new build, pass the freshly built packages to a clean chroot, container or VM instead.
- [30:45] autodep8 is a helper that writes the test list automatically for whole families of packages (Ruby, Perl, Node.js, and kernel modules built with DKMS). Adding a new family takes two small files.
- [34:53] For debugging, the runner can drop you into a shell inside the test machine, either always or only when a test fails.
- [36:42] Questions: the central service tests what is already in the archive and does not rebuild. Install scripts can be tested by having the test itself install the package as root. There was no good answer yet for tests that need a real graphical screen (a fake one via `xvfb-run` is the stopgap). Running tests before a package enters the archive was "possible" but not done in Debian then.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Add `debian/tests/control` with 2-3 smoke tests to each of our own .deb packages (CLI, daemon, kits) | Take | Our .deb packages and kits | Debian-native format; the repo shows no package-level installed tests today. Start tiny: "command prints its version", "service starts and answers". |
| Run those tests with autopkgtest using the QEMU back end in CI | Adapt | CI, QEMU batteries (T1-T5) | Gives a fresh machine per run and tests exactly what we ship. (our note) It complements, not replaces, our boot batteries: batteries test the whole image, this tests one package. |
| Mark tests with the right restriction: "isolation-machine" for anything touching services or the kernel, "needs-root", "breaks-testbed" | Take | Package tests | Keeps dangerous tests off a developer's own machine, as the talk explains. (our note) The same marking keeps them off live devices, in line with our "AI is read-only on live devices" rule. |
| Copy the "report only on state change" rule for the nightly suite | Take | Nightly AI daily-task suite, CI notifications | A quiet feed gets read. Constant pass/fail noise gets ignored. |
| Copy the Redmine pattern: one script, several configurations, end with an HTTP fetch that fails on an error page | Adapt | Gateway (FastAPI), Market apps | A cheap end-to-end check for each app: install, start, fetch one page. (our note) The talk shows this for a Debian package, not for containers; the pattern carries over. |
| Test the built packages before publishing them, not after | Take | Release pipeline | The speaker does this by hand with a wrapper; for us it should be a gate before a package enters an image. |
| GUI tests that need a real screen | Watch | Wayland desktop, kiosk mode | The talk had no real answer (only a fake X screen). (our note) We need a Wayland-aware approach; screen-driven QEMU tests are the likely route. |

## Debian packages, tools and commands named

- autopkgtest — the test runner for installed packages — in Debian (first upload 2006, per the talk)
- adt-run — the full runner command inside autopkgtest — in Debian
- sadt — simple runner, part of devscripts — in Debian
- autodep8 — writes test lists automatically for package families — in Debian (implied)
- debci / ci.debian.net — Debian's continuous integration service — a Debian service
- DEP-8 — the written standard for declaring tests — a Debian document
- shunit2 — test framework for shell scripts — used as a test dependency, so in Debian
- britney (heard as "Brittany") — the tool that moves packages between suites; Ubuntu feeds it test results — named only
- schroot, LXC, QEMU/KVM, SSH — places the tests can run — back ends that existed
- pbuilder, Docker — requested back ends, not yet written at the time
- sbuild — package build tool; a questioner asks about running tests after it — named only
- xvfb-run — starts a fake X11 screen for tests — named in Q&A
- DKMS — builds kernel modules on the user's machine — one of the autodep8 families
- pinpoint, Rails, Redmine, Apache (with Passenger), SQLite, PostgreSQL, MySQL, `file` — the example packages and helpers
- UDD, the maintainer dashboard and the package tracker — Debian sites that show the CI results

## Open questions and things to verify

- (our note) Names have changed since this talk: the runner command is now `autopkgtest` rather than `adt-run`, and the temporary-folder variable is now `AUTOPKGTEST_TMP`. Check the current manual before copying any command.
- (our note) Debian now uses these test results to gate movement into "testing", and tests more architectures. The talk describes an earlier, weaker state.
- Our own packages are not built from a classic `debian/` source folder today (the repo shows none). We need to decide where the test files live and how the runner is pointed at them.
- Can a "Testsuite" field hold two values at once (shared recipe plus custom tests)? The speaker did not know.
- UNCERTAIN: the names of the two summer students were garbled in the transcript and are left out here.
- UNCERTAIN: the header value for family recipes was heard as "autopkgtest-pkg-" plus the language name.

## One line from the talk

"You want to test the actual thing that users are going to use."
