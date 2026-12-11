<!-- SPDX-License-Identifier: Apache-2.0 -->
# Debian on Network Storage Devices and Other Devices

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=XhAeW_7_MuU |
| Event and speaker | DebConf9 (from the archive link); speaker introduced as "Martin Mittelmeier" (name as captioned, UNCERTAIN spelling) |
| Length | 47 min |
| Area | hw |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — a 2009 ARM board porting story; the lessons about headless install, bootloader safety and rescue paths still fit our arm64 boards |

## The answer first
This is how Debian was brought to small ARM storage boxes with no screen and no keyboard. The devices are obsolete, but the method may help our Raspberry Pi 5 and Jetson work (our note; the talk covers only small ARM storage boxes): install over the network, never touch the bootloader, require mainline kernel support, and plan a rescue path from day one.

## What the talk says
- [01:40] Network-attached storage (NAS) boxes are full small computers with enough storage for real Debian, unlike routers. They are cheap, quiet and power-efficient, so they make good home servers.
- [03:00] Two example devices: the old, slow, popular "slug" (32 MB RAM, firmware flashable over the network, which gave a rescue route) and (from [05:20]) the new 1.2 GHz, 512 MB "plug" computer, sold as a developer kit with a serial and JTAG port (a JTAG port lets you reflash a bricked bootloader). The chip maker had started to support mainline Linux and open documentation, which made the platform attractive.
- [10:00] Supported devices were grouped by chip family (Intel IOP, Marvell Orion, Marvell Kirkwood), with several brands in each.
- [12:50] To add a device you need a serial console to see boot, working support in the mainline kernel (the kernel team refuses big vendor patch sets), and ideally a friendly vendor. Reverse engineering the firmware format is the slow part.
- [14:20] Users get a firmware image made by Debian that holds the Debian installer. After flashing, the box starts the installer, reads its old network settings, runs an SSH server and waits. The user logs in over SSH and does a normal install. Two helper tools: one reads the old network config (the speaker calls it "old-sys preseed"), and "flash-kernel" writes the kernel and RAM disk to flash or builds a bootable image on disk.
- [17:40] Rules: do not change or replace the bootloader (one wrong flash bricks the box), allow going back to the original firmware, require no manual steps. [20:58] A hook in flash-kernel (for initramfs-tools) writes the root disk into the RAM disk because the vendor boot setup passes a wrong root setting.
- [28:00] Support problems: missing DNS or gateway left the installer waiting for input nobody could answer; users expected a different fallback IP; a second disk changed disk names (fixed by using UUIDs); a RAM disk once grew too big for flash (caught in unstable, never in a stable release); "it always worked and now will not boot" with no console to see why, perhaps a file system check.
- [33:40] Big lesson: manual step-by-step instructions fail, even simple ones. [34:00] The installer is a small netboot image that downloads parts from the network, so an old image breaks when the archive moves on; for months no working image existed, so he published a tarball with simple steps and got many support mails. He credits the installer for Debian's popularity on these devices. Wishes: a rescue system in flash (one idea [36:40]: a small OpenEmbedded system in flash that uses kexec to boot Debian from disk), SSH inside the RAM disk (also for typing a disk passphrase), install-to-flash, and x86 devices that boot from flash.
- [22:35] On ARM the bootloader hands the kernel a machine ID, but vendors often reuse a bogus value from the development board, so Debian registers a real ID and overrides what the bootloader passes. The installer also picks the device from the machine string in /proc/cpuinfo [26:45].

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Make every arm64 box (Pi 5, Jetson) installable and recoverable with no screen: network or serial first, never a manual command list | Adapt | Signed installer image, arm64 boards | His main lesson; our non-technical owners cannot follow manual steps |
| Offer a tiny SSH-in-initramfs step so the LUKS passphrase or recovery key can be entered remotely when TPM unlock fails | Adapt | LUKS2, recovery kit | His idea; Debian has dropbear-initramfs (our note) |
| Do not modify the board's bootloader outside our signed A/B path; keep a way back | Adapt | RAUC A/B, Secure Boot | The talk's rule is to leave the bootloader alone so a wrong flash cannot brick the box; our A/B wording is our note |
| Only support boards whose kernel support is in the mainline Debian kernel | Take | Hardware lab, arm64 boards | He found vendor kernels unsupportable; applies to Jetson (our note) |

## Debian packages, tools and commands named
- debian-installer, base-installer, udebs, netboot images, preseed
- flash-kernel, initramfs-tools (hook), u-boot, kexec
- SSH server in the installer, network console in the kernel (netconsole)
- OpenWrt and OpenEmbedded (as comparisons); UUID-based disk naming

## One line from the talk
"Manual instructions don't work."
