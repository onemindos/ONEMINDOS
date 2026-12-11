<!-- SPDX-License-Identifier: Apache-2.0 -->
# ifupdown2, the ultimate Network Interface Manager: progress and status

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=rh2JdHHkGuA |
| Event and speaker | DebConf16 (from the archive link in the transcript header); speaker Julien Fortin, French software engineer at Cumulus Networks and new Debian maintainer of ifupdown2 |
| Length | 37 min |
| Area | net |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 1 — aimed at data-centre switches with thousands of VLANs; a home box does not need it |

## The answer first
This talk presents ifupdown2, a Python rewrite of Debian's classic network setup tool, built for network switches with huge numbers of interfaces. It gives OneMind little: our boxes have a few interfaces and should use a Debian-native network stack. The side lessons (Python not being in the minimal base, and the open-development concerns) are the useful part.

## What the talk says
- [02:05] Cumulus Networks makes Cumulus Linux, a Debian-based system for network switches (version 3.0 on Debian jessie). It contributes kernel networking patches back.
- [03:00] Complaints about classic ifupdown: written in C, hard to extend, does not understand which interface depends on which, cannot change a live setup in small steps, and cannot check what is running.
- [04:18] ifupdown2 is a compatible rewrite in Python with add-on modules. It builds a dependency graph of interfaces and brings them up in the right order, and can create implied parts (such as VLANs) for you.
- [06:48] ifquery can show dependencies, check the running state against the file, and print the live setup so you can paste it back into the config. ifreload applies only the changes. JSON input/output and templates shorten huge files.
- [11:24] New since October 2015: VLAN-aware bridges, VXLAN (an overlay that carries layer-2 frames inside UDP, giving about 16 million networks), VRF (separate routing tables), a JSON policy file for defaults, and a move from calling ip/brctl to a direct Netlink (kernel messaging) backend because configuring thousands of items took minutes.
- [17:12] Available in Debian unstable (heard as "seed", meaning sid) and jessie backports since October 2015; a 2.0 release was planned before the December freeze. [19:05] About 1.5 million switch ports and more than 400 companies use it. [28:03] Licence GPL v2.
- [28:56] The internal Cumulus version is much newer than the public one; the Debian branch lags a few months, and a private repo may hold customer information. A Debian developer in the audience objects that closed upstream work is risky for Debian. The speaker says the one private piece in Cumulus Linux is a driver [36:31].
- [24:28] Q&A: the speaker says the goal of replacing ifupdown was dropped because he expects systemd-networkd to take over (an attendee doubts there is wide agreement, 25:55). It cannot become the default because Python is not in Debian's essential set [26:12]. No Python 3 port yet (Cumulus ships Python 2) [33:35]. No network namespace support yet [30:23].
- [21:43] The previous ifupdown maintainer asks for source packages to be published, and for open discussion with the current ifupdown maintainer. Others worry that a private internal repo ahead of the public one is bad for Debian.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep our network config in one declarative Debian-native stack, not a custom Python tool | Not for us | Image network setup | Speaker's opinion (disputed in the room) is that the stack moves to systemd-networkd; (our note) Debian-native-first rule |
| Check the running network state against the written config at boot | Adapt | Health checks for A/B rollback | The "query and check" idea fits a post-update health gate |
| Keep Python out of the minimal base unless needed | Watch | Image size, read-only root | Python missing from the minimal set is why it never became default (our note: our gateway already needs Python) |

## Debian packages, tools and commands named
- ifupdown, ifupdown2 (ifup, ifdown, ifquery, ifreload)
- iproute2 (ip), bridge-utils (brctl)
- systemd-networkd
- Netlink; Python NL manager library (package name not stated; python-nlmanager UNCERTAIN)
- Linux bridge, VLAN, VXLAN, VRF
- Cumulus Linux

## One line from the talk
"it's going to be replaced by SystemD, NetworkD and everything else" (about ifupdown; the speaker's view)
