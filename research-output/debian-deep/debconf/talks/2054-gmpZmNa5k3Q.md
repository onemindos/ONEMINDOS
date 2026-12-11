<!-- SPDX-License-Identifier: Apache-2.0 -->
# FAI - the Fully Automatic Installation

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=gmpZmNa5k3Q |
| Event and speaker | DebConf7 (2007), judging by the archive link in the transcript header; speaker not stated in the talk (the presenter is addressed as "Thomas" by the room, UNCERTAIN) |
| Length | 53 min |
| Area | inst |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 1 — a 2007 demo of a network installer; the ideas are old and our image-based install already replaces them |

## The answer first
This is a live demo and question session about FAI, a tool that installs many Debian machines with no one at the keyboard. The first 12 minutes of the recording are noise and the talk is mostly loose Q&A. It gives OneMind a little background and no new work.

## What the talk says
- [12:18] FAI keeps all setup in a "config space": one file for disk layout, one list of packages, and a folder tree that mirrors the real root file system and holds file templates.
- [12:47] Each machine belongs to "classes" (like "web server"). A copy command picks the template matching the machine's classes. The team plans a layout where one folder holds everything for one class, so people can share setups easily.
- [16:27] One command builds a partial package mirror from the package lists, about 450 MB in the demo. A second command turns it into a bootable ISO (about 600 MB), and a few more steps make a USB stick.
- [19:51] Normal network install boots a small kernel and initrd, then mounts the rest of the installer over NFS (a network file share). The speaker advises against one huge initrd (about 350 MB over TFTP), which scales badly.
- [23:56] The live demo installed a base system in 221 seconds; a GNOME desktop takes longer. At [25:48] the speaker names as a big plus that the installer can start an SSH server, so you can log in during install and debug.
- [24:34] FAI is "fully automatic": many post-install scripts, sorted by class, instead of one giant script. At [39:08] the speaker adds that the extra consoles can be switched off so a person at the machine cannot get root.
- [26:44] Gaps admitted: weaker disk-layout support (LVM) than the Debian installer; power control (IPMI) is deliberately left to separate tools.
- [34:30] A packaging rule came up: the Filesystem Hierarchy Standard leaves the layout of /srv to the local admin, so a Debian package must not drop files there. FAI's package only makes a subfolder and its command fills it later; the TFTP and Apache packages still use the old paths.
- [40:00] Asked about merging with the Debian installer CD tools and other image builders, the speaker says FAI does not use udebs (installer-only packages), so merging would take work. It could also build live CDs.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Install by running an installer on each box | Not for us | Image build and installer | We ship a pre-built signed image, not a per-machine package install |
| "Classes" idea: one base plus small per-role layers | Watch | Roles hub, worker, leaf | We already vary the image by role; the idea is the same, FAI is just older |
| Mirror only the packages a list needs, then pack to media | Watch | Offline packs | Matches our offline kit idea, but we pin snapshot packages instead |

## Debian packages, tools and commands named
- FAI (fai, fai-mirror, fai-cd, fcopy; names corrected from speech)
- debian-installer and preseeding (called "preceded DI" in the transcript)
- live-helper / live-package (Debian Live tools, UNCERTAIN)
- NFS, TFTP, PXELinux, GRUB, DHCP server
- xen-tools (Xen guest installer)
- squashfs, unionfs

## One line from the talk
"NFS is so easy."
