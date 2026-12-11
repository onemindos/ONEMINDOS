<!-- SPDX-License-Identifier: Apache-2.0 -->
# GnuPG in Debian report

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=OsKzIjlbN0s |
| Event and speaker | DebConf15 (from the archive link in the transcript header). Given by two members of the Debian GnuPG packaging team; the speakers introduce themselves only as "DKG" and Eric Dorland |
| Length | 40 min |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — useful background for our signing and key-handling choices (offline primary key, random-key encrypted swap, autopkgtest); the GnuPG-2.1 transition itself is old news for trixie |

## The answer first
A yearly report from the team that packages GnuPG for Debian. Main news: GnuPG 2.1 reached unstable and will replace the old versions as the default "gpg". For OneMind the small practical ideas are an offline master key, encrypted swap with a random key at each boot, and package-level tests with autopkgtest.

## What the talk says
- [01:03] Since the year before: packaging moved to Git, the team took over related packages (pinentry, libassuan, gpgme), and GnuPG now builds reproducibly (same input gives identical output).
- [01:59] Version 2.1 had been in experimental for months and had just landed in unstable. The goal is to get wide testing before it reaches stable.
- [02:46] Minimal server installs pulled in graphical libraries because the default pinentry (the password prompt helper) is graphical. Workaround: install the text-only pinentry. The team fixed this for the next release but missed it for Jessie; the release team is reluctant to change Jessie, and users who care are told to raise a bug's severity.
- [04:46] Why 2.1: Debian relies on GnuPG to verify software; it has a faster key store, elliptic-curve keys (stronger for less compute), background daemons that isolate secret keys, and it lets Debian stop offering broken old algorithms by default.
- [06:22] Elliptic-curve notes: the newer curves (Ed25519 and Curve25519) are easier to implement safely than the NIST ones. Public-key support must spread first; key generation stays behind an expert flag. Later [37:35], a keyring-team member in the audience said Debian infrastructure may need two to four years before it accepts such keys.
- [09:19] A hard switch, not the "alternatives" mechanism: 2.1 becomes the "gpg" command, 1.4 becomes a separate "gpg1" for people who need it. The team chose this over the "alternatives" switch because the two versions no longer share an interface or algorithms and it keeps work focused. The cutover is tried in experimental first. The installer's small packages (gpgv and others) move too; an unused crypto-disk helper package will probably be dropped.
- [14:10] Pinentry no longer insists on locking memory so passwords never reach swap. A speaker suggests encrypted swap as the real answer, with a random key each boot (no password needed), and hopes Debian will make that the default.
- [18:10] Debian may change defaults slightly for hardening (for example blocking memory dumps of the agent via ptrace) and revert if it breaks interoperability.
- [21:36] The team wants more autopkgtest (tests run on the built package, with chosen other packages installed). They also want an easier setup for smart cards and offline primary keys.
- [28:40] Backports: a backport of 2.1 was requested, but backports policy needs the package in testing first and the team will not ask for an exception; a security commitment to maintain it would also be needed [29:41].
- [30:27] Smart-card udev rules will move to the package that provides the gpg command [33:55]; the upstream scdaemon author said it now handles more card readers, so pcscd is often not needed [31:36]. A questioner also asked about an audit log of key use [24:35].
- [39:00] With 2.1, an offline primary key is simple: find its keygrip and delete that key's file from the private-keys folder, keeping a copy on a secure machine.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Use encrypted swap with a random per-boot key (or no swap on the read-only root, our note) | Take | Disk layout, LUKS2 setup | Closes the "secrets written to swap" gap without asking for a password |
| Add autopkgtest checks for our own .deb packages | Adapt | Our .deb packages, CI | The talk presents it as tests of the built package with other packages installed |
| Keep primary signing keys offline and use subkeys on the YubiKey | Adapt | Key ceremony, update signing | Matches the offline-primary-key best practice discussed |
| Do not rely on elliptic-curve keys inside Debian's own tooling for years | Not for us | Debian archive verification | Date-bound advice from 2015; trixie handles it already (our note) |

## Debian packages, tools and commands named
- gnupg, gnupg2 (2.1), gnupg1 (1.4), gpgv, gpgv-udeb, gnupg-udeb
- pinentry, pinentry-curses, libassuan, gpgme
- scdaemon, pcscd, udev rules
- autopkgtest, apt, partman-crypto, debian-installer udebs
- code-search.debian.net, reproducible builds, Debian Bug Tracker
- gpg key listing with keygrip (offline key trick; exact option UNCERTAIN, heard as "dash dash key grip")

## One line from the talk
"The usability is security argument is pretty strong."
