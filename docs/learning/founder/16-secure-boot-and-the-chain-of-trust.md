<!-- SPDX-License-Identifier: Apache-2.0 -->
# Secure Boot and the chain of trust, explained for a first-time OS builder

**Asked by:** the founder, 2026-12-02 ("do we need secure boot? ... I'm trying to understand what it even is for us ... save these teachings so I can become a better operating system engineer").
**Status:** founder-requested learning entry. It records the founder's schedule call of 2026-12-02 (section 6). It reopens no decision: D-019 stays the direction.
**Serves:** D-019 (Secure Boot with signed UKIs), D-020 (disk encryption by default), D-010 and D-031 (the key ceremony), IMG-01 ([#148](https://github.com/onemindos/ONEMINDOS/issues/148)), REL-01 ([#153](https://github.com/onemindos/ONEMINDOS/issues/153)).
**Sources:** a read-only review of the joined branch on 2026-12-02 (nine reviewers plus one sizing pass). Every claim marked UNVERIFIED was not proven by a test or on hardware.

---

## 1. The one idea: each step checks the next one

A computer does not start an operating system in one jump. It starts a small program, which starts a bigger one, which starts the next. **A chain of trust means every step checks a signature on the next step before it runs it.** If any link is not checked, an attacker changes that link and owns everything after it.

A **signature** is a stamp made with a private key. Anyone holding the matching public key can check the stamp. Nobody can make the stamp without the private key.

Our chain, from power-on to an app, and what checks each link:

| # | Link | What checks it | State on 2026-12-02 |
|---|---|---|---|
| 1 | Firmware (UEFI, the program on the mainboard) | The hardware maker | Not ours |
| 2 | The boot file on the ESP (the small first partition) | **Secure Boot**: firmware checks the signature against keys stored in the firmware | Built and tested in CI, but **not in the release image** |
| 3 | Kernel, initrd and kernel command line | Signed together as one file, a **UKI** (unified kernel image) | Built; release pipeline does not sign with real keys yet |
| 4 | The root filesystem (the OS itself) | **dm-verity** would check every block against a signed hash | **Not built.** The root is read-only but not verified |
| 5 | The data disk key | The **TPM** (security chip) releases it only if the boot it measured is the expected one | Built, but tied to one weak measurement (section 3) |
| 6 | An OS update | **TUF** metadata (who may publish) plus a **RAUC** bundle signature | Built; real keys come from the ceremony |
| 7 | An app | The signed catalogue, the scan and the owner's approval | Built (Market 3.0 lands the box-side checks) |

Links 6 and 7 are strong today. Links 2 to 5 are where the gaps are.

## 2. What Secure Boot is

- The firmware keeps four lists of keys:
  - **PK** (platform key): the owner of the machine. One key. Whoever holds it may change the other lists.
  - **KEK** (key exchange keys): who may update the allow and deny lists.
  - **db**: the allow list. A boot file signed by a key in db may start.
  - **dbx**: the deny list. Known-bad signatures that must never start.
- With Secure Boot **on**, the firmware refuses any boot file that is not signed by a db key.
- A machine fresh from the shop has Microsoft's keys in these lists. **Setup mode** is the state with no PK; in it, new keys can be written. Writing a PK leaves setup mode.
- "Our own keys" means OneMind's db key is in the allow list, so the firmware starts only what OneMind signed. D-019 also allows **sovereign mode**: the owner puts in their own keys.

A **UKI** is the kernel, the initrd (the small early system) and the kernel command line glued into one signed file. Signing one file closes a classic hole: with a separate, unsigned command line, anyone can add `init=/bin/sh` and get a root shell.

## 3. Why it matters to OneMind: the stolen-box test

Ask one question of any security claim: *what happens when someone takes the whole box?*

- **Disk encryption (D-020)** keeps the data key in the TPM. The TPM releases it when a measurement called **PCR 7** matches. PCR 7 records the Secure Boot state and keys.
- With Secure Boot **off**, PCR 7 is the same no matter what was booted. A thief boots a USB stick on the stolen box, asks the TPM, and gets the key. The code says this itself (`os/rootfs/layers/base/usr/lib/onemind/data_encrypt.py`, the comment near the PCR choice).
- So today "encrypted by default" protects a **disk pulled out of the box**. It does not protect a **stolen box**.
- With Secure Boot **on** and our keys, the USB stick does not start, or it starts with a different PCR 7, and the TPM keeps the key.

The same logic covers the approval rule. The gateway enforces "AI never actuates without human approval", and the gateway lives in the OS. An attacker who can change what boots sits under the gateway.

**How vital is it?** The OS works without it. The promises do not hold without it once a box is outside a locked home: an office, a vehicle, a field kit, a customer's house.

## 4. The two boot routes in this repo

| | GRUB route (ships today) | UKI route (D-019) |
|---|---|---|
| Boot file | GRUB, unsigned, with a config file on the ESP | One signed UKI per slot, no GRUB |
| A/B slot choice | A GRUB environment file | Firmware boot entries and `BootNext` |
| Boot-menu lock | A GRUB password | A firmware (BIOS) admin password |
| Secure Boot | Not possible as built | Yes |
| Where | `os/assemble/grub.cfg.in`, `os/boards/x86_64-efi/board.yaml` (`route: grub-efi`) | `os/assemble/uki.py`, `os/rauc/efi-slots.conf.in`, `os/gate/gate-slot-env-efi` |
| Tests | The main battery (T-tests) | SB1 to SB7 in `test/qemu/secureboot.py`, 7 of 7 passing on the nightly runs of 2026-11-30 and 2026-12-02 |

Two facts the sizing found that change the plan:
1. **Both routes already use the same disk partitions** (`onemind-boot-a` and `onemind-boot-b` exist in every x86 layout). What differs is the content of the ESP and the update bundle.
2. **The installer erases the whole disk.** It has no keep-data mode. So a box installed on the GRUB route cannot simply be "re-flashed" onto the UKI route: it needs a backup, a wipe, a new TPM seal and a restore.

That is why the route matters more than the switch. **A box on the UKI route can turn Secure Boot on later** by enrolling keys once (UNVERIFIED until a test boots the UKI route with Secure Boot off). A box on the GRUB route cannot get there without a wipe.

## 5. What "the full path" needs

Sized on 2026-12-02 at about 13 to 16 pull requests, two to three weeks including a session on real hardware. Most of the work is not new features. It is making everything that already passes on the GRUB route pass on the UKI route.

| Group | Work |
|---|---|
| **Decisions** | Where the db key lives (in CI, locked to `main`, so nightly updates can be signed with no person present; or on a YubiKey, so a person signs each release). Whether Microsoft's keys stay next to ours (they are needed for some graphics cards and docks to show a screen at power-on). Who holds PK and KEK. |
| **Build** | The UKI route becomes the default for the x86 board. The release and nightly pipelines build and sign real UKIs. A guard so a GRUB box is never offered a UKI bundle, or the reverse. |
| **Installer** | It detects setup mode, enrols db, KEK and PK, and verifies. The installer stick itself must be signed, or a Secure Boot box cannot be reinstalled or rescued without turning Secure Boot off. This is the riskiest part, because every firmware behaves differently. |
| **TPM** | A re-seal step for when PCR 7 changes (a BIOS update or a dbx update), or the box asks for the recovery key at every boot. Later: a signed PCR 11 policy, so the TPM is tied to *our signed kernel*, not only to the key lists. |
| **Tests** | Port the main battery from the GRUB environment file to firmware variables. Recovery mode, factory reset and owner rollback tests on the UKI route. Make the Secure Boot test able to fail the build. |
| **Hardening that can follow by update** | dm-verity on the root (link 4). Refusing an older signed kernel (anti-downgrade). A deny-list (dbx) and key rotation path. |
| **Hardware proof** | Enrol keys on the Dell and in a Proxmox VM (its EFI disk must be created *without* pre-enrolled keys). Boot, update, pull the power in the middle of an update. Only real hardware proves the firmware part. |

Boards that stay on the GRUB route: the VM, cloud and Proxmox images (a hypervisor gives little Secure Boot value), and the NVIDIA board until its drivers are proven under kernel lockdown (UNVERIFIED).

## 6. The founder's schedule call (2026-12-02)

- **Tonight's image does not wait for Secure Boot.** It goes to Proxmox for the live tests on the GRUB route, which VM images keep anyway.
- **The full Secure Boot path is the last piece of this push,** after the cluster move, and during or after the website work.
- **The key ceremony moves with it.** One ceremony then makes every key, including the Secure Boot keys, and the first signed image is built on the UKI route.
- **Recommended, not yet decided:** do not install the Dell (the daily hub) from a GRUB-route image in the meantime, because that would mean a wipe later.

## 7. The other links to watch (so nothing surprises us later)

These came out of the same review. None is Secure Boot, but each is part of "can this box be trusted and kept running for years".

| Link | Gap found | Why it matters |
|---|---|---|
| Update signing | No written procedure created the RAUC CA and the yearly signer (fixed by PR #1611) | Without it no update is release-signed |
| Signing secrets | They were readable from any pushed branch (fixed by #1611: a `main`-only environment) | A leaked signer is a leaked update channel |
| The image trusts the **CA**, not the signer | Not enforced before #1611 | The signer expires every year. If the image trusts the signer directly, a leak or an expiry means re-installing every box |
| Signer expiry | Nothing watches the 365-day certificate, and renewal has no runbook | Updates stop silently one year after the ceremony |
| Root renewal | A renewed TUF root reaches boxes only when a rebuild happens | A box can be left unable to follow the next root |
| The signed installer | It exists only as a 14-day build artifact | People need a permanent, signed download |
| Root filesystem | Read-only, not verified (no dm-verity) | A root user can remount it and change it until the next update |
| Clock | Nothing waits for a correct clock before making certificates and using TLS | A wrong clock makes valid signatures look expired, or expired ones look valid |
| machine-id | It changes at every boot | Several workarounds exist only because of this |
| Snapshots | Limits are set so that snapshots can fill the data disk | A full data disk is the most common way an appliance dies |
| Recovery | The recovery partition is empty; recovery covers only a bad data disk | If both slots fail to boot, there is no way back without a USB stick |
| One release path | Two release workflows exist, and one cannot publish an OS image | The signed image must come from one known place |

## 8. The habits of an OS engineer (what this taught us)

1. **Ask the stolen-box question** of every security claim, and the pulled-power question of every update step.
2. **A test that cannot fail is not a test.** The Secure Boot step ran with `continue-on-error`, so nobody knew its state until someone read the verdict lines.
3. **Trust the long-lived key, sign with the short-lived one.** Boxes trust the CA (offline, years). CI signs with a one-year signer. Losing the signer costs one rotation, not a re-install of every box.
4. **Decide the things that cannot change by update before the first install:** the partition layout, the boot route, the trust roots. Everything else can be fixed later by an update.
5. **Keep the offline keys offline.** Root, CA, PK and KEK never touch a networked machine. Only the keys that must sign every night live in CI, in an environment only `main` can read.
6. **Test the spare.** A third key that has never signed anything is not a backup.
7. **Reading code finds gaps; only booting finds truth.** CI proves the route in a virtual machine. The Dell proves the firmware.

## 9. Words used here

| Word | Meaning |
|---|---|
| ESP | EFI system partition: the small first partition the firmware reads boot files from |
| UKI | Unified kernel image: kernel, initrd and command line in one signed file |
| PK, KEK, db, dbx | The four Secure Boot key lists in the firmware (owner, updaters, allow, deny) |
| Setup mode | Firmware state with no PK, in which keys can be enrolled |
| TPM | Security chip that stores keys and releases them only for an expected boot |
| PCR | A TPM register that records what was booted. PCR 7 is the Secure Boot state; PCR 11 records the UKI |
| Seal / re-seal | Storing a key in the TPM tied to PCR values; doing it again after they change |
| dm-verity | A kernel feature that checks every block of a read-only disk against a signed hash |
| RAUC | The A/B updater: it installs to the unused slot and switches |
| TUF | The Update Framework: signed metadata that says who may publish updates |
| CA / signer | The long-lived authority and the short-lived key it certifies |
| Anti-downgrade | Refusing an older, validly signed but vulnerable version |
