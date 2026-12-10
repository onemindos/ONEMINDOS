<!-- SPDX-License-Identifier: Apache-2.0 -->
# Testing Debian on embedded systems using labgrid and gitlab-ci.

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=GnIIEYRJpGg |
| Event and speaker | A DebConf talk (the speakers thank DebConf; the year is not stated). Speakers: Manuel and Philip, test engineers at Mettler-Toledo who build Debian-based embedded devices; Manuel also contributes to Mobian. |
| Length | 44 min |
| Area | test |
| Transcript source | YouTube auto-captions (errors in names and terms are possible) |
| Worth for OneMind | 5 — a working recipe for the thing we do not have: automated tests on real boards, shared between people and CI, built from a Raspberry Pi, a relay board and free software. |

## The answer first

Some bugs appear only on real hardware. The speakers show how they test Debian devices every night with labgrid, a free tool that lets a script power a board on and off, flash it, log in over a serial cable and run tests, while making sure only one user holds a board at a time. A small helper computer sits next to each board. For OneMind this is the plan for our first real-board tests on the Raspberry Pi 5 and Jetson: one helper Pi per board, power and boot-mode under script control, a full reflash before each run, and the same pytest results flowing into CI.

## What the talk says

- [02:02] Why real hardware: emulation cannot show a new kernel failing to boot on a board, timing and performance, or trouble with attached hardware such as lost characters on a serial line. The hard parts are getting a broken board back quickly and handling many hardware setups.
- [03:19] Two real catches from nightly runs: a kernel update changed a power-chip driver so Ethernet and the SD card clashed and the board stopped booting (fixed in the device tree and sent upstream); and a screenless device was wrongly set to expect a touchscreen, found by comparing with earlier nightly builds.
- [04:46] labgrid has three parts. The exporter runs on a small Linux computer wired to the device under test and offers "resources": a GPIO pin (a software-controlled switch line) for power, a USB link for flashing, a serial port, a network link. The coordinator runs anywhere on the network and keeps the list of resources. The client runs on a laptop or in CI and asks for a "place" (one test station).
- [06:11] One exporter can serve several boards, but mixed power supplies and grounds caused electrical trouble, so they use one exporter per board.
- [08:07] Configuration is in YAML text files. The exporter file names each resource and how to find it; a place is created and resources are matched to it; an environment file binds drivers; a "strategy" describes the steps to reach a state such as "Linux shell" (power on, wait, log in).
- [11:16] Serial adapters are matched by the physical USB port path from udev (the Linux device manager), not by a device name that can change after reboot, so a dead adapter can be swapped without editing files.
- [12:26] A shell driver logs in over the serial line using the known prompt, user and password. A user locks the place, gets a console with one command, and unlocks when done.
- [14:07] Tests use pytest (a Python test tool). A test asks for the "Linux" state and labgrid powers and logs in by itself. Example: fail if the kernel log holds errors. Tests should stay as simple as what you would tell a colleague to do by hand. Results come out as JUnit files.
- [16:16] Recovery is not automatic: labgrid gives the tools (vendor USB loaders, fastboot, U-Boot's DFU mode, and a flash command that sends an image through the exporter), and you write the steps.
- [17:50] Lab benefits: hardware and its odd cables stay together and described; a bug report can just name the place number; at night CI spreads integration tests across places.
- [19:48] Their standard: one container image for the coordinator, one SD-card image for all exporters, one container image used by both CI and developers, and a blueprint for a place: exporter and board on one metal sheet, with serial, Ethernet, USB for flashing, and two GPIOs for power and the boot-mode jumper. A place needs only mains power and one network cable; the exporter makes a private sub-network for the board.
- [23:35] Two grids: a CI grid that must always be in a good state, and a developer playground with looser rules.
- [24:48] The CI job locks a place, writes the complete image to internal storage (so the starting state does not matter), runs tests, then restores a "known good" image before releasing the place.
- [27:54] One speaker is packaging labgrid for Debian; its dependencies were waiting in Debian's queue for new packages at the time. Mobian proof of concept: a Raspberry Pi with a relay board switches USB power and battery power of a PinePhone and presses the buttons of a OnePlus 6 to reach recovery mode. Power leaking back through the serial line kept one phone alive, so the serial lines are switched by relays too. A serial console log is captured for the whole run, which shows exactly where boot stops. This rig is unfinished: it has no recovery (reflash) step yet, the tests are trivial, and one of the two phones did not boot at the time.
- [35:55] Conclusions: a lab needs constant care (dead SD cards, loose cables), but manual testing across ten different devices is impossible. They test release-candidate kernels and LTS point releases as well as their stable platform, fix bugs upstream, then backport to the kernel series in their products (6.12, 6.6 and 6.1 are named).
- [39:11] Q&A: they also install freshly built Debian packages on the target board inside the packaging pipeline, as an extra job beside the usual checks. A shared community lab could work with a private network or several coordinators. Their devices run Debian user space, but the bootloader and kernel come from upstream with a small set of patches, not from Debian. A questioner suggests linking such a lab to Debian's package tests so packages are re-tested on real hardware when the kernel changes; they have not done that.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Build one labgrid place for the Raspberry Pi 5: helper Pi, relay for power, serial console, USB or network flashing | Take | Hardware lab, arm64 boards | We have no automated real-board tests. This is the smallest proven design. (our note) Our research notes already list labgrid as a gap to close. |
| Reflash the full image before every run and restore a known-good image afterwards | Take | Board tests, RAUC install path | A run never depends on what the last run left behind. (our note) It also exercises our real install path each time. |
| Capture the serial console for the whole test and keep it with the results | Take | QEMU batteries and board tests | Shows where boot stops. (our note) Worth adding to QEMU runs too if not already kept as an artefact. |
| Write a recovery step first: script the boot-mode switch so a board with a bad image can always be reflashed | Take | Lab design for Pi 5 and Jetson | The speakers call the unrecoverable board their most stressful early problem. |
| Two pools: a CI pool kept clean and a playground for agents and people | Adapt | R530 lab VMs and future boards | (our note) Fits our lab ring. AI agents and CI should not fight a person for the same board; labgrid's lock handles that. |
| Reuse the same pytest-style checks for QEMU and for boards, with JUnit output | Adapt | T1-T5 boot batteries | The talk uses pytest with JUnit output for boards. (our note) One test body for two targets is our idea; labgrid also has a QEMU driver; verify before planning on it. |
| Test release-candidate and LTS point-release kernels on boards | Watch | Real-time kernel variant, arm64 | They do this because they ship an upstream kernel with patches. (our note) Useful once we carry kernel patches; today we use Debian's kernel. |
| Phone relay rig for Mobian | Not for us | — | Our phone is an app on Android, not an OS on the phone. |

## Debian packages, tools and commands named

- labgrid (client, exporter, coordinator) — board control and test library by Pengutronix, GPL — the talk says it is being packaged for Debian, not yet in at the time.
- pytest with the labgrid plugin — Python test runner — status not stated.
- JUnit XML — common test result format — not a package.
- GitLab CI and Salsa CI — pipelines; Salsa is Debian's GitLab — Debian service.
- gitlab-runner — the program that runs pipeline jobs, here on a Raspberry Pi — status not stated.
- udev — Linux device manager used to match adapters by port — part of the base system.
- sysfs GPIO interface — kernel files for switching pins — kernel feature.
- microcom or picocom — serial console programs (speaker unsure which) — status not stated.
- fastboot — Android flashing protocol — status not stated.
- U-Boot DFU — flashing mode of the U-Boot bootloader — status not stated.
- NXP USB loader tool — factory flashing for NXP chips (name unclear, UNCERTAIN) — status not stated.
- systemd-run — runs the console logger in the background — part of systemd.
- openQA — screen-driven test system; said to combine easily with labgrid — status not stated.
- autopkgtest and debci — Debian package tests and their CI, raised by a questioner — Debian tools.
- lintian — Debian package checker, mentioned as another pipeline job — Debian tool.
- Mobian, postmarketOS wiki — Debian for phones; a wiki of phone serial ports — projects, not packages.

## Open questions and things to verify

- Whether labgrid is in Debian 13 or only in later releases is not known from the talk; check before relying on a package. (our note) If it is missing, a Python virtual environment on the helper Pi is the fallback.
- The year is not stated. One speaker's Debian start date is heard as 2024, which does not fit "one of the first Raspberry Pis"; treat as a caption error (UNCERTAIN).
- The names of the NXP loader tool and the serial program were not clear (UNCERTAIN).
- The talk does not cover Secure Boot or encrypted boards. (our note) Our boxes unlock disks with a TPM and boot only signed images, so lab flashing needs test keys and a defined way to reset the TPM state.
- It does not cover x86 PCs. (our note) Old PCs have no boot-mode pin; power can be switched by a relay or smart plug and boot chosen by network boot, and the R530's management controller already gives power and console control.
- How well labgrid's locks work with many AI agents at once is untested for us.

## One line from the talk

"we regularly see some bugs only show up on real hardware"
