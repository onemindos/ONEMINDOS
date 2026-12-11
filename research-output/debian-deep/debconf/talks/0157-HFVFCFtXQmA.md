<!-- SPDX-License-Identifier: Apache-2.0 -->
# Past, Present and Future of Networking in Debian

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=HFVFCFtXQmA |
| Event and speaker | DebConf24 (from the archive link); speaker Lukas, a Debian developer, software engineer on Canonical's Ubuntu Foundations team and upstream maintainer of Netplan. Format: a BoF (open discussion) |
| Length | 44 |
| Area | net |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — confirms our split (NetworkManager on desktops, systemd-networkd on static boxes) and warns off ifupdown and ISC dhclient |

## The answer first
Debian has too many ways to set up networking: four ifupdown versions, NetworkManager, systemd-networkd and Netplan.
The room agreed ifupdown and the dead ISC DHCP client are a dead end; systemd-networkd and NetworkManager are the living options.
OneMind already uses NetworkManager on some boards and systemd-networkd on others and in recovery, with no ifupdown.
Most useful thing: write down one rule for which stack each board uses, and never rely on ifupdown-style hook scripts.

## What the talk says
- [01:17] The speaker maintains Netplan: a tool that reads one declarative network config (a file that says the end state, not the steps) and drives a backend daemon, systemd-networkd or NetworkManager.
- [03:19] History: early Debian had simple network scripts; in 2000 these became ifupdown, configured in /etc/network/interfaces ("ENI") with hook scripts in if-up.d and if-down.d that run on link up or down.
- [04:53] Today there are four ifupdown implementations: classic ifupdown, ifupdown2 (Python, different design), ifupdown-ng (modern, mostly drop-in) and BusyBox's trimmed fork. Plus NetworkManager, systemd-networkd and Netplan.
- [05:58] Who uses what: the installer sets up NetworkManager for GNOME desktops; systemd-networkd is shipped with systemd but not enabled by default; Debian cloud images use Netplan on top of systemd-networkd since bookworm.
- [07:16] ISC deprecated its dhclient; the move to a new DHCP client (dhcpcd-base is the likely pick) had been stuck for over a year.
- [08:24] Problems with classic ifupdown: you must order parent and child interfaces (bridges, bonds, VLANs) by hand; hook scripts make the real state unknowable; you must hard-code interface names, which hurts images used on many machines; reloading at runtime is weak; its autopkgtests (Debian's automatic package tests) mostly skip in CI; and it is a Debian-only legacy code base.
- [11:11] ifupdown maintainers talk of joining efforts on one implementation; the speaker thinks ifupdown-ng fits best because of its tests and modern code.
- [13:41] Problem statement: telling users to do one thing on servers, another on desktops, another on cloud and another on Raspberry Pi is bad. Common objections to change: pulling Python into the base system, ifupdown hook compatibility, and very different needs (desktop Wi-Fi switching by normal users versus small static servers).
- [16:38] Scenario A "status quo plus plus": keep ENI, maybe move to ifupdown-ng, fix the DHCP client, ask the FTP masters (archive admins) to change package priorities.
- [17:52] Scenario B "minimised": enable systemd-networkd on base and server installs (already installed, no size cost), keep NetworkManager on desktops, drop ifupdown (saves about 200 KB). Hooks would move to networkd-dispatcher and NetworkManager-dispatcher, which many packages already support. A Debian installer merge request was pending.
- [20:17] Scenario C "universal" (his favourite): keep ifupdown at least for trixie upgrades, NetworkManager on desktops, systemd-networkd on servers and containers, with Netplan on top as one shared format. Netplan is in Calamares, FAI and, he says, now the trixie installer; about 5 MB extra.
- [22:19] Netplan has a large test suite that runs every network setup (bridges, VLANs, VXLANs) against both backends, taking almost an hour. In scenario C, upgraded systems keep ifupdown and only new installs get the new tooling.
- [25:09] A cloud team member: cloud images moved to Netplan mainly because ISC DHCP was dead and cloud-init integrates with it, letting them drop a hacky udev hotplug hook. Another person: since bookworm, interface renaming must be done in systemd-networkd link files, not udev rules.
- [27:53] An audience member wants one tool for routing rules, nftables and traffic control too; the speaker says firewalls are out of scope, but networkd and Netplan leave unconfigured interfaces alone (NetworkManager tries to grab them all), so tools like FRR can coexist.
- [33:40] Python worry answered: Netplan was split so the boot-time generator is pure C; the Python CLI is optional.
- [34:22] Hooks debate: networkd-dispatcher only sends events after the fact; it cannot block or rewrite setup the way ifupdown and dhclient hooks can, so some old setups cannot be carried over.
- [37:20] Many packages ship ifupdown hooks (even sshd had one, since dropped); Ubuntu made the same switch about seven years earlier and sent patches, many now in Debian, leaving a long tail still open. The speaker would keep ifupdown at least for trixie.
- [38:34] Next step: a six to eight week deadline and a single proposal to debian-devel; one idea is Netplan at "standard" priority so minimal containers keep plain networkd. Closing views split between "only networkd is left" and "ifupdown-ng is still an option".

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep systemd-networkd for static boxes, installer, recovery and the WireGuard relay link | Take | Base image, recovery, mesh | We already do this; it ships with systemd and leaves unmanaged links alone, which suits k3s and WireGuard |
| Keep NetworkManager only where Wi-Fi and desktop switching are needed, and never run both on one board | Take | Desktop and Wi-Fi boards | We already do this, with a build check that fails if networkd is enabled on a NetworkManager board |
| Never install ifupdown or rely on if-up.d hook scripts | Take | Base image, our .deb packages | The talk shows hooks are legacy and not portable; use systemd units or dispatcher scripts instead (our note) |
| Use dhcpcd-base, not ISC dhclient, wherever a DHCP client package is needed | Take | Cloud boards | We already ship dhcpcd-base for cloud-init; ISC dhclient is deprecated |
| Match interfaces by type or MAC in networkd .network/.link files, not by fixed names | Adapt | Image, hardware variety | Same image on many PCs and boards; names change per machine. Renames belong in .link files since bookworm |
| Consider Netplan as one config format across both backends | Watch | Network settings UI, gateway | Could give one schema for our UI, but adds a layer; Debian has not made it default (our note) |
| Expect NetworkManager to grab every interface; mark k3s and WireGuard links unmanaged | Adapt | k3s, mesh | The talk notes NetworkManager manages all interfaces by default; check our conf.d does this (our note) |

## Debian packages, tools and commands named
- ifupdown — classic Debian network scripts, /etc/network/interfaces — in Debian
- ifupdown2 — Python rewrite of ifupdown — in Debian
- ifupdown-ng — modern, mostly compatible rewrite — packaged in Debian (needs work, per the talk)
- busybox ifupdown — trimmed fork inside BusyBox — in Debian via busybox
- network-manager — desktop network daemon — in Debian, default for GNOME installs
- systemd-networkd — network daemon in systemd — installed with systemd, not enabled by default
- netplan.io — declarative network config generator — in Debian, used on cloud images since bookworm
- isc-dhcp-client (dhclient) — DHCP client, deprecated upstream — in Debian
- dhcpcd-base — replacement DHCP client under discussion — in Debian (UNCERTAIN on exact package name heard)
- networkd-dispatcher, NetworkManager-dispatcher — run scripts on network events — in Debian
- cloud-init — cloud instance setup — in Debian
- Calamares, FAI, debian-installer — installers that support Netplan — in Debian
- FRR — routing daemon suite — mentioned by an audience member
- autopkgtest, debci — Debian package tests and CI — in Debian

## Open questions and things to verify
- What Debian finally decided after the six to eight week deadline is not in the talk; check trixie's actual defaults (our note).
- Whether Netplan really landed in the trixie installer by release is the speaker's claim at the time; verify.
- The size figures (about 200 KB saved, about 5 MB added) are the speaker's estimates.
- The "Santiago" quoted on ifupdown and the cloud team member named "Wildy" are UNCERTAIN names from speech-to-text.
- The point about udev renames no longer working since bookworm should be checked against systemd docs before we rely on it.
- "dhcpcd base" was heard as "DHCP CD base"; corrected to dhcpcd-base (UNCERTAIN but likely).

## One line from the talk
"That's just a really bad user experience" (on different network setups per Debian variant)
