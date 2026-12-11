<!-- SPDX-License-Identifier: Apache-2.0 -->
# Debian Live Systems

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=0axPq4A-ImY |
| Event and speaker | Not stated in the talk. The archive link in the transcript header points to DebConf7 (2007). The speakers are not introduced in the transcript; first names such as Daniel and Otavio are mentioned (UNCERTAIN who is who) |
| Length | 62 min |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a loose 2007 workshop on building bootable images; the ideas (config tree, hooks, persistence) are now standard and our image build is different |

## The answer first
This is an informal question-and-answer session about "live-helper", the early name of Debian's live image builder (now live-build, our note). It is a brainstorm, not a polished talk, and the audio is patchy. For OneMind it is background: it shows how Debian built bootable images from one config folder, which we already do in a different way (pinned snapshots, mmdebstrap-style).

## What the talk says
- [00:22] You do not need Debian to build a live image. You need a shell and the bootstrap tool (cdebootstrap, a small static program that installs a base system into a folder).
- [03:25] You pick a package set ("standard" means all packages of priority standard or higher), add the extra packages you want, and dependencies come in on their own.
- [07:46] A new project starts with a config command that creates one folder tree. There is a config file for each phase: bootstrap, chroot (the working copy of the system), and binary (the final image). The final image can be an ISO, a USB image, or a network-boot tree.
- [09:48] Boot options ("cheat codes") change behaviour. One option loads the whole system into RAM so you can pull the CD out, useful for kiosks. [31:03] Changes can be kept: either on a writable partition, or as a "snapshot" saved at shutdown (to spare USB sticks from many writes).
- [26:53] Building as root is a big pain for automated builds. The bootstrap tool mounts /proc as root; they ask for a no-proc option so a normal user can build. [28:11] The speaker avoids debootstrap because it is less portable than the static tool.
- [40:55] A wrapper command (name garbled in the transcript, probably "make-live"; UNCERTAIN) runs all steps in one go, with options such as a package task and a mirror. Package lists live in small files in the config folder (not long command lines), and ready-made package lists sit in a system folder. [51:20] Local include folders copy your own files into the image; hooks run your scripts inside the chroot.
- [52:38] Big selling point: you only keep the config folder; you can throw away everything else and rebuild, and you can switch Debian release by changing one setting.
- [55:24] A plan to reuse the Debian installer for installing the live image to disk, so users see one installer. A first start of this was committed the week before.
- [48:56] You can turn off package signature checking and security mirrors to make images smaller (below about 50 MB, since the GnuPG package is left out). The speaker says normal users should never do this.
- [53:47] Answers for package questions can be pre-filled (preseed) at build time, so the finished system is configured your way.
- [35:49] Booting from USB works only on newer machines; old machines may need a boot floppy or CD that then looks for the system on USB.

## What OneMind should do with it
| Action | Verdict | Which part of our OS | Why |
|---|---|---|---|
| Compare live-build with our own installer-image build before we write more custom code | Watch | Signed installer image | House rule: Debian native first (our note: live-build is in Debian 13, but it does not pin snapshots the way our build does) |
| Keep "all inputs in one config folder, rebuild from it" as our rule | Take | Image build | Matches our reproducible-build goal |
| Use the "copy to RAM, then remove media" idea for kiosk or field boxes | Watch | Kiosk mode, leaf role | Our box uses read-only root, but a RAM-run installer stick could help rescue (our note) |

## Debian packages, tools and commands named
- live-helper (now live-build), live-initramfs (now live-boot), cdebootstrap, debootstrap, debian-installer, unionfs, squashfs, preseed, xdebconfigurator (UNCERTAIN spelling), grub (heard as "GroovGrab", UNCERTAIN), QEMU, mtools.

## One line from the talk
"As long as you have this directory, you can always rebuild the image."
