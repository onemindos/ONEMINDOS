<!-- SPDX-License-Identifier: Apache-2.0 -->
# FAIme web service hands-on workshop

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=ZzwyQTgcNls |
| Event and speaker | DebConf25 (from the recording archive name); Thomas Lange, author of FAI (speech-to-text wrote "Thomas Langer") |
| Length | 37 |
| Area | inst |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 (lowered from 3: mostly a hands-on workshop for a public web service; the useful parts are the class idea and PXE resets) — FAI is Debian's own mass-install tool and the Debian cloud team uses it; useful for lab provisioning and as a design check, but it does not replace our A/B image |

## The answer first
FAI (Fully Automatic Installation) installs Debian on many machines from plain-text config files. FAIme is a web page where anyone can order a custom installer, live or cloud image built with FAI.
For OneMind it is not a replacement for our read-only A/B image, which we assemble ourselves from pinned snapshots.
The most useful thing: borrow FAI's ideas (a "class" system per machine role and a readable disk layout file) for our hub/worker/leaf roles, and consider FAI's network (PXE) install to reset test boxes in the hardware lab.

## What the talk says
- [00:47] FAI means fully automatic installation. It began as network install for bare-metal servers, then added virtual machines, install media, chroots (a mini system inside a folder), live images and cloud images. Debian's cloud team builds the official cloud images with it.
- [01:34] Design goal from the start: admins adjust plain-text config files instead of accepting a default install.
- [02:00] FAIme brings this to end users as a web service. Choices are kept simple: picking a language also sets time zone and keyboard. You choose stable or testing (oldstable was removed recently), a desktop, extra package names, and an optional post-install script.
- [04:02] Install images take one to three minutes to build; live and cloud images five to seven. The server runs one job at a time, so jobs queue.
- [05:30] Advanced options include adding an SSH public key for root (passwordless login) and partitioning with LVM (flexible volume layer) or a separate home partition.
- [06:14] FAIme can make a stable installer with the backports kernel (a newer kernel for new hardware), which the official Debian installer cannot do, per the speaker.
- [07:07] How an install ISO is built: debootstrap plus a Perl wrapper around apt-get; first a partial package mirror of everything needed (download only), then the "nfsroot" (the small Debian system that runs during install), the mirror and a config space of about 20 to 40 readable files, all put on one bootable ISO.
- [09:08] FAI uses its own shell and Perl scripts, not the Debian installer. Partitioning uses an fstab-like file: sizes such as "10 GB up to 20 percent of disk", Btrfs, LVM, software RAID and encryption.
- [10:09] The class system: scripts assign each machine classes (for example per department, or "XFCE"), and package lists and settings hang off classes.
- [11:20] Building uses custom scripts, not live-build. arm64 support was added to the ISO script about half a year earlier, but the web page does not offer it; he says he still lacks hardware to test (the word is garbled, possibly RISC-V, UNCERTAIN). FAI uses dracut (not initramfs-tools) for the initrd.
- [13:05] Derivatives: you can add one extra public repository (people add Proxmox's). Ubuntu is offered, Linux Mint is coming. Pinning needs your own FAI server.
- [15:00] Without a given password, the job's random ID becomes the password; you should change it, or give a password hash instead.
- [16:40] Scripting: an "API URL" can be driven with curl. Q&A on reproducibility: images differ each build; the speaker says it is not a priority and names squashfs and the dracut initrd as likely obstacles.
- [18:53] UEFI and legacy boot both work; GRUB starts the install and the installed system shows a normal Debian boot entry.
- [22:59] Safety note: a FAI ISO booted without touching anything starts the install after a short GRUB timeout and erases the disk.
- [23:44] The same control scripts run whether you install from ISO, PXE (network boot) or a raw disk image. With PXE no ISO is needed; dracut can fetch the root image over HTTP(S) or CIFS instead of NFS.
- [29:08] The plain FAI demo ISO is not fully automatic: it shows a menu to choose what to install. A FAIme-built ISO installs with no input.
- [31:19] Demo of the "simple" example config: class scripts ordered by number, .var files for shell variables, a disk_config example, and package lists with logic on classes (skip if class X, add for an architecture). Compared to debian-installer preseeding, the speaker calls preseed partitioning ugly and hard to debug. He keeps shell rather than TOML on purpose.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Model hub / worker / leaf differences as named classes that select packages and settings | Adapt | Image assembly, roles | FAI's class idea is a proven, readable way to vary one base image per role (our note) |
| Use FAI's PXE network install to wipe and reinstall lab VMs on the Dell R530 | Watch | Hardware lab, test batteries | Same scripts for ISO and network install; fast resets for T-series tests (our note) |
| Keep our own mmdebstrap-based A/B image instead of switching to FAI | Not for us | Image build, RAUC updates | FAI makes classic installs; we need read-only root, A/B slots and reproducible builds (our note); the speaker says reproducibility is not a priority for FAIme |
| Never ship a default password tied to a job ID; take an SSH key or a hash at setup | Take | Installer, first boot | FAIme uses the job's random ID as the default password and only tells users to change it; our setup should demand owner credentials (our note) |
| Note dracut vs initramfs-tools choice when we build UKIs and TPM unlock | Watch | Boot, LUKS2 TPM unlock | FAI picked dracut; our TPM-unlock path must match whichever initrd tool we use (our note) |
| Point technical users to FAIme for a quick plain Debian test install of old PCs | Not for us | — | Handy, but not part of our product (our note) |

## Debian packages, tools and commands named
- fai (FAI, Fully Automatic Installation) — mass installer driven by config files — Debian project tool; Debian cloud images built with it
- FAIme — web service front end for FAI — run by the speaker
- debootstrap — builds a minimal Debian system — in Debian
- apt-get (download-only mode) — used to make a partial mirror — in Debian
- dracut — initrd builder used by FAI instead of initramfs-tools — in Debian
- initramfs-tools — Debian's default initrd builder — mentioned
- live-build — Debian live image tool — mentioned, not used by FAI
- squashfs — compressed read-only file system on the ISO — mentioned
- GRUB, UEFI, PXE, NFS, LVM, Btrfs, software RAID — boot and disk technologies mentioned
- debian-installer preseed — answer file for the standard installer — compared unfavourably for partitioning
- fai-kvm — speaker's wrapper to test installs in QEMU/KVM (name UNCERTAIN)
- curl — used to call the FAIme API URL

## Open questions and things to verify
- The talk gives no detail on Secure Boot with custom keys for FAI-built media; how it would interact with our owner-key setup is unknown (our note).
- FAIme's server runs one job at a time; this is a property of that public service, not of FAI itself.
- Whether FAI's disk config can create LUKS2 volumes bound to a TPM; the talk only says "crypt" in general (our note).
- arm64 support on the FAIme web page may have been added after the talk; check current state.
- The claim that the official installer cannot use the backports kernel is the speaker's; verify for Debian 13.
- Name of the KVM wrapper script ("fai-kvm") and the example config folder ("simple") are as heard; UNCERTAIN.
- Whether a person in the Q&A mentioned an RPM-based distro (Rocky) as supported: classes named Rocky appear in the demo, but support level is not stated.

## One line from the talk
"I want to keep it simple, stupid."
