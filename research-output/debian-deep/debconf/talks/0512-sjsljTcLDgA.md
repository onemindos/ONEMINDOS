<!-- SPDX-License-Identifier: Apache-2.0 -->
# Contemporary networking configuration with ifupdown-ng

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=sjsljTcLDgA |
| Event and speaker | DebConf21 (2021); speaker Maximilian Wilhelm, introduced as a senior network engineer |
| Length | 17 min |
| Area | net |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a small, tidy network tool, but Debian 13 already gives us systemd-networkd and we should stay native |

## The answer first
ifupdown-ng is a small rewrite of the classic Debian "ifupdown" network tool, written in C. It reads the same /etc/network/interfaces file. It was built for tiny Alpine images. For OneMind it is background only, because the talk is aimed at small footprint and Alpine, not at Debian.

## What the talk says
- [00:50] The author needed network setup for routers with old hardware and tiny images. Python and Rust were too big. systemd-networkd was ruled out because it does not run on Alpine (it uses musl, a small C library).
- [02:17] Existing choices: ip commands in scripts (hard to automate), ifupdown 1 (C, monolithic, reads the file top to bottom, cannot handle dependencies), ifupdown2 (Python, from Cumulus, modular but too big for him), NetworkManager, netplan and systemd-networkd.
- [04:42] Goals: a drop-in replacement for both ifupdown versions, support for modern features (VRF, VXLAN), easy to extend, small footprint.
- [05:43] Design: a C core reads the interfaces file and builds a dependency tree. It sets up a bond before the bridge on top, and tears down in reverse, whatever the file order. Small "executors", currently shell scripts, do the real work.
- [08:06] Clearer option names with a compatibility map for old names. A command "ifquery -P" shows how it reads the config. About ten man pages cover bonds, VLANs, bridges, VRFs and more.
- [10:55] Supported: static IPs, DHCP, bridges, bonds, VLANs, PPP, tunnels, VRF, VXLAN, WireGuard, Wi-Fi client, batman-adv mesh, simple MPLS.
- [11:55] Alpine 3.13 made it the default network tool, with few complaints.
- [12:24] Plans: compare the running state with the file, reload with minimal changes, phase-wise execution, static routes, policy routing, later a daemon that reacts to netlink events (like udev for networking). He seeks a Debian maintainer.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep Debian 13 native network stack (systemd-networkd or what we already choose); do not add ifupdown-ng | Not for us | Network config on the box | House rule: Debian native first; we run systemd, so the Alpine reason does not apply (our note) |
| Note the idea of "check running state against file, then change the minimum" for our own network and mesh config checks | Watch | Daemon and WireGuard mesh setup | Same idea as our health-checked config; useful pattern only (our note) |

## Debian packages, tools and commands named
- ifupdown, ifupdown2, ifupdown-ng
- ifquery (with -P and --check)
- systemd-networkd, NetworkManager, netplan, udev
- iproute2 (ip), busybox, WireGuard, openrc (Alpine side)
- /etc/network/interfaces

## One line from the talk
"Clearer terminology leads to cleaner code and configuration files."
