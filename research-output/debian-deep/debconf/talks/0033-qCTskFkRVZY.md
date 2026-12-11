<!-- SPDX-License-Identifier: Apache-2.0 -->
# Preseed your PBX for Fun and Profit

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=qCTskFkRVZY |
| Event and speaker | DebConf25 (named by the session chair); speaker introduced as Chris May (spelling uncertain), open source advocate at Sangoma, the company behind FreePBX and Asterisk |
| Length | 20 min |
| Area | inst |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — a real vendor shipping appliance boxes with a repacked Debian installer; the install-time ideas map well to our box installer |

## The answer first
A phone-system vendor turned the stock Debian installer ISO into its own hands-off appliance installer using an Ansible role that unpacks, patches and repacks the ISO. The useful ideas for us are installer "profiles" chosen from the boot menu, disk layouts that stop one runaway folder from killing the box, and a strong random password made at install time.

## What the talk says
- [03:03] The vendor moved its appliance from CentOS (end of life) to Debian 12. It needed warehouse installs with no clicking, fixed disk layouts, and unique passwords per box, because new rules in the UK and California require unique passwords or a forced change on first use [07:18].
- [07:50] An Ansible role (named SNGFD12, Sangoma FreePBX Distribution 12) runs on the local machine, unpacks a stock Debian ISO (with a tool heard as "Zorizo", probably xorriso, UNCERTAIN), edits it, and repacks it. It is described as reproducible: same input ISO gives the same output ISO [08:00].
- [08:34] Preseed files (answer files that let the Debian installer run unattended) are generated from templates in loops. A "spice level" picks which one runs. Two outputs: a full ISO, and a mini ISO plus tarball for network (PXE) boot in the warehouse [08:48].
- [10:20] The choice is made by options on the kernel command line, set from a GRUB menu entry. Examples: spice level, which package repository (production or test), and serial console [13:19]. A warehouse install takes about three keystrokes over the serial port.
- [11:30] The public profile behaves like normal Debian but has no countdown, so nobody wipes a disk by accident. The warehouse profile skips language and region questions.
- [13:56] Disk layout uses partman recipes plus logical-volume resizing and resize2fs afterwards. Voicemail/recording space and logs get their own volumes, so a full recording folder cannot stop calls working [06:20]. Spare space is left on SSDs for wear levelling [14:44].
- [15:10] At install the installer makes a strong random password (OpenSSL, with haveged for randomness), avoids look-alike characters, and lets the admin regenerate it from a second console [16:33].
- [12:04] The installer ISO is only a vehicle: first-boot systemd scripts then run the vendor's own shell installer, with reboots in between. Future plans: encrypted disks, automatic RAID 1, and SBOM (SPDX) automation for the EU Cyber Resilience Act [16:47].
- [08:22] Why repack at all: their hardware cards are tied to kernel versions, so QA approves one exact Debian point release and the ISO is rebuilt around it. Their test loop is a new ISO in about two minutes, then a fresh VM [14:24].
- [16:01] Factory boxes use a fixed password so the warehouse stays fast, plus an end-of-line script run before shipping that the installer also generates [16:09].

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Generate a unique strong password or code at first install and show it once | Adapt | Installer image, recovery kit, first-boot setup | Matches the new shared-default-password laws and our recovery kit idea; use look-alike-free characters (our note) |
| Choose install profile (hub, worker, leaf) from one boot-menu entry and kernel command-line flags | Adapt | Signed installer image, GRUB menu | Same pattern as "spice levels"; keeps one image for all roles (our note) |
| Give user data (files, recordings, logs) its own volume with a size cap | Take | Disk layout, restic, read-only root | Stops one full folder from taking the box down; fits our read-only-root design (our note) |
| Repack a stock Debian ISO with Ansible and xorriso | Not for us | Image build | We build from pinned snapshot packages; repacking would break our reproducibility and signing chain (our note) |

## Debian packages, tools and commands named
- debian-installer, preseed (early and late commands), partman recipes
- xorriso (UNCERTAIN: heard as "Zorizo"; ISO unpack and repack)
- Ansible, systemd first-boot scripts, GRUB, PXE and Cobbler
- openssl, haveged, resize2fs, LVM
- FAI (mentioned as a related project); one more alternative heard as "Yachtil" (UNCERTAIN) and SquashFS-based live images
- non-free firmware for telephony cards; SPDX SBOM

## One line from the talk
"Reproducible, same input ISO, same output ISO."
