<!-- SPDX-License-Identifier: Apache-2.0 -->
# d-i skills exchange

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=cPz_l6FDaoI |
| Event and speaker | DebConf12 (per the archive link in the transcript header). An open question-and-answer session on the Debian Installer, moderated by Joey Hess; several other installer developers answer from the floor. |
| Length | 45 min |
| Area | inst |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — old but practical: shows how Debian's installer is built and tested, which matters only if we use it |

## The answer first
This is a hands-on chat about how to hack on the Debian Installer (d-i): where its code lives, how to build and test it, and where it is weak. OneMind builds its own signed installer image, so most of it is background. A few points (preseed files, firmware, disk layout limits) are worth knowing before we choose how the installer partitions a box.

## What the talk says
- [01:30] d-i is a few hundred small packages kept in git, most of them "native" Debian packages. A single command fetches the whole tree; one directory holds the packages and another builds the installer images.
- [02:50] Installer parts are udebs, a variant of the .deb format handled almost like normal packages. [05:30] Much of the logic sits in each package's control data, its question templates (debconf) and its postinst script, run when the step is chosen in the menu; one speaker puts it at about 90 percent.
- [03:15] Building for unstable quietly pulls udebs from testing, which surprises people. Changes you have not released must be dropped into a local udeb folder so the build sees them.
- [06:00] Testing is awkward: nearly everyone uses QEMU or VirtualBox. Tips: edit the postinst live and read the debug log on console 3, use a preseed file that runs until the step you care about, use VM snapshots, or run the installer inside a container.
- [11:40] Preseed (answers to all installer questions, given in advance) can be made from a finished manual install: the installer keeps its question database under /var/log/installer, and the manual describes how to dump it into a preseed file. It needs some cleanup.
- [14:00] A first-boot user and keyboard setup (OEM) mode exists on Ubuntu (oem-config, part of ubiquity) but pulls in many dependencies; the room floats a small installer image kept on a rescue partition with a preseed file.
- [24:00] To bring up a new ARM board you add it to a board table, copy a similar entry in the image build config, and the kernel must already be supported in mainline Debian. Extra udebs and firmware files can be added to the image by list files or an environment variable.
- [35:00] Weak spot: the partitioner's automatic LVM layout cannot leave free space in the volume group or on the disk. The workaround is a big dummy volume deleted later. The recipe language is described as old and hard to change; size rules would need to adapt to tiny and huge disks.
- [16:00] The installer's kernel is its biggest size problem and is expected to grow further as signed kernel modules are added (relevant to Secure Boot).
- [29:49] The installer's initramfs is a plain gzip cpio archive that can be unpacked and edited; GRUB netboot now handles large ones. Two developers had discussed using the installer as the initramfs, for example to run an SSH server before disks are mounted, but never finished it.
- [42:30] Missing features are hard to build because testing needs special setups (enterprise Wi-Fi with a RADIUS server, VLAN switches, IPv6). One unexplained bug: GRUB sometimes installs to the installer USB stick instead of the real disk.
- [44:15] There is no automatic reporting back; users must send an installation report, and the bug tracker dislikes huge logs.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| If our installer uses Debian's partitioner, plan for the LVM limit and leave space for snapshots by design, not by workaround | Watch | Signed installer image, LUKS2 layout | (our note) Same limit could hit our encrypted-disk and snapshot plans. |
| Use preseed answers generated from a reference install for the QEMU boot tests | Adapt | QEMU boot batteries (T1-T5) | (our note) The talk shows how to dump a preseed file from a finished install; using it for our tests is our idea. Repeatable unattended installs are what automated tests need. |
| Use the "add a firmware list into the installer initrd" route for boards needing non-free firmware | Watch | Hardware support, firmware | Our note: today Debian ships non-free-firmware in the installer by default, so check current behaviour first. |

## Debian packages, tools and commands named
- debian-installer (d-i), udebs, anna, main-menu, partman, partman-auto, libdebian-installer
- debconf, preseed, installation-report, reportbug
- debian-installer-utils (its readme lists helper commands)
- busybox, syslinux, grub, Debian Live (live-build itself is not named), initramfs-tools, mklibs (heard as "makelibs")
- QEMU, VirtualBox, LXC (heard as "LXE", UNCERTAIN), gdb
- ubiquity and oem-config (Ubuntu's installer pieces)

## One line from the talk
"probably 90% of the interesting stuff does live in the packages control metadata."
