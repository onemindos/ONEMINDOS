<!-- SPDX-License-Identifier: Apache-2.0 -->
# Debian on Chromebooks: What's New and What's Next?

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=-LaynzExq9E |
| Event and speaker | The speaker gives his first name as Alper (surname garbled in the captions, UNCERTAIN). The archive link in the transcript header shows DebConf24 (2024). He says he gave an earlier talk "two years ago" at a Kosovo DebConf. |
| Length | 20 min |
| Area | hw |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — useful background on non-standard ARM and x86 boot paths and initramfs size limits, but Chromebooks are not our target hardware |

## The answer first
This is a status report on running Debian on Chromebooks, which boot in a non-standard way. It gives OneMind little directly. The useful parts are lessons on ARM64 device support: find the right kernel config options, keep the early boot image (initramfs) small, and keep non-free firmware out of installer images.

## What the talk says
- [00:23] The speaker works on Debian support for Chromebooks and helped enable the ARM64 graphical installer. He has sent fixes to Linux, PipeWire (spoken as "PyPyre", UNCERTAIN), PulseAudio and the systemd hardware database.
- [01:12] Chromebooks use Google's own bootloader on top of coreboot (open firmware). They do not boot a kernel the normal UEFI way, so Debian needs special handling.
- [01:57] His tool, depthcharge-tools, builds the special kernel image the Chromebook firmware needs. Another Debian developer sponsored it into Debian, and he later gained maintainer and upload rights. One command builds the image.
- [03:03] He added an installer step that writes that image to disk, and a partitioner helper for the special Chrome OS boot partition, so the Debian installer can set up a Chromebook.
- [04:11] A netboot installer image for these devices was proposed. Three problems: the partitioner chose MBR when the firmware needs GPT (partition table types), the payload size limit was too small, and test builds cannot include non-free firmware, so a blank partition was added for users to add it.
- [06:50] Kernel support is the slow part: finding which kernel config options each chip needs (MediaTek MT8173, MT8183, MT8186 and Rockchip RK3399), then getting them into Debian. A tool reads the device tree and lists the needed drivers.
- [09:26] The initramfs (early boot disk image) must hold the right modules but stay small because of firmware size limits. He avoided graphics modules by using the coreboot framebuffer, and fixed initramfs-tools so it adds only the modules the current system needs (the modules=dep setting). He also got Chrome OS drivers and a faster device-tree parse into dracut-ng.
- [09:44] Picking modules per device is hard: device-tree boards have module dependencies that are not declared and only show up at runtime, and the kernel fw_devlink feature added trouble. [11:48] On old ARMv7 models the kernel unpacks itself over the firmware's load region, leaving about 12 MB instead of 16 MB.
- [13:37] Status: x86 Chromebooks work best, since free firmware exists and a community supports them. RK3399 boots Debian netinst almost fully. Newer MediaTek chips have display, sound and module-order bugs. Qualcomm SC7180 is broken.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep the initramfs small and use only modules the board needs (hostonly style) | Adapt | Image build, arm64 boards (Pi 5, Jetson) | (our note) The talk does this for tight firmware size limits; the same trick fits any board with odd hardware |
| Compare Debian kernel config to a working vendor config to find missing options (device-tree driver lister) | Watch | Arm64 board bring-up | Helps when a new board boots but a device is missing |
| Keep non-free firmware out of the base image and add it as a separate, tracked layer | Take | Image build, licence tracking | (our note) The talk keeps non-free firmware out of the installer image and adds it as a separate partition |
| Chromebook support itself | Not for us | Hardware list | Not a stated target; the effort is large |

## Debian packages, tools and commands named
- depthcharge-tools (and its installer component), partman helper for Chrome OS partitions
- debian-installer, netboot images, initramfs-tools, dracut
- coreboot, U-Boot, device tree (DTS), PostmarketOS
- systemd hwdb, PipeWire/PulseAudio UCM, Plymouth

## One line from the talk
"But Chromebooks are very non-standard in how they boot."
