<!-- SPDX-License-Identifier: Apache-2.0 -->
# Automate Debian installation over the network (many computers at once)

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=DZ_PmMi1TDc |
| Event and speaker | DebConf20 (from the archive listing); the speaker's name is garbled in the transcript (UNCERTAIN, possibly "Sumanita"); the title is in Malayalam |
| Length | 36 minutes |
| Area | inst |
| Transcript source | local speech-to-text (errors in names and terms are possible; large parts are garbled) |
| Worth for OneMind | 2 — the outline (PXE boot plus an answer file) is useful for the lab, but the transcript is too damaged for detail |

## The answer first
The talk shows installing Debian on many lab machines with no one at the keyboard. A machine boots from the network, fetches the installer, and reads a preseed answer file from a web server. Much of the audio is lost, so treat this as an outline only.

## What the talk says
- [01:47] The setting is a lab of 30 or 40 machines on one local network, where clicking through the installer on each is too slow.
- [02:36] His test setup is a desktop on a wired home network with a KVM virtual machine as the target.
- [06:34] Preseed (a text file that answers every installer question in advance) is served from a web server (he shows an http address ending in preseed) and its address is given to the installer at boot.
- [14:15] Network boot (PXE, where a computer loads its start-up files over the network) needs a DHCP side that points to the boot file, a TFTP server (33:16, 33:28) and a web server for the large files (25:43). The exact split is partly garbled.
- [17:19] iPXE is an open-source (GPL) boot program that is more capable than plain PXE. It can show a boot menu (16:13); loading files over HTTP is likely but UNCERTAIN because the audio is garbled. A "chainload" step hands a basic PXE client over to iPXE.
- [18:25] dnsmasq runs as a "proxy DHCP": it adds boot information without replacing the existing DHCP server on the network.
- [25:07] The web server holds three things: the Linux kernel, the initial RAM disk, and a filesystem image of the installer. The iPXE menu script points to them. (The exact file names are partly garbled; UNCERTAIN.)
- [21:53] The iPXE firmware file can be built from source from the iPXE project site, then served by the TFTP server.
- [30:41] Q and A: preseed also works for Ubuntu and Debian-family spins; Red Hat family systems use Kickstart instead. [31:28] An audience question asks about conditions such as "if the partition is over 20 GB"; the speaker says his talk is basic and promises a link to example preseed files, with no worked answer in the audible text.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep a netboot plus preseed path in mind for installing many lab boxes at once | Watch | Signed installer image, hardware lab | (our note) Useful for the Dell R530 VMs and any batch of test machines; real owners will use the USB installer. |
| Use a preseed-style answer file for unattended installs of the signed installer | Adapt | Installer | (our note) Debian already supports this natively, so wire it rather than build our own. Netboot must still verify the signed image. |

## Debian packages, tools and commands named
- debian-installer with preseed (preseed.cfg)
- dnsmasq (proxy DHCP), tftpd-hpa (UNCERTAIN, heard as "TFTP-HPA")
- iPXE, PXE, TFTP, DHCP
- A web server (nginx named once, UNCERTAIN)
- Debian 10 netboot files (vmlinuz, initrd, squashfs)
- KVM for testing; Kickstart (Red Hat) mentioned for comparison

## One line from the talk
None used; the transcript is too garbled for a reliable quote.
