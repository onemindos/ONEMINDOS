<!-- SPDX-License-Identifier: Apache-2.0 -->
# Debian derivatives discussion

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=Cd1EoPoICJU |
| Event and speaker | DebConf14 (named in the transcript header); an open panel of derivative makers (people from Ubuntu, SteamOS, HP's HLinux and small derivatives). Individual names are garbled by the transcript, so none are given here |
| Length | 42 min |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 - an honest list of the pains of building a Debian-based image; first-boot cleanup and reproducible installs match our work, but the talk is 2014 and loose |

## The answer first
This is a casual round table of people who ship their own Debian-based systems. The useful part is the long middle section on building images: what must be removed so every machine is unique, and what makes an image differ from build to build. We already solve most of it with mmdebstrap, a read-only root and pinned snapshots, but it is a good checklist.

## What the talk says
- [04:34] Someone asks derivatives about Secure Boot. Most are waiting for Debian to sort it out. The shim project was making its builds reproducible, so the same shim with a different embedded key would be easy for Microsoft to approve quickly. Signing still costs a small fee.
- [08:22] One speaker ships a whole image as one product, including proprietary out-of-tree kernel modules, and is happy to verify the whole image because that is their security model. They suggest this may be easier than pulling in the full Secure Boot patch set for people with live systems. (Ubuntu's kernel did not check module signatures at the time, so DKMS-built modules still loaded.)
- [13:38] To change a config file from a parent package without messy maintainer scripts, one tool (config-package-dev, UNCERTAIN spelling) sets up dpkg diversions for you. It is meant for derivatives, not for packages in the Debian archive, and it leaves a symlink and keeps the original file so users can point back to it.
- [16:56] dpkg-vendor lets a package ask "am I on Debian, Ubuntu or a derivative?" at build time. The speaker prefers patches that behave conditionally over separate per-vendor patch series, which drift apart.
- [23:35] Installers: SteamOS uses a customised, preseeded Debian installer plus a Clonezilla-style disk image; HP's cloud team boots raw images built with a disk-image tool. An embedded-Debian speaker (28:15) says pretty much nobody uses the installer and images are often cross-built; they use multistrap because debootstrap can use only one archive, but multistrap cannot run pre-install scripts, so packages such as MySQL need fix-up scripts.
- [25:37] Per-machine files (SSH host keys, machine-id) must not live in a shared image. One idea: a package-control field listing "files to remove when making an image", declared rather than scripted. Another: a postinst mode that says "image, not instance" and runs the rest later.
- [32:15] Warning: do not make SSH host keys on first boot in a place with no randomness; surveys of weak keys found exactly that. Make them where entropy exists.
- [35:15] Reproducible installs: the man-page database (man-db) stores a timestamp, so two builds differ. Fix proposed: give the database file itself the right modified time instead of storing a timestamp inside it; the man-db maintainer agreed to look at it. The host name of the build machine also leaks into configs; one answer is `unshare --uts` to fake it.
- [40:00] systemd "first boot" idea: boot with an almost empty /etc and fill only what that machine needs.
- [19:13] Most derivatives stay on initramfs-tools; moving to dracut is seen as a lot of work for little gain, and live-boot or Casper still matter for live images.
- [21:24] A tool built on snapshot.debian.org downloads every derivative's source packages and diffs them against old Debian versions, which shows what each derivative changes. (Its use for us is our note.)

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Write a "per-machine files" checklist (machine-id, SSH host keys, random seed, hostname) and test it in the QEMU battery | Take | Image build, first boot | Prevents two boxes sharing keys or IDs |
| Build image in a fake-hostname namespace and diff two builds | Adapt | Reproducible image build | Catches host leaks like hostname and timestamps |
| Generate SSH and other keys after install on the box, with TPM or hardware randomness present (our note) | Adapt | First boot, LUKS and TPM | Avoids the weak-key trap the talk warns about |
| Config diversion tool for parent-package files | Watch | Our own .deb packages | We mostly ship drop-in files under .d directories instead (our note) |

## Debian packages, tools and commands named
- dpkg-vendor, dpkg diversions, config-package-dev
- debootstrap, multistrap, debhelper
- initramfs-tools, dracut, live-boot, casper
- shim, GRUB 2, DKMS, reprepro
- man-db, systemd, cloud-init, unshare (`unshare --uts`)
- debian-installer with preseed, Debian Pure Blends

## One line from the talk
"a really bad idea to generate host key on first boot"
