<!-- SPDX-License-Identifier: Apache-2.0 -->
# Device Trees

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=9gvJYxfkcgI |
| Event and speaker | MiniDebConf Santa Fe 2024 (per the archive link). Speaker introduces himself as Lisandro, a long-time Debian Developer and Qt 5 maintainer; full surname not stated in the talk |
| Length | 47 min |
| Area | hw |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — clear beginner explainer of device trees and overlays, the thing that makes our arm64 boards boot; no Debian packaging or tooling advice |

Language: the talk is in **Spanish**. This summary is in English.

## The answer first
On a PC the hardware announces itself. On boards like the Raspberry Pi it does not, so the
kernel needs a written map of the hardware: the device tree. This talk explains how to read
one, how the kernel matches each part to a driver, and how small "overlay" patches add extra
hardware (like a clock chip) without touching the main map. For OneMind, the useful action is
to treat device trees and overlays as versioned parts of each boot slot, owned by the kernel
package, and to ship any extra hardware we support as overlays, never as edited base files.

## What the talk says
- [02:53] The speaker frames the talk as a follow-up to an earlier talk at the same event about the Raspberry Pi. He works on embedded systems professionally and is an electronics engineer by training.
- [03:23] On a desktop PC, buses like PCI let the system auto-detect cards. Small boards are built to be static, with no auto-detection, so something must tell the kernel what is wired where.
- [04:37] In the past that description was written in C and compiled into the kernel. Today it is a text file, the device tree source (DTS): a tree of nodes, one per piece of hardware.
- [05:31] Inside a computer the CPU connects through buses (for example the AMBA bus on ARM chips, or memory-mapped addresses) to controllers such as a USB host, and devices hang off those. Drawn out, this forms a tree.
- [07:52] Two styles of embedded hardware: self-contained boards like the Pi, and a "system on module" (a small card with the system-on-chip, RAM and flash) plugged into a "carrier board" that adds connectors. A system-on-chip (SoC) is one piece of silicon with the CPU and many controllers.
- [10:19] The description is split into files the same way: one for the SoC (his example is an NXP i.MX 8M Plus with many Ethernet, GPIO, I2C, MMC and serial controllers), one for the module, one for the carrier board. The SoC has more functions than pins, so only some can be used at once.
- [12:31] First example: a status LED. Each node's most important property is "compatible", which names the driver the kernel should bind. At [13:48] he shows how to learn a driver's properties: grep the kernel's own documentation, where each binding is a text file (he describes it as a markup-language file, likely YAML) listing required and optional properties.
- [15:25] The "status" property turns a node on ("okay") or leaves it described but not started ("disabled"). His LED blinks on activity of the internal eMMC flash, wired to GPIO controller 4, pin 18, through a transistor.
- [19:05] Second example: a GPIO expander chip on the I2C bus (a simple two-wire chip bus) adds pins for four buttons. The gpio-keys driver turns each pin into a keyboard key (Back, Up, Home, Down), with active-low logic and an option to wake the system from sleep.
- [24:30] When a button is pressed, the expander raises an interrupt (a "look at me now" signal) to the SoC; the device tree must say which GPIO line carries it and (at [27:40]) that it fires on the falling edge, the change from 1 to 0.
- [25:28] A "compatible" entry can list several drivers in order. The kernel tries the first, then falls back. This lets one device tree work across kernel versions where a newer driver may be missing.
- [28:03] A second expander of the same chip has no interrupt because all its pins are outputs; drivers must handle several identical chips independently.
- [29:50] Pin multiplexing ("pinmux"): one physical pin can carry one of several functions (digital audio, serial, plain GPIO, a clock). You find the options in the board's datasheet, and the module's factory options (for example an audio codec fitted or not) change what a pin means.
- [36:24] Q&A: the Pi has no real-time clock (RTC). You can wire one to the 40 pins and tell the kernel with a device tree overlay: a small fragment added to the main tree, like an ornament on a Christmas tree. Overlays are compiled with the device tree compiler and can be applied at boot, or even while running; removing one live is something he is unsure about.
- [40:04] Q&A on uses: his company builds custom embedded systems, often medical devices and air-quality sensors. Below roughly 3,000-6,000 units a year, buying ready modules from vendors is cheaper and keeps driver and security patching mostly with the vendor; above that, a custom board pays, but you need in-house OS skills. He notes that EU cyber-resilience rules and the US FDA increasingly demand faster security patches.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep shipping the kernel's own `.dtb` files and `overlays/` inside each A/B boot slot, copied from the same kernel package that boots | Take (we already do this for the Pi 5 board) | arm64 image, RAUC boot slots | The talk does not discuss slots or kernel pairing; a device tree that does not match its kernel can stop a board booting, so pairing them per slot keeps rollback safe (our note) |
| Add any extra hardware we support (RTC module, HATs, field sensors) as overlays enabled from `config.txt`, never by editing base device trees | Adapt | Raspberry Pi 5 board, kits | The talk shows overlays add nodes without touching the main tree; keeps updates clean (our note) |
| Make an RTC overlay part of the field box recipe, since the Pi has no battery clock | Watch | leaf/field role, time sync | The talk names the missing RTC; offline boxes need correct time for TLS, TUF expiry and logs (our note) |
| Include `device-tree-compiler` (dtc) in the build environment, not the box, to check or compile overlays in CI | Adapt | build tooling, CI | dtc is the compiler the talk refers to; validating overlays at build time catches typos (our note) |
| When choosing arm64 hardware, prefer boards whose device trees are in the mainline kernel | Take | hardware support list | The talk says vendors now upstream drivers; mainline device trees mean Debian's kernel can drive the board (our note) |
| Use the module-plus-carrier lesson for Jetson-class hardware: vendor modules carry vendor device trees and patch duty | Watch | Jetson support | The speaker says vendors own much of the patching for modules; we must know who patches each board's tree |

## Debian packages, tools and commands named
- device tree source / device tree blob — text and compiled forms of the hardware map; not described as a Debian package.
- device tree compiler (dtc) — mentioned as the tool that compiles fragments; Debian package `device-tree-compiler` is our note, the talk does not name it.
- grep — used to search the kernel's binding documentation.
- Kernel binding docs (YAML files in the kernel source) — reference for each driver's properties.
- gpio-leds, gpio-keys — kernel drivers used in the examples.
- PCA6408 (NXP GPIO expander, name UNCERTAIN in transcript) — example chip.
- OBS — streaming software he used; crashed on Debian unstable.
- Debian unstable — the speaker's own system.

## Open questions and things to verify
- Whether live (runtime) overlay loading works on Debian's kernel for the Pi 5; the speaker himself was unsure about removing overlays live. (our note: on the Pi this is usually done by the firmware at boot via `config.txt`.)
- The second chip name in the "compatible" fallback example is garbled ("nxp-lis2334") — UNCERTAIN, treat as a made-up illustration.
- The vendor names in the module market answer (heard as "Varys", "Toradex", "Advantech", "Variscite") are UNCERTAIN.
- The EU law named is likely the Cyber Resilience Act; the speaker could not recall the name — UNCERTAIN.
- The unit-count thresholds (3,000-6,000 per year) are his rule of thumb, not data.
- Talk is from 2024; Pi 5 device tree support in Debian's own kernel may have changed since. Check which kernel our Pi 5 image uses for its device trees (our note).

## One line from the talk
"No hay autodetección de cosas." (There is no auto-detection of things.)
