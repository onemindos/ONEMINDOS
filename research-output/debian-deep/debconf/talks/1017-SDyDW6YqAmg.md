<!-- SPDX-License-Identifier: Apache-2.0 -->
# FAI.me - Build Service for Installation and Cloud Images

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=SDyDW6YqAmg |
| Event and speaker | A Debian conference in Taipei (the host says so); speaker is Thomas Lange from Cologne, the author of FAI. The year is not spoken in the talk. |
| Length | 46 min |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a nice demo of "click a web page, get a custom image", but it is a 2018 prototype and we already have a stricter build chain |

## The answer first
FAI (Fully Automatic Installation) is Debian's old tool for unattended installs. FAI.me is a small web front end that builds a custom installer ISO or a ready disk image in about one to two minutes. It gives OneMind an idea for a future "build my own box image" page, but little we can adopt now.

## What the talk says
- [01:18] The speaker built FAI in 1999 for sysadmins (the idea came from Sun's Jumpstart installer). At [02:05] a neighbour's broken Windows PC showed him that beginners cannot edit FAI config files, so he built a web form on top.
- [05:00] The form asks everything up front: user and password, language, Debian release (stretch or buster), backports kernel, desktop, extra package names. Then the install runs with no questions.
- [09:00] The result is an ISO in about 65 seconds. The packages are inside the ISO, so install works offline. The page also gives the log, the exact config and the two commands used, so anyone can rebuild it.
- [18:00] The same service can build a raw disk image for VMs (a 5 GB disk became a 250 MB sparse file, compressed with zstd) in about 80 seconds [22:15]. He boots it in KVM and it comes up very fast.
- [26:00] Behind the page: a web server (Perl CGI) validates input, each job is a folder with config and status files, and one shell script on a separate build machine picks jobs up. Builds happen in RAM (tmpfs) [28:54]. A fresh "NFS root" (the small live system used for installing) is rebuilt each night for the release [26:59]. Old images are deleted after 1-2 days [27:13].
- [29:14] FAI "classes" are like Lego bricks: a class name picks a disk layout, a package list or a desktop. Disk config looks like an fstab file [31:02]; package lists are plain text [31:52]. XML was avoided on purpose [30:57].
- [37:20] Questions: the speaker admits the "cloud" label was partly marketing; the images are not ready-to-go for cloud providers (no cloud-init data sources, no hot-plug setup yet).
- [39:34] A questioner (who says this is common for Microsoft/Azure customers) asked about repeatable package repositories so customers can test updates before rollout. The speaker says the ISO carries the packages plus one extra repository line for later upgrades; how upgrades run (unattended-upgrades, cron) is left to the user [41:04].
- [41:40] The web form cannot add config files; for that he says to run your own FAI server.
- [46:28] Compared with Yocto/BitBake-style tools, FAI starts from ready Debian packages and does not rebuild everything. Cross-architecture builds work [47:49].
- [43:44] The FAI packages are GPL 2 plus, but the web site and its back-end scripts were not yet open source.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Idea of a web form that builds a signed installer for one box | Watch | Installer image, Market | Could inspire a later "make my box image" page; ours must stay signed and pinned |
| Publish the exact config and commands next to each image | Adapt | Reproducible image build, SBOM | Lets anyone rebuild and compare; fits our reproducible-build goal |
| Use FAI itself for image building | Not for us | Image build | We use mmdebstrap-style pinned snapshots; FAI adds a second system for no gain (our note) |
| Build in tmpfs and delete old artefacts | Take | CI runners | Cheap speed-up for CI image builds (our note) |

## Debian packages, tools and commands named
- fai, fai-mirror (partial package mirror), fai-cd (ISO from a FAI server), fcopy, debootstrap, apt-get, cloud-init, unattended-upgrades, parted, mkfs.ext4, LVM, KVM, PXE boot, zstd, GRML (live CD that uses FAI), Yocto/BitBake (compared).

## One line from the talk
"Boot the media, go get a coffee, come back and the computer is ready."
