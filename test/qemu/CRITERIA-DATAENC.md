# QEMU battery, encrypted data: pass/fail criteria (pre-registered)

**Status:** PRE-REGISTERED. Written 2026-11-21 before `os/rootfs/layers/base/usr/lib/onemind/data_encrypt.py` was booted anywhere. Its sha256 at that moment is in `PREREGISTRATION.sha256`. Nothing here may change afterwards except typo fixes; any other change is a new, dated section at the end. Results never live here (they go to the harness's `results.json` and CI logs).

**Serves:** IMG-LUKS-01 (LUKS2 on `/data`, TPM2 unlock, recovery key), H-11, SB-5, finding F-04, `docs/leap/core/SECURITY.md` §3.6; unblocks the factory-reset PR #549, which refuses to wipe a `/data` that is not LUKS2. Harness: `test/qemu/dataenc.py` (`make dataenc`).

## 1. Starting state and rules

- Image: `make fixtures DATA_FS=luks2`. The `onemind-data` partition is **blank** (all zero, no signature). Boot slot A, version 1, the test overlay (serial shell).
- A software TPM 2.0 (swtpm) is attached to the VM unless the test says "no TPM". "TPM #1" and "TPM #2" are two swtpm instances with separate state, so TPM #2 does not know any key that TPM #1 sealed. Booting with TPM #2 is how a disk that moved to another machine looks.
- "Marker" means a file `/data/onemind/e-marker` of 32 random bytes written in E1; "marker kept" means its sha256 is unchanged.
- No human input except what a test sends on the serial console (the recovery key, a wrong key). A test that cannot run because of an environment limit is **BLOCKED** with the reason, never PASS.

## 2. Tests

| ID | Test | PASS if | FAIL if |
|---|---|---|---|
| E1 | First boot, blank data, TPM #1 | The console prints `ONEMIND-DATA-CRYPT: RECOVERY KEY` with a key of eight groups of eight modhex letters; the gate commits slot A; `/data` is mounted from `/dev/mapper/onemind-data`; the raw partition's signature is `crypto_LUKS`; `cryptsetup luksDump` lists a `systemd-tpm2` token and a `systemd-recovery` token; `/run/onemind/data-recovery-key` exists with mode 600; the recovery key does not appear in the journal of this boot | Any item missing, the key in the journal, `/data` still on the plain partition, or the box not reaching the gate |
| E2 | Reboot, same disk, TPM #1 | With nobody typing: the console shows `data disk unlocked (tpm2)`, no passphrase prompt appears, the gate commits, and the marker is kept | A prompt, an unlock by any other means, a new recovery key, or the marker changed |
| E3 | Moved disk: same disk, TPM #2 | A passphrase prompt for `onemind-data` appears; sending the E1 recovery key unlocks it (`data disk unlocked (recovery-key)`), the box reaches the gate and the marker is kept | No prompt, the TPM #2 unlocking the disk, the recovery key refused, or the marker changed |
| E4 | No TPM, wrong key | A prompt appears; three wrong keys end with `the data disk is locked`; the box enters recovery mode (`ONEMIND-RECOVERY: entered ...`); `/data` is not mounted and the raw partition is still `crypto_LUKS` (nothing was formatted) | `/data` mounted, the partition re-formatted or its signature changed, or no recovery mode |

## 3. What these tests do not cover (reported, never claimed)

- Real TPM hardware, a Secure Boot chain, and firmware updates that change PCR 7. PCR 7 alone is a weak binding without Secure Boot; the recovery key is the strong fallback.
- Migration of boxes installed before this change (their `/data` is plain ext4 and is left untouched on purpose).
- Growing an encrypted `/data` to a bigger disk (`data_extend.py` skips it and says so), and boards other than `x86_64-efi`.
- Showing the recovery key in the first-run recovery-kit step (PR #551). Here the key is on the console and in RAM only.

## 4. Amendment 2026-11-28 (#1118): the recovery key never reaches a serial console by default

Written before the matching change to `data_encrypt.py` and `dataenc.py` was booted anywhere. Why: a serial console is often logged on another machine (a hypervisor serial log, a terminal server, QEMU `-serial file:`), so a key printed there can end up in a file other people read. The key is now shown on the screen's own terminals only (`tty0`, `tty1` ...), on a serial console only when the first boot had the kernel command line word `onemind.recovery_key=serial`, and it stays in `/run/onemind/data-recovery-key` (RAM, mode 600) for the recovery-kit step. The test VM boots without that word (the default).

- **E1, first PASS clause replaced.** Instead of "the console prints `ONEMIND-DATA-CRYPT: RECOVERY KEY` with a key of eight groups of eight modhex letters": the console prints `ONEMIND-DATA-CRYPT: recovery key made`; `/run/onemind/data-recovery-key` holds a key of eight groups of eight modhex letters; and the serial console output of this boot, from power-on until the gate commits (before the harness runs any shell command), contains neither that key nor a `RECOVERY KEY` line. All other E1 clauses stay.
- **E1 FAIL also if** the key or a `RECOVERY KEY` line appears on the serial console in that window.
- **E3** sends the key the harness read from `/run/onemind/data-recovery-key` in E1.
- Not covered: that the key is drawn on the screen (`tty0`); the battery captures the serial port only. The unit tests (`test/unit/test_data_encrypt.py`) check which terminals get the key.

## 5. Amendment 2026-12-02 (Lane S, item G): the TPM is re-sealed after the recovery key

Written before the re-seal change to `data_encrypt.py` and `dataenc.py` was booted anywhere. Why: PCR 7 changes after a BIOS update, a dbx update, or Secure Boot turned on or off. Before this change the box then asked for the recovery key at every start, for ever. Now a TPM box asks once, opens the disk with that key, and binds the TPM to the new state. TPM #2 in E3 stands in for "PCR 7 changed": to the disk, a different TPM and a changed PCR 7 look the same (the old seal no longer opens).

- **E3, PASS also needs:** after `data disk unlocked (recovery-key)`, the console of the same boot prints `ONEMIND-DATA-CRYPT: TPM re-sealed`; `/run/onemind/tpm-reseal.json` exists, says `"ok": true` and `"trigger": "boot"`, and does not contain the recovery key; `cryptsetup luksDump` of the raw partition lists exactly one `systemd-tpm2` token and still one `systemd-recovery` token.
- **E9 (new), re-sealed disk, TPM #2 again.** Power off after E3 and boot the same disk with TPM #2. PASS if, with nobody typing, the console shows `data disk unlocked (tpm2)`, no prompt for `onemind-data` appears, the gate commits, and the marker is kept. FAIL on a prompt, an unlock by any other means, or a changed marker.
- E4 (no TPM, wrong key) runs after E9 and is unchanged.
- Not covered here: a real BIOS or dbx update and a real Secure Boot switch on hardware (only the Dell session proves the PCR 7 values); the gateway copying the re-seal into the audit log (core unit tests cover it); the `data-encrypt reseal` console command (unit tests only).

## 6. Amendment 2026-12-03: ES1–ES3, encrypted data with Secure Boot on (Lane S, part S-K)

**Written before ES1–ES3 or any encrypted boot with Secure Boot on had run.** E1–E8 are unchanged. They now run on the fixtures' own route: since Lane S, `make fixtures DATA_FS=luks2` on `x86_64-efi` makes signed-UKI-route fixtures (`CRITERIA.md` §5), booted with Secure Boot off. Why ES1–ES3: §3 lists "a Secure Boot chain" as not covered. With Secure Boot on, PCR 7 measures the Secure Boot state and the enrolled keys, so the TPM binding means something; turning Secure Boot off must make the box ask for the recovery key.

**Starting state.** A fresh copy of the `DATA_FS=luks2` fixtures on the signed-UKI route (blank data partition). Firmware: the Secure Boot OVMF build used by SB1–SB7 (`OVMF_CODE_4M.secboot.fd`, q35 with SMM), with a variable store holding throwaway PK and KEK made inside the run and the fixtures' `db.crt` as the only db entry, Secure Boot on (as SB1; no Microsoft keys; no real key). A software TPM, swtpm #5, with its own state. ES1–ES3 run in this order on the same disk. They run only on signed-UKI-route fixtures (`boot-route` says `efi` and `db.crt` exists); on GRUB-route fixtures the harness says it skipped them, which is not a verdict.

| ID | Test | PASS if | FAIL if |
|---|---|---|---|
| ES1 | First boot, Secure Boot on, TPM #5 | The console shows `EFI stub: UEFI Secure Boot is enabled.` and `ONEMIND-DATA-CRYPT: recovery key made`; the gate logs `RESULT committed-boot slot=A version=1`; `/data` is mounted from `/dev/mapper/onemind-data`; the LUKS2 header (`cryptsetup luksDump --dump-json-metadata`) has a `systemd-tpm2` token whose `tpm2-pcrs` list contains 7; the `SecureBoot` firmware variable's data byte reads 1; a key of eight groups of eight modhex letters is in `/run/onemind/data-recovery-key`, and neither it nor a `RECOVERY KEY` line is on the serial console of this boot before the gate's line | Any item missing, Secure Boot not on, no TPM token bound to PCR 7, or the key on the serial console |
| ES2 | Reboot, Secure Boot on, same TPM | Same variable store and swtpm #5. Nobody types: the Secure Boot line, `data disk unlocked (tpm2)`, no passphrase prompt, the gate commits slot A, and the ES1 marker is kept | A prompt, an unlock by any other means, no Secure Boot line, or the marker changed |
| ES3 | Secure Boot turned off, same TPM | Same disk and swtpm #5; firmware: the T-battery's OVMF build without Secure Boot and a fresh copy of its stock variable store (what an owner gets by turning Secure Boot off and clearing keys). A passphrase prompt appears; the ES1 recovery key unlocks it (`data disk unlocked (recovery-key)`); the gate logs `RESULT committed-boot slot=A version=1` (with no boot entries yet, the firmware starts the ESP's fallback file, the slot-A UKI); the marker is kept; the `SecureBoot` variable is absent or 0 | The TPM unlocks the disk (its binding ignores the Secure Boot state), no prompt, the key refused, or the marker changed |

- "Marker" is `/data/onemind/e-marker` (32 random bytes) written in ES1, as in §1.
- Timeouts (wall clock): the Secure Boot line 600 s; the key line and each unlock line 900 s; each gate line as in E1.
- **Not covered (listed, not hidden):** re-sealing the TPM after Secure Boot is turned on later on an installed box (Lane S part S-G), the signed PCR 11 policy (part S-H), Microsoft's keys enrolled next to OneMind's (a Microsoft-signed live stick would then boot; PCR 7 then records which certificate verified it, UNVERIFIED here), and a real TPM.

## 7. Amendment 2026-12-12 (#2341, PR #2346 review): K1–K2, the setup kit's disk key after a restart before setup

**Written before K1–K2 or `data-encrypt kit-handoff` had booted anywhere.** E1–E9 and ES1–ES3 are unchanged. Why: the first boot keeps the recovery key in RAM only, for the setup kit. Before #2346 a restart before the first owner finished setup lost it, and setup stopped at `disk_recovery_key_missing` (seen on the Latitude 5540 lab hub, 2026-12-12). `onemind-data-kit-handoff.service` now asks the TPM for a new recovery key while the gateway says setup is unclaimed or pending.

**Starting state.** A fresh copy of the `DATA_FS=luks2` fixtures (blank data partition), a NoCloud seed with `onemind: {role: hub}` (as F1), and its own software TPM ("swtpm kit"). Harness: `dataenc.py --only kit`. K0 is the first boot: it is not a verdict; it records the E1-style key and the number of LUKS2 keyslots. If the gateway is not active after K0, K1 and K2 are **BLOCKED** with that reason, never PASS. Nobody claims the box in any boot.

| ID | Test | PASS if | FAIL if |
|---|---|---|---|
| K1 | Restart before setup, same TPM | Nobody types. `data disk unlocked (tpm2)`; the gate commits. Within 480 s of the shell being ready, `onemind-data-kit-handoff` has logged a `kit handoff:` line. Then: `/run/onemind/data-recovery-key` holds a key of eight groups of eight modhex letters, different from K0's key, mode 600, that opens the raw LUKS2 partition (`cryptsetup open --test-passphrase`). K0's key still opens it. The header lists one `onemind-kit-handoff` token and exactly one keyslot more than after K0. `GET /v1/auth/setup/status` says `unclaimed` or `pending`; the gateway is active. The new key is in neither this boot's journal nor its serial output | Any item missing; K0's key refused; no new key, or the new key does not open the disk; more than one extra slot; the key in the journal or on the serial console |
| K2 | Restart again before setup | Every K1 clause, with a key different from both K0's and K1's, **and still exactly one keyslot more than after K0** (the K1 handoff slot was wiped once the K2 slot existed) | Any K1 FAIL item, or the slot count grew past K0 + 1 |

- **Not covered (listed, not hidden):** a real TPM and the Dell (the hardware check is the next Latitude reinstall); downloading the kit and finishing setup with the new key over the API (core unit tests cover the kit and finish routes); the race in which setup finishes while the key is made, and an answer from something other than the gateway on port 8080 (unit tests in `test/unit/test_data_encrypt.py` only).
