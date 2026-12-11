<!-- SPDX-License-Identifier: Apache-2.0 -->
# Freedombox Progress Report

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=IIoOhc6GIzE |
| Event and speaker | DebConf11 (Banja Luka), per the transcript header and the talk; speaker is a FreedomBox Foundation board member and chair of its technical advisory committee, name garbled in the captions (heard as "Dale Garby", UNCERTAIN; not stated clearly) |
| Length | 45 min |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a 2011 status report with a vision and hardware story; a few ideas still apply, little is build-ready |

## The answer first
This is an early, 2011 progress report on the FreedomBox project: a personal home server on Debian. It is close to OneMind's own idea, so it is good background and a warning about pitfalls. It gives no concrete build recipe we can use today.

## What the talk says
- [02:00] The vision: a cheap, low-power personal server in your own home, running free software, so you keep control of your data instead of handing it to cloud services. Home placement also matters legally.
- [06:16] Why Debian: volunteer-run, international, runs on many kinds of hardware, and most free software is already packaged, so a FreedomBox needs little new software.
- [14:01] The foundation does not write all the code. It rests on four pillars: technology, user experience, publicity and fundraising, and industry relations. The last one means talking to hardware makers, which often needs NDAs [18:55].
- [24:25] The first reference hardware was a plug computer (DreamPlug, an ARM box). Problems: missing source for the Wi-Fi tools and the U-Boot bootloader, a closed Wi-Fi firmware blob, and vendor kernel patches never sent upstream.
- [28:30] Trust bootstrap: how do two boxes first learn each other's keys? The idea is to use phone cameras and QR codes to swap key fingerprints when people meet in person.
- [36:00] Done at the conference: the Wi-Fi user tools were packaged and uploaded to Debian unstable. An image-building toolset ("Freedom Maker") was started. A bootloader patch set was heading upstream. Newer kernels already had many needed patches.
- [39:26] First image idea: a chat server (XMPP) plus file serving. Identity would be based on OpenPGP keys, using Monkeysphere parts. Images would also be emitted as x86 images for virtual machines, for easy testing.
- [17:13] The target is a consumer device people can buy in a shop, not a spare PC in a closet (the speaker notes experts could use an old PC or notebook, but that is not the goal).
- [32:16] DreamPlug facts: the bootloader (U-Boot, like a PC BIOS) sits in small flash; a 2 GB micro SD card attached over USB holds a kernel and root filesystem; two gigabit Ethernet ports allow it to sit at the edge of a home network.
- [42:33] Ask to Debian packagers: think about privacy when choosing default configurations for packages.
- [44:13] Biggest open gap: user interface for non-technical people. No volunteer lead found; money is needed.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Learn from the user-experience gap: plan paid design effort for setup and recovery screens | Watch | Setup wizard, recovery kit | The talk says tools for experts fail ordinary people |
| Exchange keys in person (QR code of a fingerprint) when pairing boxes | Adapt | WireGuard mesh and Headscale enrolment (our note) | The talk describes the first-trust problem and the phone-camera idea; applying it to our enrolment is our note |
| Insist on full source and upstream for firmware, bootloader and kernel patches before choosing a board | Take | Arm64 board choice (Pi 5, Jetson) | The DreamPlug story shows the cost of closed vendor code |
| Build the same package set also as a VM image for testing | Take | QEMU boot batteries | Our note: this is already our approach; the talk only describes doing it for easier testing |

## Debian packages, tools and commands named
- u-boot (bootloader), Debian kernel packages
- Marvell micro-AP user-space tools (package names UNCERTAIN; heard as "UAP, UTL" and "UAP event", probably uaputl and uapevent)
- Monkeysphere (OpenPGP-based identity)
- Lintian (package checker)
- Freedom Maker (their image builder, not a Debian package)
- XMPP server (type of software, no package named)

## One line from the talk
"using OpenPGP keys as the basis of the identity system"
