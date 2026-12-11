<!-- SPDX-License-Identifier: Apache-2.0 -->
# A glimpse into a systemd future

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=JeNLA4zUpPI |
| Event and speaker | DebConf14, 2014 (from the archive link in the transcript header); speaker Josh Triplett (introduced at the start) |
| Length | 52 |
| Area | sys |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — a tour of the systemd parts we now rely on; good background, but 2014-era and we already use most of it |

## The answer first
This talk is a tour of what systemd can do beyond starting services, given just after Debian chose systemd as its default.
It names almost every systemd piece OneMind uses today: journald, logind, networkd, resolved, timers, sysusers,
first-boot setup, and service lock-down settings. Its biggest lesson for us is the speaker's push to lock down every
service by default. We already score our units with `systemd-analyze security`; the most useful next step is to make
that a hard gate for every new OneMind and kit service, and to prefer declarative files (sysusers, tmpfiles) over install scripts.

## What the talk says
- [00:26] Debian made three decisions in 2014: systemd is the default init (the first program that starts everything), packages may use systemd-only features, and packages may still support other inits.
- [02:45] systemd's aim is shared plumbing across distributions and desktops: power management, suspend, backlight, sound levels and rfkill (the radio on/off switch) belong in the system, not inside GNOME or KDE.
- [05:00] journald (systemd's log service) stores structured logs with trusted facts from the kernel about which user and program wrote each line. It rotates logs by itself, including when the disk fills, and captures anything a service prints. A persistent journal could replace a separate syslog daemon.
- [06:57] logind (the login and session manager) lets desktops ask for "do not suspend yet" locks, which avoids double-suspend bugs and screen-lock races.
- [08:18] The initramfs (the tiny early-boot system that unlocks and mounts the real disk) could use systemd instead of shell scripts, and systemd can fully unmount the root disk at shutdown. An audience member says initramfs-tools looks like a dead end and dracut already supports systemd; the initramfs-tools maintainer asks for helpers.
- [11:57] nss-myhostname makes the machine's own name always resolve locally, even with the network down, so the hostname lives in one file only. He suggests installing it by default.
- [14:15] networkd (systemd's network manager) targets servers, VMs and containers: bridges, bonds, VLANs, tunnels. It has a built-in DHCP client and server, brings links up in milliseconds, and avoids spawning helper programs. Wireless would come from a separate tool he calls IWD (UNCERTAIN spelling; later known as iwd, our note).
- [18:15] machined and machinectl track containers and VMs and resolve their names without a local DNS server.
- [19:03] resolved (systemd's DNS cache) follows interfaces as they come and go, which fixes stale cache entries after changing networks or VPNs, and handles link-local names.
- [20:21] Socket activation's real value: services start in parallel because their sockets exist before they run, so you no longer need explicit start order.
- [21:50] kdbus, a proposed in-kernel message bus to replace the D-Bus daemon, was expected for the release after Jessie. Audience members say library support was not ready. (It never landed in mainline Linux, our note.)
- [28:05] Service lock-down: systemd exposes Linux features such as seccomp (system-call filters), dropped capabilities, read-only file systems, private /tmp and a private network namespace. He wants Debian to lock down services by default and expects Debian policy to list these settings.
- [02:14] Debian's own policy text for systemd was being written at that time; he expects it to list the lock-down directives services should consider.
- [42:32] Q&A on ifupdown: its strength is that VPN and other packages drop hook scripts into it; he says networkd is unlikely to add script call-outs. The suggested pattern is to bring up the link with another tool (like a wireless daemon or VPN) and hand the configured interface to networkd.
- [30:44] Timer units can replace cron and anacron, with logging built in and without periodic wake-ups just to check for work.
- [32:19] Transient units let a daemon ask systemd to run and supervise children. sysusers declares the system users a package needs. First-boot setup lets a system or container start with an empty /etc and create what it needs.
- [34:22] He ties it together: containers, fewer maintainer scripts (install-time shell scripts in packages) in favour of declarative config files, one event loop for power saving, and systemd user sessions to replace GNOME/KDE session starters.
- [39:30] "systemd is about choice": drop-in overrides, virtual units and masking let admins swap or tighten parts without editing long scripts. In Q&A he predicts ifupdown will lose to networkd for dynamic setups, though it will take more than one release.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Lock down every service with systemd.exec settings (the talk names seccomp filters, dropped capabilities, read-only file systems, private /tmp, private network; the exact directive names are our note) | Take — we already do this | All OneMind services, kits | Our units use these widely and a unit test scores them with `systemd-analyze security`. Make the threshold apply to kit services too. |
| Use networkd and resolved for box networking (our note) | Adapt — partly done | Network, mesh | Today the hardware boards (x86, arm64, Pi 5) use NetworkManager with resolved for DNS, and networkd is used on cloud boards, the installer and the WireGuard relay link. The talk (2014) predicted networkd would win for wired and virtual setups but wireless needs a separate tool, which fits NetworkManager on laptops and Pi boards. Keep the split; do not claim networkd everywhere. |
| Declare users with sysusers.d and folders with tmpfiles.d, not postinst scripts | Take | Our .deb packages, read-only root | Declarative files work on a read-only, image-based root; scripts that edit /etc at install time do not. |
| Use timer units, not cron, for snapshots, backups and checks | Take | restic backups, health checks | Logged, can catch up after downtime (Persistent=), no extra cron package (our note). |
| Use systemd first-boot machinery (systemd-firstboot, empty-/etc start) | Adapt | First boot, factory reset | Fits a read-only root where /etc must be built on first boot; we already touch systemd-firstboot. |
| Pick the initramfs builder deliberately (initramfs-tools vs dracut) | Watch | Boot, TPM unlock | The repo mentions both; TPM-unlocked LUKS via systemd-cryptenroll is simpler in a systemd-based initramfs (our note). Record the choice in DECISIONS. |
| kdbus | Not for us | — | Abandoned upstream (our note). |

## Debian packages, tools and commands named
- systemd (and systemd-sysv as default init) — init and service manager; talk says it is Debian's default.
- journald, logind, networkd, resolved, machined / machinectl, timer units, sysusers, transient units — parts of systemd; talk says resolved had just been released upstream.
- systemd-shim — compatibility shim for non-systemd desktops; mentioned as in Debian.
- initramfs-tools — Debian's default early-boot builder; in Debian.
- dracut — alternative early-boot builder with systemd support; talk implies it is available.
- nss-myhostname — local hostname resolver; talk suggests making it standard.
- NetworkManager, ConnMan, ifupdown, dhclient (isc-dhcp-client), dnsmasq, avahi — older network tools contrasted with networkd.
- wpa_supplicant, iwd — wireless tools; iwd was only a plan at the time.
- D-Bus / kdbus, memfd — message bus and a kernel feature (memfd in Linux 3.17 per the talk).
- cron, anacron — classic schedulers.
- rsyslog — classic syslog daemon.
- gpg-agent, ssh-agent, gnome-keyring — examples of swappable session services.

## Open questions and things to verify
- This is from 2014 (Jessie era). Several predictions changed: kdbus was dropped; nss-myhostname became part of systemd's own packages; iwd exists but is optional. Verify each against Debian 13 before relying on it (our note).
- Which initramfs builder does our image use for TPM unlock, and is it the systemd-based path? The repo names both; check os/secureboot.
- Is the `systemd-analyze security` threshold enforced for kit and Market services, or only for our own units?
- The talk mentions a systemd resume-device unit near the end; audio is poor there (UNCERTAIN).
- The last few minutes of the transcript are garbled side conversation and add nothing.

## One line from the talk
"We want security to be our default."
