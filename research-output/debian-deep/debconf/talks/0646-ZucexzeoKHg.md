<!-- SPDX-License-Identifier: Apache-2.0 -->
# Debian Expert Install

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=ZucexzeoKHg |
| Event and speaker | DebConf20 (from the archive listing); speaker first name Daniel, a developer who sends patches and maintains a package but is not yet a Debian Developer (as he says) |
| Length | 11 minutes |
| Area | inst |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 1 — a personal walk through the Debian installer's expert mode; light and aimed at desktop hobbyists |

## The answer first
A short tour of the Debian installer "expert" mode, used to get a small base system and then add only wanted software. It gives OneMind little. The one useful idea is the installer's choice between generic and targeted drivers.

## What the talk says
- [01:33] His reasons: a minimal system, less time wasted installing then removing software, full control, and a personal custom install.
- [03:25] In the Debian 10 (Buster) boot menu, expert install sits under "Advanced options". There is a text version and a graphic version; the graphic one allows mouse use.
- [04:57] He always turns on disk encryption and LVM (flexible disk volumes, so a partition such as home can be resized later).
- [05:49] Only in expert mode can you choose, at base-system install, between generic drivers (everything available) and targeted drivers (only what this machine needs). He picks targeted, so for example no NVIDIA driver on an Intel graphics machine.
- [07:03] In software selection he unticks the default desktop (GNOME) and keeps only "standard system utilities". He installs his own desktop afterwards.
- [08:24] After the first boot he moves to Debian unstable (called "sid" in the talk), changes his login shell to fish, and adds the rest of his software.
- [09:51] His summary: minimal, no wasted time, control, customised from the first install.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep the generic driver choice in our image | Not for us | Image and installer | (our note) Our boxes include old PCs and must survive a hardware swap, so an image that loads many drivers is safer than a targeted one. |
| Skip expert mode; use our own signed installer with preseeded answers | Watch | Signed installer image | (our note) Debian's installer can be fully automated with a preseed file, so no human needs to click through menus. |

## Debian packages, tools and commands named
- debian-installer (expert and graphical expert modes)
- LVM, disk encryption (LUKS, not named by that word in the talk)
- fish shell
- Debian unstable (sid)

## One line from the talk
None used.
