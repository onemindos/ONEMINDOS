<!-- SPDX-License-Identifier: Apache-2.0 -->
# FreedomBox, Libre Personal Server

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=aOfH4SbF9Ls |
| Event and speaker | James Valleroy (heard as "Valeroy"), on FreedomBox since 2013 and a Debian maintainer "since May of this year". The first stable release is in Debian Stretch "this year". The recording sits in the DebConf17 archive. |
| Length | 37 minutes |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — FreedomBox is the closest Debian-native cousin of our home box and the backup and field-use points matter, but the main problem it raises (conffile prompts on in-place package upgrades) matters less for our read-only A/B images; the talk is 2017 status (our note) |

## The answer first

FreedomBox is a home server built only from Debian packages, with a web interface (Plinth) for non-technical owners and "zero administration" as the goal. The talk is a status report plus a list of hard problems.

Most useful thing for OneMind: the conffile problem. If we edit a config file that a Debian package owns, unattended upgrades stop to ask which version to keep. The talk suggests generating config in the package's install script, using ucf, or using debconf; (our note) for us, preseeded debconf answers and drop-in folders at image build time.

## What the talk says

- [00:55] FreedomBox is a Debian Pure Blend: every piece is packaged in Debian. Aim: replace third-party cloud services with a server at home, with zero administration.
- [02:02] First stable release is in Debian Stretch. Live images exist for many ARM single-board computers, x86 and virtual machines; any Debian system can become a FreedomBox by installing a package and running a setup script.
- [03:00] Apps include Gobby server, ikiwiki, ejabberd (XMPP chat), Repro (SIP), Mumble, Radicale (calendar/contacts), Let's Encrypt, Privoxy, OpenVPN, Tor, Quassel, BitTorrent. Coming: Syncthing, Matrix Synapse, Tahoe-LAFS, Diaspora, single sign-on.
- [06:15] Hardware: Olimex OLinuXino, Cubietruck, Cubieboard, BeagleBone Black, pcDuino, Raspberry Pi (model number unclear, "2" UNCERTAIN; a Pi 3 image was in progress at [25:38]), x86. He says the images currently use non-free firmware, with a free replacement being developed but not ready.
- [07:07] Demo of Plinth: installed apps, per-app status and settings, a front end to NetworkManager, Let's Encrypt setup.
- [08:58] Core packages: freedombox-setup (depends on everything, enables Apache modules, first-boot scripts that set up network and make SSH/SSL keys); Plinth (Python/Django, one module per app that installs with apt and configures via debconf or Augeas); Freedom Maker (image builder using vmdebootstrap, plus board steps like placing U-Boot).
- [10:35] Other Debian pieces: Augeas (config editing), Avahi (`.local` names), Certbot, etckeeper (puts /etc in Git), ez-ipupdate (dynamic DNS), firewalld, NetworkManager, NTP, Snapper (Btrfs snapshots and rollback), OpenLDAP (users), PageKite, unattended-upgrades.
- [12:16] Ask to packagers: package more web apps, ship systemd units, use dbconfig-common for database setup, add web server snippets, help reproducible builds, add systemd hardening and AppArmor profiles.
- [16:11] Main problem: if FreedomBox edits a conffile (a config file owned by dpkg), the next upgrade asks keep-or-replace. That breaks unattended upgrades and confuses non-technical users. Workarounds: generate config in the postinst script, use ucf for three-way merges, use debconf. Really the package maintainer must handle config upgrades.
- [18:05] Backup and restore: need both full-system backup and per-app data backup (to move to new hardware). He wishes Debian had a standard way to ask a package to back up or restore its data.
- [18:41] Other issues: making blends discoverable after install, building live images on Debian infrastructure, and moving Plinth off GitHub.
- [21:22] Q&A: no special RAID support; mixing other Debian packages works only if you know what you are doing (for example a second web server may conflict).
- [24:53] Q&A: someone asks why not systemd-networkd/timesyncd instead of NetworkManager and NTP. The speaker says he has not found these services big compared with the apps.
- [27:21] A former NTP maintainer in the audience answers: boxes are also used in the field, as network clients with VPNs, so a more general network tool is needed, and FreedomBox predates those systemd parts. The speaker adds village Wi-Fi setups in India [29:32].
- [32:13] Q&A: ownCloud left Debian, so FreedomBox dropped it; Syncthing replaces file sync. An audience member [34:26] says the cause was ownCloud upstream refusing to give security patches for old versions, and warns that when packages leave Debian, blends lose features.
- [33:59] Hardware: the original Raspberry Pi image was not being built because of a build problem, and he notes that board does not use Debian's packaged kernel.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Never edit dpkg-owned conffiles; put our settings in `.d/` drop-ins, systemd drop-ins, or preseeded debconf answers at image build | Take | Image build, read-only root | Avoids upgrade prompts; with A/B images this also keeps the image reproducible (our note) |
| Add a CI check that fails if any conffile in the built image differs from its package (dpkg's conffile checksums) | Adapt | CI, image build | Catches hidden edits early (our note) |
| Define a per-app backup/restore hook in our Market app contract, wired to restic | Adapt | Market, k3s apps, restic backups | The talk's unsolved gap; we control the app format so we can require it |
| Ship systemd hardening options and AppArmor profiles for our services | Take | Go daemon, capability gateway | Talk names both as wanted; AppArmor is Debian's default LSM today (our note) |
| Keep NetworkManager-class networking for field and leaf boxes rather than a fixed static setup | Watch | Networking, leaf role | Talk's field-use argument matches our field box |
| Track packages our features rely on for removal from Debian | Watch | Package choice, licence/CVE gate | ownCloud left Debian and FreedomBox lost the feature |
| Look at FreedomBox's current image builder and app modules before writing our own setup UI | Watch | Installer, first boot | Follow-proven-competitors rule; tools have changed since this talk (our note) |

## Debian packages, tools and commands named

- freedombox-setup, plinth — FreedomBox core and web interface — talk says in Debian Stretch.
- freedom-maker — image builder — FreedomBox tool.
- vmdebootstrap — disk image builder used by freedom-maker — Debian tool.
- augeas, avahi-daemon, certbot, etckeeper, ez-ipupdate, firewalld, network-manager, ntp, snapper, openldap (slapd), pagekite, unattended-upgrades, tor — named as used.
- debconf, ucf, dbconfig-common — config and database setup helpers — in Debian.
- infinoted (Gobby), ikiwiki, ejabberd, repro, mumble-server, radicale, privoxy, openvpn, quassel, syncthing, matrix-synapse, tahoe-lafs, diaspora — apps named.
- systemd-networkd, systemd-timesyncd, systemd-resolved — raised by an audience member.
- Weblate — translation service used for Plinth.
- AppArmor — security profiles, then being discussed as a Debian default.

## Open questions and things to verify

- Package names for apps are as I understood them; "Infantotead" is likely infinoted, "Charlie" likely Shaarli (UNCERTAIN).
- Which systemd hardening options he means is not stated.
- vmdebootstrap has since been retired in Debian (our note); check what FreedomBox builds images with today.
- Whether Debian has since gained any standard per-package backup hook (our note: not that I know of; verify).
- The last minute of the transcript is repeated filler from the speech-to-text tool, not talk content.

## One line from the talk

"This makes unattended upgrades impossible because it doesn't know which version to keep."
