<!-- SPDX-License-Identifier: Apache-2.0 -->
# Debian on a smart phone, are you serious?

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=CWXYNE5WrLY |
| Event and speaker | MiniDebConf Regensburg 2021 (from the archive link); speaker introduced as Guido, a Debian developer who works with Purism on the Librem 5 phone |
| Length | 25 min |
| Area | hw |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 1 — a phone talk from 2021; only the "mainline kernel first" lesson carries over to our ARM boards |

## The answer first
The talk shows that Debian can run on phones because a few devices now run the main Linux kernel instead of vendor Android kernels. OneMind does not target phones, so this is background. The one transferable point: pick hardware whose drivers are in the mainline kernel.

## What the talk says
- [01:15] Why bother: on phones we usually lack free software, control over data, and timely security updates.
- [02:40] Most phones ran heavily patched Android kernels, locked bootloaders and closed GPU drivers. Reverse-engineered GPU drivers (Etnaviv, Panfrost) changed that.
- [04:50] Linux-first devices (Librem 5, PinePhone) and a few reverse-engineered Android phones (OnePlus 6 and 6T, Pocophone F1) now run a mainline kernel.
- [06:15] Warning: some vendors advertise "Linux phones" that still use an Android kernel with a layer heard as "Helium" (probably Halium, UNCERTAIN) under a new user space. They are unlikely to get good Debian support.
- [07:00] User interfaces: Lomiri, Phosh (GNOME-based), Plasma Mobile, Sxmo. Phosh runs the normal GNOME session and apps, which adapt to small screens through a library heard as "Lippendi" (libadwaita, UNCERTAIN). Phosh splits the Wayland compositor, shell and on-screen keyboard [07:59].
- [09:30] The GNOME stack handles calls, mobile data, sensors and basic camera. Android apps can run in an emulator (Anbox, Waydroid) as a last resort.
- [11:00] Debian status: most of the Phosh stack is expected in Bookworm; device tweak packages and meta packages exist. Still missing: a Debian kernel and U-Boot that boot a phone, and installer images. Mobian and PureOS carry these meanwhile.
- [19:00] Battery life is still a weak point; deep suspend can miss events.
- [13:00] Most devices still need small extra patches that are not yet in mainline, and no device yet boots with the kernel Debian ships; U-Boot needs the same [13:38].
- [23:11] Testing without a phone: shrink a GTK window, or run the compositor nested at phone screen size on a laptop.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Prefer boards whose drivers are already in the mainline kernel; avoid vendor kernels | Adapt | arm64 boards (Pi 5, Jetson) | Jetson normally needs NVIDIA's own kernel; this is the same trade-off (our note) |
| Phone support | Not for us | Whole OS | Our box is a hub, worker or leaf, not a handheld (our note) |

## Debian packages, tools and commands named
- phosh (heard as "Foch"), libadwaita (heard as "Lippendi", UNCERTAIN), gnome-settings-daemon
- lomiri, plasma-mobile, sxmo
- anbox, waydroid
- u-boot, Debian kernel (mainline)
- mobian (separate distribution, not a package)

## One line from the talk
"We basically want to be in control"
