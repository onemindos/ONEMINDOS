<!-- SPDX-License-Identifier: Apache-2.0 -->
# Automated Validation in Debian using LAVA

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=VcThkY-uuMY |
| Event and speaker | Speaker not named in the talk. The archive link in the transcript header places it at DebConf14 (2014). The speaker works on LAVA at Linaro's Cambridge lab and says packaging LAVA for Debian was their main job for a year. Others named: Andy (open-hardware "lab in a box"), Antonio (co-worker, answers a question), Lars (original vmdebootstrap author), Daniel and Patrick (audience). |
| Length | 51 minutes |
| Area | test |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — the clearest picture of what automated real-board testing needs (power switching, serial control, a recovery image, error classes); we have none of this yet, but the 2014 tool details are dated |

## The answer first

LAVA is Linaro's system for booting real development boards (and VMs) automatically, running tests on them and keeping the results over time. This 2014 talk announces that LAVA is now packaged in Debian and offers it to Debian for testing the ARM multiplatform kernel, the installer and upgrades.

For OneMind it is a checklist for the hardware lab we have not built: remote power, serial console control, a way to recover a "bricked" board without a human, and a clear split between "lab broke" and "test failed". The single most useful thing: when we build real-board tests for Pi 5 and old PCs, design board recovery first, and pin every test input to a snapshot so old tests can be rerun.

## What the talk says

- [00:00] Goal: grow LAVA from kernel and basic root filesystem testing on development boards to more architectures and uses, with Debian's help. Slides and a shared notes document are offered.
- [00:41] LAVA used to be installed from PyPI (Python's package site). The speaker spent about a year packaging it; it is now in Debian for the "jessie" release.
- [01:03] What LAVA does: continuous integration (automatic testing on every new build). Kernel CI jobs submit builds; the main instance has 103 devices online and a staging instance about 40 more. Images tested include Ubuntu, OpenEmbedded, Yocto; Fedora showed little interest.
- [02:23] Main work so far is kernel boot testing, then tracking performance and LTP (Linux Test Project) results over time. New "multi-node" lets one test span several devices that synchronise over serial and can even run different operating systems.
- [03:24] Key message: LAVA does not write or prescribe tests. The people who want the data write the tests and the summary reports. Results are kept long-term and can be exported.
- [05:41] Extra hardware can extend LAVA: a relay board (heard as "NMP", UNCERTAIN) that switches the SD card, network or SATA under test control. This allows hostile tests and bootloader testing: if a bootloader bricks the board, switch back to the good card. Automatic board recovery is the heart of automation; some boards fail in silent ways, so tests add diagnostics.
- [07:32] Support: mostly ARMv7 boards, ARMv8 arriving via new hardware and models, some x86 test devices, any QEMU architecture by emulation, and VMs on ARM boards. "Dummy devices" are a chroot or SSH target that is already set up; avoiding clashes between jobs is the test writer's problem.
- [09:54] Bootloaders: U-Boot first, UEFI is the next big one, GRUB support is planned but not there. Only Linux kernels tested so far.
- [10:49] Test jobs are YAML plus shell. LAVA records whether deployment worked, then your tests, with parsers for pass/fail and measurements with units. For other suites (LTP, Python tests) writing a small wrapper script that prints simple results is often easier. LAVA adds a POSIX-shell overlay of helper scripts to the image.
- [12:54] They push back on board makers: a board that needs manual steps to boot cannot be automated, and they boot each board several times per test.
- [13:50] Debian: LAVA infrastructure moved from Ubuntu to Debian packages. Plan to test the armmp kernel (Debian's one kernel for many ARM boards) to show not just that it boots but that the board's hardware works, and to track that over time. Wants better initramfs options (the default uses klibc) and to test the Debian installer on ARM unattended, using dual media.
- [17:29] Bigger idea: with piuparts, ci.debian.net and archive rebuilds, LAVA lets Debian test package combinations, upgrades across releases (squeeze to sid), "dirty" systems with random config changes, and client/server pairs where one side is upgraded first.
- [19:30] Tip: "hacking sessions". Give your SSH public key and IRC nick; LAVA boots the chosen device and image, starts OpenSSH and messages you the login.
- [21:01] Planned refactoring: modular code, a dry-run that shows every step a job would take, and error classes: LAVA bug, infrastructure fault (a switch died), job error (typo), or real test failure. On errors, grab diagnostics while still connected. Per-board timeouts instead of one long default.
- [24:37] Andy's open-hardware "LAVA in a bag": up to six devices, one 5 V input, built-in power switching, network switch and remotely controlled serial that can be cut during reset (one board locks its bootloader if serial stays connected).
- [26:48] Demo: a KVM job using an image built with vmdebootstrap, checksum check, overlay, boot time tracked, network and install tests. A model of an ARMv8 CPU running on x86. A Panda board over a Cyclades serial server: a "master image" on one SD partition flashes the test image to other partitions, LAVA drives U-Boot with pexpect, then returns to the master image to collect results.
- [35:36] A lesson in the demo: an old test failed because Ubuntu removed that release from its mirrors. Put what tests depend on in your own repository or a snapshot so they can be rerun years later.
- [43:05] Q&A: the serial connection is a per-device command (telnet, screen, minicom, IPMI all work). Hacking sessions need a network for now. Signed images that cannot be unpacked are not supported yet; the plan is to verify and deploy them as is. Package dependencies in tests can be named per distribution; on OpenEmbedded, which cannot install packages, LAVA just warns.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Build the planned real-board lab around remote power + serial console + automatic recovery (a known-good boot medium to fall back to) | Adapt | Testing, hardware lab (labgrid is already on our worklist) | The talk shows recovery is what makes unattended board tests possible; RAUC rollback tests will brick boards sometimes |
| Classify every lab failure as tool / lab / job / real failure | Take | CI, QEMU T1-T5, lab | Stops flaky hardware from being mistaken for a real regression, and matches our "flakes are rerun" rule |
| Pin every test input to snapshot.debian.org timestamps and our own artifact store | Take (we already pin image builds to snapshots) | CI, image build | The talk's failed rerun shows unpinned inputs make old tests impossible to repeat |
| Per-board boot timeouts instead of one global default | Take | QEMU batteries, lab | Faster failure on fast boards; long timeouts hide hangs |
| Track boot time and test pass rates over time per board type | Adapt | CI dashboards | Catches slow drift (boot time, hardware not working) that a single pass/fail misses |
| Consider LAVA itself (lava-server, lava-dispatcher) for the lab | Watch | Hardware lab | Debian-packaged and mature, which fits "Debian native first"; but it is heavy, and labgrid may suit a small lab better (our note: compare before choosing) |
| Signed images in the lab must be deployed and verified as is, not unpacked | Take | Secure Boot, RAUC bundles, lab | Our signed bundles and installer must be tested exactly as shipped |

## Debian packages, tools and commands named

- LAVA (Linaro Automated Validation Architecture; our note on the expansion) — board test framework — talk says it is packaged in Debian for jessie
- QEMU / KVM — emulation and virtual machines — named
- LTP (Linux Test Project) — kernel test suite — named
- vmdebootstrap — builds Debian VM images — named, author Lars
- piuparts — install/upgrade/remove package tests — named
- ci.debian.net — Debian's package CI — named
- initramfs-tools, klibc — boot-time early environment tools — named
- linux-image armmp — Debian multiplatform ARM kernel — named
- debian-installer — Debian's installer — named
- U-Boot, UEFI, GRUB — bootloaders — named
- OpenSSH server — remote login for hacking sessions — named
- pexpect — Python tool to drive serial consoles — named
- apt-get — used by LAVA's package-install helper script — named
- lsb-release — distribution identification — named in Q&A
- telnet, screen, minicom, IPMI — ways to reach a serial console — named
- Debian BTS — bug tracker — named

## Open questions and things to verify

- Speaker's name is not said in the talk (our note: LAVA's Debian packager at the time is widely known, but we do not state it here).
- All numbers (103 devices, about 40 on staging, 47-second job, 5-second kernel boot) are from 2014 and only describe Linaro's lab then.
- The relay board's name ("NMP") is UNCERTAIN. "Larva" and "Lama" in the captions mean LAVA.
- LAVA has changed a lot since (the refactoring described here became a new dispatcher, and job files moved to YAML). Check current Debian packages and docs before adopting.
- Whether LAVA now handles GRUB, UEFI Secure Boot and signed images without unpacking is not answered here.
- Whether LAVA fits a one-person lab (Dell R530 VMs plus a few boards), versus labgrid, needs our own comparison.

## One line from the talk

"Give us a board that we can reasonably automate."
