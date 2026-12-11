<!-- SPDX-License-Identifier: Apache-2.0 -->
# Cumulus Linux: Debian for Network Switches

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=DqaYbb2SNNk |
| Event and speaker | DebConf15 (from the video archive link); speaker introduced as "Nolan Lake" (spelling UNCERTAIN); the talk is about Cumulus Linux and he says "we" for its makers |
| Length | 21 min |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — a clear model of a Debian derivative that stays close to Debian and boxes in its one closed part |

## The answer first
Cumulus Linux is a Debian-based OS for network switches. About 90% of its packages are plain Debian binaries. Configuration uses normal Linux tools, not a special command line.
For OneMind it is a good pattern: reuse Debian packages as-is, rebuild only what you must change, push fixes upstream, and keep any closed piece small and optional.
The single most useful thing: write down which of our packages are stock Debian, which are patched, and which are ours, and keep the patched list short.

## What the talk says
- [00:20] Cumulus Linux is heavily Debian-derived. Most packages come straight from the Debian archive. Some get extra patches and are rebuilt. Some are new.
- [01:01] There is no special switch command line. You log in over SSH and get bash. Each front-panel port shows up as a normal network device, so standard Linux tools work (ISC DHCP, Quagga for routing; Bird can be installed instead).
- [01:43] A switch is a small computer (PowerPC, Intel or ARM, with RAM and storage) plus a big ASIC (a chip that does the packet forwarding in hardware) on PCI Express.
- [02:35] Each port gets a TUN/TAP device (a virtual network device) for traffic to the CPU. Routing tables, bridges and firewall rules are the kernel's own (brctl, iptables, ebtables), not a proprietary blob.
- [03:25] To install an OS on a bare switch they use ONIE (spoken "ONI"), a tiny BusyBox-based Linux that is on the switch when it leaves the factory, contributed to the Open Compute Project. It plays the role PXE network boot plays on servers, but supports IPv6, HTTPS and SFTP. After it installs the OS it steps aside.
- [04:46] They contribute heavily upstream: OSPF (including OSPFv3 for IPv6) and BGP work in Quagga, and kernel patches. He says they keep no patches proprietary, though a few kernel patches were still waiting to go upstream.
- [05:29] They rewrote ifupdown (the tool behind the network interfaces config file) in Python as ifupdown2. Reasons: it scales to thousands of interfaces, it sorts interfaces by dependency so file order does not matter, and it can reload by comparing the kernel's live state with the file and applying only the minimal change.
- [07:02] They were working to get ifupdown2 into Debian as a package; not there yet at the time.
- [07:12] One closed part: switchd, which drives the Broadcom ASIC through an SDK under NDA. The kernel side was opened as GPL with the vendor. Without switchd the OS still works fully in a VM or on an x86 router; only hardware forwarding is lost.
- [08:33] Long-term fix: switchdev, a kernel interface for switch chips, like netdev for network cards. Chip vendors are secretive; some "open" drivers are thin stubs calling a closed blob on the chip.
- [10:48] Q&A: they never fall back to slow CPU forwarding. In almost all cases a change the hardware cannot do is warned about and rolled back; a few edge cases do not yet behave that way.
- [11:49] Q&A: base is wheezy, moving to jessie. They use Debian binaries for about 90% of packages; Quagga, the kernel and ifupdown2 are their own builds.
- [13:14] Q&A: no stacking (proprietary chassis protocols are brittle). Customers manage switches with Ansible or Puppet and open routing protocols. You can run KVM virtual machines on the switch with apt-get.
- [16:11] Q&A: one customer runs about 30,000 switches for two-plus years. Older releases get security fixes only.
- [18:15] Q&A: no in-service software upgrade (keeping live state across a reboot is too complex). Build redundant networks (MLAG, routing) and do rolling upgrades, one switch at a time. MLAG is mostly a Python state machine using kernel bridge features and a modified mstpd.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep a list: stock Debian / patched-and-rebuilt / our own packages, and track its size each release | Adapt | Image build, SBOM, our .deb packages | The ~90% stock-Debian figure is the talk's main health signal (our note) |
| Keep closed pieces (vendor firmware, GPU blobs, Jetson parts) optional, so the box still runs without them | Take | Hardware support, firmware packs, kits | Mirrors switchd: lose speed, not the OS |
| Push our fixes upstream instead of carrying private patches | Take | All our Debian changes | Cuts the rebuild burden that they describe |
| Prefer rolling, one-box-at-a-time updates over clever live-state upgrades | Take — we already do this (RAUC A/B with health-checked rollback) | Updates, hub/worker fleets | Same philosophy as their no-ISSU stance |
| Use ifupdown2 for networking | Not for us | Networking | Some of our boards use NetworkManager in the image (our note: see os/rootfs/layers/networkmanager); ifupdown2's dependency ordering matters for big switch configs, not boxes (our note) |
| Look at ONIE-style "tiny installer environment that fetches the real image over HTTPS" for our installer stick and network install | Watch | Installer, recovery | Same job as our recovery and installer path (our note) |

## Debian packages, tools and commands named
- Cumulus Linux — Debian-based switch OS — a derivative, not in Debian.
- bash, ssh — shell and remote login — in Debian.
- isc-dhcp (spoken "ISE DHCP") — DHCP server — in Debian.
- quagga — routing suite (OSPF, BGP) — used from their own patched build.
- bird — routing daemon — "just install it".
- brctl (bridge-utils, spoken "VRCTL") — bridge setup — in Debian.
- iptables, ebtables — firewall rules — in Debian.
- TUN/TAP devices — virtual network devices in the kernel.
- ONIE — switch install environment — Open Compute Project, not Debian.
- BusyBox — small userland — used inside ONIE.
- ifupdown, ifupdown2 — network interface config tools — ifupdown in Debian; ifupdown2 was being packaged.
- Mako — Python templating library — used by ifupdown2.
- switchd — Cumulus's closed ASIC daemon — not in Debian.
- switchdev, netdev — kernel interfaces for switch chips and network cards.
- OpenDataPlane — data plane API for SoCs — mentioned by an audience member.
- kvm, Xen — virtual machines; KVM via apt-get, Xen not supported.
- Ansible, Puppet — configuration management — mentioned.
- sFlow, NetFlow, EVPN, VXLAN, MPLS — network features — status given in Q&A.
- mstpd — spanning tree daemon — modified for MLAG.
- ip rule — multiple routing tables for the management port.

## Open questions and things to verify
- ifupdown2 is in Debian today (our note); the talk only says it was being worked on in 2015.
- Cumulus was later bought by a large chip vendor and its direction changed; the 2015 figures (90% stock, 30,000 switches) are only as stated then (our note).
- "John was just filling in" near the end: the second person's name is UNCERTAIN.
- Does any OneMind hardware (Jetson, Pi 5) need a closed driver that would stop the box from booting without it? Worth listing (our note).
- The speaker's company is implied by the product; the talk does not spell out his job title.

## One line from the talk
"The CLI is bash."
