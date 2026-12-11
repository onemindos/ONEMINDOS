<!-- SPDX-License-Identifier: Apache-2.0 -->
# How to write new tests for openqa.debian.net

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=5jEpjN3KDi0 |
| Event and speaker | Debian Reunion Hamburg 2022 (from the archive link); speaker introduces himself as Philip (heard as "Philip Hans"; likely Philip Hands, UNCERTAIN; surname not clear in the talk) |
| Length | 21 |
| Area | test |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 4 — openQA is a ready, Debian-packaged way to test our installer, desktop and kiosk screens automatically |

## The answer first
openQA boots a system (usually a VM), watches the screen, types and clicks, and checks that the right pictures appear. Debian runs it at openqa.debian.net to test every installer and desktop several times a day.
A new test can be a few lines: install a program, start it, look for a saved screenshot fragment (a "needle").
For OneMind, openQA is the natural next layer on top of our QEMU boot batteries: it can test the installer, greetd login, kiosk mode and recovery screens, which plain boot checks cannot see.

## What the talk says
- [00:33] openQA drives a system (normally a VM, seen over VNC), types and clicks at the right moments, and reports pass or fail. That indirectly proves the software works.
- [01:05] It matches small pieces of screenshots against remembered ones, ignoring fine detail so small colour changes do not break tests.
- [01:24] He points to his earlier, more detailed talk (heard as "devconf21", probably DebConf21, UNCERTAIN) for depth.
- [01:41] Write tests on your own laptop, not the live server: the edit-and-rerun cycle is much faster.
- [02:11] Install openQA locally (directly or in a VM). After installing the package you need about five extra steps, including an Apache virtual host for the web interface. He wants the Debian package to be more helpful here.
- [03:18] Tests run as a service user ("geekotest") and live under /var/lib/openqa. He uses a bind mount so the test files really sit in his home directory, plus a shared user so both he and the service account can write (he is unsure this is the right way).
- [04:41] Debian's tests are on Salsa. Most of them install Debian; he installs every desktop four times a day, via both BIOS and UEFI. Installer tests are complex because prompts change order.
- [05:26] Simple app tests exist too, such as one that prints to PDF and checks the result. He copied that and turned it into an Emacs test.
- [06:09] The test: wait for the desktop to settle, switch to a text console, install the app with apt, return to the graphical console, start Emacs, and fail if still on the text console.
- [08:05] A "needle" is a named screenshot fragment the test looks for ("needle in a haystack"). The test then runs Towers of Hanoi inside Emacs and looks for its picture. Four typed commands test a lot of Emacs and GNOME.
- [09:04] Maintainers bored of testing by hand on every upload could add such tests to openqa.debian.net. Emailing the responsible person on failure is planned but not built.
- [09:20] Tests can be marked non-fatal, or use "milestones/anchor points" to recover and continue (term UNCERTAIN).
- [09:39] To run it, clone an existing job from the public instance into your local one (a clone-job command; a "skip deps" option skips earlier jobs but may fail without the same apt cache).
- [11:06] The first run fails because there are no needles. The web needle editor lets you mark the region and save it. "Developer mode" lets you pause a live run, add needles and continue.
- [13:29] A templates file adds the test to the schedule, so it runs each time a new ISO is uploaded. For Debian's own instance, he loads your change into it himself.
- [14:31] Q&A: it has already found real bugs, some unknown before. Jobs start from installed hard-disk images (GNOME and Xfce kept) to save time.
- [16:25] It works with anything it can see and control; it uses VNC (he is not sure, maybe Spice). The serial port is used for scripted commands, with a marker and return code at the end; a second serial port has its own "_serial" commands. OCR is also available.
- [15:26] A normal job first tries to reach the boot menu; if that fails it is almost always the second menu, usually from a kernel mismatch after a kernel upgrade. Useful for us: kernel updates are a common cause of boot-test failures.
- [18:40] On failure it collects logs: switches to US keyboard layout, installs curl, tars up /var/log and uploads it to the web interface.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Run a local openQA (Debian package openqa, our note) on the R530 lab VMs | Adapt | Test lab, CI | Adds screen-level tests on top of our QEMU T1-T5 boot batteries |
| First tests: signed installer flow, greetd login, kiosk mode, first-boot setup, recovery screen (our note) | Take | Installer, desktop, kiosk | These are visual flows plain boot checks cannot verify |
| Test both BIOS and UEFI like Debian does, plus Secure Boot on/off (our note) | Adapt | Boot and trust | Debian runs every desktop via BIOS and UEFI; we need UEFI with our own keys |
| Use the serial-port script mode for text checks (k3s up, NATS up, rollback worked; our note) | Take | Updates, RAUC rollback tests | Return codes over serial are faster and steadier than screenshots |
| Keep installed disk images as starting points for later tests | Take | CI speed | Avoids reinstalling for every app or Market test |
| Collect /var/log automatically on failure | Take | CI | Makes failed runs debuggable, as in the talk |
| Borrow ideas from Debian's test repo on Salsa rather than writing from scratch | Take | Test lab | His test was mostly copied from an existing one |
| Plan real-board testing later; openQA can drive anything it can see and control | Watch | Hardware lab | We have no automated real-board tests yet |

## Debian packages, tools and commands named
- openQA — automated OS testing by screenshots and input — the talk installs it as a Debian package (exact package name not stated)
- openqa.debian.net — Debian's public openQA instance
- Apache — web server needed as a front end — Debian package
- apt — used inside tests to install the app
- Emacs — app used in the demo test — Debian package
- CUPS — printing system, in the original PDF printing test
- curl — used to upload logs on failure
- VNC, serial console, OCR — ways openQA sees and controls the system
- clone-job command (likely openqa-clone-job with a skip-deps option, UNCERTAIN)

## Open questions and things to verify
- Which openQA version is in Debian 13, and is setup still about five manual steps? (our note, verify)
- He mentioned a bug blocking his intended demo; not described.
- Can openQA drive a UEFI VM with custom Secure Boot keys and a virtual TPM (swtpm) for our LUKS TPM unlock? Not covered (our note).
- arm64 support for our Raspberry Pi and Jetson images was not discussed.
- How much disk the saved images need was raised but not quantified; plan storage on the R530 (our note).
- Whether failure emails to maintainers were ever added is unknown (talk is from 2022).

## One line from the talk
"OpenQA is looking for needles in haystacks."
