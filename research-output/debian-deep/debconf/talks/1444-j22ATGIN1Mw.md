<!-- SPDX-License-Identifier: Apache-2.0 -->
# LAVA: full-system testing on real hardware

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=j22ATGIN1Mw |
| Event and speaker | DebConf13 (2013, per the archive link in the transcript header); speaker introduced only as "Antonio", working at Linaro |
| Length | 20 |
| Area | test |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — LAVA is a candidate for our biggest test gap (automated tests on real boards), but this 2013 talk shows an old version and no comparison with simpler tools |

## The answer first
LAVA is a test lab system. It takes a test job, picks a free real device, writes an OS image onto it,
boots it, runs shell tests, and collects the results in a web dashboard. It was built at Linaro for ARM boards.
OneMind has QEMU tests and a hardware lab but no automated real-board tests yet. The most useful thing to do:
try LAVA (Debian packages, our note) on one Raspberry Pi 5 and one old x86 PC in the lab, driven from our CI,
and reuse the same tests we already run in QEMU.

## What the talk says
- [00:10] The speaker works at Linaro (heard as "Aros", UNCERTAIN spelling), whose mission is to improve Linux on ARM. They need a way to check that engineering work actually works on hardware. LAVA is that tool.
- [01:05] LAVA stands for Linaro Automated Validation Architecture. It receives jobs, assigns them to free devices, deploys an OS image (Debian, Ubuntu, Fedora, OpenEmbedded, Android), boots it, runs tests and pulls results back to a dashboard.
- [01:55] Tests are just shell commands, kept in a version-control repository, run on the "device under test" (the board being tested).
- [02:18] Supported devices: ARM development boards in Linaro's Cambridge lab, phones and tablets, early ARM servers (Calxeda Highbank), ARM Fast Models (slow proprietary emulators), and QEMU / x86 KVM virtual machines. KVM lets them check ARM kernel work does not break x86.
- [03:41] Key rule: a device must always be recoverable, even after a broken kernel or bootloader. That needs out-of-band management (control from outside the OS: fastboot, IPMI, network boot) or at least a serial console to see early boot logs.
- [04:57] Image needs are small: it must boot straight to a shell with no login prompt, and have a POSIX-like shell.
- [05:36] Typical flow: source and tests in version control; Jenkins (a CI server) builds on a timer or per commit, generates a LAVA job from the build output and submits it; LAVA runs it and reports back.
- [06:42] A job is a JSON file naming the device type, the OS image and the tests. Test definitions are reusable across devices and jobs. A new command-line tool to auto-generate these was in progress.
- [08:03] Results come two ways: helper commands LAVA puts on the device (a command passing means the test passes; you can also declare pass/fail directly and attach measurements such as benchmark numbers), or regular-expression matching on an existing test suite's output, with a mapping of its words to pass / fail / skip.
- [10:04] Demo: the job file lists actions (deploy image, then run shell tests pulled from a Bazaar repository). The test definition is YAML with metadata, dependencies (installed the right way for each distribution), and run steps.
- [12:37] Linaro reuses upstream test suites a lot, for example the Linux Test Project, by writing a matching pattern for their output.
- [13:07] The web UI lists lab devices, accepts job submissions and shows live console output while the device boots and tests run. The KVM demo was fast; real boards are slower because the image must be written to SD card or similar.
- [14:58] Architecture: web UI and dashboard (can mark devices offline for maintenance), a relational database, a scheduler daemon that assigns jobs, and a dispatcher process with a back end per device type. The dispatcher can run alone with one board on a serial port, for development.
- [16:37] Uses at Linaro: kernel CI for ARM and x86, hardware enablement for member companies (some run private LAVA labs), Wi-Fi and power-management tests, testing OS builds, and starting to test bootloaders, including the official UEFI test suite.
- [18:11] Debian packaging was in progress, with initial packages from Collabora. The speaker suggested Debian use LAVA only for what needs real hardware and keep the rest in Jenkins. No questions from the audience.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Pilot LAVA (lava-server plus lava-dispatcher, our note) on the hardware lab with one Pi 5 and one x86 PC | Take | Testing / hardware lab | We have no automated real-board tests; LAVA is the established open tool for exactly this |
| Make every lab device recoverable: serial console on each board, IPMI/iDRAC or network boot on PCs (the talk's options); a controllable power switch (our note) | Take | Hardware lab | The talk's core rule; without it one bad image bricks the test rig |
| Run the same T1-T5 test scripts in QEMU and on real boards, with one shared test definition | Adapt | Testing (QEMU batteries) | LAVA test definitions are reusable across QEMU and hardware |
| Add a test image flavour that boots to a shell without login | Adapt | Image build | LAVA needs this; it must never ship in production images (our note) |
| Trigger LAVA jobs from GitHub Actions (self-hosted runner) instead of Jenkins | Adapt | CI | Same pattern as the talk's Jenkins flow, using our CI |
| Record boot time and update/rollback time as measurements | Adapt | RAUC A/B updates | LAVA can store numbers per run, so slowdowns show up over time |
| Use an upstream UEFI / Secure Boot test path on real firmware | Watch | Boot and trust | Linaro was starting UEFI testing; QEMU firmware differs from real PC firmware |

## Debian packages, tools and commands named
- LAVA (lava-server, lava-dispatcher) — hardware test lab system — talk says Debian packages were being prepared; "apt-get install lava-server" was the goal
- Jenkins — CI server — mentioned as being adopted in Debian at the time
- QEMU / KVM — emulator and virtualisation — used as LAVA device types
- fastboot — Android bootloader control protocol — named as out-of-band option
- IPMI — server remote management — named as out-of-band option
- Linux Test Project (LTP) — kernel and system test suites — reused via output matching
- Bazaar (bzr) — version control — used for test repos in the demo
- lava-test-case — on-device helper command to record a result (name UNCERTAIN, heard as "LavaTestK")
- lava-test-shell — job action that runs shell tests

## Open questions and things to verify
- The talk is from 2013. LAVA has since been rewritten (LAVA v2, YAML jobs, Docker-based workers, our note); the JSON job format shown is old. Check current docs and the current Debian package state before planning.
- Is LAVA still packaged in Debian 13, or only from Linaro's own repository? (our note; verify)
- How does LAVA handle a device with Secure Boot using our own keys and TPM-sealed LUKS? Not covered.
- Can LAVA drive an A/B update test (install, reboot, health check, forced rollback)? Not covered.
- Simpler alternatives for a small lab (for example labgrid, our note) may fit better; compare.
- Speaker's surname is not stated; the name of the on-device helper is UNCERTAIN.
- How much lab hardware (power switches, serial adapters, USB SD-card muxes) a small LAVA setup needs is not covered; price this before committing.
- Could the Dell R530 VMs act as LAVA "devices" for x86 while real boards are added later? The talk shows KVM devices work, so likely yes (verify).

## One line from the talk
"you have to always be able to recover a device"
