<!-- SPDX-License-Identifier: Apache-2.0 -->
# virtme-ng: quickly test a kernel from Debian

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=mEiGuiT8S2w |
| Event and speaker | DebConf25 (named in the archive link); speaker introduced as Helen Koike (spelling may be wrong) |
| Length | 21 min |
| Area | test |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — a quick way to smoke-test a kernel (including arm64 and our real-time variant) before a full image boot, but not a replacement for our QEMU batteries |

## The answer first
virtme-ng ("vng") boots a kernel in a throwaway QEMU virtual machine in seconds. It reuses your own computer's files as the guest's disk, so no VM image is built. For us it is a cheap first check for a kernel package, before the slower full-image boot tests T1 to T5.

## What the talk says
- [01:43] Testing a kernel the old way means installing it on your own machine and rebooting. A crash then costs you the machine and the logs. A normal VM is safer but brings many chores: where to compile, how to copy the kernel in, how to build the initramfs, how to share test code, how to keep clones from drifting apart [04:08].
- [10:12] virtme-ng is a small tool for running a kernel inside QEMU for kernel developers. "vng-build" builds the kernel from source with a minimal config if none exists. Plain "vng" boots it [10:27].
- [13:28] It borrows the host's root files and puts an overlay on top (overlayfs). Anything changed inside the guest is thrown away and the host is not touched [13:44]. Workshop attendees who edited files inside the guest later found the change missing on the host [14:06], so it is worth knowing.
- [12:47] You can instead pass a folder as the guest root, or pick another CPU type such as arm64, if the matching QEMU is installed [13:03].
- [14:46] Kernel packages: you can pull the kernel out of a .deb with dpkg and boot it, or hand vng a URL to a Debian kernel .deb. The speaker says this part is work in progress [15:51]. Planned: take a package name, and use the Debian cloud image as the base instead of Ubuntu's [16:45]. By default it downloads Ubuntu kernels and the Ubuntu cloud image [15:21].
- [17:14] Uses: teaching first kernel patches (cut from two four-hour workshops to under two hours), tests that need no special hardware, and CI. The live demo hit a kernel panic in init, which the speaker guessed came from her own tinkering the day before [11:48].
- [18:05] Debian's Salsa CI does not yet allow nested virtualization, which blocks automated kernel tests there. Under questions: to get files out, share a folder; the read-write option exists but is not recommended [19:33]. The package is in Debian unstable with very few installs [18:35].
- [20:04] Asked whether the Salsa limit is the GitLab runners or missing bare-metal hosts, the speaker was unsure and thought it was mostly a matter of enabling it on the machines.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Try vng as a 1-minute smoke test of a kernel .deb (amd64 and arm64) before the full QEMU battery | Adapt | CI on GitHub Actions, kernel and RT variant, QEMU T1-T5 | Fast feedback for kernel changes; arm64 runs under emulation, so it checks boot only, not real boards (our note) |
| Do not use it to test our image, A/B updates or Secure Boot | Not for us | RAUC, Secure Boot, LUKS/TPM tests | It skips GRUB, the initramfs path and the real disk, which are exactly what those tests check (our note) |
| Watch for the Debian-kernel URL and package-name features to land | Watch | Kernel test automation | Still unfinished; self-hosted runners may allow nested virtualization where Salsa does not (our note) |

## Debian packages, tools and commands named
- virtme-ng (vng, vng-build, vng -r, --arch, --root, --rw, --verbose)
- qemu (qemu-system, KVM, virtio), overlayfs
- dpkg (to extract a kernel from a .deb), GRUB, initramfs, vmlinux
- Salsa (Debian GitLab), popularity-contest

## One line from the talk
"Demos are like that."
