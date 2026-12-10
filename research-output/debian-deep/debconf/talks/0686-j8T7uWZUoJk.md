<!-- SPDX-License-Identifier: Apache-2.0 -->
# FreedomBox: The Home Server Appliance

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=j8T7uWZUoJk |
| Event and speaker | The speakers do not name the event; the archive address in the transcript header points to DebConf20. Speakers: James Valleroy (heard as "Valaroy"), release manager of FreedomBox, and Sunil Mohan Adapa (heard as "Nadapa"), core contributor since 2013, employed at ThoughtWorks. |
| Length | 45 minutes |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 4 — the closest Debian-native project to our own box: same goal, same base, opposite choice on apps (Debian packages, not containers), and a frank list of what still does not work |

## The answer first

FreedomBox is a home server for non-experts, built entirely from Debian packages and sold as a ready-made hardware kit. This talk is its yearly status report, including an honest scorecard of gaps.

The most useful thing for OneMind: their unattended-maintenance recipe. Automatic upgrades, automatic restart of services after a security fix, a scheduled reboot after a kernel update, and no questions ever put to the user. All of it uses stock Debian tools. Second: their one generic UEFI image for many arm boards, instead of one image per board.

## What the talk says

- [01:20] FreedomBox is a server in your home that keeps your data there. It targets people without technical skills: one click installs an app, and it should need little upkeep. All of its software is in Debian; no outside repository is used.
- [02:45] The biggest change of the year was a hardware kit made with Olimex, an open-hardware maker in Bulgaria: a small board, metal case, SD card with the system, battery and power supply. The aim is setup as easy as a Wi-Fi router. User participation rose clearly after the launch, and a SATA disk add-on followed.
- [04:40] More boards were added, and images are now built with backports (newer package versions for a stable Debian release) switched on, so new FreedomBox versions reach users.
- [05:30] New approach for arm boards: one generic UEFI image. UEFI is the standard start-up interface PCs use. The board's firmware (for example U-Boot) is kept separate from the operating system image. Any board the Debian kernel supports then works with the same image. They tested it on four boards including the Raspberry Pi 4. Before, they built one image per board, which did not scale. The speaker believes openSUSE used the approach first.
- [07:30] New uses: file storage on the network, backups of home devices, media streaming to televisions, and a TURN/STUN server (coturn, heard as "Corton") so chat servers can carry audio and video calls.
- [09:00] Security work: systemd sandboxing per service (limits on what a service may do, such as a private temporary folder), switched on for only a few services so far; a strict content security policy and browser-side sandboxing for the web interface.
- [10:00] needrestart checks after each upgrade whether a running service still uses old files and restarts it. After a kernel upgrade a system restart is scheduled. Other update fixes: a manual update button, a refreshed package list before upgrading, a fix for the interface interrupting its own upgrade, and an apt option that lets it recover from certain errors by itself.
- [11:00] New apps: WireGuard VPN (needs a newer NetworkManager, so only in the next release), GitWeb, and a "performance" app that shows system metrics in Cockpit. Two of these came from community members, not the roadmap.
- [12:10] Interface refresh: app logos, action buttons in place of tabs, toggle switches, and a spinner so the user sees something is happening. They say users expect a phone-like feel.
- [13:10] Releases about every two weeks. A systemd container replaces the virtual machine for development and testing. The main package is being renamed from plinth to freedombox. A Discourse forum brought far more user feedback than the mailing list and chat channel ever did.
- [16:20] Numbers for the year: 66 code contributors, 13 of them regular; 50 translators.
- [17:10] Scorecard: about 25 apps. Missing and often requested: Nextcloud, federated social networking, an email server, Jitsi and BigBlueButton. "Reachability" (making a home server reachable from outside without a fixed or public address) has only partial answers such as dynamic DNS; the user experience there needs to guide and automate more.
- [22:25] They do not think running the Debian installer and then installing a package is easy enough for users. So they publish ready-made images for more than 20 small boards that go straight onto an SD card.
- [23:15] Core plumbing they count as done: unattended-upgrades, a (self-described hacky) method so changed configuration files never stop an upgrade with a question, needrestart, an automatic firewall, automatic Let's Encrypt certificates, app-data backups, and automatic disk snapshots with Btrfs and snapper. Advanced administration is handed to Cockpit, now a required dependency. Missing: scheduled backups to a remote place, stronger sandboxing, and acting as a login provider for other apps.
- [26:45] Plans: automatic upgrade to the next Debian stable release, declarative apps (an app describes what it needs instead of code), and functional tests in CI that start the system in a container and drive a web browser against it.
- [29:45] Packages versus containers. Other home-server projects install apps as containers: faster to add apps, and sandboxed. FreedomBox stays with Debian packages because Debian's review gives reasonable assurance of no phoning home, no binary blobs, security updates, and a working upgrade path. The cost is fewer apps.
- [37:50] Q&A: users do run extra apps in containers behind FreedomBox, which then provides the certificates and firewall at the host level and forwards traffic to the container.
- [41:00] Q&A: the Raspberry Pi needs a proprietary boot blob that first runs on the graphics chip. With the generic image the user fetches a UEFI firmware bundle (TianoCore-based, with the blobs inside) separately and puts it on an SD card; the OS image goes on a USB disk. The boot chain is blob, then UEFI firmware, then the OS image, so the OS image itself stays fully free.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Study the generic UEFI arm64 image: one image, board firmware kept separate | Adapt | arm64 images (Raspberry Pi 5, other boards), installer | We boot with UEFI and GRUB on x86 already. The same path on arm64 means one image and one Secure Boot story, not one per board. Jetson stays on its vendor system (our note). |
| Use needrestart logic after any package-level change, and a clear "restart needed" signal after kernel changes | Adapt | Updates, health checks | Our root is read-only with RAUC A/B, so a full update is a reboot anyway (our note). It matters for our own .deb packages and kits installed on a running box. |
| Never ask the user a question during an update | Take | RAUC updates, kits, .deb packages | Their rule for non-experts. Our image updates already avoid package prompts; hold kits and add-on packages to the same rule. |
| Keep sandboxing every systemd service | Take (we partly do this) | Image services | Our note: at check time about two thirds of the service units in our image layers (50 of 74) carried hardening options; close the gap. FreedomBox had only begun. |
| Functional test that boots the system and drives a real browser against the web interface | Take | QEMU batteries, CI | They planned it (in a container); we can run it in our QEMU boot battery against the dashboard and first-run screens (our note). |
| State our app-trust position in writing: container apps must pass the same checks Debian gives packages (no phoning home, no blobs, updates) | Adapt | Market, k3s apps, licence and CVE gates | Their argument against containers is our risk list. Our SBOM, CVE gate and licence tracking are the answer; say so in the Market rules. |
| Copy the scorecard format: use cases, done, missing | Take | Roadmap and release notes | (our note) Plain and honest; good for a non-technical owner and for users. |
| A user forum early | Watch | Community | They got feedback they never got from the mailing list and chat channel. |
| Btrfs with snapper for automatic disk snapshots | Take (we already do this) | Data partition | Our note: our image build already enables snapper timeline and clean-up timers and takes a Btrfs snapshot of the data volume around updates, next to A/B root and restic. The talk confirms the choice; nothing new to build. |
| Cockpit as the "advanced administration" escape hatch | Watch | Dashboard | We have our own dashboard and gateway (our note). In the talk Cockpit covers rare tasks such as RAID and VLANs so FreedomBox need not build those screens. |

## Debian packages, tools and commands named

- freedombox (formerly plinth) — the FreedomBox interface and logic — in Debian, in backports for the stable release of the time
- freedombox-doc-es — Spanish manual — in Debian
- unattended-upgrades — automatic package upgrades — in Debian
- needrestart — restarts services that use outdated files — in Debian
- systemd sandboxing options; systemd containers (systemd-nspawn, not named exactly) — in Debian
- network-manager — network configuration — in Debian
- wireguard, openvpn — VPN — WireGuard in backports at the time
- coturn (heard as "Corton") — TURN/STUN server for calls — in Debian
- matrix-synapse, ejabberd — chat servers — in Debian (Synapse via backports)
- tor, i2p — anonymity networks — named as apps
- gitweb — web view of Git repositories — named as an app
- cockpit — web system administration — required dependency
- btrfs, snapper — file system with snapshots and its snapshot tool — in use
- Let's Encrypt — free TLS certificates — client not named
- syncthing — file synchronisation — named in Q&A
- shaarli (heard as "Charlie") — bookmark app — was in Debian, removed, to be repackaged
- repro — SIP server — removed from Debian
- nextcloud, mastodon, pleroma, peertube, jitsi, bigbluebutton — wanted, not in Debian at the time
- u-boot — board firmware that can offer UEFI — named
- TianoCore-based UEFI firmware for the Raspberry Pi, from a project heard as "Pi Firmware Task Force" — outside Debian
- Debian FastTrack — a channel for fast-moving packages — named for Nextcloud
- discourse — forum software — used by the project

## Open questions and things to verify

- The talk is from 2020 (DebConf20). The missing apps, the WireGuard status and the hardware list have surely changed (our note).
- How exactly they stop configuration-file questions during upgrades is not explained; they only call it hacky. Look at their source before copying (our note).
- Does the generic UEFI image approach work on the Raspberry Pi 5 with our Secure Boot and TPM plans? The talk only covers the Pi 4 and does not mention Secure Boot (our note).
- Whether the automatic stable-to-stable upgrade was delivered is not known from this talk.
- Speaker surnames, "Olimex", the board name (heard as "Line2", likely Lime2) and "Charlie" (likely Shaarli) are corrected from mishearings; treat as UNCERTAIN.
- Our note: FreedomBox is AGPL-licensed. Copy patterns only, never code, per our licence rule; verify the licence before reading their source closely.

## One line from the talk

"FreedomBox always relies on Debian packages."
