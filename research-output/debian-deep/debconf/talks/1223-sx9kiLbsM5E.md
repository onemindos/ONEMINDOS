<!-- SPDX-License-Identifier: Apache-2.0 -->
# FAI -- the universal deployment tool

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=sx9kiLbsM5E |
| Event and speaker | Thomas Lange (he introduces himself; long-time university sysadmin and FAI author). The archive link in the transcript header points to DebConf15 (2015). |
| Length | 19 minutes |
| Area | inst |
| Transcript source | local speech-to-text (errors in names and terms are possible; "PHY", "Phi" and "Perl" in the captions all mean FAI) |
| Worth for OneMind | 2 — a clear tour of the classic "install from a plan" tool; we build signed images instead, so it is background, plus one or two ideas for a lab installer |

## The answer first

FAI (Fully Automatic Installation) turns a blank computer into a working Debian machine with no one at the keyboard, from one central plan. It does this by installing packages on each machine, not by copying a finished image. OneMind went the other way on purpose: one reproducible, signed, read-only image with A/B updates, so FAI is not our installer.

The single most useful thing: borrow FAI's "class" idea (a machine gets tags like hub, arm64 or GPU, and each tag pulls in its own files) as a model for how our image build and first-boot setup pick per-role and per-hardware settings, and keep FAI in mind as a quick way to rebuild lab VMs on the Dell R530.

## What the talk says

- [00:00] The speaker has done automatic installs since the Sun "Jumpstart" days. In 1999 he had to install a cluster, nothing automatic existed in Debian (not even preseeding, he thinks), so he started FAI.
- [00:48] Goal: from an empty disk to a machine a user can log into. It covers partitioning, file systems, putting packages on, and configuring them, and also later upgrades and adding packages, all driven from a central server.
- [02:09] FAI does not use a "golden image" (a master copy cloned to every machine). A script drives the install, and a "class" system decides what each machine gets. Hooks (extra scripts at set points) let you extend any step. Network or USB installs both work.
- [02:52] The log files FAI leaves behind document exactly how a machine was built, so you can repeat it months later. His motto: FAI cannot plan your install, but it will carry out your plan.
- [03:31] Layout: the install server holds an NFS root (a shared file system the client boots into as a "diskless" machine, so the local disk is free to wipe), a "config space" (one directory with the settings for all clients), and access to a package mirror.
- [04:20] Install flow: network boot with DHCP and TFTP, define classes and shell variables, partition, make file systems, install packages (the kernel is just another Debian package), run customisation scripts (shell, or existing CFEngine, Puppet or Chef), then reboot.
- [05:14] Classes: a host usually has many, in a set order, so later ones override earlier ones (his "desktop" means Xfce, a "GNOME" class can override that). Files in each subdirectory are named after the class they serve, so adding a class is just dropping in a file.
- [06:57] Classes are defined by scripts: whatever a script prints becomes a class. Examples: the CPU architecture from dpkg, or a graphics card spotted with lspci, which then pulls in a matching Xorg config file.
- [08:03] Partitioning uses a short fstab-like file with flexible sizes that FAI fits to the actual disk. It supports software RAID, LVM and, recently, Btrfs. He contrasts this with preseed partitioning recipes, which he calls horrible and which can run to a hundred-plus lines.
- [09:51] Package lists live in "package_config" files per class, with simple logic for packages only some classes get. In scripts, the fcopy command copies the right file variant for the highest-priority class, and a small editing command that "appends a line if it is not already there" (named ainsl in FAI; the name is our note, not said in the talk) edits config files safely.
- [11:20] Speed: a full unattended install in about seven minutes; NFS is not a bottleneck, he says.
- [11:42] Beyond Debian, FAI can install Ubuntu, CentOS, Scientific Linux and openSUSE. Boot and partitioning do not change; only repository access, package names and customisation scripts do.
- [12:39] The same tool can target bare metal, virtual machines, chroots (a directory holding a whole system), live CDs, or even golden images. He mentions a possible future tool for cloud images. Users include Debian LAN and the city of Munich (LiMux).
- [14:28] Coming in FAI 4.4 (expected in a month or two): a rewritten FAI guide, support for installing from images (he is not a fan but it works), a switch from initramfs-tools to dracut (heard as "DreyCard", UNCERTAIN) for the install environment, and more Btrfs options. A monitor GUI shows each machine's install step in colour.
- [17:48] The demo CD carries all packages, so it installs with no internet. A sysadmin can prepare it and hand it to someone with no admin knowledge, a pattern close to our own offline installer.
- [15:50] Demo: two commands make an offline installation CD; in a KVM virtual machine an Xfce desktop is installed in 79 seconds, with all packages on the CD. Q&A: asked about Ansible, he is not sure anyone uses it with FAI.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep our image-based install (one signed, read-only image) instead of package-by-package installs like FAI | Not for us | Image build, installer | A/B updates, Secure Boot and SBOM need one known image per release; FAI builds each machine fresh, which can drift. We already do this (Containerfile plus pinned base in the rootfs build). |
| Adapt FAI's "class" idea: a small, ordered set of tags per box (role, arch, board, GPU) that select files and settings | Adapt | Image build profiles, first-boot setup | Clean way to handle hub/worker/leaf times x86/arm64/Jetson without copy-paste (our note) |
| Use FAI (fai-server, fai-quickstart) to rebuild throwaway lab VMs or test clients on the Dell R530 | Watch | Hardware lab | Debian-native and fast for lab machines that are not OneMind boxes; only if lab rebuilds become a chore (our note) |
| Treat install logs as the record of how a box was built | Take | Installer, recovery kit | Same idea as FAI's logs-as-documentation; ship the installer log and image ID with the recovery kit (our note) |
| Note the simple disk-layout file idea when we write the installer's partition plan | Watch | Installer, LUKS2 layout | Short, readable partition specs beat long preseed recipes; our layout is fixed, so low priority |
| Prefer dracut-style tooling only if our initramfs needs grow | Watch | Boot, TPM unlock | FAI moved its install environment to dracut; Debian 13 offers both initramfs-tools and dracut (our note, check which we use before changing) |

## Debian packages, tools and commands named

- FAI (packages fai-server, fai-client, fai-quickstart; package names are our note, not said in the talk) — automatic installer framework — the talk says it began as a Debian installer project.
- preseed / debian-installer preseeding — answer file for the standard installer — Debian.
- dpkg (print architecture) — Debian package tool, used to define a class — Debian.
- lspci (pciutils) — lists hardware, used for detection — in Debian (talk does not say).
- fcopy — FAI command that copies the class-matching file — part of FAI.
- ainsl — FAI's "append if no such line" editor — part of FAI.
- initramfs-tools and dracut — tools that build the early boot environment — talk does not say whether in Debian.
- NFS, DHCP, TFTP — network boot and shared root — generic.
- Btrfs, software RAID, LVM — storage options FAI supports — generic.
- CFEngine, Puppet, Chef, Ansible — config management tools — not stated whether in Debian.
- KVM — virtual machine used in the demo — generic.
- Debian LAN — project using FAI — Debian-related.

## Open questions and things to verify

- The talk is from 2015 (per the archive link). FAI 4.4 is long past; current FAI is a much later major version (our note: the gap report lists fai-quickstart 6.x). Check today's features, especially its image-building mode (fai-diskimage) and UEFI/Secure Boot support, before using it in the lab.
- He says preseeding may not have existed in 1999; he hedges this himself.
- "Debian LAN" and "LiMux" are reconstructed from the captions; likely right but UNCERTAIN.
- The planned "cloud image" tool is only an idea in the talk; not verified whether it became fai-diskimage (our note, UNCERTAIN).
- Whether our build should switch from initramfs-tools to dracut is a separate question the talk does not answer.

## One line from the talk

"If you plan your installation, then FAI will install your plan."
