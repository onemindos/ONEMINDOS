<!-- SPDX-License-Identifier: Apache-2.0 -->
# State of Debian (based) Linux live systems in 2010

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=yAY8g7-k-ik |
| Event and speaker | DebConf10 (from the archive link); speaker introduced as Michal Prokop, who says he leads the Grml live system |
| Length | 46 min |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 1 — a 2010 tour of live-image tooling; most of it is long superseded, only a few ideas still apply |

## The answer first
This is a history lesson on building bootable "live" images in 2010. Almost every tool named is now replaced (live-build is the survivor). OneMind gains a few ideas: a daily-built image as continuous testing, a "first boot of a clone" step, and the pain of editing config files you do not own.

## What the talk says
- [01:00] About half of all live systems were based on Debian. People use live media to try hardware before installing. At [28:40] the speaker asks for an official live image as a goal for each Debian release (an audience member notes official images already existed for Lenny).
- [02:00] Hardware detection (udev plus the kernel) used to be the hard part. By 2010 it was solved, so builders could focus on image building and software choice.
- [03:00] Two boot loaders: GRUB (many file systems, loopback ISO booting, weak docs) and the syslinux/isolinux family (very stable, fewer features). GRUB loopback lets you boot an ISO file straight from a hard disk, with no USB stick.
- [06:30] Packing more software than a CD holds needs a compressed read-only file system. SquashFS won; an LZMA variant compressed 8 to 10 percent better but was not yet in the kernel. A union file system layers a writable area over the read-only image (the options he names were unstable, slow, or not in the mainline kernel then).
- [10:30] Early-boot scripts must find the image: initramfs-tools was the Debian choice, dracut was coming; live-boot (successor of live-initramfs, related to Ubuntu's casper) did the finding.
- [12:00] Build tools: his own Grml build (class-based, uses FAI, the Fully Automatic Installation tool), Debian Live's live-helper (lh_config then lh_build), plus web front ends such as studio.debian.net. "Hybrid" ISOs can be copied with dd to a USB stick and still boot from a CD.
- [18:30] Quality problems: tools break during each live-system release cycle, unresponsive maintainers (worked around with an NMU, a non-maintainer upload through the delayed queue), too little hardware for rare architectures. Tools that helped: piuparts (install/remove checks) and lintian (package checks).
- [21:30] Daily image builds from unstable work as continuous integration. [23:30] He asks for automated package tests run in a safe KVM virtual machine (his Grml prototype injects a script and reports back; he points to the Red Hat "Autotest" suite). [26:00] He also wants a dpkg-divert-like way to override config files; at [31:54] a Debian/Ubuntu developer (Colin, per the captions) replies that diverting config files is fragile, and the better fix is to find those packages and give them an override mechanism (he mentions Upstart for init scripts).
- [38:10] An audience member asks for a way to tell a booting system it is a clone of another (new host name, IP address, keys), maybe via an init option or a dpkg-reconfigure option. [42:40] The speaker himself does not ship SSH host keys in the image and creates them when SSH first starts, because boot-time generation costs time.
- [43:40] An upstream author of debirf (builds an all-in-RAM initramfs that looks like a normal Debian system) asks for it to be folded into Debian Live; useful for forensics and upgrades.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Build the image every night from pinned and from latest packages, boot it in QEMU and run tests | Adapt | CI, QEMU boot batteries T1-T5 | Same idea as his daily builds (the pinned part is our note): find breakage the day it happens |
| Add a "this is a clone, make new identity" first-boot step (new host name, SSH host keys, machine-id) | Take | First boot, image, recovery kit | An audience member raised it ([38:10]); it matters when we copy a box disk to a new box (our note). The speaker also keeps SSH host keys out of the image |
| Prefer drop-in config directories over diverting packaged files | Take | Image build, Debian native first | Matches the Debian reply; diverted files break when the package changes |
| GRUB loopback ISO boot, hybrid ISO | Watch | Signed installer image | Our installer ISO is likely hybrid already; check (our note) |

## Debian packages, tools and commands named
- live-build (lh_config, lh_build), live-boot, live-helper (old names)
- initramfs-tools, dracut, squashfs, isolinux, syslinux, grub2, memdisk
- FAI, piuparts, lintian, autopkgtest (named as an idea, UNCERTAIN spelling in captions)
- dpkg-divert (as the thing to avoid), NMU with the delayed queue, debirf, Autotest (Red Hat)
- Grml, Debian Live studio web front end

## One line from the talk
"I'd like to crash it in a controlled environment."
