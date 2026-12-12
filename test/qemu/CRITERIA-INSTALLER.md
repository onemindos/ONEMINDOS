# QEMU battery, USB installer: pass/fail criteria (pre-registered)

**Status:** PRE-REGISTERED. Written 2026-11-12 before the USB installer (`os/boards/installer-x86_64/`) was written, built or booted. Its sha256 at that moment is in `PREREGISTRATION.sha256` and in the commit that adds it, which comes before the code it judges. Nothing here may change afterwards except typo fixes; any other change is a new, dated section at the end. Results never live here (they go to the run's `results.json` and CI logs).

**Serves:** the founder's request of 2026-11-12 (every deployment boots straight into OneMind), D-007, brief 30 B2. **Does not replace** `CRITERIA.md` or `CRITERIA-FIRSTBOOT.md`; the image the installer writes must still pass those on its own.

## 1. Starting state and rules

- Two virtual disks and nothing else: the **installer stick** (attached as USB mass storage, first in the boot order, opened copy-on-write so the run cannot change the file) and an **empty target disk** (NVMe, a fresh all-zero sparse file of 40 GiB, larger than the 32 GiB image). No NoCloud seed, no test overlay, no serial autologin on either system.
- The payload on the stick is a **development image** built by `make image BOARD=x86_64-efi` (throwaway signing CA). The expected image sha256 is the one in that build's `SHA256SUMS`.
- Every input the test gives goes through the installer's own console menu (serial console, plain text mode) or its LAN web page, as a person would. Nothing is written to the target from outside the guest.
- The owner token of the installed box is read only from the guest's console.
- A test that cannot run because of an environment limit is **BLOCKED** with the reason, never PASS. A harness bug may be re-run once and is named as such.
- Every verdict records KVM or TCG and the host CPU count.
- Timeouts (wall clock): installer menu 600 s from QEMU start; write + verify 3600 s from the confirmation; installed system first-boot line 900 s from the reboot; gateway `/healthz` 900 s; node listed 600 s after `/healthz`.

## 2. Tests

| ID | Test | PASS if | FAIL if |
|---|---|---|---|
| I1 | Installer boots and lists the target | Within the timeout the console shows the installer menu listing the NVMe target with its size, and does **not** list the installer stick itself; the LAN page (`GET /` on :8080) returns HTTP 200, names the same target and says the disk will be erased | No menu, the stick offered as a target, or no page |
| I2 | Erase needs explicit confirmation | Choosing the target and answering the confirmation with anything other than the exact confirmation word leaves the target untouched (the sparse file still has no allocated blocks) and returns to the menu; a web install request without the one-time code shown on the console is refused (HTTP 403) and the target is still untouched | Any byte written to the target without the confirmation word, or a web install accepted without the code |
| I3 | Write with verification | After the confirmation (role `hub`), the console reports the payload checksum verified, then the written disk read back and its sha256 **equal to the dev image's `SHA256SUMS` entry**, then `done`, then the machine reboots with no further input | Mismatch, no read-back verification, an error, or no reboot |
| I4 | Installed disk layout | After the run, the target's GPT has the image's partition labels and partition UUIDs, its backup header is at the end of the 40 GiB disk, `onemind-data` extends to the end of the disk, and its ESP holds `onemind.conf` (or `onemind.conf.applied`) with `role = hub` | Any label or UUID differs, the backup header is not at the end, data not grown, or the role not set |
| I5 | Installed disk boots into OneMind | Booting the target (the stick removed, or left in when the installer set the firmware's next boot to the target) with no input: the console shows `ONEMIND-FIRSTBOOT: configured role=hub source=esp` and exactly one `ONEMIND OWNER TOKEN: <64 hex>` line; the gate logs `RESULT committed-boot slot=A`; from outside the guest, `/healthz` returns HTTP 200, `GET /v1/nodes` with that token lists a node with role `hub`, without a token gets 401, and `GET /` returns HTTP 200 with an HTML page | Any item missing, the token absent or printed more than once, or the node never listed |

## 3. Verdicts for this task

- **x86_64** (OVMF) runs I1–I5. On a host without x86 KVM the run uses TCG and says so; a timeout missed only because TCG is slower is **BLOCKED (TCG timing)** with measured times, and must then pass on a KVM host (CI) before it counts.
- Required for this task's "done": I1–I5 PASS on x86_64. An arm64 installer, if built, is reported, never required.

## 4. Amendment 2026-12-02: I6-I8, Secure Boot key enrolment and the signed stick (Lane S, part S-F)

**Written before the enrolment code, the signed stick or I6-I8 existed.** I1-I5 and their PASS/FAIL text are unchanged. Why: from Lane S on, the x86_64-efi image boots signed UKIs (founder decision D-019) and Secure Boot is optional per box. When a PC's firmware is in **setup mode** (no Secure Boot keys: a Dell after "delete all keys", a Proxmox VM with `pre-enrolled-keys=0`), the installer can give it OneMind's keys, so the box boots with Secure Boot on from its very first boot and the TPM seals in that final state. The stick itself must also boot under Secure Boot, or a Secure Boot box could not be re-installed or rescued.

Starting state for this section (I1-I5 keep theirs):
- The stick is built from an image on the signed-UKI route (`make image BOARD=x86_64-efi`: throwaway db key, its public `db.crt` next to the image). `make installer` then makes **throwaway** PK, KEK and a db key for the stick inside the build, signs the stick's own boot file (a UKI holding the installer's kernel, initrd and command line) with that db key, and destroys every private key. The stick carries public certificates only: PK, KEK, the stick's db certificate and the image's db certificate. Their copies next to the stick (`out/installer-x86_64/secureboot/`) are what the test compares with. No real key is used.
- A **stand-in vendor key**: the test makes two more throwaway certificates inside the run (`vendor-db`, `vendor-KEK`) to play Microsoft's keys, which a real PC keeps in the firmware variables `dbDefault` and `KEKDefault`.
- Firmware variables are read from outside the guest after QEMU stops (`virt-fw-vars --output-json`). PK, KEK and db are each parsed as EFI signature lists. A certificate counts as "in" a variable when its DER bytes are one of the variable's X.509 entries.

| ID | Test | PASS if | FAIL if |
|---|---|---|---|
| I6 | Setup mode: the installer enrols the keys and the box boots with Secure Boot on | Firmware: the Secure Boot OVMF build (`OVMF_CODE_4M.secboot.fd`, q35 with SMM) with a fresh copy of its stock variable store (no PK, KEK or db: setup mode), plus `dbDefault` = the stand-in vendor db certificate and `KEKDefault` = the stand-in vendor KEK certificate. Fresh 40 GiB target. The menu prints `ONEMIND-INSTALLER: secure boot state=setup` and, after the role, asks whether to enrol the Secure Boot keys. The answer is `yes`, then `ERASE`. The console shows `verified sha256=` equal to the image's `SHA256SUMS` entry, then `ONEMIND-INSTALLER: secure boot: enrolled db, KEK, PK`, then the reboot. The installed disk then boots with no input: the console shows `EFI stub: UEFI Secure Boot is enabled.` and the gate logs `RESULT committed-boot slot=A`. After QEMU stops, the variable store has PK = exactly the stick's PK certificate; KEK holds the stick's KEK certificate and the stand-in vendor KEK; db holds the image's db certificate, the stick's db certificate and the stand-in vendor db certificate | No `state=setup`, no question, a sha256 mismatch, no `enrolled` line, no Secure Boot line or no commit after the reboot, a firmware refusal, a variable missing a listed certificate, or PK holding anything else |
| I7 | Not in setup mode: install with Secure Boot off and say so | The I1-I5 run itself (the battery's OVMF build without Secure Boot support, `OVMF_CODE_4M.fd`). The menu prints `ONEMIND-INSTALLER: secure boot state=` with a value other than `setup` and never asks the Secure Boot question. During I3 the console shows `ONEMIND-INSTALLER: secure boot: not enrolled (` with a reason, on a line that also says `Secure Boot off`. Whether the install itself worked is judged by I3 and I5, not here | The question is asked, no `not enrolled` line, or `secure boot: enrolled` appears |
| I8 | The signed stick boots under Secure Boot | Firmware: the Secure Boot OVMF build with a fresh variable store in which PK, KEK and db (the stick's db certificate and the image's db certificate) are the stick's throwaway certificates and Secure Boot is on (`virt-fw-vars --secure-boot`). The stick and a fresh target attached. The console shows `EFI stub: UEFI Secure Boot is enabled.`, then `ONEMIND-INSTALLER: secure boot state=on` and the menu (`ready disks=1`) offering the NVMe target. Nothing is installed | No Secure Boot line, a firmware refusal, no menu within the menu timeout, or a state other than `on` |

- Timeouts (wall clock): as section 1 (menu 600 s, write + verify 3600 s from the confirmation); the installed box's gate line 1800 s from the reboot; each Secure Boot line 600 s from the QEMU start or reboot that prints it.
- **A refused write is covered by `test/unit/test_installer_secureboot.py`, not by QEMU:** OVMF accepts every write in setup mode, so QEMU cannot make one fail. The rule that unit test holds: the installer puts back every variable it changed, reports `secure boot: not enrolled (...)`, and still finishes the install with Secure Boot off.
- **Not covered (listed, not hidden):** real firmware (Dell all-in-one, Proxmox VM; steps in the installer README, UNVERIFIED), a firmware that demands a self-signed PK even in setup mode, turning Secure Boot on later on an installed box (the owner command `onemind secureboot`, a follow-up), the TPM re-seal (part S-G), the release keys (part S-CD and the ceremony).

## 5. Amendment (2026-12-02): the installed box's serial port is opted in for the owner token (rv7 OS-03)

**Status:** PRE-REGISTERED in its own commit, before the change to `onemind_firstboot.py` and the harness. No criterion's PASS or FAIL text changes. (Numbered 4 on main; section 5 since the merge of main into train lane-s, after Lane S's section 4 (I6-I8); no criterion changed.)

From this change first boot shows the owner token only on the screen's own terminals and in `/run/onemind/owner-token`, never on a serial console, unless the machine booted with the systemd system credential `onemind.secrets-serial=yes` (`CRITERIA-FIRSTBOOT.md` section 33 has the reason). The installer test's VM (`installer.py`) carries that credential (`-smbios type=11,value=io.systemd.credential:onemind.secrets-serial=yes`) on every boot, the stick's and the installed disk's; the stick and the disk image are unchanged. So I5's "exactly one `ONEMIND OWNER TOKEN: <64 hex>` line" is read from the console as before.

## 6. Amendment (2026-12-10) · I9, owner setup is reachable after install

**Status** · PRE-REGISTERED before the harness change. Serves #2221 and D-016. I1–I8 retain their existing checks. The dedicated release-mode framebuffer and desktop check is tracked in #2098.

| ID | Test | PASS if | FAIL if |
|---|---|---|---|
| I9 | A second device can load owner setup on the freshly installed x86 hub | On the same committed installed boot checked by I5, the host uses the guest's LAN HTTPS forward without credentials. `GET /` returns HTTP 200 and includes a local dashboard module under `/assets/`. The module returns HTTP 200 with a JavaScript media type and a body. `GET /v1/auth/setup/status` returns HTTP 200 with `state: "unclaimed"` and `screen: true`. | Missing or invalid dashboard module, unreachable setup status, or the status cannot offer screen-based first-owner setup. |

The check reads no setup code and leaves the owner unclaimed. It proves the LAN responses before account creation. The separate framebuffer check judges rendered pixels.
