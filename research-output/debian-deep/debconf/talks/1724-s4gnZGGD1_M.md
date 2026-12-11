<!-- SPDX-License-Identifier: Apache-2.0 -->
# boot loaders

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=s4gnZGGD1_M |
| Event and speaker | Not stated in the talk (the archive link in the transcript header points to DebConf9, 2009). Speaker not named. |
| Length | 53 minutes |
| Area | boot |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 1 — a 2009 debate on old BIOS boot loaders (Lilo, GRUB 1 and 2, Syslinux); little applies to our UEFI, Secure Boot and TPM design. |

## The answer first
The talk asks whether Debian should drop Lilo and keep one boot loader. It covers only PC BIOS boot and ends with no decision. For OneMind it gives little. The one useful idea is the "boot a new kernel once, then fall back" feature, which is what our A/B update rollback needs.

## What the talk says
- [01:40] The speaker explains the old BIOS boot path: the first sector of a disk carries a small program (the speaker says only about 500 bytes), so a loader has very little room. The talk covers only PC (x86) machines, not Macs or other CPUs.
- [10:42] Lilo is described as unmaintained upstream (last release 2007). GRUB 1 ("grub legacy") is also no longer really maintained. GRUB 2 is the newer one but is not finished, and Syslinux/Extlinux is small and Linux-only.
- [14:46] Design difference: Lilo stores raw disk sector numbers of the kernel, so overwriting a kernel without re-running Lilo makes the machine unbootable. GRUB reads the file system at boot time, so it is harder to break.
- [18:34] Wish list for any loader: pick a kernel, edit kernel options, boot single-user mode, load big initramfs files, boot a new kernel only once, offer memtest, and be easy to configure and well documented.
- [33:36] Boot-once matters for remote servers. The group says GRUB can do it with a saved default entry, though reports say it is unreliable in some setups.
- [40:52] Where Lilo still wins: everything on LVM (disk volumes), since Lilo needs no LVM knowledge in the loader. GRUB 2 was still working on LVM and RAID support.
- [42:34] A tool called mbootpack bundles a Xen hypervisor, a kernel and an initrd into one file that Lilo can start.
- [45:14] Idea from the audience: use GRUB 2 for the installer CD in a couple of years. Concern: typing boot options is harder for blind users than at the Syslinux prompt.
- [50:37] A participant notes GRUB 2 can look inside ISO files on a USB stick, pull out the kernel and initrd and boot them.
- [38:05] Conclusion: GRUB 1 stays the default for now; postpone the decision. A summary was to be sent to the mailing list (at [52:09]).
- [44:09] Benefit of mbootpack: it makes a copy of kernel plus initrd owned by the boot system, so a kernel package update does not make the machine unbootable.
- [23:55] The kernel package's hook that re-ran Lilo after a kernel install had just been removed as too buggy, so an automatic boot-loader update on kernel install was seen as needed.
- [28:08] Someone reports that GRUB 2 only just began to get boot-password support; without it people would keep GRUB 1.

## What OneMind should do with it
| Action | Verdict | Part of our OS | Why |
|---|---|---|---|
| Keep "boot a new entry once, then fall back to the old one" as a must-have of our update design | Take | RAUC A/B update and GRUB | The same need as a health-checked rollback; our note: GRUB's `grub-reboot` and the grubenv file do this today. |
| Ignore BIOS-era loader comparisons (Lilo, Extlinux) | Not for us | Boot and trust | We use UEFI, GRUB and Secure Boot with owner keys. |
| Keep a memtest entry for old x86 PCs | Watch | Old-PC support and the recovery kit | Cheap way to tell a bad RAM stick from a software bug. |

## Debian packages, tools and commands named
- lilo, grub (legacy), grub2, syslinux, extlinux, isolinux
- memtest86, mbootpack, Xen
- initramfs / initrd, LVM, RAID, ISO loopback boot
- the `savedefault` setting in GRUB

## One line from the talk
"Postpone the decision to next year."
