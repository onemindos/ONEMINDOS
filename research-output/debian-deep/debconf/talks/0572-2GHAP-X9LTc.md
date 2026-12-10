<!-- SPDX-License-Identifier: Apache-2.0 -->
# Workshop: Making your own Debian Distro

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=2GHAP-X9LTc |
| Event and speaker | MiniDebConf India 2021 (from the archive link in the transcript header; the speakers say "2021"). Two speakers, heard as Sriharsha and Yuraj, free software contributors from Hyderabad (name spellings UNCERTAIN) |
| Length | 60 min |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a beginner tour of live-build; we already build our image a stricter way, but two small ideas are worth keeping |

## The answer first

This is a first-steps workshop on live-build, Debian's tool for making a bootable "live" ISO (a system
that runs from a USB stick without installing). It gives OneMind little that is new: we build a
read-only image from a pinned snapshot with mmdebstrap, which is more controlled than what is shown.
The one thing worth doing: use a local package cache during builds, as the speakers insist, so repeated
builds do not download everything again. Their habit of hand-installing software in an interactive
shell during the build is the opposite of what we want and should not be copied.

## What the talk says

- [01:14] A Debian-based distribution is the Debian base system plus chosen packages and custom parts.
  The speakers list the pieces: kernel, package manager and repositories (online package stores),
  display server, window manager, desktop environment.
- [04:57] Examples of Debian-based systems: Ubuntu and its variants, Linux Mint Debian Edition, Kali,
  Parrot, Deepin, PureOS (shipped on Librem phones and laptops).
- [06:49] Why make your own: it serves one purpose well (developers, designers, schools, a local
  language), and a working system gathers a community around it. They mention local Indian
  distributions for students and for children.
- [09:22] Tools to build one: Linux From Scratch, live-build, "respin" tools that capture an installed
  machine into an ISO, and Linux Live Kit. They pick live-build.
- [10:24] A live system boots from removable media and does not change the disk of the machine.
- [12:32] Four parts of a live system: the compressed kernel image (vmlinuz); the initrd (initial RAM
  disk, a small temporary system that prepares the real one); the system image, stored as SquashFS (a
  compressed read-only file system) and loaded with changes kept only in memory; and the bootloader
  (the small program that starts the kernel, here GRUB).
- [16:40] Why live-build: it makes a live image, and that image can carry an installer (Calamares or
  the Debian installer) to put the system on disk. It is a Debian package, installed with apt, and
  can be scripted.
- [19:11] Three commands: "lb config" creates the configuration tree, "lb build" builds the image, "lb
  clean" removes build leftovers. A build takes from minutes to hours.
- [21:08] Build time depends mostly on processor cores and on the mirror. Pick a nearby mirror, or
  better, run a caching server on the local network and point the configuration at it, because you
  will rebuild many times while testing.
- [22:50] Customisations: GRUB fonts and background, the boot splash animation (Plymouth), extra
  packages, and "hooks" (scripts that run automatically during the build, for example to copy a
  custom GRUB image into place).
- [25:10] "Interactive" mode: the build pauses and gives a shell inside the system being built, so you
  can install or change things by hand, then continue.
- [30:37] Demo: make a directory, install live-build and xorriso (the tool that writes the ISO), run
  "lb config", then write an auto/config script setting the distribution (buster), mirror,
  architecture (amd64), archive areas (main, contrib, non-free), interactive shell, and the Debian
  installer.
- [38:07] Demo continued: a package list file names what to install (git, sudo, a desktop task such as
  GNOME or KDE). Files placed under the chroot includes directory (they use /opt) end up in the image;
  they use this for .deb files and tarballs that are not in Debian and install them by hand in the
  interactive shell.
- [44:33] "sudo lb build" with output sent to a log file; the result is a hybrid ISO (bootable from
  USB or CD). They boot an earlier 1.35 GB (UNCERTAIN unit) image in QEMU to show it works.
- [49:28] Question on user data: a live system loses all changes at shutdown unless the USB stick is
  set up with persistence (a writable area that survives reboots).

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Run a package cache on the build network and point every build at it | Take | Image build, CI runners, lab VMs | The speakers' main practical advice, and it matches the snapshot rate-limit problem from other talks. (our note) apt-cacher-ng is the Debian-native choice and works with snapshot URLs |
| Keep building with mmdebstrap from a pinned snapshot, not live-build | We already do this | Image build | (our note) live-build as shown pulls from a live mirror, so two builds on different days can differ. Our method gives the same packages every time |
| Never use an interactive shell step in an image build | Not for us | Image build, kits | (our note) The workshop installs things by hand in this shell. Hand steps cannot be repeated, reviewed or recorded in the SBOM. Every change must be a script or a package |
| Ship extra software as proper .deb packages or signed kits, not loose files dropped into /opt | We already do this | Our own .deb packages, kits | (our note) The workshop's /opt method skips signatures, licence tracking and the CVE scan |
| Consider live-build (or live-boot under our own build) only for a "try before install" or rescue USB | Watch | Signed installer image, rescue system | A live, RAM-only session is a sound model for a rescue stick. (our note) the Debian live team's tooling is what official Debian live images use |
| Brand GRUB and Plymouth through build hooks | Adapt | Boot look (Atlas design) | The talk shows hooks copying a custom GRUB image into place. (our note) Ours must be scripted and pass Secure Boot; a changed GRUB theme is fine, a changed GRUB binary needs our signing |

## Debian packages, tools and commands named

- live-build — builds Debian live images; said to be a Debian package installed with apt.
- lb config, lb build, lb clean — the three live-build commands.
- xorriso — writes ISO images; installed with apt in the demo.
- Debian installer (debian-installer) — included in the image as an option; part of Debian.
- Calamares — graphical installer; named as a possible add-on, packaging status not stated.
- GRUB — bootloader; themed in the demo.
- Plymouth — boot splash; named for customisation.
- SquashFS — compressed read-only file system used for the live system image.
- apt cache server (heard as "app cache"; probably apt-cacher or apt-cacher-ng, UNCERTAIN) — local
  package cache.
- task-gnome-desktop, task-kde-desktop — desktop meta-packages put in the package list.
- git, sudo — example packages added to the list.
- dpkg -i — used by hand in the interactive shell.
- dd, VirtualBox, QEMU — ways to write or test the ISO.
- Linux From Scratch, respin tools, Linux Live Kit — alternatives named, not Debian tools.
- live-config, live-config-systemd — packages seen in the default package list (UNCERTAIN, heard as
  "live config system ending").

## Open questions and things to verify

- The demo targets buster (Debian 10). (our note) live-build's options and directory layout have
  changed since; check the current live-manual before relying on any setting shown.
- The talk never covers signing, Secure Boot, reproducibility, updates or disk encryption. For our
  purposes those gaps are the whole job.
- Which cache server they mean is unclear in the audio (UNCERTAIN).
- The live demo build did not finish in the session ("a few bad packages"); they showed an ISO built
  earlier, so the exact configuration was not proven on screen.
- UNCERTAIN: the names of the Indian student and children's distributions mentioned, and the name of
  the desktop for the lighter option (heard as Xfce and LXDE).
- The opening calls the event the "31st Debian Conference" while the archive path says MiniDebConf
  India; treat the event name as uncertain.

## One line from the talk

"with these three simple commands you can actually build your own operating system"
