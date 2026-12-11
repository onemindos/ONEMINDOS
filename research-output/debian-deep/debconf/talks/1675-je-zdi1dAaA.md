<!-- SPDX-License-Identifier: Apache-2.0 -->
# Interesting network features of your Debian system

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=je-zdi1dAaA |
| Event and speaker | DebConf10 (per the archive link in the transcript header); the speaker gives his first name as Guido, a Debian developer working at Google on the Ganeti project |
| Length | 39 minutes |
| Area | net |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — the earlier, shorter version of another Linux-networking tour in this series; same ideas, no Open vSwitch, nothing that changes our build |

## The answer first
This is the 2010 form of a tour of Linux networking tricks: VLANs, tunnels, policy routing, routing daemons, anycast, load balancing and network namespaces. It gives OneMind background on what the kernel can do, but our WireGuard mesh and k3s already cover the same ground in a safer way.

## What the talk says
- [01:00] Linux networking is powerful but poorly documented; some of it is only in mailing lists or source code. The speaker uses the modern "ip" command, not the old ifconfig [02:15].
- [04:00] VLAN tagging: one network port carries several separate virtual networks if the switch agrees. Useful to put virtual machines on different networks.
- [06:48] Tunnelling with GRE (wrapping packets inside other packets) lets you add addresses or move a machine between sites without the network team's help, as long as they do not block it.
- [09:12] An "unbound" tunnel with no fixed far end lets one tunnel reach many machines; the kernel looks up the real far end in its neighbour table, filled by hand, by multicast or by a small daemon [10:11]. Kernel work stays fast even with huge tables [12:46].
- [13:05] Policy routing: several numbered routing tables and rules choose which one a packet uses (by incoming interface or firewall mark). A "throw" route makes exceptions [18:28]. Packet-too-big messages need a rule, or tunnels break [17:36].
- [19:36] Routing daemons (Quagga or Bird) share routes by OSPF or BGP; anycast means announcing the same address from several machines so traffic fails over without waiting for DNS [22:51].
- [24:14] Linux Virtual Server balances load by NAT, tunnel or direct return of replies, which halves the balancer's traffic.
- [26:09] Network namespaces isolate one process's network; shown with unshare, a virtual ethernet pair and moving one end in. Encrypt GRE with OpenVPN or IPsec on untrusted paths [31:08].
- [35:17] Q&A: to firewall one program differently, a separate network namespace works, but the simpler way is to run it as its own user and filter by user in iptables, which avoids the extra virtual interface and routing lookup. Creating the namespace needs root; the program can drop root afterwards [35:50].

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep WireGuard (Headscale) as our overlay instead of GRE tunnels | Not for us | WireGuard mesh | GRE is unencrypted, which the speaker himself warns about |
| Use per-app network separation through k3s rather than hand-made namespaces | Adapt | k3s, capability gateway | Our note: the kernel feature is the same, but we should let the container runtime manage it |
| Remember MTU and "packet too big" problems when running tunnels | Take | WireGuard mesh, field boxes on odd links | A real source of strange failures on tunnels |
| Anycast and BGP | Watch | Multi-box hub future | (our note) Overkill for a home box |

## Debian packages, tools and commands named
- iproute2 (ip link, ip tunnel, ip route, ip rule, ip neigh)
- bridge-utils (brctl)
- iptables (mangle table marks)
- quagga, bird (routing daemons)
- ipvsadm / Linux Virtual Server
- lxc, unshare
- openvpn, vde2, socat
- ganeti, ganeti-mbma (name garbled, UNCERTAIN)
- opennhrp (not packaged then)

## One line from the talk
"GRE you should only use in a trusted environment or over IPsec."
