<!-- SPDX-License-Identifier: Apache-2.0 -->
# SteamOS and Debian

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=kPIWzAi1x2M |
| Event and speaker | DebConf14 (from the archive link). Speaker introduces himself as John from Valve; a colleague named Pierre-Loup answers some questions (spelling UNCERTAIN) |
| Length | 46 |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — a real company's story of running a Debian-based appliance OS; confirms choices we already made (image updates, beta then release channels) |

## The answer first
Valve explains how SteamOS, a living-room gaming OS, is built on Debian: every package rebuilt, upstream changes merged daily by a robot, a beta channel before a release channel, and silent automatic updates.
Their stated area of interest for the next version was moving from package updates to read-only image updates with rollback, which OneMind already does with RAUC A/B.
The most useful lesson for us: decide clearly what the product is NOT (they refused desktop use, VMs and old hardware), and write a reason in the changelog for every patch we carry against Debian.

## What the talk says
- [00:00] Valve made PC games since 1996, then Steam (an app store and community, over 75 million active users). They worry that platforms are becoming closed and want an open living-room platform.
- [02:38] Pieces of the plan: a big-screen interface for a controller, streaming Windows games to a Linux box over the home network, family sharing, a new controller, and Linux support.
- [04:49] Steam for Linux first targeted Ubuntu 12.04. To avoid rebuilding games for every distribution they made the "Steam runtime", a fixed set of libraries (based on Ubuntu 12.04) that all games run on, with binary compatibility promised. About 600 Linux games at the time.
- [06:05] SteamOS is a Debian derivative for consumers, sold mostly preinstalled by hardware partners, yet open: you can reach the desktop and install anything.
- [07:18] What it is not: not a good Linux desktop, not meant to be mixed with Windows (this part is unclear in the transcript), not for end-user install through a Debian installer, not for VMs (needs real 3D graphics), not for old hardware.
- [09:05] Consumer changes: automatic updates using apt and the unattended-upgrades package, applied at shutdown, on by default; the user only sees "reboot to apply".
- [09:44] A smooth graphical boot from firmware through GRUB to the Steam login, with no text or screen flicker; setup is fully controller-driven.
- [10:20] A separate Steam session and a GNOME desktop session that can be switched on the fly.
- [12:22] Their own compositor (the program that draws windows) keeps games full screen and lets an overlay kill a hung game.
- [11:11] Graphics: Mesa (open graphics drivers) work for Intel, funded through LunarG [13:17]; close work with AMD and NVIDIA. [14:00] Kernel based on the 3.10 long-term branch; they add drivers when a hardware partner ships an unsupported part (for example a wireless chip) and improved Xbox 360 controller support, which was sent upstream.
- [15:25] Build: they rebuild all Debian packages from source in OBS (Open Build Service). Merge-O-Matic checks Debian daily and auto-merges security fixes and new versions into OBS for approval.
- [16:17] Release: a beta channel updated about weekly (may break things; early adopters opt in), promoted to the release channel once stable. Cadence expected to slow to security fixes and drivers about every six months.
- [17:58] Sources: mostly Debian wheezy, a few from jessie, kernel and Mesa from GitHub, internal packages from Perforce. reprepro moves packages between internal beta and release repos; rsync mirrors internal to public, so the public gets the same bits they tested.
- [41:56] Why a stable base: they build on wheezy, not unstable, purely to reduce work; tracking more releases means more to manage and they lack staff. [30:26] Once a library is added to the Steam runtime it is hard to remove without breaking games.
- [20:07] Next (said as personal interest, not a commitment): move from apt-based to image-based updates (read-only, same on every machine, easy rollback, atomic), while admitting the trade-off with user freedom is unsolved; a TV-friendly power-user desktop; containers and sandboxed click-to-install apps; moving to jessie.
- [23:46] Thanks Debian; free Valve game keys for Debian developers (415 handed out by then).
- [25:21] Q&A: desktop use is low priority; Steam itself is in Debian non-free for jessie and sid; Wayland gives them no clear benefit and risks breaking X-based games; no Wine integration; only the Steam client and games are closed source.
- [38:04] Q&A on giving back: bug fixes to apt and unattended-upgrades, Mesa and kernel work going upstream. Valve was a DebConf gold sponsor. Last comment: many SteamOS patches (for example disabling the iptables test suite) have no rationale in the changelog; Valve says tests misbehaved in their chroot build system.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep read-only image updates with A/B rollback instead of apt-on-the-box | Take | RAUC A/B, update channel | Valve named this as a direction they were interested in; we already do this (os/update/README.md) |
| Keep a beta/early channel ahead of stable, plus staged rollout | Take | update channels (TUF) | Matches their beta-to-release model; we already have security and stable channels and percent rollout |
| Daily robot that notices Debian security fixes and proposes a rebuild | Take | CI security-nightly | Their Merge-O-Matic idea; we already run a nightly "does Debian have a fix we lack" check |
| Write a reason in debian/changelog for every patch or disabled test we carry | Take | our own .deb packages | The closing audience complaint; makes our patches reviewable and easier to drop later (our note) |
| Write a short "what OneMind is not" list (e.g. not a general desktop, which hardware is out) | Adapt | product docs, DECISIONS.md | Valve says naming what you are not stops you doing everything; old PCs are in scope for us, unlike Valve |
| Flicker-free boot from firmware to first screen | Adapt | GRUB, Plymouth, greetd/kiosk | Consumer feel; we ship firstboot and screen services, check the boot path is quiet (our note) |
| Mirror internal repo to public with rsync so users get exactly what was tested | Watch | package/kit repo hosting | Same idea as our "publish only tested, signed files"; reprepro or aptly if we host our own apt repo (our note) |
| Rebuild every Debian package from source in OBS | Not for us | image build | We use Debian binaries from pinned snapshots; full rebuild costs a team (Valve said one release keeps them busy) |

## Debian packages, tools and commands named
- apt — Debian package manager — in Debian
- unattended-upgrades — automatic apt updates — in Debian (Valve sent bug fixes)
- GRUB — bootloader — in Debian
- Mesa — open graphics drivers — wheezy version said too old for them
- Linux kernel 3.10 long-term — kernel base used by SteamOS
- X server (Xorg) — display server, patched by Valve
- GNOME — desktop used as a bare-bones fallback session
- OBS (Open Build Service) — build farm that rebuilt all packages; set up with a consultancy heard as "Cloudware" (probably Collabora, UNCERTAIN)
- Merge-O-Matic — tool that auto-merges upstream Debian changes — not stated whether in Debian
- reprepro — apt repository manager — not stated whether in Debian
- rsync — file mirroring — not stated
- Perforce — Valve's internal version control, not Debian
- steam — Steam client, said to be in Debian non-free for jessie and sid
- iptables, PHP — packages whose test suites caused trouble in chroot builds
- Wayland, Wine, Clang, GCC — discussed in Q&A
- Debian releases named: wheezy (base), jessie (next), sid (unstable)

## Open questions and things to verify
- The talk is from 2014. SteamOS later moved to Arch Linux with an A/B image design for the Steam Deck (our note); this talk only covers the Debian era.
- How they planned to keep user-installed packages working with image updates was unsolved in the talk; we face the same question for kits (our note: systemd-sysext and k3s apps are our answer, verify).
- Consultancy name "Cloudware" and email domain are likely Collabora; UNCERTAIN.
- The co-presenter's name ("Pierre-Lou") is UNCERTAIN.
- The "Alchemist" release name is heard as the codename of their wheezy-based release; spelling likely "Alchemist", UNCERTAIN.

## One line from the talk
"what it is you're not doing or else you end up doing everything"
