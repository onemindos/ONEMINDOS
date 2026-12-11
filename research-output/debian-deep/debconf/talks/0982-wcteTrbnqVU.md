<!-- SPDX-License-Identifier: Apache-2.0 -->
# di-netboot-assistant: Install Debian in your LAN

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=wcteTrbnqVU |
| Event and speaker | DebConf18 (from the archive link in the header); speaker introduced as Andreas Mundt, a school teacher and former physicist |
| Length | 22 min |
| Area | inst |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — a ready Debian tool for network-booting installs on our lab, plus the idea of running configuration at the end of install |

## The answer first
The package di-netboot-assistant downloads the official Debian installer images, checks their signatures, and sets up a network-boot menu. For OneMind this is a cheap way to install many test boxes in the Dell R530 lab or on old PCs. The "run Ansible at the end of the install" idea is a pattern we can copy in spirit.

## What the talk says
- [03:45] Network install basics: a machine asks the network for a boot file over DHCP, then downloads it over TFTP (a simple file transfer). Old BIOS machines and UEFI machines need different boot files, set on the DHCP server.
- [05:21] di-netboot-assistant is an old Debian package that fetches and organises installer files and builds a boot menu. The speaker added signature checks, UEFI support, a record of when each image was installed, and automatic package tests (probably autopkgtest, UNCERTAIN).
- [07:02] One command installs several releases (his demo used stable and testing; the list also offers Ubuntu) onto the TFTP server. Booting a PC then shows a menu to pick one.
- [09:18] Preseeding means giving the Debian installer its answers in advance through a file fetched by URL, so the install runs with no questions. An example file ships in the package (language, partitions, SSH key).
- [11:22] Complex setup in preseed is hard to test. His idea: at the very end of the install, run "ansible-pull" (fetch a playbook from a Git repo and apply it). One shot gives the final system, and the same config can later update running machines.
- [15:26] His example setups: an "install box" (DHCP, package cache, TFTP), a kiosk PC that resets on reboot, and a small home "cloud box". Playbooks are published for others to adapt.
- [17:42] ARM: he found that the u-boot board loader can read PXE-style menus, so an ARM board netbooted from the same menu and loaded kernel, initrd and device tree (DTB).
- [19:20] Non-free firmware: a new command toggles firmware into the installer's initial ramdisk per release, for PCs whose network or graphics card needs it. iPXE support was asked about and the answer was "not known".

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Use di-netboot-assistant on the lab server to boot test installs by network | Take | Hardware lab (Dell R530, VMs), QEMU batteries | Debian-native, signature-checked, no USB sticks |
| Copy the pattern "install minimal, then apply config from a Git repo at first boot" (our note on how) | Adapt | Installer image, first-boot setup | Fits our kit and box-role setup, but we would use our own signed config, not ansible-pull from the internet |
| Check the firmware toggle and ARM u-boot menu for Pi 5 and Jetson netboot | Watch | arm64 boards, non-free firmware | Only tested on one board by the speaker |
| Do not use stock Debian installer preseed as our product installer (our note) | Not for us | Signed installer image | Our installer is a signed image, not a generic Debian one |

## Debian packages, tools and commands named
- di-netboot-assistant (commands: di-netboot-assistant install, firmware toggle)
- tftpd-hpa or similar TFTP server (UNCERTAIN, only "TFTP server" said)
- DHCP server
- preseed (debian-installer answer files)
- ansible, ansible-pull
- autopkgtest (UNCERTAIN, transcript says "auto-package tests")
- u-boot, PXE, UEFI, DTB
- Git, Salsa

## One line from the talk
"The better they are, the better you can work with them."
