<!-- SPDX-License-Identifier: Apache-2.0 -->
# Story of DRBL and Clonezilla

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=R7dgbrS9X0o |
| Event and speaker | DebConf18 (from the archive link in the header); speaker name not stated in the talk. The speaker works at a national computing centre in Taiwan (NCHC). |
| Length | 42 min |
| Area | inst |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a history talk, but it shows a working "clone a disk image to many machines" tool that fits our factory and lab needs |

## The answer first
This is a photo-driven history of two Taiwanese projects: DRBL (boot many PCs from one server) and Clonezilla (copy a whole disk to or from an image). It gives OneMind almost no engineering detail. It does name Clonezilla as a ready-made way to stamp the same disk onto many boxes, and it confirms arm64 support exists but is not officially released.

## What the talk says
- [05:36] The story starts in 2001. A small PC cluster of 30 to 40 machines began to show disk bad sectors after about a year. Replacing a node meant hours or days of reinstalling, so they moved the nodes to "diskless" boot (no local disk, the OS comes over the network).
- [12:00] In 2002 they tried to bring free software into school computer rooms. Teachers feared they could not restore Windows afterwards. A thin-client design (LTSP) needed too big a server, so they chose network boot plus NFS (shared network files). They used Etherboot because not every PC had PXE (network boot firmware).
- [16:37] A hands-on teacher course in late 2002 failed: only one of about thirty teachers finished following a long document. Lesson: turn the document into scripts and software.
- [18:44] In 2003 a new classroom PC was not supported by the old commercial imaging tool, so they built their own. Clonezilla began as a part of DRBL, built on the Partclone project.
- [25:36] From 2007, Clonezilla Live (a live USB or CD) let one person back up or restore a single machine with no server. [32:18] In 2016 a user asked for a simpler option, so a "Lite Server" mode was added. It reuses the DHCP service on a network for mass deployment, including multicast (send once to many).
- [29:21] A Japanese company reused and improved Clonezilla in a product and gave code back. That added support for more disk device names and extra diagnostic information.
- [36:36] Q and A: arm64 is working and tested in virtual machines but not officially released. 32-bit ARM was hard because of the boot loader.
- [38:26] A professor wanted to deploy whole racks including network switches (open switch systems). That is why ARM was tried.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Look at Clonezilla Live or Lite Server for stamping many boxes in the lab or factory (our note) | Watch | Installer image, hardware lab | Our signed installer is the product path; imaging is only a lab shortcut |
| Do not use disk images as the field update path (our note) | Not for us | Updates (RAUC, TUF) | Whole-disk copies skip our signing and rollback story |
| Remember that arm64 Clonezilla was "not officially released" (as of this talk) | Watch | Raspberry Pi 5, Jetson | Check current state before relying on it (our note) |

## Debian packages, tools and commands named
- drbl (Diskless Remote Boot in Linux)
- clonezilla (and Clonezilla Live, Clonezilla Lite Server)
- partclone
- LTSP
- Etherboot, PXE, NFS, DHCP
- Open Network Install Environment style switches (UNCERTAIN, transcript garbled)

## One line from the talk
"We have a booth outside then we can chat."
