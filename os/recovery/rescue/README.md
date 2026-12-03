<!-- SPDX-License-Identifier: Apache-2.0 -->
# The rescue system: OneMind's "recovery mode", like a phone's

**What it is for.** A box has two system slots, A and B. If both fail to start, the box needs help that does not
depend on either of them. Until now that help was a USB stick (rv7 OS-16). The rescue system lives on the 1 GiB
`onemind-recovery` partition, so it is always on the box.

**Which boxes have it.** Boxes on the signed-UKI boot route (x86_64-efi, D-019). A *UKI* (unified kernel image) is one
EFI program that holds the kernel, a small starter filesystem (the *initrd*) and the kernel command line, all signed
together. The GRUB-route boards (vm, cloud, cloud-proxmox, x86_64-efi-nvidia, x86_64-efi-rt) keep an empty partition.

**Spec:** [test/qemu/CRITERIA-RESCUE.md](../../../test/qemu/CRITERIA-RESCUE.md) (RS1-RS5, pre-registered).

## How it is built

`os/assemble/rescue.py`, called by `assemble.py disk` when the disk is signed (`--sb-key/--sb-cert`):

- The kernel is the slot image's own Debian kernel.
- The initrd holds only programs that are already in the image (copied with their libraries), the drivers for disks,
  file systems, the TPM and keyboards, and the scripts in this folder. So the rescue system's RAUC, keyring and RAUC
  configuration are the image's own: a bundle the box trusts is a bundle the rescue system trusts.
- It is signed with the same db key as the slot UKIs and written as `\EFI\Linux\onemind-rescue.efi` to a FAT file
  system labelled `RESCUE` on `onemind-recovery`.
- Left out on purpose: every TPM library and the TPM unlock plugin. The rescue system cannot unseal anything.

## How the box finds it

`os/rauc/onemind-efi-entries` runs at every boot of a slot. When it sees the `RESCUE` file system it creates a firmware
boot entry labelled `Rescue` and puts it in `BootOrder` right after the first slot entry. If the firmware refuses the
slot's UKI (a broken or wrongly signed file), it moves on to the next entry: the rescue system, before any other disk.
RAUC only moves slot entries when it commits an update, so `Rescue` stays where it is.

The owner can also pick `Rescue` in the firmware's one-time boot menu (often F12).

## What it does when it starts (`init`)

1. Mounts the kernel file systems and loads its drivers.
2. **Locks the TPM.** It extends PCR 7 with its own value. A *PCR* is a TPM register that can only be added to, never
   set, until the next reset. The key of an encrypted `/data` is bound to the value PCR 7 has in a normal boot, so after
   this step the TPM refuses to release it for the rest of this boot. If this fails, the menu says so and the rescue
   console stays closed.
3. Names the partitions (`/dev/disk/by-partlabel/...`) from the kernel's own partition names.
4. Starts the menu on every console of the kernel command line: the local screen and the serial port.

## The menu (`onemind-rescue`)

| Key | Does | Writes to a disk? |
|---|---|---|
| s | Status: each slot's version and whether its UKI is there, /data's type and lock state, Secure Boot and boot entries | No |
| c | Check the disks: `e2fsck -n`, `fsck.fat -n`, `btrfs check --readonly`, SMART health | No |
| r | Reinstall a slot from a signed bundle in `/data/onemind/rescue/` | Only after the owner types the recovery key and `reinstall A` or `reinstall B` |
| x | Rescue console (a root shell) | Whatever the owner does there |
| b / p | Restart / power off | No |

**Reinstall, step by step.** The owner types the recovery key (it is not shown). `/data` opens read-only. Each bundle is
checked with `rauc info` against the image's keyring and shown with its version. The owner picks one, picks the slot and
types the confirmation. Only then does `/data` open for writing. RAUC writes the slot's root and boot partition and the
trial marker, and gives the new slot one trial boot (`BootNext`). After the restart the normal health gate decides,
exactly as after a normal update.

Why RAUC is told a slot is "booted": RAUC always writes the slot that is *not* booted. The rescue system is not a slot,
so it tells RAUC (on a private copy of the kernel command line) that the other slot is booted.

## Not built yet (next slices)

- Automatic fall-back after N failed boots of a kernel that starts and then fails (needs a boot counter).
- Bundles from a USB stick or the network, with the TUF checks (fresh, not rolled back, the right target).
- Factory reset from this menu; checking an encrypted `/data` from inside.
- Updating the rescue system itself through bundles (today it is written only when the disk image is made).

## UNVERIFIED until CI's KVM battery or real hardware

- Everything at runtime: the RS1-RS5 run on CI is the first boot of this code.
- That the raw TPM command works on real TPMs (the unit test checks its bytes against the TPM 2.0 spec).
- That RAUC 1.15.2 installs with a "booted" slot taken from a bind-mounted command line, and keeps `Rescue` in
  `BootOrder` when it commits.
- That a Dell's firmware loads a UKI from a partition whose GPT type is "Linux", not "EFI system", and lists `Rescue`.
