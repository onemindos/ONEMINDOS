<!-- SPDX-License-Identifier: Apache-2.0 -->
# Building virtual machines with KVM, QEMU and LibVirt

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=jSS8_B6mBTg |
| Event and speaker | DebConf21 (online); speaker gives his first name as "Fernand"/"Fernão" (speech-to-text, UNCERTAIN), a technology consultant from Curitiba, Brazil |
| Length | 97 min |
| Area | test |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a beginner's tour of desktop virtual machines; a long first half is politics and security opinion, and our QEMU test batteries already go further |

## The answer first
This is a home-user introduction to running virtual machines on Linux with KVM, QEMU and libvirt. OneMind already boots images in QEMU, so the technical part is mostly confirmation. A few small habits (disk format, snapshots, test networks, PXE) are worth noting for the hardware lab.

## What the talk says
- [07:15] Defines terms: a virtual machine is a whole simulated computer; the "hypervisor" is the program that watches over all guests. KVM turns the Linux kernel itself into one.
- [14:50] Real speed came around 2005, when Intel and AMD added CPU virtualization features. They must be switched on in the firmware settings of the host.
- [16:00] Virtual machines can leak, for example through the Spectre and Meltdown CPU flaws, and a hijacked hypervisor controls every guest.
- [18:00] About 23 minutes of opinion on privacy, closed hardware, encryption backdoors and supply-chain attacks. It is the speaker's view, not Debian guidance.
- [41:20] KVM is the kernel module, QEMU is the program that emulates the machine, libvirt is the common management layer (virsh on the command line, virt-manager as a window, GNOME Boxes as the simplest tool). Machines can move between hosts.
- [56:00] Disks: raw is simple, qcow2 supports snapshots. Preallocate with fallocate rather than dd. A qcow2 disk can be mounted on the host through NBD (network block device). An encrypted disk was shown too.
- [60:30] Snapshots are like an undo button, internal (inside the disk file) or external (a separate file with the original made read-only).
- [62:55] Networking: a bridge makes a guest look like a real machine on the LAN; NAT or "host-only" keeps guests private. Libvirt runs one dnsmasq per virtual network ([67:06]). The speaker built his own bridge and NAT with iptables rules because libvirt's own network setup conflicted with his laptop's network manager, and left libvirt's default network inactive. Guests can also boot over PXE (network boot) from a server he runs.
- [47:00] A small command diagnoses whether the machine can use KVM. If it fails, the KVM kernel modules may need loading. The user should be in the kvm and libvirt groups ([49:11]).
- [75:15] The virtual firmware can be BIOS or UEFI. He says virtualizing ARM needs UEFI firmware and is less transparent ([72:13]); he did not demo it.
- [95:22] A dnsmasq setting can hand out fixed IP addresses by MAC address, so a guest is easy to find.
- [68:00] Uses: testing ISO images (including own images over PXE, [68:44]), testing OpenWrt before a real router, packaging, clean development, hostile software. Demos at [83:00]-[87:00] booted Tails, OpenWrt, FreedomBox and a fully free Arch Linux.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep test disks as qcow2 so each QEMU boot test can start from a snapshot or an overlay | Adapt | QEMU boot batteries T1-T5 | Cheap reset between runs (our note: qemu-img backing files do this) |
| Use libvirt on the Dell R530 lab for named VMs, virtual networks and host-only test nets | Watch | Hardware lab | Libvirt is the Debian native way to manage lab VMs; Proxmox may already cover it (our note) |
| Try PXE network boot of our installer image in a lab VM | Watch | Signed installer image, hub/worker/leaf | Shows the installer without a USB stick |
| The politics and encryption opinions | Not for us | none | Not about building the box |

## Debian packages, tools and commands named
- qemu-system (qemu-kvm), qemu-img, libvirt (libvirt-daemon), virsh, virt-manager, gnome-boxes
- EDK II (named as "EFI development kit"; the Debian package name ovmf is our note), a free BIOS heard as "cBIOS" (probably SeaBIOS, UNCERTAIN)
- dnsmasq, iptables, NBD (cryptsetup is our note; the disk encryption command was not named)
- fallocate; qcow2, raw and vmdk disk formats
- OpenWrt, FreedomBox, Tails (guests in the demos)

## One line from the talk
"It's almost like a control Z for machines."
