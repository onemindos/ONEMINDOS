<!-- SPDX-License-Identifier: Apache-2.0 -->
# Debian CD workshop

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=rKLifY2EsJI |
| Event and speaker | DebConf18, 3 August 2018 (from the archive link in the transcript header). The speaker is the person who runs Debian's image builds; he does not say his name in the recording. |
| Length | 64 minutes |
| Area | inst |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — a frank tour of how Debian builds, checks, signs and publishes its install images; good lessons for our release day, not new tools |

## The answer first

This is a live, unprepared walk through the scripts that make Debian's official install images (netinst, DVD, Blu-ray, live). It is honest about the mess: one person, shell scripts grown over 15 years, a lot of manual typing on release day, and only one person able to do a full release.

For OneMind the value is the warnings, not the code. The single most useful thing to do: write our own release-day runbook as a script with no hand-typed steps, and make sure at least two people (or one person plus a recorded walk-through) can sign and publish a release. Debian's image maintainer says the manual merging of image sets on release day is where mistakes happen, and that he does a lot of typing there.

## What the talk says

- [00:00] Images are built on a big dedicated build machine (heard as "Kazulana", the Debian host casulana). The scripts were written about 15 years ago and have grown bit by bit ever since. A readme on the machine documents the release-day steps.
- [01:46] There is one central set of Git checkouts, with a build folder per Debian release. Each build type has a config file named conf.sh.something; the suffix picks the build (for example an installer alpha or beta).
- [02:34] A cron job runs every five minutes. It checks whether the local mirror of the archive has changed; if so it starts a build. Weekly builds happen on the first archive change each Monday. Logs are copied to a public web host afterwards.
- [04:21] The daily job loops over architectures and calls the debian-cd build with settings. A netinst (small network installer image) leaves out release notes and the manual, turns off Recommends and Suggests, and includes only the installer plus kernel "task" (a named list of packages).
- [07:30] Settings choose output: real ISO files, jigdo files, or both. Jigdo is a small recipe file that lets a user rebuild the exact ISO from ordinary mirror packages.
- [09:24] Builds for one architecture run in parallel in the background (about eight daily variants for amd64/i386). Running them together is much faster because the input files are already in memory. A helper waits for all of them, checks errors, then collects outputs and makes checksum files.
- [13:02] Results are copied to the publishing machine (Pettersson, in Sweden) without the ISOs: only jigdo files go across, and the far side rebuilds the ISOs from its own mirror. That moves under 1% of the data. The daily run takes about 20 minutes for about 11 architectures.
- [16:24] A "release build" uses a release-specific config and is NOT auto-signed with the testing key. Images go to a holding folder, get tested by hand, then are signed with the official Debian CD release key.
- [17:35] Production builds run debian-cd straight from Git, not from the Debian package, because testing changes all the time. Stable-release branches only get well-reviewed fixes.
- [18:35] The weekly build makes DVD sets (the first DVD capped at 4 GB so it fits a USB stick), full source ISOs, Blu-ray jigdos, a firmware DVD, one XFCE CD, all netinsts, and Debian Edu variants. Package order on later discs comes from popularity-contest data (popcon: anonymous install counts).
- [22:10] A maximum package size setting exists because one 1.5 GB game data package once made the build loop for a day and a half, trying image number 2345.
- [28:43] Separate firmware tarballs exist, but he wants to drop them: users can't make them work. At the end the build updates trace files (the transcript garbles what this triggers; probably it tells mirrors new data is ready, UNCERTAIN).
- [30:36] When the build borrows files from binary packages (syslinux, GRUB) to make media bootable, it now records which binary and source packages they came from and keeps copies, so sources are never lost. Earlier, debian-cd carried its own syslinux binaries and lost track of their source.
- [32:12] Jigdo images need old packages to stay available, so snapshots are kept. He says the problem is smaller now that snapshot.debian.org exists; backup snapshot copies sit on the UK Debian mirror and on the publishing machine.
- [37:16] Inside debian-cd: build.sh plus a shell config; tasks (named package lists) are expanded with the C preprocessor (cpp) so they can include each other; the installer-plus-kernel task always goes first; a dependency sorter pulls in and orders dependencies; a popcon list ships inside the source so builds work offline.
- [42:20] Per-architecture boot scripts hold all the knowledge of making one image boot amd64 and i386, BIOS and UEFI, from CD and USB. They build a roughly 1,000-character xorriso command line (heard as "Kaiser FS" and "Zoizo"; earlier mkisofs). They also add GRUB and an EFI FAT partition.
- [46:10] To save disk and I/O, disc trees are built from hard links into the mirror. A Perl script fills each disc, estimates size, checks with the real tool near the limit, and backs off one package when it goes over. Order is never changed so every disc stays installable.
- [50:29] Release day: run the weekly build, test by hand, then pull checksum files to his own machine to sign (the key is never on a public machine). He wanted automated image testing for years but never had time.
- [51:51] Point releases also get "update" images holding only what changed since .0, made from a stored list of every file per release and a diff. Merging these by hand is error-prone.
- [58:36] Only he can do a full release build and sign; one other person holds a copy of the key but would not know how to use it. The CD release key is less trusted than the archive key and nothing checks it at boot.
- [57:41] He keeps three copies of the snapshot archive (UK mirror, the publishing machine, his own home mirror) for redundancy, because disks fail and software bugs lose files.
- [56:28] The release-day readme starts by disabling the automatic daily and weekly builds, so the machine does not start a normal build mid-release.
- [33:34] Live and cloud-style images are built in VMs by a separate script; he plans to move to disposable VMs rather than long-running ones.
- [62:03] Q&A: the monolithic script must be split into jobs a scheduler can run (for cloud builds triggered by Git). He prefers each architecture's set to publish as one block so checksums stay together.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Write release day as one script with no hand-typed merge or rename steps, plus a written runbook | Take | Release process, signed installer image | The talk says manual merging of image sets is where mistakes happen. (our note) Our release-image script already refuses to finish when UKI signatures fail to verify. |
| Keep build output in a holding area; only sign after automated QEMU boot tests pass | Adapt | CI, T1-T5 boot batteries, release signing | Debian relies on manual QA and admits it never automated it. We can gate signing on our boot batteries. |
| Record where every borrowed boot binary came from (GRUB, shim, firmware) and keep its source | Take | SBOM per image, licence tracking | Debian lost track of syslinux sources once. Our SBOM should list source package and version for each boot file. |
| Keep a pinned package snapshot so old images can be rebuilt | Take — we already do this | Image build (pinned snapshot.debian.org) | Talk calls snapshot.debian.org the primary snapshot and keeps extra copies for safety. (our note) We already pin a snapshot timestamp in our versions lock file; consider a second copy of the packages we use. |
| Avoid a bus factor of one for the signing key: two holders and a practised, recorded ceremony | Take | YubiKey key ceremony, recovery kit | Debian's CD key had one active holder; the second key holder would not know how to use it. |
| Don't ship separate firmware add-on bundles that users must combine themselves | Take | Installer, non-free firmware | Debian's own maintainer says users can't make the separate firmware tarballs work. Put firmware in the image. |
| Use xorriso for any hybrid ISO (BIOS+UEFI, CD+USB) rather than hand-made tooling | Watch | Installer image, if we ship an ISO | (our note) We ship raw disk images today; only matters if we add an ISO. |
| Jigdo, popcon-sorted multi-disc sets, update DVDs | Not for us | — | Built for huge offline disc sets; our images are single, small and signed. |

## Debian packages, tools and commands named

- debian-cd — Debian's install-image build scripts — in the Debian archive, but production runs from Git (talk says so).
- jigdo — recipe files to rebuild an ISO from mirror packages — used by Debian (package jigdo-file is our note).
- xorriso — tool that writes ISO images — heard as "Zoizo"; replaced mkisofs (heard as "MacKaiser FS"). UNCERTAIN spelling in transcript.
- syslinux / isolinux — legacy BIOS bootloader for CDs and USB — boot files taken from Debian packages.
- GRUB — bootloader used for EFI booting on images — from Debian packages.
- win32-loader — Windows launcher for the installer — added to x86 images (heard as "Win32 loader bits").
- popularity-contest (popcon) — anonymous install counts used to order packages on discs.
- cpp — C preprocessor, used to expand task lists.
- apt-cdrom — lets apt use a set of discs, including update discs (heard as "AppCD"; UNCERTAIN).
- snapshot.debian.org — archive of every past package version — primary snapshot for jigdo.
- Debian Installer (d-i) — the installer the images carry.
- Debian Edu — a Debian blend; netinst variants were added the week before the talk.

## Open questions and things to verify

- The talk is from 2018. Debian has since folded non-free firmware into official images (our note: since Debian 12), so the firmware-tarball complaint is likely solved.
- Whether the monolithic cron script was later split into scheduler jobs, as promised in Q&A, is not covered.
- Machine names (casulana, pettersson) and tool names are speech-to-text guesses; "Kaiser FS" is very likely mkisofs/xorriso. UNCERTAIN.
- Whether Debian ever added automated QA before signing images is not stated; worth checking (our note: openQA is used by some Debian teams).
- Speaker identity is not stated in the recording.

## One line from the talk

"We have currently bus factor one."
