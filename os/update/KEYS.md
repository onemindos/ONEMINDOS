<!-- SPDX-License-Identifier: Apache-2.0 -->
# Release keys: who holds what

**Status:** K-ROOT on YubiKeys is decided (D-031, 2026-11-25); Zeus is the sole key holder (2026-11-27). K-RAUC-CA: option B now is PROPOSED (2026-12-02, rv8 F1, from the rv8 fix brief; Zeus has not confirmed it yet, decision 1 below). The Secure Boot key plan below is **Proposed, needs Zeus** (Lane S, D-043). The key list follows brief 30 B4.6 (K-ROOT, K-RAUC-CA/SIGN, K-TUF-ONLINE, K-SB). No agent makes, holds or sees a real key.

## Why there is more than one key

A box checks an update twice, with two different keys, before it runs it:

1. **TUF** (`root.json` and its online keys) answers "is this the newest release OneMind published for my board?". It stops old, replayed or frozen update lists.
2. **RAUC** (the X.509 keyring in the image, `/etc/rauc/keyring.pem`) answers "was this exact bundle signed by OneMind?". `rauc install` refuses a bundle whose signature does not chain to the keyring.

With **Secure Boot** on (the `efi` route, D-019), the firmware adds a third check at every start: the kernel image must be signed by a key in the firmware's `db` list.

## The map

| Key | What it signs | How often | Where it lives (proposal) | State |
|---|---|---|---|---|
| K-ROOT (TUF root, 3 keys, any 2 sign) | `root.json`: which keys may sign the update lists | Once a year (renewal) | **3 YubiKeys, PIV slot 9c**, kept in three different places ([CEREMONY.md, Ceremony on YubiKeys (D-031)](CEREMONY.md#ceremony-on-yubikeys-d-031)) | Decided (D-031); tooling and rehearsal ready; real-YubiKey steps UNVERIFIED until the spare trial |
| K-TUF-ONLINE (targets, snapshot, timestamp) | The update lists | Nightly and every 6 hours | GitHub Environment `tuf-signing`, `main` only (D-010) | Unchanged |
| K-RAUC-SIGN | Every bundle | Nightly | Secrets `ONEMIND_RAUC_SIGNING_KEY` + `_CERT` of the GitHub Environment `rauc-signing`, `main` only (rv8 F3): online, because the nightly signs without a person | 1-year cert issued by K-RAUC-CA (`scripts/rauc-ca.sh signer`); renewed yearly (CEREMONY-CHECKLIST.md part C) |
| K-RAUC-CA | Only the K-RAUC-SIGN certificate, once a year | Yearly, offline | Encrypted key file on two LUKS sticks kept apart (option B); its public cert is `ONEMIND_RAUC_KEYRING_CERT` and the image keyring | Proposed: B now, A later (needs Zeus to confirm); made by `scripts/rauc-ca.sh ca` at the ceremony |
| K-SB-db | Each kernel image (UKI) | Nightly, on the `efi` route | GitHub Environment, `main` only (see [Secure Boot keys](#secure-boot-keys-proposed-needs-zeus)) | **Proposed, needs Zeus** |
| K-SB-PK, K-SB-KEK | The firmware's key lists (db, dbx) | Rarely | Offline (see [Secure Boot keys](#secure-boot-keys-proposed-needs-zeus)) | **Proposed, needs Zeus** |
| K-SB-PCR | The expected PCR 11 value inside each UKI | Nightly | Only if the signed PCR 11 policy is built (Lane S item H, later) | Not needed yet |

## Decision 1: where the RAUC CA lives

The RAUC CA is the key the image's keyring trusts. It signs one thing, the nightly signer's certificate. X.509 has no "2 of 3", so the protection has to come from custody and from having more than one CA.

| Option | How | For | Against |
|---|---|---|---|
| **A. Two CAs, each made on a YubiKey** (retired PIV slot `82` on two of Zeus's three YubiKeys) | The image keyring holds both CA certificates; either can issue a new signer certificate | No CA key ever exists as a file. One lost YubiKey changes nothing | The tool that issues a certificate with a YubiKey key (PKCS#11 signing of the certificate) is **not built yet**; RAUC accepting a two-certificate keyring is UNVERIFIED here |
| **B. One CA as an encrypted key file, made at the ceremony** (offline machine, `openssl`, passphrase), copied onto two encrypted sticks kept in two of Zeus's three places | Same commands as `os/update/build-release.sh` uses with throwaway keys today | Works with today's tools, so Step 5 can use a real CA | The key existed as a file in the offline machine's memory; a stolen stick plus its passphrase is a copy |
| C. No CA: the signer certificate itself is the keyring (today's fallback in CHANNEL.md §6) | | Simplest | A leaked signer key means re-flashing every box; nothing can rotate it |

**Proposal (2026-12-02, rv8 F1; needs Zeus's confirmation, not a founder decision yet): B now** (`scripts/rauc-ca.sh`, rehearsed by `scripts/rauc-ca.sh rehearse`; CEREMONY.md Rehearsal checklist step 3), **then A**: the CA key moves to a YubiKey slot as a planned keyring rotation once the YubiKey certificate tool exists. C is refused: a publishing run needs `ONEMIND_RAUC_KEYRING_CERT` = the CA, never the signer (rv8 F4, `os/update/check-rauc-keys.sh`). Either way the signer certificate lives one year, so a leaked signer stops being accepted when it expires; a CRL in the keyring would end it sooner (RAUC supports one, UNVERIFIED here).

## Secure Boot keys (Proposed, needs Zeus)

This is the one place that says where the Secure Boot keys live. Other files (`os/secureboot/README.md`, `CEREMONY.md`) point here. Every line is **Proposed, needs Zeus** until Zeus confirms it; changing one line here is enough to change the plan.

**Words.** The firmware keeps four lists. **PK** (platform key) owns the box's key lists. **KEK** (key exchange key) may change db and dbx. **db** lists the keys whose signed programs may start. **dbx** lists what is banned. An **`.esl`** file is a key list in the firmware's format; an **`.auth`** file is the same list signed by the key above it (db signed by KEK, KEK signed by PK, PK signed by itself), so the firmware accepts it outside setup mode.

| Key | Proposal | Why |
|---|---|---|
| **db** (signs every UKI) | Made **offline** at the ceremony as a key file. One copy goes through the transfer drive into a GitHub Environment `secureboot-signing` that only `main` can use, no required reviewer (like `tuf-signing`), as secrets `ONEMIND_SB_DB_KEY` and `ONEMIND_SB_DB_CERT`. One encrypted backup stays offline with PK and KEK. | Nightly updates carry a signed UKI per slot, so the db key must sign without a person. The backup means a lost CI secret does not force a new db key onto every box. Part S-CD sets the final environment and secret names. |
| **PK** (one) and **KEK** | **Offline**, never in CI. Two media are possible; Zeus picks one. **Option A, YubiKeys:** PK in a retired PIV slot on YubiKey A, one KEK in a retired PIV slot on each of YubiKeys B and C (both KEK certificates enrolled, so one lost KEK changes nothing). **Option B, encrypted files:** PK and KEK as key files made with `openssl` and `efitools`, on two LUKS-encrypted sticks kept in two of Zeus's three places, with a passphrase Zeus types. | Used only to enrol a box or change db and dbx, a few times a year at most. **Recommendation: B for the first Secure Boot ceremony.** Signing `.auth` files with a PKCS#11 (YubiKey) key is UNVERIFIED and not wired. A later rotation can move them onto YubiKeys. |
| **Microsoft's keys** | **Kept** enrolled next to OneMind's: Microsoft's KEK and its two db certificates (UEFI CA and Windows Production CA), taken from the box's own firmware defaults (`KEKDefault`, `dbDefault`) at enrolment. | Graphics cards, docks and network cards carry firmware (option ROMs) signed by Microsoft's UEFI CA. Without that key some machines show no screen at power-on. OneMind itself does not need them: there is no shim. |
| **PCR signing key** | **Only if the signed PCR 11 policy is built** (Lane S item H, a later normal update). Then online next to db, as a separate key. | It lets the TPM unlock /data only for a genuine OneMind UKI. Not built yet, so no key is made now. |
| **dbx** | No entry yet. A leaked db key is answered with a KEK-signed dbx update; that path is not built (Lane S item O, later). | Listed so it is not forgotten. |

**Secure Boot is optional on each box.** The signed-UKI route also boots with Secure Boot off (SB8). A box can turn Secure Boot on later, without a re-install, by enrolling these keys in setup mode. The first unlock after that asks for the recovery key once, because PCR 7 changes (`os/secureboot/README.md`, TPM section).

**Sovereign mode** (D-019, #1294): the owner's own PK replaces OneMind's, and OneMind's KEK and db stay enrolled so updates keep working. Not built yet.

**When the keys are made.** At the one ceremony that makes every key, after Lane S is green (D-043). The steps, in rehearsal form with throwaway keys, are in [CEREMONY.md, Secure Boot keys](CEREMONY.md#secure-boot-keys-lane-s-rehearsal).

## What each choice needs from Zeus

1. Confirm decision 1 (B now, A later) in review of the rv8 fix.
2. The Secure Boot key plan above: confirm each line or change it (db online in a `main`-only environment; PK and KEK offline, option A or B; Microsoft's keys kept).
