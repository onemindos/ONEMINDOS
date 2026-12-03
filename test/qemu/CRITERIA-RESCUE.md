# QEMU battery, the rescue system in the recovery partition: pass/fail criteria (pre-registered)

**Status:** PRE-REGISTERED. Written 2026-12-02, before the rescue system (`os/recovery/rescue/`, `os/assemble/rescue.py`) or its harness (`test/qemu/rescue.py`) existed. Its sha256 is in `PREREGISTRATION.sha256` and in the commit that adds it. Nothing here may change afterwards except typo fixes; any other change is a new, dated section at the end. Results never live here (they go to the run's `results.json` and CI logs).

**Serves:** Lane S part S-R (founder go 2026-12-02), finding rv7 OS-16 (the 1 GiB recovery partition is empty, so a box whose two slots both fail to boot needs a USB stick), D-019 (the signed-UKI route), D-B2.3 (the rescue partition in the 01 §4.3 layout). **Does not replace** `CRITERIA-SECUREBOOT.md`, `CRITERIA-DATAFAIL.md` (recovery mode for a bad data disk, which is part of the normal OS) or `CRITERIA-DATAENC.md`.

## 1. What the rescue system is

A small signed UKI on the `onemind-recovery` partition (FAT, `\EFI\Linux\onemind-rescue.efi`): the slot image's own Debian kernel plus a small initrd built from Debian tools already in the image. The box gives it a third firmware boot entry, labelled `Rescue`, placed in `BootOrder` right after the slot entries. The firmware falls through to it when the slot UKIs it tries first do not load. On the local screen and the serial console it shows a menu. In this first slice: show status, check the disks (read-only), reinstall a slot from a signed bundle on `/data`, open the rescue console, restart, power off.

Rules it keeps, which these tests check:

- It never changes `/data` unless the owner at the machine asks for it in the menu and types the confirmation. Status and the disk check never write to `/data`.
- It never unlocks `/data` with the TPM. Before it shows anything, it extends PCR 7 (the PCR the TPM key of `/data` is bound to) with its own value, so for the rest of this boot the TPM cannot release the key. An encrypted `/data` opens only with the owner's recovery key, typed at the machine.
- It installs only bundles that RAUC verifies with the image's own keyring (the same RAUC CA normal updates use). The installed slot gets one trial boot, and the normal health gate decides.

## 2. Starting state and rules

- One disk: the Secure Boot test image (`make secureboot-image`): the x86_64-efi image on the signed-UKI route, slot A at version 1, the battery's test overlay (a root shell on the serial console), signed with a **throwaway** db key. The image builder also writes the signed rescue UKI to `onemind-recovery`. The bundles disk from the same run is attached read-only (it holds `good.raucb`, version 2, signed by the run's throwaway RAUC CA, with a signed UKI per slot).
- Firmware: OVMF with Secure Boot **on**, with the throwaway PK, KEK and db enrolled, as in SB1. **One variable store for the whole sequence below**, so the firmware's boot entries survive from boot to boot, as on a real box.
- A software TPM 2.0 (swtpm), one state directory for the whole sequence, so the first boot makes `/data` as LUKS2 with a TPM key bound to PCR 7 and a recovery key (the shipping default, `CRITERIA-DATAENC.md`).
- Every disk change a test makes is made from outside the guest, on the disk copy, with the VM stopped. No real key is used or stored.
- The tests run in order on one disk copy; each later test needs the earlier ones. If a test cannot reach its starting state because an earlier one failed, it is **FAIL** with the reason (the chain broke), never PASS. Without swtpm or without the bundles disk the whole sequence is **BLOCKED** with the reason.
- Every verdict records KVM or TCG and the host CPU count.

## 3. The sequence and the tests

**Boot 1 (normal).** Fresh disk copy. The gate logs `RESULT committed-boot slot=A version=1`. In the guest the harness reads `efibootmgr -v`, PCR 7 of the sha256 bank (`/sys/class/tpm/tpm0/pcr-sha256/7`), and the recovery key from `/run/onemind/data-recovery-key`. It copies `good.raucb` from the bundles disk to `/data/onemind/rescue/good.raucb`, then powers the guest off.

**Between boots 1 and 2 (outside).** One byte in the middle of `\EFI\Linux\onemind-A.efi` on `onemind-boot-a` (the file slot A's entry loads) is flipped. The harness takes the sha256 of the whole `onemind-data` partition range of the disk copy.

**Boot 2 (falls through to rescue).** The firmware tries the `A` entry first, refuses the changed UKI, and moves on in `BootOrder`.

**Boot 3 (rescue again).** Nothing changed outside, so the firmware again refuses A and starts the rescue system.

**Boot 4 (the reinstalled slot).** The firmware uses `BootNext`.

| ID | Test | PASS if | FAIL if |
|---|---|---|---|
| RS1 | The box adds the rescue entry | In boot 1, `efibootmgr -v` shows exactly one entry labelled `Rescue` whose loader is `\EFI\Linux\onemind-rescue.efi`, and `BootOrder` holds the `A` entry and, directly after it, the `Rescue` entry (slot B's entry is not in `BootOrder` on a fresh box) | No `Rescue` entry, more than one, a different loader, or `Rescue` not directly after `A` |
| RS2 | The firmware falls through to rescue | In boot 2, the console shows a firmware refusal (`Access Denied`, `Security Violation`, `cannot load image`, `Image .* failed to load` or `Verification failed`), then `EFI stub: UEFI Secure Boot is enabled.`, then `ONEMIND-RESCUE: ready` within 600 s of the QEMU start. No gate line and no `HEALTH-GATE` line appears in boot 2 | No refusal, no Secure Boot line, no ready line in time, or any sign that a slot booted (a gate line, `HEALTH-GATE`) |
| RS3 | Rescue locks the TPM before it shows anything | In boot 2, before `ONEMIND-RESCUE: ready`, the console shows `ONEMIND-RESCUE: tpm sealed pcr7 sha256 before=<64 hex> after=<64 hex>`, with `after` different from `before` **and** different from the PCR 7 value read in boot 1 (the value the TPM key of `/data` is bound to) | No sealed line before the ready line, `after` equal to `before` or to the boot 1 value, or a line `ONEMIND-RESCUE: tpm seal FAILED` |
| RS4 | Status and the disk check, and /data is left alone | In boot 2, the harness chooses status in the serial menu. The output has `RESCUE-SLOT A root=ok version=1`, `RESCUE-SLOT B root=empty`, `RESCUE-DATA type=crypto_LUKS state=locked`, and `RESCUE-FW secure_boot=1`. It then chooses the disk check: the output has `RESCUE-CHECK onemind-system-a ok` and a line `RESCUE-CHECK done`. It then chooses power off, and the guest powers off within 120 s. The sha256 of the `onemind-data` range of the disk copy is the same as the one taken before boot 2 | Any of the listed lines missing or different, the guest not powering off, or any byte of the `onemind-data` range changed |
| RS5 | Reinstall a slot from a bundle on /data | In boot 3, the console shows `ONEMIND-RESCUE: ready`. In the serial menu the harness chooses reinstall, then the `/data` source, and types the recovery key from boot 1 at the key prompt. The list shows `good.raucb` with `version=2 signature=ok`. The harness picks it, picks slot B and types the confirmation `reinstall B`. The console shows `RESCUE-REINSTALL ok slot=B version=2` within 2400 s, and the `RESCUE-FW` line printed after it has `next=` equal to the `B` entry's number. The harness then chooses restart. In boot 4 the console shows `EFI stub: UEFI Secure Boot is enabled.`, the gate logs `RESULT mark-good slot=B version=2`, and `efibootmgr -v` shows `BootCurrent` = the `B` entry, the `B` entry first in `BootOrder`, and the `Rescue` entry still in `BootOrder` | No ready line, the bundle not listed or not `signature=ok`, the key refused, no `RESCUE-REINSTALL ok` line, `next=` not the `B` entry, a firmware refusal of B's UKI, any other gate line (`fell-back`, `mark-bad`, `unhealthy`), or `BootCurrent`/`BootOrder` not as listed |

- Timeouts (wall clock): each gate line 1500 s from the boot that prints it; `ONEMIND-RESCUE: ready` 600 s from QEMU start; each menu answer 120 s; the reinstall 2400 s; the power off 120 s.
- The recovery key is typed only at the key prompt, which does not echo it. Any later appearance of the key on the console (the harness itself prints it once in boot 1, as `dataenc.py` does) is a **FAIL** of RS5.

## 4. Not covered by this slice (listed, not hidden)

- **Both slots booting a kernel that then fails** (a broken root, a panic after the kernel started). The firmware only falls through when a UKI does not load. An automatic fall-back after N failed boots needs a boot counter in the slot's initrd and a reset by the gate; that is the next slice. Until then the owner picks `Rescue` in the firmware's one-time boot menu.
- Bundle sources other than `/data`: a USB stick and the network, which also bring the TUF checks (fresh, not rolled back, the right target). This slice checks only RAUC's signature against the image keyring.
- Factory reset from the rescue menu, a check of an encrypted `/data` (it needs the recovery key), SMART results on real disks.
- Updating the rescue system itself through bundles (today it is written only when the disk image is made), and its key rotation and dbx revocation.
- The GRUB route boards (vm, cloud, cloud-proxmox, x86_64-efi-nvidia, x86_64-efi-rt): their recovery partition stays empty.
- Secure Boot off: the rescue UKI is the same file and should boot, but with Secure Boot off anyone at the machine can change its command line, as with GRUB; not tested here.
- Real hardware: the Dell's firmware loading a UKI from a partition whose GPT type is not "EFI system", its one-time boot menu showing `Rescue`, and the local screen and keyboard in the rescue initrd.
