<!-- SPDX-License-Identifier: Apache-2.0 -->
# OpenQA - the integration testing framework for fully tested daily releases

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=CpuMGVXUwg4 |
| Event and speaker | Adam Major or Adam Meyer (he says both pronunciations are correct; written spelling not stated, "Majer" UNCERTAIN), a Debian developer since about 2001 who works at SUSE. He says it is his first DebConf; the recording sits in the DebConf17 archive. |
| Length | 25 minutes |
| Area | test |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 4 — openQA tests a whole OS the way a person would (screen, keyboard, serial); it fits our QEMU boot batteries and later the hardware lab |

## The answer first

openQA is a web service that boots a whole operating system in a virtual machine and drives it like a user: it looks at the screen, types, clicks, and reads the serial console. openSUSE uses it to stop a daily release when an install or upgrade breaks. The speaker got a basic Debian install test working in a few hours.

Most useful thing for OneMind: try os-autoinst/openQA for the installer and first-boot screens (greetd, kiosk, setup), on top of our QEMU T1-T5 batteries.

## What the talk says

- [00:28] Speaker background: long-time Debian developer, maintains Qt Creator and ISC Kea (the DHCP server replacement), now at SUSE.
- [02:05] openQA is a "system under test" framework: it tests a full OS, not one application. It is a web application written in Perl using the Mojolicious web framework (heard as "Modulisa").
- [03:00] It can run many test scenarios at once with several backends. Usually QEMU plus VNC (remote screen); also IPMI for real hardware, libvirt, and s390.
- [03:56] Layers: QEMU runs the virtual machine; os-autoinst (already in Debian, he says) runs the test steps against it; an openQA worker drives one os-autoinst; the web app keeps state in a database and talks to workers over WebSocket and a REST API.
- [05:27] Why use it: it tests as a user would, without special hooks. Four abilities: match the screen, type, move and click the mouse, use the serial console.
- [06:21] Scale: openSUSE has run over a million tests, about 25 years of test time, and found what sounds like close to 1000 problems (the transcript is garbled here, "1000 months of the years"; the unit is UNCERTAIN).
- [07:17] Users: SUSE enterprise products, openSUSE Leap and Tumbleweed, and Red Hat (a Fedora openQA instance is also mentioned later).
- [07:51] Tumbleweed is "almost daily": a release is held back when openQA finds a broken upgrade, a missing symbol, or a failed install.
- [09:17] When to use it: any test you repeat with the same expected result, such as installs, desktop apps, console apps. Do not build your own screen-matching tool; corner cases pile up.
- [11:31] Demo: openQA installing Debian and booting to the desktop; each step is a check with a screenshot. He built these tests in a few hours, mostly waiting for boots, with three test files: boot, install, boot to desktop.
- [12:35] How tests are written: a main.pm file loads test modules. Each module has a `run` routine. Booting is two lines: wait up to 15 seconds for the bootloader screen, then press Return.
- [14:05] A "needle" is a saved screenshot with a marked area to match (for example a Continue button); "assert and click" clicks its centre.
- [14:42] Most openQA dependencies were already in Debian; a few were missing. He met another developer (Hideki) at the conference to package the rest.
- [16:44] A re-run of the same ISO failed because an extra device name appeared on screen. The failure page shows the expected and actual screenshots side by side.
- [19:16] Q&A: matching is not byte-for-byte; it reduces colours, allows fuzziness, and supports several match areas and exclusion zones (for example a changing banner).
- [22:30] Q&A: tests live in their own repository (openSUSE's are on GitHub), unlike Debian's per-package autopkgtest tests. Logs include a video and a step-by-step record.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Prototype os-autoinst against our installer image in QEMU (boot, install, first-boot screen) | Adapt | Testing (QEMU T1-T5), signed installer | Tests the screens a real owner sees, which our current batteries may not check |
| Use serial-console checks for headless roles (hub, worker) and screen needles for kiosk/greetd | Adapt | Testing, kiosk mode, Wayland desktop | openQA does both; match the method to the role |
| Gate releases on an install-then-upgrade test (old image, apply RAUC update, boot, health check) | Take (as a practice) | RAUC A/B updates, CI | Exactly the "stop the daily release" model openSUSE uses |
| Use exclusion zones and fuzzy matching to avoid flaky screen tests | Take | Testing | The talk's own demo failed on a changing device name |
| Later: IPMI backend for the Dell R530 lab | Watch | Hardware lab | Gives real-hardware runs without new tooling; our R530 has iDRAC/IPMI (our note) |
| Check Debian's own openQA work before building ours | Watch | Testing | A DebConf26 talk titled "Debian openQA" is listed in our research (our note) |

## Debian packages, tools and commands named

- openQA — web service to run and review whole-OS tests — talk says most dependencies are in Debian and a few are missing (what that means for the web app itself is unclear in the transcript; UNCERTAIN).
- os-autoinst — the test runner that drives the VM — talk says it is in Debian.
- QEMU — machine emulator — in Debian.
- VNC — remote screen protocol used to watch the VM.
- IPMI, libvirt, s390 — other backends.
- Mojolicious — Perl web framework openQA uses.
- autopkgtest (described, not named) — Debian's per-package tests.
- Qt Creator, ISC Kea — packages the speaker maintains.

## Open questions and things to verify

- Whether the openQA web app has since entered Debian, and in which release (our note: check before planning).
- How heavy openQA is to run on a self-hosted CI runner; the talk gives no sizes.
- Whether os-autoinst alone (without the web app) is enough for CI pass/fail; the talk does not say.
- "Hideki" is a first name only; full name not stated.
- The 1 million tests / 25 years / ~1000 bugs figures are from the talk's time.

## One line from the talk

"It literally interacts with the system under test just like a normal user would."
