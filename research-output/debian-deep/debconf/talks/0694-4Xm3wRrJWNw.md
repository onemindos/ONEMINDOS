<!-- SPDX-License-Identifier: Apache-2.0 -->
# My phone runs Debian - and it does phone calls!

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=4Xm3wRrJWNw |
| Event and speaker | DebConf20 (archive link in the header). The host thanks the speaker as "Guido"; he says he is a Debian developer who works with Purism on the Librem 5 phone |
| Length | 40 min |
| Area | hw |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — good proof that Debian plus Wayland can run on small devices; little we can use directly |

## The answer first
A Debian developer shows the full software stack of the Librem 5 phone: GNOME apps, a Wayland shell, mainline kernel, plain Debian packages. The lesson for OneMind is how to bring a board close to a mainline kernel and keep the userland plain Debian. Phones themselves are not our target.

## What the talk says
- [02:35] Why phones resist Debian: poor chip documentation, locked boot loaders, closed OpenGL/Vulkan blobs, heavily forked Android kernels, and a different userland (Bionic libc).
- [05:15] The Librem 5 goal: pure Wayland GNOME stack, mainline Linux kernel, Debian base, no binary blobs in userland. "Convergence" means the same apps run on phone and desktop, and the phone can drive a screen and keyboard.
- [07:30] libhandy is a GTK widget set that makes normal apps adapt to window size and touch. Apps stay regular GNOME apps; no rewrite.
- [10:45] Instead of GNOME Shell the phone runs Phosh (the shell), Phoc (the compositor, built on wlroots) and Squeekboard (on-screen keyboard). Split parts restart on their own; only a compositor crash ends the session [13:49]. Feedbackd handles vibration and LED.
- [16:51] Debian state: most parts are in testing or unstable. Still open: the on-screen keyboard (blocked on a Rust dependency), calls and chat apps (in NEW), and a meta package to pull everything in [24:06]. Mobian is the Debian-based image project that drove much of this.
- [19:29] Kernel work: the team first took about 100k lines of patches from the chip vendor's kit; the delta against mainline later shrank to about 38k lines (kernel 5.3) and about 35k (5.7), of which about 25k is one Wi-Fi driver with a mainline replacement; about 2k expected after that. Speaker thinks mainline support is doable in the bookworm cycle [22:49]. About 125 patches upstreamed.
- [23:44] Wanted: official installer and image generation, per-device suspend rules, mobile tweaks, and a way to hide desktop apps that do not fit small screens [16:01].
- [27:52] Hardware rule of thumb from the Q&A: if a board runs a mainline kernel and some OpenGL, the stack should run; tested on the Librem 5 and PinePhone, and he expects a recent Raspberry Pi with a GSM modem to work too.
- [23:08] U-Boot and ARM Trusted Firmware patches still have to go upstream; the ATF part is harder because the vendor uses an older branch for power management.
- [35:00] Asked about an on-screen keyboard to unlock an encrypted disk at boot: not there yet, but wanted.
- [29:26] Q&A: SMS stored in SQLite; no VoLTE or NFC yet; systemd is used; Android apps are awkward (Mobian looked at Anbox, but they need Google services), so he prefers web apps.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Prefer boards with a mainline kernel and a free GPU driver | Adapt | arm64 board choices (Pi 5, Jetson) | Fewer vendor patches means easier Debian updates |
| Keep the desktop split (compositor, shell, keyboard as separate restartable parts) in mind for kiosk mode | Watch | Wayland desktop and kiosk | Phosh/Phoc/wlroots show a small, crash-tolerant design |
| Phone and Android work | Not for us | none | Out of scope for a hub, worker or leaf box |

## Debian packages, tools and commands named
libhandy, phosh, phoc, squeekboard, feedbackd, wlroots, gnome-session, gnome-settings-daemon, polkit, upower, udisks, NetworkManager, ModemManager, systemd, U-Boot, ARM Trusted Firmware, GNOME Calls, Chatty, Mobian, PureOS.

## One line from the talk
"Let's build a modern smartphone running a pure Wayland GNOME based software stack"
