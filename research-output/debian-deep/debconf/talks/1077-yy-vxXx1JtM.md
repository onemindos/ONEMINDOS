<!-- SPDX-License-Identifier: Apache-2.0 -->
# Patterns for Testing Debian Packages

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=yy-vxXx1JtM |
| Event and speaker | DebConf17 (from the archive link in the transcript header; the speaker says "DebConf" and refers to an earlier, more detailed talk, heard as "in that 15", probably DebConf15, UNCERTAIN). Speaker: Antonio Terceiro (heard as "Tercero"), who started Debian CI. |
| Length | 39 minutes |
| Area | test |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 4 — a ready-made recipe book for testing our own .deb packages and kits the Debian-native way, which we do not do yet |

## The answer first

The talk gives seven proven recipes ("patterns") for testing a Debian package after it is installed, using autopkgtest, Debian's own test tool. The core idea: test what the user actually gets on the system, in a fresh throwaway machine, not what sits in the source folder.

For OneMind the best single step is small: give each of our own .deb packages a `debian/tests/control` file with one smoke test (for example "the command starts and prints its version"), and run it with autopkgtest in a clean container or VM in CI.

## What the talk says

- [00:10] Debian CI (debci) is a service that aims to run automatic tests for the whole Debian archive. The speaker started it in 2014 as a simple loop and grew it with help from summer students. The transcript gives the creation year of autopkgtest as 2016, which cannot be right given the 2014 start. UNCERTAIN.
- [01:40] There is a plan to use these results to decide how fast a package moves from "unstable" to "testing": faster when everything still works, blocked when a new upload breaks something.
- [02:17] The service keeps the test history of each package and about six months of logs, including which package versions were installed in each run. Coverage grew from about a hundred source packages to roughly 8,000, about 28% of the archive, around 20 new packages a day on average.
- [03:34] After writing and reviewing many test suites he kept seeing the same solutions. He wrote them up as "patterns" (a reusable, documented answer to a problem that keeps coming back) in a paper for a patterns conference. Each pattern has: title, context, problem, forces (trade-offs), solution, consequences, examples.
- [07:55] The basics. The specification (DEP-8, heard as "that page") says: test the package as installed. Tests are listed in `debian/tests/control`, in the same format as the main control file. Each test is a program under `debian/tests/`; exit code 0 means pass. A test can list its own extra dependencies; the `@` sign means "all binary packages built from this source". A newer `Test-Command` field lets you write the command inline. Since the dpkg in stretch, the needed source header is added automatically.
- [10:31] autopkgtest is the only complete implementation. It can run against a source package, a `.changes` file with freshly built binaries, or the current folder, and can use QEMU, LXC or no isolation at all.
- [11:38] Pattern 1, reuse existing tests: when upstream already has tests, write a small wrapper that runs them against the installed package. Unit tests suit libraries; acceptance tests suit applications. LXC is the example where upstream's tests already assume an installed system.
- [14:01] Pattern 2, test the installed package: many test suites secretly load code from the source folder. Change them to call programs by name and load libraries the normal way, so the system copy is used. Only when not under autopkgtest (he checks a variable heard as `ADTTMP`) should the source folders be added to the search paths. Otherwise you believe you tested the install but tested the source tree.
- [18:12] Pattern 3, clean and disposable test bed: use a fresh container or VM each run so a failure can be reproduced. This exposes missing dependencies at once. Run locally without isolation while writing tests, but always run clean before uploading. Debian CI used LXC and was moving to QEMU so kernel-level things (file systems, kernel modules) can be tested. Ubuntu is said to use both, depending on the architecture.
- [21:13] Pattern 4, acknowledge known failures: when a few of many tests fail and cannot be fixed now, keep a list of known failures and do not fail the run for those. All other tests then guard against regressions. Any failure not on the list fails the run. The list is a to-do list and must not live forever.
- [24:32] Pattern 5, generate test metadata automatically: for families of similar packages, a tool called autodep8 detects the package type and writes the test definition at run time. One fix in one place then covers a thousand packages. It supports Ruby, Perl, Python, Node.js, DKMS, R, ELPA (Emacs) and Go.
- [28:05] Pattern 6, smoke test: a quick test of the most basic function. It is also the place to test what only the Debian package adds (for example what the maintainer scripts do at install time), which upstream's tests never cover. Even running the program with `--version` catches broken library interfaces, missing dependencies, binaries built for the wrong processor generation, and packaging mistakes. The Chef package example installs one package through a recipe and checks that it is there.
- [31:56] Pattern 7, record an interactive session: for old programs with no tests, exercise the command line or network interface on a clean machine, save commands plus expected output in a file, and replay it. A tool heard as "CLI test" (probably clitest, UNCERTAIN) treats each `$` line as a command and the lines below as the expected output.
- [36:58] Questions: there is no built-in way to test under both systemd and sysvinit, though separate test beds could do it. Extra tests can be added on top of the generated ones through an append file under `debian/tests/` (exact file name UNCERTAIN).

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Add `debian/tests/control` with a smoke test to each of our own .deb packages (daemon, CLI, gateway): the command runs, prints its version, the systemd unit starts | Take | Our .deb packages | The repo shows no autopkgtest use today. This is the Debian-native way (house rule) and costs a few lines per package. (our note) |
| Run those tests with autopkgtest in a fresh container, and in a QEMU VM for anything that touches the kernel, disks or boot | Take | CI on self-hosted runners | Clean test bed pattern. A fresh machine proves our dependency lists are complete, which matters on a read-only image where nothing can be added later. (our note) |
| Check that our tests exercise the installed files, not the build folder | Take | Gateway (Python) and Go daemon test suites when run post-install | Pattern 2. A Python test that imports from the source tree passes even if the package ships a broken or missing file. (our note) |
| Use recorded command sessions (command plus expected output) as tests for the `onemind` CLI | Adapt | `onemind` CLI | Pattern 7. Cheap regression tests for the plain-text output of CLI groups; a file of commands and outputs is easy for a non-engineer to read. (our note) |
| Keep a visible known-failures list instead of deleting or loosening a failing test | Adapt | QEMU batteries, train gate | Pattern 4 fits our "never weaken a test" rule only if the list is explicit, reviewed and shrinking. Founder call whether such a list is allowed at all. (our note) |
| Define a tiny "smoke test" contract for every kit and offline pack: after install, one command proves it loaded | Adapt | Kits, Market apps | Same pattern outside .deb packaging: catches missing dependencies before the owner does. (our note) |
| autodep8 auto-generated tests for language families | Watch | Our .deb packages | Useful only if we ship many similar library packages; we ship a few applications. (our note) |

## Debian packages, tools and commands named

- autopkgtest — runs "as installed" package tests on a local system, LXC container or QEMU VM; in Debian.
- debci / ci.debian.net (heard as "DevNCI") — the archive-wide test service built on autopkgtest; Debian infrastructure.
- DEP-8 (heard as "that page") — the specification for `debian/tests/control`. UNCERTAIN that the speaker said "DEP-8"; the content matches.
- `debian/tests/control`, `Tests:`, `Depends: @`, `Test-Command:` — the test definition file and its fields.
- dpkg-source — adds the test-suite source header automatically from stretch on, per the talk.
- A second, incomplete implementation in the devscripts package (heard as "dev scripts") — named but not by command. UNCERTAIN.
- autodep8 (heard as "autodep edge", "alphabet page") — generates test definitions per package type; in Debian.
- gem2deb-test-runner (heard as "gen2dev test runner") — the Ruby team's test runner, with an `--autopkgtest` option; in Debian.
- QEMU / KVM, LXC — virtual machine and container test beds.
- clitest (heard as "CLI test") — replays a recorded shell session as tests; the talk does not say if it is in Debian. UNCERTAIN name.
- Example packages: lxc, chef, vim, a Ruby package heard as "Ruby Solace" (UNCERTAIN).

## Open questions and things to verify

- All numbers (8,000 packages, 28%, 20 a day, six months of logs) are from 2017; they have changed.
- The variable used to detect an autopkgtest run was heard as `ADTTMP`; newer autopkgtest versions use `AUTOPKGTEST_TMP` (our note). Check the current documentation before copying.
- The exact name of the append file for adding tests on top of autodep8 was not clear in the answer. UNCERTAIN.
- The paper with the full pattern catalogue is said to be linked from the conference schedule and the Debian CI documentation; the link itself is not in the transcript.
- How autopkgtest fits a read-only, image-based system like ours is not covered: the test bed would be a plain Debian 13 container with our package installed, not the finished image (our note). The image itself stays covered by our QEMU boot batteries.
- The "2016" creation date for autopkgtest is a speech-to-text or speaking slip. UNCERTAIN.

## One line from the talk

"You want to test what's installed in the user system."
