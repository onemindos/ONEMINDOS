<!-- SPDX-License-Identifier: Apache-2.0 -->
# Running tests and analysing results on an Embedded Debian system with BMW/Genivi tooling

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=W_qLhGLkOjM |
| Event and speaker | DebConf18, 3 August 2018 (from the archive link in the transcript header). The speaker introduces himself as a long-time Debian developer working at BMW Car IT; his name is heard as "Igarth Machinos" (probably Aigars Mahinovs, UNCERTAIN spelling). |
| Length | 49 minutes |
| Area | test |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — a clear recipe for automated testing on real devices, which we lack; the specific BMW tools were not yet released |

## The answer first

A BMW test engineer explains how car head units are tested at huge scale, and which pieces he wants to bring into Debian: a log stream standard (DLT), a Python log-analysis tool, and a test runner that drives real hardware.

For OneMind the value is the shape of the setup, not the tools. The single most useful thing to take: build our first real-board test rig the BMW way. A test host fully controls the box (power through a relay, serial and network only through the host), flashes it, waits for it to report ready in its log, runs tests, writes start/stop markers into the log, and reboots the box to a known state after any crash. Results come out as JUnit files for CI.

## What the talk says

- [00:11] The speaker has been a Debian developer and Python developer for many years, earlier tested devices at Nokia and a set-top box for the BBC, and joined BMW Car IT after DebConf15.
- [02:16] A modern car is full of screens and up to 80 computers. Merging them into fewer, larger computers adds complexity, which needs more testing.
- [04:57] Car software lives very long: about 2 years to first car, years more across the brand range, then up to 25-35 years of security updates. The people who wrote it will be gone, so automated tests must keep running and keep telling you if a patched library broke anything.
- [07:27] The head unit project ("MGU", the media graphics unit) has about 194 Git repos, 64 SVN repos holding pre-built binaries, 62 domain "meta" repos joined as submodules, around 11,000 packages, a 1 GB+ image, 12 GB of extra debug and test packages, 4 hardware variants and 30 partitions.
- [09:44] Three test levels: inside a domain (unit tests), integration across a meta repo, then release level. At each level the build must pass acceptance tests on both virtual and real hardware before changes move up.
- [10:53] Scale: up to five release candidates on two branches daily, about 800 system builds and 2,400 component builds a week, over 1.3 million tests a week.
- [12:20] After a release, longer tests run for up to a week: does the unit drop to low power after two hours, power down fully after days so the battery is not drained, and wake fast. Then dozens of teams test in real cars.
- [15:04] AUTOSAR (car industry standards group) wrote the DLT standard: Diagnostic Log and Trace. GENIVI (another industry group) builds the software.
- [17:36] The DLT daemon runs on the device, collects logs from many sources (including syslog), keeps them in RAM so it disturbs the device less, and streams everything from boot to any client that connects. Each source has an application ID and context ID, each with its own log level the client can change live. Messages are typed and can carry binary data; time is stamped on the device and on the receiver.
- [21:27] Crash dumps are sent out through the log and deleted from the device, so the device does not fill up. Test tools can also inject lines into the log to mark when each test starts and stops.
- [23:04] GENIVI's DLT Viewer is a desktop app for reading logs. For automation BMW wrote "DLTlyse" (heard as "DLTLize"), a Python framework: logs are parsed in C by libdlt and fed to Python plugins, each subscribed to certain IDs. Licence: Mozilla Public License 2.0, and it is meant to go into Debian.
- [25:53] Plugins can write CSV files and JUnit test results. Example: a memory plugin records available memory each second and fails the test if it ever drops below 1 GB. The graph shows memory steady after boot, so no leak.
- [30:27] A second tool, a test runner (heard as "XTE") built on the Python test tool nose, does the full cycle: set up logging, switch the device into flashing mode, flash, boot, confirm it came up, mark setup as done in the log, then collect tests from hundreds of team folders.
- [32:11] A release-team-owned file decides which tests count for build acceptance and which flaky tests still run but cannot fail the build. Failed tests can be retried. After a crash the runner waits for the full crash dump, then reboots the target to a known good state so one crash does not fail the next 20 tests.
- [36:03] A log monitor thread follows the device state (all services up, or recovering from a crash). Tests check the device's own logged state instead of guessing from screenshots. The analysis tool runs live during tests, so results exist the moment the run ends.
- [37:35] Lab setup: the device talks only to a test host (Ethernet, CAN, serial), so the host can fake services such as update servers. An Arduino with a relay cuts power, presses buttons and plugs or unplugs USB.
- [34:57] The runner was not yet ready for open source at the time (he had hoped to release it by this talk); [41:35] he planned blog posts showing a Raspberry Pi as the test target, and the goal of Debian packages for the whole setup.
- [42:37] Q&A: security updates go through full testing, so they are slow; urgent problems are handled by switching features off remotely first. Demo: a DLT daemon on his laptop feeding journal messages and per-process load data (a KPI tool) into the viewer. Hackable car software is unlikely because road-safety certification forbids uncertified software.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Build a real-board rig: test host plus a USB relay to power-cycle the box, serial console, isolated network | Take | Hardware lab, Raspberry Pi 5 and x86 boards | We have no automated real-board tests yet. This is a cheap, proven layout. |
| Test runner writes "test X start/stop" lines into the box's journal and reboots to a known state after any crash | Adapt | QEMU boot batteries (T1-T5), hardware lab | (our note) Use the systemd journal and `logger`, not DLT; same idea, Debian native. |
| Check readiness from logged state (for example a "health OK" journal line or systemd target), not from screenshots | Take | RAUC health check, boot batteries | Matches our health-checked rollback; tests and rollback can share one signal. |
| Keep a release-owned list of which tests gate a release and which are known-flaky | Take | CI, release process | Mirrors our "flakes are rerun" rule, but makes the flaky list explicit and owned. |
| Long soak tests: memory trend over hours, idle power behaviour, fast wake | Adapt | Hardware lab, field boxes | (our note) A 24-hour memory-leak test on a hub with k3s and local AI would catch real problems. |
| Ship crash dumps off the box instead of filling the disk | Watch | Read-only root, logging | (our note) Debian's systemd-coredump and systemd-journal-upload can do this natively; check settings before building anything. |
| DLT daemon, DLT Viewer, DLTlyse | Not for us | — | Car industry format; Debian's journal plus our own small analysis is enough. |

## Debian packages, tools and commands named

- DLT daemon (GENIVI) — on-device log and trace collector — talk says GENIVI tools would be packaged for Debian.
- DLT Viewer (GENIVI) — desktop app to read DLT logs.
- libdlt — C library to parse DLT logs; plus a BMW-written Python binding.
- DLTlyse (heard "DLTLize") — BMW's Python plugin framework to analyse DLT logs; MPL-2.0; planned for Debian.
- XTE (heard; UNCERTAIN name) — BMW test runner on top of nose; not released at the time.
- nose — Python test runner (heard as "NOS").
- Jenkins — CI server that shows JUnit results.
- JUnit XML — common test result file format.
- KPI logging tool (heard "DPL KPI", probably dlt-kpi; UNCERTAIN) — logs per-process CPU and memory into DLT.
- systemd journal / syslog — fed into DLT in the demo.

## Open questions and things to verify

- Whether DLTlyse, python-dlt and the test runner were ever published and packaged in Debian (our note: check the Debian archive for dlt-daemon and related packages before assuming).
- The promised Raspberry Pi example blog posts: did they appear?
- nose is no longer maintained (our note); any modern version of this would use pytest.
- (our note) Debian-packaged board-test tools such as labgrid or LAVA may give us the relay/serial/flash layer ready-made; verify availability in Debian 13.
- Speaker and tool names come from speech-to-text and may be wrong. UNCERTAIN.

## One line from the talk

"up to 80 different computers in it" (about how many computers a modern car holds)
