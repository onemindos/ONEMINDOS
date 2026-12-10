<!-- SPDX-License-Identifier: Apache-2.0 -->
# USB installer for x86_64 PCs (`installer-x86_64`)

**Serves:** the founder's request of 2026-11-12 (every deployment boots straight into OneMind), D-007, brief 30 B2. **Tests:** `test/qemu/CRITERIA-INSTALLER.md` (I1–I8, pre-registered), `test/unit/test_installer.py`, `test/unit/test_installer_secureboot.py`.

> **Explain it like I am the founder**
> Flashing a disk image with a USB adapter works, but a Beelink's NVMe drive sits inside the box. The installer is the usual way around that (Ubuntu, Proxmox and Home Assistant OS ship one): you write **one stick**, boot the PC from it, pick the internal disk, type `ERASE`, and the stick copies OneMind onto the disk, checks every byte, and restarts into OneMind. The stick itself is never changed, so it works again on the next box.

## Use it

1. `make installer BOARD=installer-x86_64` → `out/installer-x86_64/onemind-installer-amd64-<version>.img` (about 1 GB of data; write it to any 4 GB+ stick with balenaEtcher, Raspberry Pi Imager or `dd`).
2. Boot the PC from the stick (Beelink: F7 at power-on for the boot menu). A stick built from a signed-UKI image boots with Secure Boot on or off; an older GRUB stick needs it off. To give the PC OneMind's Secure Boot keys, see [Secure Boot](#secure-boot) first.
3. The screen (and the serial console) shows the disks it can install to. The stick itself, read-only disks, mounted disks and disks smaller than the image (32 GiB) are listed as "not offered".
4. Pick the disk, pick the role (`hub`, `worker`, `leaf`, or `setup` to choose later in the browser). Only when the firmware is in Secure Boot setup mode, it asks whether to enrol OneMind's keys. Type **`ERASE`**. Anything else writes nothing and goes back to the menu.
5. It writes, verifies, sets the role, points the firmware's next boot at the new disk and reboots. Pull the stick when it says so (if you do not, the firmware boot entry it set still boots the disk).

From another computer on the same network, `http://onemind-installer.local:8080/` (or the address the menu prints) shows the same choice. An install from that page needs the **8-digit one-time code** shown on the PC's screen; five wrong codes turn the page's installs off until the stick is rebooted. Anyone on your LAN can otherwise see the page, so only boot the installer on a network you trust.

## Optical media in the hardware lab

After producing a signed lab image under `out/image-x86_64-efi/`, run `make installer-iso BOARD=installer-x86_64`. The build writes a UEFI-bootable ISO and `SHA256SUMS` to `out/installer-x86_64-iso/`. It uses generated rehearsal keys and the verified payload from the lab image. The signed UKI mounts the read-only ISO9660 root by label and the installer reads the payload from its usual path. Verify the checksum and boot the ISO with lab trust enrolled in a disposable OVMF guest before mounting it through AMT.

## What it checks (why the install can be trusted)

| Step | Check |
|---|---|
| Before writing | The compressed image on the stick has the sha256 recorded when the stick was built (`payload.json`); build.sh only packs an image whose sha256 matches the image build's `SHA256SUMS`. |
| While writing | The decompressed stream must be exactly the image size and hash to the image's sha256. All-zero blocks are **zeroed on the disk** (`BLKZEROOUT`), never skipped, so old data cannot survive inside the new filesystems. |
| After writing | The disk's cache is dropped and the whole image range is read back; its sha256 must equal the image's again. The console prints `verified sha256=…`. |
| Then | The GPT backup header moves to the real end of the disk and `onemind-data` grows to fill it (`e2fsck` + `resize2fs`; if that fails the box still works at 32 GiB and a warning is printed). |
| Role | `onemind.conf` on the new disk's ESP gets `role = …` and is read back; `onemind-firstboot` applies it at the first boot (docs/leap/core/IMAGES.md §3). |

## What is on the stick

| Part | Contents |
|---|---|
| ESP (FAT, volume id `4F4E-4955`, not the images' `4F4E-454D`) | Signed-UKI stick: `EFI/BOOT/BOOTX64.EFI` is one signed UKI (kernel, initramfs, command line), plus `onemind-keys/` (the public certificates as `.cer` and `.esl`, for a firmware's "import key from file" screen). GRUB stick (image without `db.crt`): GRUB built from the stick tree's own `grub-efi-amd64-bin`, its `grub.cfg`, the kernel and initramfs. Both: `README.txt` |
| `onemind-installer-root` (ext4, mounted read-only; `/var` and `/tmp` in RAM) | Debian 13 from the same pinned snapshot as the images (`os/rootfs/debian.args`): kernel, systemd, `gdisk`, `e2fsprogs`, `mtools`, `zstd`, `efibootmgr`, Python 3 for the menu and page, avahi. `/usr/share/onemind-installer/payload/`: the zstd-compressed `onemind-x86_64-efi-<version>.img` and `payload.json` |

No root password and no login: tty1 and the serial console run the installer menu instead of a login prompt. **No private key is on the stick.** It carries public certificates only (`/usr/share/onemind-installer/secureboot/`: `PK.crt`, `KEK.crt`, `db*.crt`). Setup mode needs no signature, which is why PK and KEK can stay offline.

## Files

| File | What |
|---|---|
| `board.yaml` | arch, target board (`x86_64-efi`), GRUB target, ESP volume id |
| `Containerfile` | the live tree (Debian 13, pinned base digest and snapshot) |
| `build.sh` | tree + image → stick image (GPT: ESP, read-only root); runs in the tools container |
| `rootfs/usr/lib/onemind-installer/onemind_installer.py` | menu, LAN page, install + verify |
| `rootfs/usr/lib/onemind-installer/sb_enrol.py` | Secure Boot: firmware state, signature lists, the ordered writes, read-back, put-back |
| `rootfs/usr/lib/systemd/system/` | `onemind-installer@tty1`, `@ttyS0` (menus, one shared lock) and `onemind-installer-web` |

## Not done yet (tracked)

- **arm64 installer:** the Containerfile and program already take `arm64` (kernel and GRUB packages switch on `TARGETARCH`); a `installer-arm64` board.yaml with `target_board: arm64-efi`, `grub_target: arm64-efi`, `efi_binary: BOOTAA64.EFI`, `console=ttyAMA0` and an AAVMF run of the battery are still to do.
- **Secure Boot on real firmware:** the steps below are UNVERIFIED until the Dell session and a Proxmox VM on the R530 (work item Q). Release keys for the stick come with Lane S part S-CD and the ceremony.
- **Turning Secure Boot on later on an installed box:** the owner command `onemind secureboot status|enrol` is a separate PR.
- **Real hardware:** run on the Beelink as part of kit LT-X86-01 (QEMU results only so far).
- **Whiptail-style screen:** the menu is plain text on every console, which is also what the QEMU battery drives.

## Secure Boot

**In plain words.** With Secure Boot on, the PC's firmware only starts boot files signed by a key in its `db` list. Who may change `db` is decided by `KEK`, and who may change `KEK` by one platform key, `PK`. A firmware with no PK is in **setup mode**: it takes new keys without a signature and does not enforce Secure Boot. The installer uses that moment.

**What the installer does** (`sb_enrol.py`, founder decision D-019):
1. The menu prints `secure boot state=` with one of `setup`, `on`, `off`, `unsupported`, `no-efi`. Only in `setup` does it ask "Enrol OneMind's Secure Boot keys". The LAN page shows the same choice as a checkbox. A dev stick with throwaway keys says so and defaults to no.
2. After the write is verified, it first checks that the installed boot file is signed by a db key on the stick. If not, it enrols nothing.
3. It writes **db** (OneMind's db certificates plus the firmware's own `dbDefault`, which holds Microsoft's keys), then **KEK** (OneMind's plus `KEKDefault`), then the firmware's own **dbx** revocation list if it has one, and **PK last**. Writing PK ends setup mode.
4. It reads each one back. If any write fails or reads back wrong, it puts back every variable it changed, prints `secure boot: not enrolled (<reason>); OneMind installs with Secure Boot off`, and still finishes the install.
5. On a real PC with no `dbDefault`/`KEKDefault` it refuses to enrol. With OneMind's keys alone, a graphics card's firmware (signed by Microsoft) could stop showing a picture at power-on. A virtual machine has no such cards, so there it goes on with OneMind's keys only.

Then the first boot seals the TPM in its final state (Secure Boot on), the order `os/secureboot/README.md` asks for.

**Assumed, needs Zeus:** Microsoft's keys stay enrolled next to OneMind's (`KEEP_VENDOR_KEYS` in `sb_enrol.py`); PK and KEK stay offline; Secure Boot is optional per box.

### Dell all-in-one (UNVERIFIED: menu names differ per model and BIOS version)

1. Power on and press **F2** for BIOS setup. Set a BIOS admin password if there is none (it stops anyone turning Secure Boot off later).
2. Open **Secure Boot**. Under **Expert Key Management**, turn on **Custom Mode**, then choose **Delete All Keys**. Apply and exit. The firmware is now in setup mode.
3. Press **F12** at power-on and boot the OneMind stick.
4. The menu shows `secure boot state=setup`. Pick the disk and role, answer **yes** to the Secure Boot question, type `ERASE`.
5. Look for `secure boot: enrolled db, KEK, PK (vendor keys kept: …)`. If it says `not enrolled`, the box still installs, with Secure Boot off; the line says why.
6. After the reboot, check in BIOS setup that **Secure Boot Enable** is on. Some Dell BIOS versions may need it switched on by hand (UNVERIFIED).

If the installer's writes are refused, the BIOS can import the keys by hand: the stick's ESP has `onemind-keys/` with each certificate as `.cer` and `.esl`. Import db first, then KEK, then PK. Keep Microsoft's keys: use "append", not "replace".

### Proxmox VM (UNVERIFIED on PVE 9)

1. Create the VM with `--bios ovmf --machine q35` and an EFI disk **without** Microsoft's keys: `qm set <vmid> --efidisk0 <storage>:1,efitype=4m,pre-enrolled-keys=0`. That EFI disk starts in setup mode. With `pre-enrolled-keys=1` it holds only Microsoft's keys and refuses OneMind's boot files.
2. Attach the stick image as a USB or SATA disk and boot it.
3. Answer **yes** to the Secure Boot question. A VM usually has no `dbDefault`, so the line says `OneMind keys only (virtual machine without factory keys)`.
4. Or enrol from the Proxmox host instead, as the QEMU tests do: `virt-fw-vars --inplace <efidisk file> --set-pk <guid> PK.crt --add-kek <guid> KEK.crt --add-db <guid> db.crt --secure-boot` with the VM stopped.

### Undo, and what can go wrong

- **Undo:** in the firmware, "Restore factory keys" puts Microsoft's keys back, or turn Secure Boot off. OneMind then boots with Secure Boot off. /data survives, but the TPM sees a different PCR 7, so the box asks for the recovery key once.
- **Firmware that will not enter setup mode or hides custom keys:** install with Secure Boot off; nothing is lost.
- **Other boot sticks** (rescue, other OS) stop booting while Secure Boot is on, unless Microsoft's keys were kept and the stick is signed by them.
- **Firmware that wants a signed PK even in setup mode:** the write is refused, put back, and the box installs with Secure Boot off (UNVERIFIED which firmware does this).
