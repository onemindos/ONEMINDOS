<!-- SPDX-License-Identifier: Apache-2.0 -->
# A declarative approach to Linux networking with Netplan

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=zvbd64ORw8k |
| Event and speaker | DebConf23 (named in the archive link of the transcript header); speaker introduced as Lucas, upstream Netplan maintainer and Debian maintainer of netplan.io (surname not stated in the talk) |
| Length | 41 min |
| Area | net |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — good fit with a read-only root and one config for hub, worker and leaf, but systemd-networkd alone may already be enough |

## The answer first
Netplan lets you write network settings once, in YAML, and turns them into settings for systemd-networkd or NetworkManager at early boot. For OneMind it is an option for one network file shared by servers and desktops. The talk also warns it is not yet 1.0 and has no hooks.

## What the talk says
- [03:00] Netplan is not a network daemon. It reads YAML files and writes settings for a real daemon (a "backend"), using a systemd generator early in boot.
- [05:50] The generated files go to a temporary area that is wiped each reboot, so nothing is stored on the root disk.
- [08:00] The two backends: systemd-networkd (small, static, good for servers) and NetworkManager (roaming Wi-Fi, mobile modems, desktop applet). You can use each for different interfaces.
- [15:00] Simple case: a short YAML file turns on DHCP for one wired port. Adding a second file that sets the default backend to NetworkManager switches it without touching the first file.
- [19:40] Core is written in C; the command-line tool is Python and optional. Useful commands: apply, try (named, but the talk does not explain what it does), get and set (edit YAML from scripts), and status (shows all interfaces and which backend owns them).
- [23:20] If a feature is missing, you can add raw backend settings next to the generated ones, but then the config no longer works with the other backend.
- [25:50] Netplan only touches interfaces named in its YAML. Anything else is left alone.
- [26:40] Debian 12 (Bookworm) cloud images use Netplan by default (through cloud-init). The Debian installer still uses ifupdown, which the speaker calls old and in maintenance mode. He started a prototype for the installer and a Debian reference doc update.
- [31:00] A 1.0 release with stable APIs is planned for the year after the talk.
- [37:40] There is no tool yet to turn a running setup into YAML.
- [39:00] No native hooks in Netplan; the speaker points to the networkd-dispatcher package for scripts.
- [05:00] Netplan also covers Wi-Fi regulatory domain, and (at [23:05]) tunnels such as WireGuard and VXLAN.
- [21:50] The core library checks the YAML before applying, so bad config is not applied. An audience member warned that a YAML typo on a remote box can still take the network down; the speaker pointed to get/set commands and a coming NetworkManager text-UI link, not a fix.
- [10:55] Netplan is tested with autopkgtest on debci and Salsa CI plus GitHub Actions, each run about 90 minutes.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Decide: plain systemd-networkd files in the image, or Netplan on top | Watch | Image build, network config | (our note) Debian first: systemd-networkd is already native; Netplan adds one more layer. Revisit if desktop boxes need NetworkManager |
| If we ship Wi-Fi laptops or kiosks, use Netplan so one YAML works on both backends | Adapt | Wayland desktop, kiosk mode | Talk: roaming Wi-Fi suits NetworkManager, servers suit networkd. Using it for kiosks is (our note) |
| Use "netplan try" style rollback for network changes sent by the daemon | Adapt | Go daemon, RAUC health check | (our note) Losing the network on a remote box is the main field risk; the talk names `netplan try` but does not describe a rollback, so check it before relying on it |
| Use networkd-dispatcher for hooks, not Netplan | Take | WireGuard mesh scripts | Talk: Netplan has no hook support. The WireGuard use is (our note) |

## Debian packages, tools and commands named
- netplan.io, python3-netplan, libnetplan
- systemd-networkd, networkd-dispatcher, NetworkManager (nmtui)
- cloud-init, ifupdown, Open vSwitch
- netplan apply, netplan try, netplan get, netplan set, netplan status
- autopkgtest, debci (their test setup)

## One line from the talk
"It only functions on the interfaces that it is explicitly configured to own."
