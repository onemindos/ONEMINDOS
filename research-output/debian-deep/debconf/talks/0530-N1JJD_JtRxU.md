<!-- SPDX-License-Identifier: Apache-2.0 -->
# openqa.debian.net -- automated testing of debian-installer and beyond

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=N1JJD_JtRxU |
| Event and speaker | DebConf21 (from the archive link in the transcript header). The speaker gives his name; the transcript garbles it as "Flip Hans" (email and IRC nick suggest Phil Hands, UNCERTAIN), a Debian developer for nearly 25 years. |
| Length | 45 min |
| Area | test |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 4 — shows a proven way to test what a person actually sees on screen (installer, desktop, kiosk), which our serial-console QEMU tests cannot check |

## The answer first
openQA is a test robot. It boots an image in QEMU (or drives a real machine), "looks" at the screen, compares it with saved picture snippets, types and clicks, and records screenshots, a video and logs.
Debian runs its own instance, openqa.debian.net, mainly to test the Debian installer and the desktops after install.
For OneMind, our QEMU batteries check the box through the serial console. Nothing checks what the owner sees: the setup wizard, the greetd login, kiosk mode. The most useful step: try openQA (or its engine, os-autoinst) on our installer and kiosk screens, starting on the lab server.

## What the talk says
- [00:00] The speaker set up openqa.debian.net a few years earlier so a machine could do the repetitive testing for him. He mentions an earlier DebConf17 openQA talk as extra motivation.
- [02:02] Anyone with a Salsa account (Debian's GitLab) can log in. To write tests you ask to become an "operator". Tests are written in Perl. His advice: if you test something by hand more than about three times, automate it.
- [03:01] At the time only one architecture was tested (amd64). He asked ARM people to help.
- [03:27] The basic job installs GNOME by pressing Enter through the installer. Each job shows screenshots of every moment it looked for something, and a "live" tab to watch a running install.
- [05:50] Jobs depend on each other. An "early fail check" job first proves the image boots at all, so a broken image does not waste many runs. Then all desktops are tried, and later jobs boot the disk that the install job produced.
- [06:26] He has not tried it, but believes openQA is not limited to VMs: with a KVM switch (keyboard-video-mouse remote box) and power control it could test real hardware, even a camera pointed at a screen; it can also send and expect text over a serial port.
- [08:28] The after-install tests (boot the installed disk, log in, reach the desktop) were borrowed from Fedora's openQA tests, as was the script that starts and stops every app in the menu [25:22]. Later jobs also open the browser, download a file, add an add-on and print a text file to PDF. Making Debian and Fedora tests portable did not really work out.
- [11:29] "Needles" are the saved screen snippets a test looks for. Images are turned to grayscale and matched fuzzily; the match level and how far the snippet may move are tunable (the Q&A at [41:21] says the default aims for about 96%, and below about 80% it matches unexpected things).
- [13:35] Needles are edited in a web needle editor. Saving commits to a git repository (images in Git LFS) and pushes to Salsa. A flaw: workers pull that repository by a cron job each minute, so an immediate retry can fail again on an old copy.
- [15:10] Each job keeps a sped-up video, the QEMU settings file, the test log, the package list of the worker, the syslog of the tested machine, the ISO used, and a copy of the disk it booted, so failures can be reproduced at home.
- [17:21] Shell scripts run inside the tested machine; each echoes back a one-time token and its exit code over the serial port, so openQA knows the script truly finished. Post-run checks include a full-disk check.
- [21:01] When a user interface changes slightly, a test "rots". Fixing it is just drawing a new needle and pressing retry, work that anyone can do, not only the test author.
- [26:13] Tip: run openQA on your own laptop to develop tests; "developer mode" can pause a test at a chosen step or on failure. He added a separate-home partitioning option to a test and ran it with openqa-clone-job, which copies a job from the public server with a changed setting.
- [33:15] His push to Salsa ran a CI pipeline that failed on a missing signing key; he notes Docker-based CI runners start slowly and he wants his own runner.
- [35:22] openqa.debian.net runs from Debian packages he made, but they were not yet uploaded: bundled JavaScript makes Lintian complain, and Mojolicious (the Perl web framework) fetches files instead of using local copies.
- [38:04] Q&A: only amd64 so far; live images tested only now and then, because new images are found by a crude script, and he wants image builds to trigger tests through the API.
- [44:14] Q&A: openQA and autopkgtest are complementary. autopkgtest checks software works; openQA checks it looks right and is usable on screen.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Pilot openQA (or os-autoinst alone) on the installer, setup wizard, greetd login and kiosk screens | Adapt (our note) | Testing: QEMU batteries, installer, Wayland desktop | Our QEMU tests drive the serial console only; nothing proves the owner sees the right screen |
| Copy the "early fail check" idea: one quick boot test first, then the long jobs | Take | CI on self-hosted runners | Saves runner time when an image is broken; fits our T1-T5 battery order |
| Keep the disk image, serial log, package list and a screen video for every failed test | Adapt | CI artifacts | Lets us reproduce a failure later; the talk shows how much this helps |
| Use a one-time token plus exit code over serial to prove an in-guest script finished | Take (we already drive the guest over the serial shell; check whether we echo a token) | QEMU test harness | Avoids treating a hung or half-run script as a pass |
| Later, drive real boards with openQA through a KVM-over-IP box and switched power | Watch | Hardware lab | We have no automated real-board tests; our research leaned to labgrid, which handles power and serial better |
| Trigger tests from the image build via API, not by polling a download site | Take | CI pipeline | The speaker names polling as his weak point |

## Debian packages, tools and commands named
- openQA — automated screen-based OS testing system — the speaker packaged it but had not uploaded it at the time.
- openqa.debian.net — Debian's public openQA instance — named.
- openqa-clone-job — copies a job from one openQA server to another with changed settings — named.
- QEMU / KVM — virtual machine software the tests run on — named.
- Git LFS — stores large files (needle images) outside normal git — named.
- Salsa — Debian's GitLab — named, used for login and test repos.
- Mojolicious — Perl web framework openQA uses — named as a packaging pain point.
- Lintian — Debian package checker — named.
- autopkgtest — Debian's installed-package test system — named as complementary.
- debian-installer — Debian's installer, the main thing tested — named.
- GNOME, SDDM, Firefox, uBlock Origin — desktop, login manager, browser and add-on used in tests — named.
- Jenkins, Cucumber — other test tools mentioned in passing (Cucumber in relation to Tails, UNCERTAIN).
- os-autoinst — the openQA test engine (our note; not named in the talk).

## Open questions and things to verify
- Whether openqa and os-autoinst are now in Debian 13: the talk (2021) says not yet uploaded. Verify with the trixie archive before we plan around it (our note).
- How heavy an openQA server is to run (web UI, database, workers); the talk does not say. Running only os-autoinst plus our own needles may be lighter (our note).
- Real hardware testing was only an idea in the talk; nothing was shown.
- ARM testing was not done; we need arm64 (Pi 5, Jetson) coverage.
- The DebConf17 speaker name ("Adam Meyer") is UNCERTAIN.
- Whether the needle-sync cron problem and Debian packaging issues were fixed later is unknown.

## One line from the talk
"You care whether you're on the right screen or not."
