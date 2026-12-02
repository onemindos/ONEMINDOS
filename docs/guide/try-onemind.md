# Try OneMind

**Status: in progress (Lane L).** The trial images and this page are being built together. The download links are not published yet; this page describes how the trial will work so you know what to expect.

You can run the real OneMind OS inside a virtual machine (a VM, a pretend computer running in a window) on your Mac or Windows PC. It is the real OS, not a demo: a clean box with honest empty states and the first-boot wizard. Nothing in it is sample data.

## What you need

| Resource | Minimum |
|---|---|
| Memory | 4 GB RAM given to the VM |
| Processor | 2 cores |
| Disk | 40 GB free |

## 1. Download

Pick the image for your computer. Every download comes with a checksum and a signature, so you can check it is the file we built.

| Your computer | Image | Opens with |
|---|---|---|
| Mac with Apple silicon | UTM bundle (arm64 image) | UTM |
| Windows or Linux PC | OVA | VirtualBox or VMware |
| Windows PC with Hyper-V | VHDX | Hyper-V |
| Proxmox or QEMU | qcow2 | Proxmox or QEMU |

## 2. Import

Double-click the file. Your VM app opens and imports it as a new machine. Give it the resources in the table above, then start it.

## 3. First boot

The box starts and shows the first-boot wizard. You set the owner, and you are asked to save your recovery kit. After that you land on an empty hub: every app says plainly that nothing is set up yet.

You can install real apps from the Market and try them.

## 4. Pair your phone by QR

Open the OneMind phone app and choose to add a box. Scan the `onemind-join:v2` QR code shown on the box. No typing is needed. Your phone and the VM must be on the same local network, and the VM network must be set to bridged so the phone can reach it.

## Going further

Later steps in Lane L add a "Trial box" banner and an easy reset, then moving your trial box to a real one with box export and import, and an optional starter kit that adds layouts only, never fake records.

See all the places OneMind runs on the [surfaces map](../roadmap/surfaces.md).
