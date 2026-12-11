<!-- SPDX-License-Identifier: Apache-2.0 -->
# Partclone: Efficient Disk Imaging and Cloning for Linux Users

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=m6sNXaHxVeo |
| Event and speaker | DebConf24 (from the archive link in the transcript header); speaker introduced as "Thomas" from Taiwan, who works at a national high-performance computing centre (name and centre spelling UNCERTAIN, machine transcript) |
| Length | 38 min |
| Area | sys |
| Transcript source | local speech-to-text (errors in names and terms are possible). The first ten minutes are badly garbled and unusable; the rest is readable. |
| Worth for OneMind | 2 — a handy tool for cloning disks of old PCs and lab machines, but we use image builds and restic, so it is background only |

## The answer first
Partclone copies only the used blocks of a partition into an image file, so it is much faster than a plain byte copy. For OneMind it is a possible helper for lab work and rescue (clone an old PC disk before we install, or save a failing disk). It is not part of our shipped OS design, which builds images from packages and updates by A/B slots.

## What the talk says
- [11:15] Basic use is like the familiar mkfs and fsck tools: one command per file system type (for example one for ext4, one for NTFS), with a clone mode and a restore mode. It is installed from the normal Debian package archive.
- [13:00] How it stays fast: it reads the file system's own "bitmap" (a list saying which blocks are in use) and copies only used blocks. It gets that list by linking the file system's own libraries, such as the ext2/3/4 library, so new file system versions come along for free.
- [16:30] File systems without a usable library are hard: the team has to copy and merge their code, which they say is not easy to maintain but they have no choice.
- [17:45] The project runs automatic builds and tests on every change, including large disk copy tests that need special machines and kernels, and it publishes a container image so users on non-Debian systems can run it.
- [21:00] Extras: restore any image with one universal command; clone disk to disk; pipe the image through compression or over the network (netcat); a plain "dd-like" mode for file systems it does not understand; a text-mode menu interface at [25:10] (no graphical one).
- [25:40] A user asked for help rescuing a damaged disk. The project now can write a "domain file" for ddrescue, so ddrescue skips unused blocks and spends time only on real data.
- [27:10] A newer mode sends blocks over BitTorrent straight to the target disk with no temporary image (work with Clonezilla and a tool he calls "EZIO"; spelling UNCERTAIN). Other projects such as Clonezilla use Partclone underneath [31:00]; for FOG and one more project the transcript is unclear (UNCERTAIN). A separate third-party tool can mount a Partclone image as a block device.
- [10:14] How the project tests: create a partition, format it, copy in data and record checksums, clone it, restore to a new partition, then compare every file.
- [29:04] It also ships tools to dump image metadata and to check an image; users often damaged images by transferring them without a checksum.
- [32:40] Limits stated: Btrfs support is partial and hard to maintain; ZFS is not supported; newer versions of one file system are not supported because upstream lacks time; no incremental backups; the interface is called ugly. In Q and A: the file system must not be mounted while cloning.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep partclone in the lab toolbox (and the rescue/live image) for cloning old x86 PC disks and saving a failing disk before install (our note) | Adapt | Hardware lab, installer, recovery | Talk: fast, used-blocks-only copy; ddrescue helper fits rescue work |
| Do not use it for box backups or updates; restic and RAUC already cover those (our note) | Not for us | restic backups, RAUC A/B | Talk says no incremental mode and the file system must be unmounted |
| Watch the "write straight to disk over the network" mode for mass flashing of many boxes (our note: our signed installer image is the main path; this is only an idea for a factory line) | Watch | Installer, hardware lab | Interesting but extra moving parts, and trust must come from our signed image |

## Debian packages, tools and commands named
- partclone (clone, restore, dd-like, and "info/check" style tools)
- e2fsprogs (dumpe2fs, libext2fs), mkfs, fsck
- gddrescue (ddrescue)
- netcat
- clonezilla, FOG, EZIO (UNCERTAIN)
- partclone-nbd (UNCERTAIN name; mounts images)
- ext4, NTFS, Btrfs, ZFS, APFS (APFS support added this year, per the speaker)
- Docker Hub image

## One line from the talk
"The file system must be not mounted." (an audience member's question at 37:20, which the speaker confirmed)
