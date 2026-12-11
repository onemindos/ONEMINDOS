<!-- SPDX-License-Identifier: Apache-2.0 -->
# FAI.me - A Build Service for Installation and Cloud Images

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=WVZbwIonQ4w |
| Event and speaker | DebConf18 in Taipei, Taiwan, 2 August 2018 (the host names Taipei; the date is in the archive link). Speaker: Thomas Lange, sysadmin at the University of Cologne, Debian developer and creator of FAI. |
| Length | 49 minutes |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — a good model for "ask everything first, then install with no questions"; FAI itself is an alternative to our build, not a reason to switch |

## The answer first

FAI (Fully Automatic Installation) is a Debian tool that installs machines from plain-text configuration with no questions asked. FAI.me is a web page on top of it: you click a few choices, and about a minute later you download a custom install ISO or a ready disk image.

For OneMind the lesson is about the owner's first experience. Ask every question once, at the start, then let the install run unattended to a finished box. And always hand back the exact configuration and the commands used, so any image can be rebuilt. (our note) Our own onboarding still has many screens; this talk is a clean reference for collapsing them.

## What the talk says

- [00:53] The speaker built FAI in 1999 to install a cluster, borrowing ideas from Sun's Jumpstart, because Debian had no preseeding (pre-answered installer questions) at the time.
- [02:05] Motivation for FAI.me: a neighbour's broken Windows PC. FAI targets advanced sysadmins, and he found the Debian installer not easy for beginners either.
- [02:59] Idea: an installer that covers 90-95% of beginners, ignores special cases, asks all questions at the very beginning, builds a custom image, and then installs fully unattended. Advanced users keep their own tools.
- [05:29] Demo of the web form: username and password (generated and shown if left empty), language (Chinese, Hindi, Japanese added during the conference with about five lines of config), release (stretch or buster, optional backports kernel), desktop, package collections, extra package names, optional email.
- [07:13] Fixed sensible defaults: a 105-key PC keyboard, clock set to UTC for everyone, keyboard layout following the chosen language (for example German desktop gets a German keyboard).
- [08:08] The job is queued; the page refreshes itself. The ISO was ready in 65 seconds. Downloads include the ISO, the build log, the full FAI configuration, and the two commands used, so anyone can rebuild the same image.
- [10:07] The ISO boots in a VM and installs without input: partitioning and ext4 formatting, then packages from a partial mirror carried on the ISO itself, so it could install offline. Customisation shell scripts run at the end (add user, set password, message of the day). The install took 215 seconds; normally it would reboot on its own.
- [11:42] An "advanced" toggle adds a root password (or sudo if left empty), an SSH public key (pasted or fetched from a GitHub account), and four disk layouts: one partition, LVM, separate /home, or /home on LVM.
- [17:31] Same service for VM and "cloud" disk images: choose disk size and format, hostname, passwords. The 5 GB image is a 250 MB zstd-compressed sparse file, built in 80 seconds and booting straight to a login.
- [19:21] Ideas: a dynamic form (done at a MiniDebConf), other architectures (FAI cross-builds), other distributions (Ubuntu, CentOS), using the Debian cloud team's FAI configs for real cloud images, and a generic boot image that asks for a job ID and downloads its configuration.
- [25:29] Behind the scenes: a Perl CGI web page validates input and writes a job folder (config, metadata, status). A separate build VM, sharing folders over NFS, runs one large shell script that picks up jobs, builds, writes logs, emails the user, and deletes images after one to two days. A fresh buster base system is rebuilt nightly. All builds run in RAM (tmpfs) for speed.
- [29:14] FAI's pieces: an NFS root (the live system used while installing), the configuration space (plain text files), and access to a Debian mirror. "Classes" are named building blocks, for example one for /home on LVM or one for the GNOME desktop.
- [30:43] The disk layout file looks like an fstab on purpose (never XML) and supports software RAID and encrypted setups ("crypt"; the cryptsetup name is our note). Package lists are simple text files; a no-Recommends option exists.
- [34:04] Q&A: Btrfs subvolume support is incomplete and under discussion. A questioner points out that SSH keys and passwords on real cloud images belong to cloud-init, and that hot-plug settings and cloud agents are missing; the speaker agrees the "cloud" label is partly marketing.
- [38:50] An added third-party repository goes on the ISO and stays in the installed system's sources list; how updates are applied (for example unattended-upgrades) is left to the user. Config files cannot be added through the web form; for that run your own FAI server and use fcopy, which picks templates by class.
- [43:23] FAI is GPL-2-or-later and in Debian; the FAI.me web site and back-end script were not yet open source.
- [33:33] Grml (a sysadmin live CD) builds its daily ISOs with FAI.
- [39:00] A questioner (describing Azure customers) wants control over which package versions reach machines, tested before release, instead of blind unattended updates. The speaker only offers the extra repository entry left in sources.list; update policy is the user's job.
- [46:08] FAI differs from Yocto or BitBake: it starts from ready Debian packages instead of compiling everything, installing into a loopback disk image, and works across architectures (confirmed from the room for ARM).

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Collect every setup answer in one short form at the start, then finish unattended | Adapt | Installer and first-run onboarding | The talk's core idea; matches our onboarding redesign goal of fewer screens and blockers. |
| Use sensible defaults (keyboard from language, UTC clock, generated password shown on screen) | Take | Onboarding | Removes questions beginners cannot answer. |
| Ship the exact build config and commands with every image so it can be rebuilt | Take — partly already | Image build, SBOM, release notes | (our note) We pin a snapshot and lock versions; adding "rebuild me" commands next to each release image makes it checkable by others. |
| Model hub, worker and leaf as composable build "classes" | Adapt | Image assembly | FAI's classes are a proven way to combine role, board and desktop options without copying config. |
| Keep build workspaces in RAM (tmpfs) on the build host | Watch | CI self-hosted runners | Big speed win for image builds if runners have the memory. |
| Leave SSH keys, hostnames and passwords to first boot (cloud-init style), not baked into images | Take | Cloud images, signed installer image | A questioner's point in Q&A (cloud-init handles these on real cloud images); (our note) baked secrets do not belong in shared images. |
| Switch our image build to FAI | Not for us (for now) | Image build | (our note) We already have a pinned, reproducible mmdebstrap-style build with RAUC A/B; FAI is a heavier, install-time tool. Worth knowing as the Debian cloud team's choice. |

## Debian packages, tools and commands named

- fai (fai-server, fai-client and related) — Fully Automatic Installation — talk says the FAI packages are in Debian (GPL-2+).
- fai-mirror — builds the partial package mirror for the ISO (heard as "FI mirror").
- fcopy — FAI command that copies config file templates chosen by class.
- fai-kvm — wrapper to boot a test VM from CD or disk (heard as "5kvm"; UNCERTAIN name).
- debootstrap — base system install into a disk image (heard as "d-bootstrap").
- parted, mkfs.ext4, LVM, software RAID, cryptsetup — disk setup steps FAI runs.
- zstd — fast compression used for disk images.
- cloud-init — first-boot configuration for cloud images (raised in Q&A).
- unattended-upgrades — automatic updates (raised in Q&A).
- Grml — sysadmin live system built with FAI.
- Debian Installer and preseeding — compared to FAI.me.
- Yocto / BitBake — embedded build systems compared in Q&A (not Debian tools).

## Open questions and things to verify

- Whether the FAI.me web front end and back end were later open-sourced (not yet at the time of the talk).
- (our note) Debian's official cloud images are built with FAI by the cloud team; check the current state before comparing with our build.
- The Btrfs subvolume support gap may have been fixed since 2018.
- The URL FAI.me ran under was "not yet" the fai.me domain at the time; the current address is not stated.
- Tool names heard as "FI mirror" and "5kvm" are speech-to-text guesses. UNCERTAIN.

## One line from the talk

"Boot the media, go get a coffee, come back and the computer is ready."
