<!-- SPDX-License-Identifier: Apache-2.0 -->
# Running Debian Desktop in Containers

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=ziKM1sX7umw |
| Event and speaker | DebConf22 (named in the archive link of the transcript header); speaker introduced as Dashamir Hoshe (spelling UNCERTAIN) |
| Length | 50 min |
| Area | cont |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 1 — a live demo of remote desktops in Docker and LXD; our desktop is local on the box, so little applies |

## The answer first
The talk shows how to put a full desktop (LXDE, MATE, Cinnamon, KDE) inside a container and reach it from a web browser or a remote-desktop client. It uses the speaker's own Docker shell scripts. It does not help OneMind's image, update or boot work.

## What the talk says
- [01:20] Reason given: containers are lighter and easier to maintain than virtual machines for this job.
- [03:00] Plan: a minimal Debian container, then desktop packages, then remote access through RDP (Microsoft remote desktop) or X2Go (remote desktop over SSH).
- [03:50] Guacamole (a web gateway for remote desktops) sits behind a reverse proxy, with a MariaDB database, so each desktop is opened from a browser.
- [07:00] The speaker's "Docker scripts" (his own shell scripts) package a container as a small folder with a settings file; one command builds it.
- [11:30] The reverse proxy fetches a Let's Encrypt certificate by itself.
- [12:00] The Guacamole script refuses to install if the admin user and password are both left at the defaults. (The demo then used a trivial password the speaker set himself, and default demo accounts like user1 were shown on screen.)
- [20:00] Changing one setting (the desktop name) is enough to switch between LXDE, MATE and others. LXDE felt fast; Cinnamon was slow on first start.
- [25:00] To skip the gateway, forward the SSH and RDP ports from the host to the container, and [48:00] open them in the firewall (firewalld or ufw).
- [32:00] Second half uses LXD from snap: launch a Debian 11 image, install a desktop with tasksel, add a user, install the X2Go and xrdp packages, forward ports with an LXD proxy device. A listener noted [43:35] that Canonical offers a few ready-made desktop images (Ubuntu, openSUSE, Arch), but not Debian.
- [36:55] The first container had no network until the speaker changed the host firewall. [40:02] The LXD Debian images are refreshed daily, so no upgrade was needed on first start.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Remote desktop into containers | Not for us | Wayland desktop, kiosk | (our note) Our desktop runs on the box itself with greetd |
| Remember tasksel task names for desktop sets | Watch | Image package lists | Talk uses tasksel to install the LXDE set. (our note) we pin our own package list instead |
| Never expose RDP or SSH ports by default | Take | Network, capability gateway | (our note) The demo opens RDP and SSH ports and shows default logins; that is a warning, not a recommendation from the speaker |

## Debian packages, tools and commands named
- docker, LXD (via snap), lxc launch, lxc exec, lxc config device add
- tasksel (task-lxde-desktop style tasks)
- xrdp, xorgxrdp, x2goserver, remmina
- Guacamole, MariaDB, Let's Encrypt
- firewalld (firewall-cmd), ufw
- Linux Mint Debian Edition (LMDE)

## One line from the talk
"Containers are a little bit more efficient than virtual machines."
