<!-- SPDX-License-Identifier: Apache-2.0 -->
# Debian installer and CD BoF

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=anK-O4JCUFA |
| Event and speaker | DebConf14 (from the archive link in the header); the speaker works on both the Debian installer and Debian CD (name not stated in the talk) |
| Length | 41 min |
| Area | inst |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a 2014 status update for Debian "Jessie"; mostly dated, with a few lasting points on image types and signing |

## The answer first
This is a status and "please help" talk from the people who build Debian's installer and install images. Very little is current. The useful parts are the thoughts on image types (installer, raw disk image, cloud image) and on why signatures inside an image prove little.

## What the talk says
- [01:24] The first beta of the installer for the then-upcoming Debian release ("Jessie", heard as "Jesse") had come out about two weeks earlier. Testing is thin: the team cannot try every hardware type or CPU family [02:04], and some ports had gone untested for a year or two [02:13].
- [04:00] The graphical installer was to become the default on x86, mainly because some languages and writing systems cannot be shown in the text installer. It still used the old GTK2 toolkit, and moving to GTK3 was called unlikely in time.
- [05:13] The default desktop choice was handled by a wiki page of criteria, like the release team's check for supported CPU types. Accessibility needs could settle it.
- [09:44] Two new CPU families (ARM64 and 64-bit little-endian PowerPC) had just entered Debian's unstable branch and were to be added to the installer. Maintainers whose installer-related packages did not build there were warned they would get a non-maintainer fix within two weeks [39:57].
- [10:40] Secure Boot support in the installer had been discussed for two years with little progress, because the people with the skill had no time. It was "nice to have", not critical.
- [16:04] The team now builds the official live images on the same machine as the install images.
- [22:18] A new version of the CD-building tool (v4) was being written to work without a full local copy of the archive, fetching what it needs over HTTP; it was far from complete [22:48].
- [24:30] Live images need root, so they must be built in a virtual machine (the only way on Debian's shared build machines) [24:36]. The same set-up could make cloud images or ready-to-write SD-card images for ARM boards. A first-boot setup tool would be needed because such images skip the installer's questions; the cloud-init tool already does part of this [33:18].
- [09:26] The speaker called firmware support in the new installer a real, important bug at that point.
- [28:32] For arm64 the expectation was mostly UEFI boot, but existing boards shipped U-Boot, and the installer can already make images that boot on boards using device tree files [28:16].
- [21:08] The first DVD image was deliberately sized just under 4 GB so it can be copied straight to a 4 GB USB stick.
- [34:43] Official images were signed with a temporary key. Signing the archive files inside a CD was called worse than nothing, because people would trust it with no way to check the path to the signer [36:44]. Putting everything behind HTTPS is awkward because the images are huge and are meant to come from mirrors, and caching proxies struggle with it [36:07] [37:27].

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep our own signed installer image and publish its signature and a verification route that does not depend on the image itself | Adapt | Signed installer image, TUF metadata | The talk shows why a signature carried inside the thing being checked adds no trust |
| Offer both an installer and a write-it-directly disk image for arm64 boards (Pi 5, Jetson), with a first-boot setup step | Watch | arm64 images, first boot | Matches the talk's point that boards boot from device-tree images; our note: Debian's current tools for this are debian-installer and cloud-init style first-boot |
| Plan for both UEFI and U-Boot paths on arm64 boards (our note: Pi 5 and Jetson use different boot chains) | Watch | arm64 images, boot | The talk says arm64 was expected to be mostly UEFI but real boards ship U-Boot |
| Debian CD and live-image tooling | Not for us | Image build | We build one reproducible image with our own method, not Debian's ISO sets |

## Debian packages, tools and commands named
- debian-installer (DI), debian-cd, debian-live
- tasksel (task and desktop choice)
- cloud-init
- u-boot, UEFI (arm64), Secure Boot (GRUB not named in the talk)
- popularity-contest (an audience member suggested it to learn how people install; the speaker noted offline users are the least likely to report) [21:43]
- device tree files for ARM boards
- Neil Williams's LAVA (board test farm), mentioned as a coming talk

## One line from the talk
"There isn't a solution."
