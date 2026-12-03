# Secure Boot and signed UKI (S-13; #148: both slots, rollback, board option)

**What this is, in plain words.** When a PC starts, its firmware (UEFI) can refuse to run any program that is not
signed by a key the owner put in the firmware ("Secure Boot"). OneMind OS adds two signed files to its boot path:
the GRUB boot program and one **UKI** (unified kernel image) per slot. A UKI is a single EFI file that holds the
kernel, the initrd and the kernel command line. Because the command line is inside the signed file, nobody at the
boot menu can add `init=/bin/sh` to get a root shell. Without Secure Boot, anyone with a keyboard can.

Boot chain (`--boot efi` + `--sb-key/--sb-cert`; since Lane S part S-B this is what `make image BOARD=x86_64-efi`
builds by default, `SECUREBOOT=0` still builds the GRUB route, and the other boards stay on GRUB):

    UEFI firmware (db = owner key)
      -> BootNext (one trial boot of a new slot) or else the first good entry in BootOrder:
         entry "A" -> \EFI\Linux\onemind-A.efi on onemind-boot-a   (signed UKI: root=PARTUUID of system-a, rauc.slot=A)
         entry "B" -> \EFI\Linux\onemind-B.efi on onemind-boot-b   (signed UKI: root=PARTUUID of system-b, rauc.slot=B)
      -> no entries yet (new box, firmware reset): the fallback file EFI/BOOT/BOOTX64.EFI = the signed slot-A UKI

There is no boot loader to attack: the firmware starts the signed UKI itself, and the firmware's boot entries are
the slot switch. **How a slot gets chosen, in plain words.** RAUC (the update tool) has an `efi` backend
(`bootloader=efi` in `/etc/rauc/system.conf`): it does not write a GRUB file, it edits the firmware's list of boot
entries with `efibootmgr`. After `rauc install` it sets **BootNext** to the new slot: the firmware starts that entry
once and then forgets it. If that boot comes up healthy, the health gate runs `rauc status mark-good`, which moves
the entry to the front of **BootOrder** (the permanent list). If the new slot crashes, hangs (the watchdog resets
the box) or the power goes, BootNext is already used up, so the next start goes to the old slot at the front of
BootOrder, and the gate's "fell-back" mode marks the trial bad. A slot counts as good while its entry is in
BootOrder. Under GRUB a new slot gets three tries; under the efi backend it gets one.

**Why not keep GRUB as the slot picker?** Tried under OVMF Secure Boot on 2026-11-21 with Debian's GRUB 2.12, signed
and with its modules built in. Chainloading a signed UKI fails twice over: `error: shim_lock protocol not found`,
and with `--disable-shim-lock` `error: verification requested but nobody cares`. GRUB only chain-loads under Secure
Boot through shim (Microsoft-signed, a different trust story than owner-held keys). So the selector must be the
firmware (RAUC's efi backend, as the hardware lab proved) or systemd-boot, not GRUB.

## How to build and test it (the default on x86_64-efi since Lane S part S-B)
- `make image BOARD=x86_64-efi` builds the signed-UKI route: RAUC's efi backend and one signed UKI per slot, signed
  with a **throwaway db key** made in the build container and deleted afterwards (the public `db.crt` stays next to
  the image). The board's `boot: efi` line in `board.yaml` sets this default (`Makefile`, `SECUREBOOT ?=`).
  `SECUREBOOT=0` builds the GRUB image instead. The vm, cloud, cloud-proxmox, GPU (`x86_64-efi-nvidia`) and realtime
  (`x86_64-efi-rt`) boards have no `boot:` line and stay on GRUB. The two routes have different RAUC compatible
  strings (`onemind-x86_64-efi` and `onemind-x86_64-efi-uki`), so an update never crosses routes.
- **Secure Boot itself is optional on this route.** The signed UKI also boots with Secure Boot off and in setup mode
  (SB8, SB9), so a box can turn Secure Boot on later without a re-install.
- `make secureboot-test` builds a test image on the same route and runs SB1-SB9 under OVMF with throwaway
  PK, KEK and db keys: signed chain boots (SB1), changed, wrongly signed and unsigned UKIs are refused (SB2-SB4),
  update to slot B boots B's own signed UKI (SB5), a bad update (health gate rejects it) rolls back to A (SB6), a
  slot B that panics at boot gets exactly one try and rolls back to A (SB7); with Secure Boot off the route boots and
  updates (SB8) and it boots in setup mode (SB9).
- The normal battery (`make battery`, `make firstboot`, `make bootlock`) still runs the GRUB route until Lane S part
  S-K ports it to firmware boot entries.

## What the code does today
- `os/assemble/uki.py`: build a UKI with `ukify` (systemd 257 in Debian 13) and sign it with `sbsign`.
- `os/assemble/assemble.py tree --boot efi`: RAUC's `efi` backend in `/etc/rauc/system.conf` (no `grubenv`,
  `efi-use-bootnext=true`, boot partitions as `[slot.efi.N]` with `parent=rootfs.N`, from `os/rauc/efi-slots.conf.in`),
  the first-boot unit `onemind-efi-entries` (`os/rauc/`) that creates the firmware entries `A` and `B` before the
  health gate, and the gate's reader for slot state in firmware variables (`os/gate/gate-slot-env-efi`, installed as
  `/usr/lib/onemind/gate-slot-env`). The gate's trial logic is unchanged. `efibootmgr` is in the amd64 package list.
- `assemble.py disk --sb-key K --sb-cert C` (needs a `--boot efi` tree): one signed UKI per slot, both in one boot
  image on `onemind-boot-a`; `onemind-boot-b` stays empty until the first update (a stray entry "B" then fails to
  load instead of starting a kernel with no root); slot A's UKI is also the ESP fallback file.
- `assemble.py bundle --sb-key K --sb-cert C --work W`: the bundle carries the release's signed UKIs as
  `[image.efi]` (`efi.vfat`), which RAUC writes to the target slot's boot partition together with its root.
  `assemble.py image --sb-key/--sb-cert` does all of this in one go.
- `make secureboot-test` (`test/qemu/secureboot.py`, criteria `test/qemu/CRITERIA-SECUREBOOT.md`): boots under
  OVMF Secure Boot with **throwaway test keys made inside the run** and checks SB1 (signed chain boots), SB2 (changed
  UKI refused), SB3 (UKI signed by an unknown key refused), SB4 (unsigned boot file refused), SB5 (after
  `rauc install` of a bundle with signed UKIs, slot B boots its own UKI with Secure Boot on and the gate commits it),
  SB6 (a bundle whose k3s fails: the gate marks B bad and the box is back on A) and SB7 (a bundle whose init exits:
  one panicking trial of B, then A with the gate's `fell-back` decision). CI runs it in the image workflow on a KVM
  runner.

## What the founder's signing ceremony must add (nothing here creates or stores a real key)

**Where each key lives is decided in one place only: [`os/update/KEYS.md`](../update/KEYS.md), "Secure Boot keys".**
The ceremony steps, in rehearsal form with throwaway keys, are in
[`os/update/CEREMONY.md`](../update/CEREMONY.md#secure-boot-keys-lane-s-rehearsal). The list below is what those
two files must cover.
1. **Make the keys offline**: a UKI/boot signing key and certificate (the `db` key) and, separately, PK and KEK.
   Keep them on a hardware token or an offline machine, with two backups in two places. Talos asks its owner for
   the same: a UKI signing key, a separate PCR signing key, and an optional PK/KEK/db enrollment set
   (docs.siderolabs.com/talos/v1.10/platform-specific-installations/bare-metal-platforms/secureboot).
2. **Sign in the release pipeline, not on the build workers**: only the release and nightly signing jobs call
   `assemble.py --sb-key/--sb-cert`, with the db key taken from a GitHub Environment that only `main` can use (the
   proposal in KEYS.md, so nightly updates can be signed without a person). No pull-request job and no build worker
   ever gets the key. A hardware signing service instead is a later option.
3. **Sign the UKIs that ride in the update bundle** at release time (`assemble.py bundle --sb-key/--sb-cert`),
   because the box never holds the key.
4. **Firmware enrollment, two modes**: (a) OneMind-keyed boxes: enroll our `db` certificate (setup mode + `.auth`
   files on the ESP, as Talos does); (b) **sovereign mode**: the owner enrolls their own keys and re-signs
   (D-009 note, Z-19 #148). OneMind boots without Microsoft's keys (there is no shim), but the plan in KEYS.md
   **keeps Microsoft's keys enrolled next to OneMind's**: graphics cards, docks and network cards carry firmware
   (option ROMs) signed by Microsoft's UEFI CA, and without that key some machines show no screen at power-on.
5. **Revocation and rotation**: a `dbx` plan for a leaked key, a yearly `db` rotation rehearsal, and a minimum-version
   rule so an old, validly signed UKI cannot boot on a newer root (SB-4, the gate's kernel/root version match).
6. **Real hardware check** on the Dell all-in-one and the R530 (their firmware may need setup mode toggled).
7. **What the ceremony must hand over, as a list:** the db key and certificate (signs every UKI); PK and KEK (key
   and certificate, offline); a **separate PCR signing key** and its public half (for the signed PCR 11 policy);
   the enrolment files (`PK`/`KEK`/`db` as `.auth` or `.esl`) for factory or setup-mode enrolment; a `dbx` entry for
   a leaked key; the written rotation runbook, which says every db or PK change moves PCR 7 and so needs the
   recovery key and a re-seal (TPM section above). The RAUC bundle signing key stays a separate key.

## TPM policy for the unlocked /data (PCR 7 changes when Secure Boot changes)
Today `data_encrypt.py` seals the /data key to **PCR 7 only** (`systemd-cryptenroll --tpm2-pcrs=7`); the recovery key is
the fallback. PCR 7 is the TPM register that records the Secure Boot state: whether Secure Boot is on, the PK, KEK, db and
dbx contents, and which db certificate approved each program the firmware ran (TCG PC Client platform firmware profile;
exact entries are firmware-dependent, UNVERIFIED on the Dell and the R530). Consequences, in plain words:
1. **Switching Secure Boot on or off, or changing any enrolled key, changes PCR 7.** A key sealed under the old value
   no longer unseals: the box asks for the recovery key. A normal release does **not** change PCR 7, because every UKI
   is signed by the same db key and PCR 7 records the certificate, not the file hash. Do not seal to PCR 4 or a raw PCR
   11 hash: they change on every update and differ between slots A and B.
2. **Encrypt after the route is final.** On a fresh install, enrol the keys first (Secure Boot on), then let first boot
   run `data_encrypt.py`, so the TPM key is sealed in the state the box will keep. Do not install on GRUB and switch later.
3. **A box that switches route** (GRUB image, Secure Boot off, to this route): reflash (the two routes have the same
   partitions, `onemind-boot-a` and `onemind-boot-b` are in every x86 layout, but they differ in what is on the ESP, in
   `/etc/rauc/system.conf`, in the bundle contents and in the RAUC compatible string, so a RAUC update cannot cross),
   restore /data from restic, or keep the disk and
   unlock once with the recovery key, then re-seal: `systemd-cryptenroll --wipe-slot=tpm2 --tpm2-device=auto
   --tpm2-pcrs=7 <data node>`. **Built (Lane S item G):** `data_encrypt.py` does this by itself. When the TPM refuses
   at start, it asks for the recovery key once, opens /data with it and re-seals (the new TPM slot is enrolled before
   the old one is wiped). It writes `/run/onemind/tpm-reseal.json` (no secret); the gateway copies it into the audit log
   once (`storage.tpm_resealed`). After a planned firmware change an administrator can run
   `sudo /usr/lib/onemind/data-encrypt reseal` at the box console. QEMU criteria: CRITERIA-DATAENC.md section 5 (E3, E9).
   **Turning Secure Boot on later on the same route** is a smaller change: no reflash, but PCR 7 changes, so the box
   asks for the recovery key once and then re-seals by itself.
4. **Key rotation and sovereign mode are planned PCR 7 changes.** Rotate the db key, or let an owner enrol their own
   keys, only with the recovery key at hand, and re-seal right after. The ceremony runbook must say so.
5. **Next step, designed below, not built:** a signed PCR 11 policy (see "Signed PCR 11 policy").
6. **What the owner is told.** Every start records the Secure Boot state in `/run/onemind/data-crypt.json`. The security
   screen and `onemind status` say it plainly (rv7 OS-05): Secure Boot off with a TPM seal protects a disk taken out of
   the box, not a stolen box (anyone can start another system on the same firmware and get the same PCR 7). Secure Boot
   on protects a stolen box too. A box that opens only with a typed key protects both.

## Signed PCR 11 policy (Lane S item H): design only, UNVERIFIED
**Why.** PCR 7 only proves "some program signed by an enrolled db key booted". Once Microsoft's keys stay enrolled next to
OneMind's (the assumed default), that is a long list of programs. A signed PCR 11 policy adds "and it was a genuine
OneMind UKI".

**How it works, in plain words.** The systemd stub inside each UKI measures the UKI's parts (kernel, initrd, command
line, os-release) into PCR 11 before the kernel starts. At build time `ukify build --pcr-private-key=<pcr key>
--pcr-public-key=<pcr pub>` works out the PCR 11 value each boot phase will have and signs it. It puts the signature
(`.pcrsig`) and the public key (`.pcrpkey`) into the UKI. On the box, `systemd-cryptenroll --tpm2-device=auto
--tpm2-pcrs=7 --tpm2-public-key=<pcr pub> --tpm2-public-key-pcrs=11` seals the /data key to "PCR 7 as it is now, and PCR 11
equal to any value signed by this public key". Every genuine release is signed by the same PCR key, so updates keep
unlocking without a re-seal; a changed or foreign UKI does not.

**What would change in the code (one later update, not this PR):**
- `os/assemble/uki.py`: pass `--pcr-private-key`, `--pcr-public-key` and `--phases` to `ukify` when a PCR key is given.
- `os/rootfs/layers/base/usr/lib/onemind/data_encrypt.py`: `TPM2_PCRS` stays `7`; first boot and `reseal()` add
  `--tpm2-public-key` and `--tpm2-public-key-pcrs=11`. Boxes sealed before the update move over through the same
  re-seal path (once, with the recovery key, or silently while the old seal still opens).
- The release job holds a **third key**, the PCR signing key, next to the db key (same custody question as item A).
- New QEMU criteria first: a genuine UKI unlocks, a UKI with a changed command line and the same db signature does not.

**Open questions (UNVERIFIED, answer before building):**
1. **Boot phases with initramfs-tools.** Debian builds the initrd with initramfs-tools, which does not run systemd. So
   `systemd-pcrphase-initrd.service` never extends PCR 11 with `enter-initrd` and `leave-initrd`. ukify signs, by default,
   only phase paths that start with `enter-initrd`. `onemind-data-encrypt.service` runs before `local-fs-pre.target`,
   before `sysinit`, so at unlock time PCR 11 should hold the UKI's own measurements and nothing else. Whether ukify can
   sign that "no phase yet" value (an empty `--phases` entry), or whether OneMind must move to dracut or a systemd
   initrd, is not known. Test in QEMU with `systemd-analyze pcrs 11` at unlock time against `ukify --measure`.
2. **Where the signature is found.** systemd-stub drops `.pcrsig` into the initrd as `/.extra/tpm2-pcr-signature.json`.
   A systemd initrd copies it to `/run/systemd/` for the main system; initramfs-tools probably does not, so it is lost
   at switch-root. `data_encrypt.py` may have to pass `--tpm2-signature=` itself, read from the booted UKI on the ESP.
3. **It does not fix Secure Boot off.** PCR 11 starts at zero and any running system can extend it. With Secure Boot
   off, a thief can start their own system and replay the genuine measurements into PCR 11. So the signed PCR 11 policy
   only adds strength together with PCR 7 and Secure Boot on. The owner-facing sentence for Secure Boot off stays
   "protects a removed disk only".

## Switch-over steps (founder go 2026-12-02, D-041)
1. **Done:** the route exists, SB1-SB7 prove boot, refusal, update, rollback and the panic path under Secure Boot,
   and SB8-SB9 prove it with Secure Boot off and in setup mode. Dev keys only.
2. **Before any real box:** the founder's key ceremony (the section above). The re-seal step (point 3 above) is built.
3. **Hardware check** on the Dell all-in-one and the R530: enrol the dev keys in setup mode, boot, update, pull the
   power during a trial, confirm BootNext fallback on real firmware (some firmware rewrites BootOrder).
4. **Promote:** done early for dev builds by founder decision (Lane S part S-B: `board.yaml` `boot: efi`, so
   `Makefile` and `os/assemble/dev-image.sh` default to the signed-UKI route on x86_64-efi). The release job follows
   with part S-CD; until then the release refuses the UKI route and the nightly says `SECUREBOOT=0`. The GRUB image
   (`SECUREBOOT=0`) stays for the boards listed above and for the lab's BIOS boards.
5. **Undo:** reflash the GRUB image; /data opens with the recovery key; nothing else on the box depends on the route.

## UKI hardening: SBAT and the anti-downgrade check (Lane S, part S-E)
- **SBAT.** Every UKI now has an SBAT section (`uki.py`, `SBAT_LINES`). SBAT is a generation number. A later shim or
  firmware policy can say "refuse onemind-uki below generation N" and old builds stop booting without touching db or dbx.
  Raise `SBAT_GENERATION` only when a release must never boot again. Today nothing enforces it: that comes with work item O.
- **Light anti-downgrade.** Before `rauc status mark-good`, the health gate runs `onemind-uki-check` (UKI route only). It
  refuses to commit if the booted kernel is not the kernel of the mounted root, or if the OS version is older than the
  highest this box ever committed (`/data/onemind/uki-floor`). A trial slot that fails this check is rolled back like any
  other failed trial (stage G9). The owner's rollback must write `/data/onemind/rollback-requested` first. One commit uses
  it up and lowers the floor. The owner's approved `os-rollback` writes it (`internal/host/rollback.go`, UKI route only;
  a cancelled rollback removes it again).
- **What this does not stop.** Someone who can write the ESP can still boot an old signed UKI. The gate only refuses to
  call it good, and a box that is not asked to commit is not protected. Real protection is the next step below.

## Next step: dbx revocation and db rotation (work item O, not built)
- **dbx** is the firmware's deny list. To revoke one bad UKI, add its hash to dbx. The dbx update must be signed by the KEK,
  and the KEK stays offline (PK and KEK are offline by default). So revocation needs a ceremony, then an enrol step on every box.
- **db rotation** replaces the kernel-signing key (for example if the online CI key leaks). Order: add the new db cert next to
  the old one (KEK-signed), ship UKIs signed by the new key, then remove the old cert. Each step changes PCR 7, so every
  box needs the re-seal step (part S-G) and the recovery key at hand.
- **Plan:** (1) SBAT enforcement through a KEK-signed policy, cheapest and no hashes to list; (2) a KEK-signed update
  path on the box (`.auth` files applied from a signed bundle); (3) a documented rotation drill on the lab VM.
  Owner: Zeus runs the KEK steps; code lives under `os/secureboot/`.

## Left after this slice (follow-ups on #148 and Lane S, not hidden)
- **Anti-downgrade** (lab finding E1, SB-3/SB-4): the ESP fallback file is a slot-A UKI pinned to `rauc.slot=A`, and
  any older UKI signed by the same key still boots. Replace the fallback with a recovery-only UKI, (the kernel/root check and SBAT are done in part S-E, see above) add db/dbx rotation (work item O).
- **Sovereign mode** (founder decision 2026-11-22): the owner can take over the box's Secure Boot keys, with physical
  presence, a clear warning, the key state on the dashboard, and OneMind's key kept enrolled next to the owner's so
  updates keep working.
- **One image for both routes**: not planned. Since Lane S the x86_64-efi image is the signed-UKI route, and
  Secure Boot on or off is a per-box firmware setting, not a different image.
- dm-verity on the booted root (audit item 10): today the root is mounted `ro` but not hash-verified (only the bundle is
  verity-protected). The root hash then goes into the signed command line, which is what completes "firmware to root".
- TPM: the signed PCR 11 policy (designed above, not built). The re-seal step is built (point 3 of the TPM section).
- Boot menu lock: the GRUB menu lock (PR 575) protects the boards that keep GRUB. A box on the signed-UKI route has no
  boot menu, so first boot writes no GRUB password there and tells the owner to set a firmware admin password instead
  (`onemind_firstboot.py`, `test/qemu/CRITERIA-UKIFLOWS.md` U1). With Secure Boot off, that password is what stops
  someone at the keyboard from adding a boot entry with their own kernel command line.
