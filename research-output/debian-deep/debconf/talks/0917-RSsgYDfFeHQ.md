<!-- SPDX-License-Identifier: Apache-2.0 -->
# Hacking with x86 Windows Tablet and mobile devices on Debian

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=RSsgYDfFeHQ |
| Event and speaker | DebConf18 (per the archive link in the transcript header); a speaker from Japan introduced as "Ken Shimon" (as heard, UNCERTAIN) who gives the pen name "Kappa" |
| Length | 44 min |
| Area | hw |
| Transcript source | local speech-to-text (errors in names and terms are possible; this transcript is rough, with many broken sentences) |
| Worth for OneMind | 2 — lowered from 3: the lessons on 32-bit UEFI, boot entries and newer kernels are real, but the talk is about 2018-era Atom tablets, which are not our targets (PCs, Pi 5, Jetson), and the transcript is very rough |

## The answer first
The speaker installed Debian on about a hundred cheap used Intel Windows tablets and mini laptops. The useful lessons for OneMind's "old PC" support are: some machines have 32-bit UEFI on a 64-bit CPU, boot menus are just stored file paths you can edit, and a newer kernel fixes most problems. The device list is dated.

## What the talk says
- [03:47] Claim: Debian is the most tablet-friendly distribution because its multi-architecture install image works with both 32-bit and 64-bit UEFI. [22:09] The speaker says other distributions then did not support 32-bit UEFI, except one heard as "Federer" (probably Fedora, UNCERTAIN).
- [05:08] Used or junk Windows tablets cost less than a Raspberry Pi 2 or 3 in Japan, yet the CPU is three to four times faster than a Pi 3. The speaker suggests US$40 to $100 devices and says Android tablets are harder to install on.
- [09:04] Two kinds of Intel x86 devices: 32-bit UEFI on 64-bit hardware (small 8-inch tablets, stick PCs) and normal 64-bit UEFI (notebooks, Surface, AMD tablets, GPD Win and Pocket). The 32-bit kind has many boot, power and black-screen bugs.
- [12:43] For 32-bit UEFI use Debian's multi-arch network install image. Write it to USB, turn Secure Boot off, and charge the device first because a network install takes over two hours [14:50].
- [15:02] Use Debian testing (then Buster) rather than stable (Stretch): a newer kernel and GNOME fixed rotation and touchscreen bugs. Kernel changelog notes from 4.9 to 4.18 list sensor, Surface, touch-screen, fan and Meltdown/Spectre fixes [17:50]. [21:04] New driver fixes take a while to reach Debian: the figures are garbled (heard as "three months to three years" for testing and about two years for a stable release kernel, UNCERTAIN), so for new hardware he advises a newer mainline kernel.
- [24:06] UEFI boot entries are stored in NVRAM as plain file paths. Editing the path (on Windows with EasyUEFI, or on Linux with efibootmgr, our note) lets you boot another loader. On one Apollo Lake tablet GRUB2 would not boot, so the speaker swapped in rEFInd by copying its EFI file and config into the boot folder [25:40].
- [28:17] Desktop tips: GNOME suits touch screens, but its on-screen keyboard lacks a Tab key. Wine, Krita and Steam on Wine were tried [29:24]. [30:43] For dual boot with Android he installs Android-x86 RPM files on Debian with a tool heard as "align" (probably alien, which converts RPM to deb, UNCERTAIN), with no extra partition. In Q&A [37:24] an attendee suggests Anbox (Android in a container); the speaker had not tried it and another attendee notes it was not in the Debian archive then.
- [23:04] ARM tablets do not use UEFI; they need a U-Boot-style boot loader, and some processor makers lock it down while others do not [23:37].
- [20:20] Touch screens are different chips per model; one cheap Chinese touch controller needs a device-specific patch (rotation, screen size) and is not in the mainline kernel.
- [36:08] Q&A: Intel tablets have worse battery life than ARM, but the speaker says that depends mostly on the kernel, display and disk. The best Debian tablets are Surface models; AMD notebook-style devices have no GPU bugs. Intel Atom parts have the most bugs; Core M and AMD parts are recommended.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Test our installer image on a 64-bit machine with 32-bit UEFI (use QEMU with 32-bit OVMF) and decide if we support or refuse it (our note) | Adapt | Signed installer image, GRUB, QEMU battery | Cheap old PCs and tablets are exactly our "old PC" audience |
| Ship the installer so it checks UEFI bitness and prints a plain message if unsupported (our note) | Take | Installer, kiosk | A clear failure beats a black screen |
| Keep a "backports or newer kernel" option for old x86 hardware (talk: newer kernel fixes most bugs) | Adapt | Image build, kernel choice | Matches the talk: newer kernel fixes most bugs; fits our house rule of using Debian packages |
| Add a recovery path that repairs a lost UEFI boot entry (copy loader to the fallback path) (our note, built on the talk's boot-entry lesson) | Adapt | GRUB, Secure Boot, recovery kit | Boot entries can vanish or be wrong on odd firmware |
| Buy no tablets for the lab (our note) | Not for us | Hardware lab | Our targets are PCs, Pi 5 and Jetson |

## Debian packages, tools and commands named
- Debian multi-arch network installer image (32-bit and 64-bit UEFI)
- GRUB 2, rEFInd (alternative boot loader), U-Boot (ARM)
- UEFI NVRAM boot entries (efibootmgr, our note; speaker names EasyUEFI on Windows)
- dd (write the image to USB)
- GNOME, Wine, Krita, Steam (tried, not endorsed)
- Mainline Linux kernel 4.9 to 4.18, Debian Stretch and Buster
- Anbox or a similar Android-in-container option (audience question; name UNCERTAIN)
- alien (RPM to deb converter, heard as "align", UNCERTAIN)

## One line from the talk
"Debian is most advanced Linux distribution on tablet."
