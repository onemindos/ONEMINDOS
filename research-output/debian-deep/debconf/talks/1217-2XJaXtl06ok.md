<!-- SPDX-License-Identifier: Apache-2.0 -->
# Thanks for maintaining a desktop environment. But is it accessible?

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=2XJaXtl06ok |
| Event and speaker | DebConf15 (from the archive link in the header). The chair thanks the speaker as "Samuel"; surname not stated in the talk |
| Length | 45 min |
| Area | desk |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — a practical checklist for making our desktop, kiosk and installer usable with a screen reader; an area we have not planned |

## The answer first
Accessibility means a blind, low-vision, one-handed or older person can use the same software as everyone else. On Linux that works through a message bus (AT-SPI) that the screen reader Orca reads. If OneMind ships a desktop or kiosk, we should test that this works and that the installer can speak.

## What the talk says
- [02:27] Accessibility ("a11y") serves many people: blind, low vision, colour-blind, deaf, motor-impaired, elderly, or anyone with a broken arm. A chart with red and green bars shows the problem.
- [05:19] He ties it to the freedom to run software for any purpose, and to the idea of reasonable accommodation. "Just modify the free software" fails because few disabled people also program [07:05].
- [08:46] Hardware: Braille displays (very costly, about 150 euros per cell), speech output, joysticks, eye tracking. Do not rely on one device type.
- [11:05] Make existing graphical apps accessible rather than build special ones, so users can get help and work with others. Accessibility should be installed and ready by default, not require an administrator [14:30]. Debian's installer already speaks and drives Braille from the boot menu [15:17].
- [17:40] How it works: apps expose a tree of their widgets through an accessibility bus; the screen reader (Orca) reads it and drives speech or Braille. When no screen reader runs, the bus is silent and cheap [19:20].
- [20:02] Status then: GTK 2/3 usable, Qt5 much better than Qt4, Mono dropped, self-drawn toolkits not accessible. Only GNOME and MATE were fully usable by keyboard; Xfce and LXDE partly [31:43]. The bus was on by default only in GTK3, and he asks to enable it everywhere early in the Stretch cycle [24:04].
- [24:50] Tests: a script collection (check, troubleshoot, and an Orca application list command) verifies the bus; a periodic VM test could raise a red light on the package tracker [40:43].
- [32:08] Developer tips: use standard widgets with labels tied to fields, give images text alternatives, work keyboard-only, and try working with the screen off [34:22].
- [27:34] GNOME uses Super+Alt+S to start the screen reader. He would like one shortcut common to all desktops but left open whether that key is suitable (a question for freedesktop).
- [29:48] Ask to desktop teams: an accessible icon to switch accessibility on, and a documented command-line way to enable it, so that choosing accessibility in the installer carries into the installed system.
- [43:46] Q&A: whether the installer's boot beep works under UEFI (GRUB instead of isolinux) was untested; GRUB has a PC-speaker driver, so it can beep. The live image already had the beep.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Install the Debian accessibility stack in the desktop image and test it in QEMU boot batteries | Adapt | Wayland desktop, kiosk mode, T1-T5 tests | The talk's "run an app, check Orca sees it" test is cheap to automate (our note: Orca works on Wayland via AT-SPI) |
| Offer a speech-enabled install option with an audible boot cue | Adapt | Signed installer image, GRUB | Our installer is GRUB-based; the Q&A asks whether GRUB beeps under UEFI and nobody had checked |
| Keep our own UI (box setup, kiosk screens) keyboard-only usable with standard widgets or proper labels | Take | Kiosk mode, setup screens | Self-drawn widgets need their own accessibility work |
| Do not build a separate accessible edition | Not for us | n/a | Talk argues accessibility belongs in every build |

## Debian packages, tools and commands named
brltty (heard as "Braille TTY"), speech-dispatcher, at-spi2-core (heard as "ATSPI core"), libatk (GTK accessibility bridge, spelled "JIL and libATK" in the transcript, UNCERTAIN), qt-at-spi, orca, gnuplot, accerciser (called "Exerciser" in the transcript), orca -l (application list), orca braille monitor (a test aid), glade (heard as "Glid", UNCERTAIN), GRUB, isolinux, edbrowse, GNOME, MATE, Xfce, LXDE

## One line from the talk
"So we really want to make accessibility mainstream"
