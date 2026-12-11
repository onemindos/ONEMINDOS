<!-- SPDX-License-Identifier: Apache-2.0 -->
# FreedomBox

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=lZRpP6neZwA |
| Event and speaker | DebConf13 (from the archive link in the header); introduced as a Debian member since 1994 and a board member of the FreedomBox Foundation, name heard as "BDL Garby" (UNCERTAIN spelling) |
| Length | 48 min |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — the closest ancestor of our idea (a personal home server on Debian); its lessons on scope, hardware and web-based setup are useful, its code is dated |

## The answer first
FreedomBox is an older project with the same goal as OneMind: a cheap personal server in your home, built on Debian, so your data stays under your control. The talk is a vision-and-status talk, and its hard lessons (do not get dragged into hardware, make setup usable by non-experts, work inside Debian) apply directly to us.

## What the talk says
- [06:51] The problem: social services run by companies must obey the law of each country, so what you put there will eventually be open to anyone with authority. Data on a server in your own home is better protected legally and you can add stronger controls.
- [08:29] The vision: many people each run a small, cheap, low-power server with free software; boxes work together ("federation") instead of one company running everything. Mesh networks could route around blocked internet.
- [13:19] Early scope decisions: software only, not custom hardware; servers, not phones; a platform for others' social networks, not a network itself. The speaker now doubts the "no hardware" choice, since a small device could have kept the project focused [14:03].
- [15:20] Existing infrastructure (DNS, certificate authorities) is used for now, but the design tries to stay able to walk away from those central control points later.
- [17:35] Why Debian: open volunteer project, international, many CPU types, and everything gets packaged there. The goal was to deliver real Debian, merged upstream, not a private fork [19:23].
- [21:24] Hard parts: binary blobs and licence problems in the first reference device (a plug computer) cost a lot of time; the key-based identity idea (OpenPGP) has a poor user interface and clashes with tools that expect certificate authorities [22:56].
- [31:44] Making it usable by "my mother", not just geeks, was the biggest challenge. For version 1.0 they chose: a Python web interface (Plinth), image building from meta-packages so one could install a single package to get the whole stack, and Monkeysphere to tie SSH and web logins to OpenPGP keys [32:44].
- [38:45] Planned 1.0 services: a filtering web proxy (Privoxy) [39:02], VPN options and a tool for finding and negotiating with other boxes [40:02], and key-based SSH and HTTPS [40:14]. A call for help asks that the web interface use Debian's own configuration tools such as debconf rather than editing config files directly [43:29].
- [34:09] Plinth is meant to be the first contact: you reach a new box through a web page over a secured local network, and that first exchange sets up the relationship between you and your box [34:27]. Add-on packages each ship a fragment of Python that plugs into the interface, so the screens grow with what is installed [34:50].
- [27:37] Hardware named: the Raspberry Pi (cheap, underpowered, runs the Debian derivative Raspbian; talk of folding Raspbian back into Debian) [28:00], and the Novena open-hardware board, attractive because it could run with no binary blobs from firmware up [30:14].
- [35:25] Lesson on packaging: the web interface author was not a Debian developer and had not thought about packaging, so the speaker spent much more time than planned restructuring it into proper Debian packages; it was not yet in the archive [35:55].

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Treat the web setup screen as a first-class feature and let it change settings only through the proper package or daemon interface, never by editing files behind the system's back | Adapt | Capability gateway, Go daemon, first-boot setup | The speaker's own warning [43:29]; (our note) it also fits our approval-gated design |
| Build the whole stack as meta-packages so one install pulls everything | Take | Our own .deb packages, image build | Already our house rule; the talk shows it works as a model |
| Compare against the current FreedomBox project before building overlapping features (our note: FreedomBox is still maintained in Debian as the freedombox package) | Watch | Market kits, apps | Avoid redoing solved parts such as Privoxy-style filtering |
| Pick hardware with open firmware where we can (our note: we accept non-free firmware where needed, so weigh this case by case) | Adapt | Hardware and firmware choices | Firmware and licence trouble cost this project a great deal of time [22:07] |

## Debian packages, tools and commands named
- debian-installer
- freedom-maker (image builder), plinth (web interface), freedombox (meta-package idea)
- monkeysphere, gnupg, libapache2-mod-gnutls
- privoxy, openssh
- debconf and dpkg-reconfigure
- Raspbian, Dreamplug, Novena (hardware)

## One line from the talk
"All free software eventually gets packaged for Debian."
