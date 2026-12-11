<!-- SPDX-License-Identifier: Apache-2.0 -->
# Testing Debian-Installer using jenkins.debian.{net,org}

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=OKv7PtnGhmM |
| Event and speaker | DebConf16 (from the archive link in the transcript header); a long-time Debian developer who gives his first name as Phil (surname garbled in the captions, UNCERTAIN) |
| Length | 46 min |
| Area | test |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — lowered from 4: good transferable ideas (tests from bugs, snapshots, branch-push builds), but the demo was broken on the day, the stack (Ruby, Cucumber, Jenkins) is not ours, and it is 2016 installer work |

## The answer first
The speaker built a robot that tests the Debian installer: you push a branch, it builds a mini installer image with your change, installs several desktops in a virtual machine by looking at the screen, reboots, and mails you if it breaks. OneMind has a signed installer image and QEMU batteries, so the same ideas (screen-driven tests, snapshots, tests written from bug reports) apply directly.

## What the talk says
- [01:00] Motivation: with little uninterrupted time, he wanted to push a change and let a machine do the dull testing, then read a mail of results later.
- [05:10] A git hook on push nudges the Jenkins server (a job runner). No login is needed because it only suggests a look; Jenkins then checks the repository, so it reacts in seconds without constant polling.
- [06:40] Jenkins jobs are written in YAML turned into XML by a Python wrapper (tool name not stated; probably Jenkins Job Builder, UNCERTAIN), with a layer of Python to generate the YAML for big test matrices. Underneath, each job just runs a few shell scripts.
- [11:18] The chain: build the changed installer parts (udebs) into a folder named after the branch, then build a mini ISO with them on top of testing or unstable. Nothing is pushed to the main branch, so no one is harmed.
- [07:40] Tests are written as plain-English scenarios with Cucumber (Ruby), the same way the Tails project does. a Sikuli-style image-recognition tool (UNCERTAIN, spoken as "Sicli") clicks and types by matching screenshots, running in a nested headless display and KVM.
- [12:30] Snapshots after key steps let later tests start from "just installed" or "first boot" instead of repeating a long install. Most often tested: install several desktops, reboot, reach a login prompt.
- [15:08] Pain points: cropping reference screenshots is slow, colour or font changes break them, and OCR (reading text from the screen) is wanted. A text-only path over SSH would avoid images. The built-in shell on the installer is a limited BusyBox, so remote commands are awkward.
- [22:30] Advice: write tests from real bug reports and keep them forever, since rarely used features silently break. Example: the preseed early-command option on the boot line stopped working in stretch after the order of steps changed (23:20).
- [27:08] Even a test that passes only three quarters of the time, run every four hours, still gives a useful traffic light before a point release.
- [36:43] VM jobs had to move off the main Jenkins machine because they ran about 30 times slower there; the cause was not found (minor CPU differences suspected). Nested KVM under stretch also had a long pause at first boot (44:00).
- [02:19] Caveat: the live demo did not fully work, since a Jenkins upgrade the night before broke the push trigger; the speaker also says it took about six months and the remote-command part barely works (38:21).
- [28:22] Idea: keep disk images saved at first boot, then boot them under QEMU with a newer kernel from outside the image, to check that new kernels reach a login prompt. Also wanted: the same approach for live images (25:03).

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Turn each fixed boot or install bug into a permanent scripted QEMU scenario | Take | QEMU boot batteries T1-T5 | Cheap, and stops old bugs returning |
| Use VM snapshots at "installed" and "first boot" so later checks start fast | Adapt | QEMU batteries, CI | Saves long reruns on slow runners |
| Add a branch-push test of the installer image, with the ISO named after the branch | Adapt | Signed installer image, GitHub Actions | Safe testing without touching main |
| Prefer text or serial checks over image matching where possible | Adapt | Test harness | The speaker says image matching breaks on colour or font changes and wants text/SSH paths; serial console is (our note) |
| Cucumber and Ruby stack as is | Not for us | none | (our note) Heavy; our harness is shell and Python |

## Debian packages, tools and commands named
- debian-installer, udeb packages, preseed (early_command, late_command), mini ISO
- Jenkins, a Python wrapper that turns YAML into Jenkins XML (probably Jenkins Job Builder, UNCERTAIN), git hooks
- Cucumber (Ruby), Sikuli-style image recognition (UNCERTAIN: spoken as "Sicli"), the Tails test approach
- QEMU, KVM (nested), BusyBox shell, screen, expect-style tools
- Debian QA channel on the OFTC network; Profit Bricks donated the CI hardware

## One line from the talk
"I think it should be driven by bugs, really."
