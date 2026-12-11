<!-- SPDX-License-Identifier: Apache-2.0 -->
# Debian as Live Netboot System on Top of existing Infrastructure

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=EWG7zGH6Ufo |
| Event and speaker | MiniDebConf Regensburg 2021 (from the recording's archive path); Andreas Mundt, a high-school teacher and maintainer of di-netboot-assistant |
| Length | 60 min |
| Area | boot |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — a clear, working recipe for booting Debian over the network with stock Debian tools; useful for our lab and installer, plus a Secure Boot warning |

## The answer first
A teacher made a whole school lab boot Debian over the network, into RAM, without touching the Windows disks. He used only standard Debian parts: di-netboot-assistant, Debian Live images built with live-build, GRUB over the network, NFS or HTTP for the system image, and SSSD with PAM modules for logins.
For OneMind this is a ready model for booting test boxes and the installer over the network in our hardware lab.
The single most useful lesson: GRUB's HTTP network module could not be used with Secure Boot in Debian at the time, because Debian's signed GRUB did not include it. Check this before we plan any Secure Boot network boot.

## What the talk says
- [02:24] The speaker teaches IT trainees. His new school ran Windows with a disk imaging system; the old Linux lab was badly kept. He wanted Linux without changing the existing setup.
- [06:09] The lab PCs had 16 GB of RAM, enough to run a system from memory. Benefits: no install, no local maintenance, no clash with the Windows bootloader, any PC works. USB sticks were tried by a colleague but were tiring to refresh and easy for students to tamper with. Network boot scales to any number of PCs.
- [09:18] Flow: the PC network-boots (PXE: the firmware loads a boot program from the network), loads GRUB, and shows a menu to start the local disk or a live system from the server.
- [11:10] Setup: existing LDAP directory (central user accounts) and Samba Windows shares stay. A new TFTP server (a very simple file transfer protocol for booting) serves GRUB for UEFI. The only change to the old network is telling DHCP to point PXE clients at the new server, which is easy to undo.
- [12:20] The system image can be downloaded whole, which is slow for a full room, or mounted read-only over NFS (network file system), so PCs fetch only what they use and cache it in RAM.
- [13:37] TFTP can drop packets when many PCs start at once. Loading GRUB's HTTP module lets kernel and initial RAM disk (initrd: the small first-stage system) come over TCP, which is more reliable.
- [15:45] di-netboot-assistant, maintained by the speaker, is a script that sets up a TFTP tree and boot menu, for Debian installers of several releases and, added by him, for Debian Live ISO images: mount the ISO in its tree and run its rebuild-menu command. For speed, the squashfs image (the compressed read-only system file) can be served by plain HTTP or shared over NFS, chosen with boot parameters.
- [21:35] Debian Live (a Debian sub-project) builds live images; its documentation explains netboot images. You can build your own image with your package list, desktop tweaks, auto-login and build "hooks" (scripts run during the build).
- [24:30] Logins use SSSD (connects Linux logins to a central directory) against the existing LDAP. Persistent home folders use SSHFS (a folder mounted over SSH), chosen because a live image cannot hold per-machine keys safely. pam_mount (mounts folders at login) also attaches the Windows shares. On the home server pam_mkhomedir (makes a home folder at first login) creates homes on demand for over a thousand students.
- [29:54] Practical limits: students get root, so each lab should sit in its own VLAN (separated network segment). A boot parameter hides the SATA disks so nobody wipes Windows by mistake. SSHFS handles hard links badly. A long-known bug: the GNOME keyring daemon tests a hard link by its inode number; over SSHFS the number differs, so it loops and fills the home folder with about 65,000 files. A bug report and patch exist.
- [34:27] Virtual machines live on a USB stick; a small script bind-mounts it into libvirt's folders, so a student's VMs follow them to any PC.
- [35:47] Kernel boot line: a host name built from the MAC address using GRUB's scripting, live-boot options, locale and keyboard, optional swap, the NFS server address, the SATA-disable option, and time zone. A second variant copies the whole squashfs into RAM so the network cable can be pulled after boot. Menu: GNOME live (the default), KDE live, a colleague's own image with extra non-Debian tools, a minimal no-desktop image (NFS or RAM), local disk, Wi-Fi setup, and preseeded installers (answers given in advance so the install runs unattended).
- [43:35] For networking lessons, each live image carries a VM template with three network cards: macvtap (VM appears directly on the real network), NAT to the host, and an unconnected bridge for linking VMs. Students boot the same image inside the VM and watch its traffic with Wireshark or tcpdump.
- [50:04] Future: every lab in its own VLAN, maybe Debian on the disk with Windows in VMs. Secure Boot did not work yet: Debian's signed GRUB core did not include the HTTP module, and GRUB cannot check signatures of separately loaded modules. Ubuntu builds it in; a Debian bug report exists.
- [53:37] Q&A: images are rebuilt by a small script running lb clean, lb config and lb build when the config changes, not yet on a timer. The writable layer on top of the read-only NFS root is handled by Debian Live itself. Students get sudo, which the lessons need.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Netboot lab VMs and spare PCs from one server using di-netboot-assistant (TFTP + GRUB menu) | Adapt | Hardware lab (R530 VMs), installer testing | Debian-native, one DHCP change, easy to undo; lets us boot many test boxes with no USB sticks |
| Fetch kernel and initrd over HTTP instead of TFTP when many machines boot | Take | Lab netboot, future fleet installs | The talk saw TFTP drop packets under load |
| Before promising Secure Boot network installs, check whether Debian 13's signed GRUB includes the HTTP and network modules | Watch | Secure Boot, signed installer | Talk says it did not at the time. (our note) With our own keys we sign our own GRUB, so we may be able to build it in ourselves |
| Offer a "boot into RAM" recovery or demo image (whole squashfs copied to memory) | Adapt | Recovery kit, demo boxes | Lets an old PC try OneMind without touching its disk, matching our "old PCs" audience |
| Use the "hide local disks" boot option for try-before-install mode | Adapt | Installer, live demo | Stops accidental wiping of the owner's existing system. (our note) Exact parameter not stated; likely a libata option, verify |
| Use SSSD + pam_mkhomedir for box logins against a directory if we add central accounts | Watch | Identity (hub serving leaves) | Stock Debian path for directory logins; not needed while each box has local users |
| Avoid SSHFS for home folders | Not for us | Storage | Hard-link and inode bugs break GNOME login |
| Build images with live-build | Not for us | Image build | We build with pinned mmdebstrap, read-only root and RAUC; live-build is a different model. Its netboot docs are still worth reading |

## Debian packages, tools and commands named
- di-netboot-assistant — sets up a TFTP boot tree and menu for installers and live images — Debian package, maintained by the speaker
- live-build (lb clean, lb config, lb build) — builds Debian Live images — from the Debian Live project
- live-boot — boot-time scripts for live images, handles the writable overlay — part of Debian Live (the talk calls it "liveboot")
- GRUB (EFI) with its http module — bootloader; network fetching — Debian's signed build lacked the HTTP module then
- TFTP server, DHCP — network boot basics — the talk does not name the exact packages
- iPXE — network boot firmware — seen on screen in the demo
- squashfs — compressed read-only filesystem for the image
- NFS — network file system for the read-only root
- SSSD — logins against LDAP — used
- libpam-mount (pam_mount) and pam_mkhomedir — mount shares and create homes at login — used
- sshfs — SSH-mounted folders — used, with hard-link limits
- libvirt, macvtap, Wireshark, tcpdump — VMs, VM networking and traffic capture
- gnome-keyring — keyring daemon with the SSHFS loop bug

## Open questions and things to verify
- Whether the HTTP module is now inside Debian's signed GRUB images; the talk is from 2021. (our note) Check the grub2 package in Debian 13 and the bug the speaker mentions.
- The exact boot parameter used to disable SATA ports is not readable in the transcript. UNCERTAIN.
- Exact live-boot parameters for NFS root and RAM copy are only partly heard ("netboot nfs", server IP). (our note) In live-boot these are netboot=nfs, nfsroot= and toram/fetch=; verify in its manual.
- The transcript renders the authentication tool and SSHFS oddly ("SSSH file system", "ta-mount"); corrected to SSSD, SSHFS and pam_mount.
- The GNOME keyring SSHFS bug may be fixed by now. Not relevant unless we use SSHFS homes.
- (our note) How would netboot fit our read-only root and RAUC A/B model? A netbooted box has no A/B slots; it is a lab or installer tool, not a production mode.

## One line from the talk
"Maybe you don't need the hard drive."
