<!-- SPDX-License-Identifier: Apache-2.0 -->
# Lenovo + Debian

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=2k0FWsHfrXA |
| Event and speaker | DebConf20 (from the archive link in the transcript header); Mark Pearson, Linux technical lead on the Lenovo PC team, with John (product manager, Lenovo workstations; surname unclear) |
| Length | 50 minutes |
| Area | hw |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — mostly vendor news from 2020; the lasting lessons are "use fwupd/LVFS" and "stable Debian lags new laptops" |

## The answer first
This is half talk, half question time, where Lenovo explains how it supports Linux on its laptops.
Most of it is old sales news (a discount portal, web sales dates). The parts that still matter
for OneMind: firmware updates go through LVFS and fwupd; brand-new laptops often need a newer kernel
and firmware than Debian stable ships; and some parts (some fingerprint readers, Intel RAID, mobile
modems) may never work on Linux. The most useful thing to do: keep fwupd as the one firmware path,
and keep a "known-good hardware" list instead of promising every PC will work.

## What the talk says
- [04:41] Lenovo plans a discount portal for Debian Developers (login with a debian.org address), first for the US and Canada, other regions later.
- [06:32] Asked whether a laptop bought online will fully work with Debian: no guarantee. Lenovo sends its fixes upstream (into the main Linux kernel and projects), so things should arrive in Debian eventually; for new laptops he advises Debian testing.
- [08:58] No Arm64 laptops with Linux are on Lenovo's roadmap; it depends on customer demand.
- [09:43] The first preinstalled-Linux model for web sale is the X1 Carbon Gen 8, with Fedora and Ubuntu options; the P53 and P1 Gen 2 also get Fedora and Ubuntu, and the other models follow with Ubuntu only. All are Linux-certified (tested and supported by Lenovo).
- [11:39] A Debian preload (factory-installed Debian) is possible in principle but needs a business case: numbers on demand and which models.
- [14:49] Coreboot (an open replacement for the PC's built-in firmware) is not on the roadmap; the hardware is identical to the Windows models, with no special Linux model. [18:17] Likewise, laptops without the Intel ME (a hidden management chip) are not offered yet.
- [22:06] Lenovo wants to contribute to Debian directly, for example by pointing the Debian kernel team at the upstream patches its new laptops need so they land sooner.
- [23:52] Lenovo QA tested Debian on X1 Carbon Gen 8 and P1 Gen 2/3. Debian 10.5 (stable at the time) left a bunch of things not working; testing plus a newer kernel was much better.
- [24:39] The biggest gap was Intel SOF audio (Sound Open Firmware, the sound chip's firmware and "topology" files), not yet packaged in Debian. Lenovo donated a laptop to a Debian developer who is packaging it and has pushed network and Bluetooth firmware fixes.
- [28:06] BIOS bugs (for example broken ACPI tables, the firmware's hardware description) get fixed far more easily on Linux-certified models; other models are case by case, and Windows comes first.
- [30:00] Fingerprint readers: the newer Synaptics reader works with libfprint and fprintd after a firmware update via LVFS; older "match on host" readers have no vendor support. Mobile broadband modems (WWAN) are hard because of FCC radio rules; Intel RAID does not work because it is not open source.
- [34:05] LVFS (the Linux Vendor Firmware Service, the shared firmware download site used by fwupd) carries Lenovo BIOS, system firmware and Thunderbolt updates. A viewer reported firmware updates wiping the GRUB boot entry; the speaker had not seen this and asked for details. [34:24] Some parts (an SSD, the mobile modem) have no LVFS update support from their vendors yet.
- [40:03] Getting a Linux model on sale took months: kickoff, images and bug fixing (including NVIDIA graphics drivers), energy certification (he mentions a systemd patch for it), a Linux user guide, and training support staff to accept Linux calls.
- [44:56] Lenovo also works upstream with audio, GNOME, systemd, thermald (the thermal management service) and graphics developers, and runs a Linux forum.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Use fwupd with LVFS as the only firmware update path, owner-approved | Take — we already do this (fwupd and fwupd-signed in the package lists, state kept on /data) | Box care, image package lists | The talk confirms big vendors ship BIOS and Thunderbolt firmware through LVFS |
| After every firmware update, check the boot entry for our GRUB/shim is still there and repair it if not (our note: efibootmgr can do this) | Adapt | Boot, RAUC health check, recovery kit | A viewer reported firmware updates erasing GRUB from UEFI; a box that cannot boot after a firmware update is a disaster |
| Ship firmware-sof-signed (our note: the Debian package for Intel SOF audio firmware) on x86 desktop images | Take (as checked, it is not yet in our amd64 package list) | Desktop/kiosk image, non-free firmware | Without it, recent Intel laptops have no sound |
| Keep a "known-good hardware" list and say clearly what does not work (fingerprint, WWAN, Intel RAID) | Adapt | Docs, installer hardware check | The talk shows even a vendor cannot promise every part works on Linux |
| On new laptops, plan for a newer kernel than the base release (our note: trixie-backports kernel as an option) | Watch | Kernel variants | Lenovo found Debian stable too old for brand-new laptops |
| Keep thermald on x86 | Take — we already do this | Box care (amd64) | Named as one of the projects vendors work on for laptop heat |
| Do not plan around coreboot or ME-free hardware | Not for us | Hardware choice | The vendor says it is not on offer for mainstream PCs |

## Debian packages, tools and commands named
- fwupd / LVFS — firmware update tool and the vendor firmware site it downloads from — talk does not say whether it is in Debian (our note: fwupd is in Debian)
- libfprint, fprintd — fingerprint reader library and service — Debian not stated
- SOF (Sound Open Firmware) firmware and topology files — Intel audio firmware — talk says it was missing from Debian at the time
- GRUB — boot loader — mentioned only in the firmware-update question
- systemd — system manager; speaker says he contributed a patch for energy certification
- thermald — thermal management service — Debian not stated
- GNOME — desktop — mentioned as an upstream project Lenovo works with
- Nouveau / NVIDIA driver — open and closed NVIDIA graphics drivers — mentioned as a pain point
- coreboot — open firmware — not offered by Lenovo
- Buster backports — a viewer gets newer kernels from Debian's backports archive
- Think LMI — a Lenovo BIOS settings tool, listed on a slide but not covered (UNCERTAIN name; our note: probably the think-lmi kernel driver for changing BIOS settings from Linux)

## Open questions and things to verify
- The talk is from 2020. Most dates, models and the portal are long out of date; check current state before relying on any of it.
- SOF audio firmware: is firmware-sof-signed in our Debian 13 package lists for x86 images? (our note: it is in Debian non-free-firmware.)
- The "firmware update erased GRUB" report was not resolved in the talk. We should test it on our lab hardware: run a capsule update with fwupd and check boot order afterwards.
- Does our hardware list mark Lenovo laptops (or any laptop) as supported? If so, record which parts do not work.
- The second speaker's surname and the name of a Debian helper mentioned by first name are unclear in the transcript (UNCERTAIN).
- "Think LMI" and the "Maximilian" who packaged SOF are names heard from speech-to-text (UNCERTAIN).

## One line from the talk
"There's no guarantees it will work with Debian is the short answer."
