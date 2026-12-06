<!-- SPDX-License-Identifier: Apache-2.0 -->
# Root key ceremony: checklist (print this)

**First ceremony (D-031):** print the [Rehearsal checklist](CEREMONY.md#rehearsal-checklist) and part Y below; together they are the single source (the order of the day: [CEREMONY-RUNBOOK.md](CEREMONY-RUNBOOK.md); [STEP5-SIGNED-UPDATE.md](STEP5-SIGNED-UPDATE.md) is superseded). Zeus tries the procedure first on one YubiKey (a spare, or with no spare one of the three production keys, reset afterwards: Y1) and is the sole holder of the three production YubiKeys, stored in three different places. **Part Y is run with the guide** (`scripts/ceremony-guide.py --yubikey`, see part Y); this sheet stays the source of truth and the paper record.

## D-010 file-key procedure (historical)

Full explanation: [CEREMONY.md](CEREMONY.md). Decision: D-010 (3 root keys, 2-of-3, encrypted sticks, offline).
**No real key is ever typed, shown or held by an agent. Root keys never touch CI.**

Date: ____________  Place: ________________  Channel(s): security / stable
Code commit (`git rev-parse HEAD`): ______________________________
Holders: A ______________  B ______________  C ______________  Witness (optional) ______________

## Before the day
- [ ] **Go/no-go:** rehearsal passed on the ceremony machine: `REHEARSAL PASSED` (the unit tests skip silently without python-tuf, so this is the proof) (`scripts/tuf-bootstrap-root.sh rehearse /tmp/rehearsal-1`), then `/tmp/rehearsal-1` deleted
- [ ] 3 USB sticks + 1 transfer stick + printer + this sheet + 3 envelopes (one for the succession note)
- [ ] Pinned tools installed (`pip install --require-hashes ... requirements-tuf.txt`) while still online

## At the table
- [ ] 1. Network off: Wi-Fi, Bluetooth, cable. The script prints **no** "default route" warning
- [ ] 2. `git rev-parse HEAD` equals the hash above; `git status` is clean
- [ ] 3. Each holder encrypted their own stick and chose their own passphrase (12+ characters)
- [ ] 4. Root keys made: `root-key` for A, B, C (each types their own passphrase twice). Public keys copied to `pubs/a.pub`, `b.pub`, `c.pub`
- [ ] 5. Online keys made: `online-keys online`
- [ ] 6. Root signed by two holders: `create out <channel> 2 <a>/root.key <b>/root.key pubs/c.pub -- online/targets.pub online/snapshot.pub online/timestamp.pub`
- [ ] 7. `check out 2 3` printed no `FAIL`. Read aloud together and compared with the screen:
  - root threshold **2 of 3**, three different key ids
  - targets, snapshot, timestamp: one key each, none the same as a root key
  - 2 valid root signatures; about 365 days left
  - **sha256 of root.json:** ____________________________________________________________
  - Signed by (initials): A ____  B ____  C ____
- [ ] 8. Only `out/root.json` copied to the transfer stick; sha256 on the online computer matches the line above
- [ ] 9. `root.json` committed in a PR as `os/rootfs/layers/base/usr/lib/onemind/tuf/<channel>/root.json`
- [ ] 10. GitHub Environment `tuf-signing` created (Settings → Environments), Deployment branches and tags → *Selected branches and tags* → `main` (verify with the two `gh api` checks in the YubiKey section), **no** required reviewer. Secrets set **in that environment** with `gh secret set <NAME> --env tuf-signing -R onemindos/ONEMINDOS < online/<role>.key`: `ONEMIND_TUF_TARGETS_KEY`, `ONEMIND_TUF_SNAPSHOT_KEY`, `ONEMIND_TUF_TIMESTAMP_KEY`. Only these three, never the root keys, never as repository secrets
- [ ] 11. Ceremony machine shut down (live USB) or `online/` and `out/` securely deleted; transfer stick wiped

## After
- [ ] 12. Sticks stored in 3 places: home ____________ · off-site ____________ · trusted person ____________
- [ ] 13. Succession note sealed in an envelope (never in the repo); location: ____________
- [ ] 14. Calendar reminder 90 days before the root expires (date: ____________, 365 days from today). The nightly also goes red 60 days before. Boxes refuse an expired root; renewal is part B below, a move onto hardware keys is the rotation section above
- [ ] 15. Still to do for a published release (not part of this ceremony): `ONEMIND_RAUC_SIGNING_KEY`, `ONEMIND_RAUC_SIGNING_CERT`, `ONEMIND_SECURITY_PUBLISH=true`
- [ ] 16. Issue #153 updated with the root.json sha256 (never a key)

## Ceremony on YubiKeys (D-031): full steps in [CEREMONY.md](CEREMONY.md#ceremony-on-yubikeys-d-031)
Decision: D-031 (2026-11-25); sole key holder (2026-11-27). You type every PIN, PUK and passphrase yourself; no AI ever sees one; a PIN is never stored with its YubiKey. Defaults before you change them: PIN 123456, PUK 12345678 (3 wrong PINs lock it).

**How to run it: the guide (2026-12-05).** On the offline Debian live laptop run `python3 scripts/ceremony-guide.py --yubikey` (offline part, Y0 to Y9); after any interruption run the same command with `--work <the folder it printed>` and it continues where it stopped. On the online computer run `python3 scripts/ceremony-guide.py --yubikey --online <transfer drive folder>` (Y10 to Y13). The guide runs the commands below in this order, checks each result (for example `attestation OK`, `TEST-SIGN PASSED`, the sha256 values, no plain `.key` on the drive) and stops with a plain explanation on anything unexpected. You plug the keys, touch them, type every PIN, PUK and passphrase into the tools' own hidden prompts, and confirm each step. **This sheet stays the source of truth and the paper record:** tick each box and write each value as the guide shows it; the guide also prints a paper sheet with the public values and blanks for your handwriting. It prints the GitHub environment steps (Y11, Y12b) for you to do, then only checks them. Practise first with `--yubikey --rehearsal`: all of part Y through the same code on throwaway SoftHSM tokens, ending with `REHEARSAL PASSED`.

Date: ____________  Place: ________________
Code commit (`git rev-parse HEAD`, status clean): ______________________________
Yubico PIV CA file SHA-256 (recorded online, compared offline): ______________________________________________
- [ ] Y0. Software rehearsals passed: `rehearse-tokens`, `ceremony-guide.py --yubikey --rehearsal` and `scripts/rauc-ca.sh rehearse <new dir>` printed `REHEARSAL PASSED`. Tools installed while online with `sh scripts/ceremony-live-prepare.sh <commit>` (or by hand: `apt-get install git python3-venv yubikey-manager ykcs11 pcscd softhsm2 age`, module `/usr/lib/x86_64-linux-gnu/libykcs11.so`; names and path verified on Debian 13, 2026-12-06), `pip -r os/update/requirements-tuf.txt` run from the repo root. Yubico CA file = old PIV root + intermediates + new root (firmware 5.7.4+). exFAT transfer drive made (Mac is fine); the two LUKS CA sticks made **on the Debian laptop** (Disks app; a Mac cannot make LUKS); `age` on the online computer (Mac: `brew install age`) and a Python 3.12 venv there (`uv`; macOS's own python3 is too old)
- [ ] Y1. Trial on one YubiKey: a spare, or with no spare one of the three production keys (founder, 2026-12-05; why it is safe: [CEREMONY.md step 2](CEREMONY.md#offline-rehearsal-and-root-creation)): reset, PIN/PUK/management key set, `yubikey-key` printed `attestation OK` (with `YUBICO_PIV_CA` set; a run without the CA does not count), `PIN policy always, touch policy always`; `create` + `check 2 3` passed with it; reset again (a production key then goes through Y2 like the other two; nothing from the trial is kept). Trial serial: ____________
- [ ] Y2. Each production YubiKey prepared, one at a time: PIN and PUK changed, management key `--generate --protect`, slot 9c empty. PINs and PUKs stored apart from the YubiKeys (a PIN is never stored with its YubiKey), never in the repo
- [ ] Y3. Network off, commit checked (steps 1 and 2 above); `date -u` matches a phone; `PYKCS11LIB` and `YUBICO_PIV_CA` set; the CA SHA-256 above matches
- [ ] Y4. Keys made ON each YubiKey (`yubikey-key "$W/pubs" <a|b|c> <serial>`), each printed `attestation OK`.
  - Serials (public): A ____________ B ____________ C ____________
  - Root key IDs printed: A ____________ B ____________ C ____________
- [ ] Y5. Online keys made (`online-keys "$W/online"`)
- [ ] Y6. Root signed by two YubiKeys plugged in together: `create "$W/out" <channel> 2 'hsm:2?yubikey=<A>' 'hsm:2?yubikey=<B>' "$W/pubs/c.pub" -- "$W/online/targets.pub" "$W/online/snapshot.pub" "$W/online/timestamp.pub"` (two PINs typed at prompts, two touches)
- [ ] Y7. `check "$W/out" 2 3`: no `FAIL`; threshold 2 of 3; the three key IDs match Y4.
  - **sha256 of root.json:** ______________________________________  Initials: ____
- [ ] Y7b. YubiKey C test-signed: B and C plugged in, `test-sign "$W/out/root.json" "$W/test-sign" 'hsm:2?yubikey=<B>' 'hsm:2?yubikey=<C>'` printed `TEST-SIGN PASSED` (scratch copy destroyed)
- [ ] Y7c. RAUC CA and signer: `scripts/rauc-ca.sh ca "$W/rauc-ca"`, then `signer "$W/rauc-ca" "$W/rauc" <year>` printed `ok:` twice. `rauc-ca.key` + `rauc-ca.pem` on both CA sticks (sha256 compared), sticks unmounted
  - RAUC CA SHA-256 fingerprint: ______________________________________________
  - Signer SHA-256 fingerprint: ______________________________________________  expires: ____________
- [ ] Y8. Copied to the exFAT transfer drive before any reboot (live USB keeps `mktemp` folders in RAM). Public as they are: `out/root.json`, `out/1.root.json`, `pubs/*.pub` + attestation files (evidence), `rauc-ca/rauc-ca.pem`, `rauc/signer.pem`. Private only as `age -p` files: `online/<role>.key.age` ×3, `rauc/signer.key.age` (never `rauc-ca.key`). `ls -R` shows no plain `.key`. sha256 of `root.json` on the drive matches Y7
- [ ] Y9. `online/*.key`, `rauc/signer.key` and `rauc-ca/rauc-ca.key` securely deleted (`shred -u`) on the offline machine; offline machine powered off
- [ ] Y10. Online computer: root.json sha256 matches Y7; `check <drive>/out 2 3` run again here shows about 365 days left (network clock); root PR opened with the public evidence under `os/update/ceremony-records/<date>/` (its README lists the files) and `os/update/rauc-signer.pem` + `os/update/rauc-ca.pem`. `#1320`'s installer job and the root PR are on `main` before any dry run
- [ ] Y11. GitHub Environment `tuf-signing`: Deployment branches and tags → **Selected branches and tags** → `main` (not "Protected branches"). Verified: `gh api repos/onemindos/ONEMINDOS/environments/tuf-signing -q .deployment_branch_policy` shows `custom_branch_policies` true; `... /deployment-branch-policies -q '.branch_policies[].name'` prints only `main`
- [ ] Y12. Three secrets set with `age -d online/<role>.key.age | gh secret set <NAME> --env tuf-signing -R onemindos/ONEMINDOS`; `gh secret list --env tuf-signing -R onemindos/ONEMINDOS` shows all three
- [ ] Y12b. Environment `rauc-signing`: the same branch policy as Y11, verified with the same two `gh api` checks. `ONEMIND_RAUC_SIGNING_KEY` (`age -d rauc/signer.key.age |`), `ONEMIND_RAUC_SIGNING_CERT` (signer.pem) and `ONEMIND_RAUC_KEYRING_CERT` (**rauc-ca.pem, never the signer**) set with `--env rauc-signing`; `gh secret list --env rauc-signing` shows all three
- [ ] Y13. Only after Y12 and Y12b both list their secrets (CEREMONY.md online step 2: the wipe is last, and the signer key is gone after it): the `.key.age` files deleted and the transfer drive erased; the transfer passphrase line on this sheet destroyed
- [ ] Y14. Dry run on `main` (`security-nightly.yml -f dry_run=true`): `publish=false`, I1 to I5 passed, artifact `installer-security-x86_64-dev`. Run ID: ____________
- [ ] Y15. Publish run (CEREMONY.md online steps 6 and 7): `publish=true`, installer mode `release`; the stick is on release `os-security-<v>` and `scripts/release/installer-sums.sh verify <dir> os/update/rauc-ca.pem` printed `ok:` with the Y7c CA fingerprint
- [ ] Y16. YubiKeys stored in three different places: ____________ · ____________ · ____________. Succession note (D-010) sealed, location: ____________
- [ ] Y17. Needs the release stick from Y15. First signed update installed on the Dell, then rolled back ([#1178](https://github.com/onemindos/ONEMINDOS/pull/1178))

## Secure Boot keys (Lane S): full steps in [CEREMONY.md](CEREMONY.md#secure-boot-keys-lane-s-rehearsal)
**Rehearsal form until Zeus confirms the key plan ([KEYS.md](KEYS.md#secure-boot-keys-proposed-needs-zeus), Proposed, needs Zeus).** You type every passphrase. **With the guide (2026-12-06) this is an optional part of Y7c**: type `SB` when it asks, and SB1 to SB7 run inside Y7c, Y8 and the online part (PK and KEK on the two CA sticks, option B; db to `secureboot-signing`); write the GUID and the three fingerprints below. By hand it runs after Y13, on the same offline machine and transfer drive. **Enrolment into a firmware is never part of this:** it is a later owner step on a box that runs stable.

Date: ____________  Code commit: ______________________________  PK/KEK medium: A (YubiKeys, not wired yet) / B (encrypted sticks)
- [ ] SB0. Online, before the day: `efitools`, `sbsigntool`, `openssl`, `uuid-runtime` installed (names verified on Debian 13, 2026-12-06; `ceremony-live-prepare.sh` installs them; `sbctl` is not in Debian 13). Rehearsal with throwaway keys passed: 17 files, three different fingerprints, folder deleted
- [ ] SB1. Network off; `umask 077`; owner GUID made (`uuidgen`). GUID: ________________________________________
- [ ] SB2. PK and KEK made with a passphrase each (no `-nodes`), db without one (the nightly signs with it; its backup `db.key.enc` is passphrase-protected), RSA 2048. PK, KEK and `db.key.enc` onto the two encrypted key sticks (option B)
- [ ] SB3. `.cer`, `.esl` for each; `PK.auth`, `KEK.auth`, `db.auth`, `KEK-append.auth`, `db-append.auth` signed
- [ ] SB4. Fingerprints (SHA-256) read aloud and written: PK ____________ KEK ____________ db ____________
- [ ] SB5. Transfer drive gets only: the three `.crt`, the three `.cer`, the `.esl` and `.auth` files, `owner-guid.txt`, and `db.key` **only as `db.key.age`** (`age -p`, the transfer passphrase). **Never** `PK.key` or `KEK.key`
- [ ] SB6. One encrypted backup of `db.key` on the key sticks; offline copies of `db.key` then `shred -u`
- [ ] SB7. Online: environment `secureboot-signing`, `main` only (both `gh api` checks pass); `ONEMIND_SB_DB_KEY` and `ONEMIND_SB_DB_CERT` set and listed; `db.key` shredded on the online computer and the drive; drive wiped
- [ ] SB8. Public files committed in a PR (path set by part S-CD); key sticks stored in two of your three places

## Rotate the root onto hardware keys (REL-02, #272): full steps in [CEREMONY.md](CEREMONY.md)
**Not for the D-031 ceremony. Only for rotating an existing file-key root onto hardware later; a D-031 root is already on YubiKeys.** (Plain key generation here: no PIN/touch policy, no attestation.)

Date: ____________  Current root.json sha256 (the one being replaced): ______________________________
Needs: 3 hardware tokens (PIN set on each), their PKCS#11 module path, 2 old sticks + passphrases, `opensc` or `ykman`, offline machine.
- [ ] R0. Rehearsal passed: `scripts/tuf-bootstrap-root.sh rehearse-rotate /tmp/rotate-rehearsal-1` printed `REHEARSAL PASSED`; the YubiKey steps tried first on a **spare** device (not yet tested on hardware)
- [ ] R1. Key made ON each device (`pkcs11-tool --keypairgen --key-type EC:prime256v1 --id 02`, or `ykman piv keys generate --algorithm ECCP256 9c`); private key says `never extractable`
- [ ] R2. Public keys exported: `token-pub 'hsm:2?label=<label>' pubs/new-<x>.pub`; each holder read their key id aloud: A ____  B ____  C ____
- [ ] R3. `rotate-root <current root.json> rotated <channel> 2 <stick-a>/root.key <stick-b>/root.key -- 'hsm:2?label=<A>' 'hsm:2?label=<B>' pubs/new-c.pub` ran (2 old passphrases, 2 PINs typed; the PINs are never in a command)
- [ ] R4. `check rotated 2 3 <current root.json>`: no `FAIL`; `version 2`, `threshold 2 of 3`, `signatures on file: 4`, **`previous root v1: 2 of its keys signed this root too`**
  - **sha256 of the new root.json:** ____________________________________________________________
  - Read aloud, signed (initials): A ____  B ____  C ____
- [ ] R5. Only `rotated/root.json` (and `2.root.json`) carried out; sha256 matches; committed as `os/rootfs/layers/base/usr/lib/onemind/tuf/<channel>/root.json` in a PR
- [ ] R6. After a release: a box that ships the old root has updated. Only then are the old sticks retired. Devices stored in 3 places: ____________ / ____________ / ____________

If any step prints `FAIL`, asks for something unexpected, or a passphrase fails three times: **stop**, change nothing, and ask.

---

# Part B: renewing the root (before it expires; two holders, same rules as above)

Practise first: `scripts/tuf-bootstrap-root.sh rehearse-renewal <new empty path>` prints `REHEARSAL PASSED`. Date practised: ____________

- [ ] B1. Offline machine, networking off, live USB. Two holders present with their sticks. Current `root.json` of the channel on the machine (channel: ____________, version now: ____)
- [ ] B2. `scripts/tuf-bootstrap-root.sh renew current/root.json out-renewed <stick-1>/root.key <stick-2>/root.key` ran; each holder typed their own passphrase; no `FAIL`
- [ ] B3. Sheet read aloud by both holders: version is one higher (____), **root key ids are the same as before**, thresholds unchanged (root 2 of 3), two valid signatures, about 365 days left
  - **sha256 of the new root.json:** ____________________________________________________________
  - Signed by (initials): ____ ____
- [ ] B4. Only `root.json` and `<N+1>.root.json` copied to the transfer stick; sha256 matches on the online computer
- [ ] B5. `root.json` committed in a PR as `os/rootfs/layers/base/usr/lib/onemind/tuf/<channel>/root.json`; PR reviewed and merged
- [ ] B6. Within 6 hours of the merge the `timestamp` job published `<N+1>.root.json` on the channel (no rebuild needed), and all older `<N>.root.json` are still there
- [ ] B7. Spare box or old VM image updated without help and reached the new root
- [ ] B8. Offline machine and transfer stick wiped; sticks back in their 3 places; next reminder set (date: ____________)

# Part C: renew the RAUC signer (yearly, 90 days before the Y7c expiry; offline machine, network off)

The nightly `root-expiry` job fails 60 days before the committed `os/update/rauc-signer.pem` expires (`cert-expiry.sh`), `rauc-keys` warns 60 days ahead of the secret's signer (and when it differs from the committed one), and `decide` refuses to publish with under 30 days left.
- [ ] C1. Mount one CA stick; `scripts/rauc-ca.sh signer <ca-stick> "$W/rauc" <year>` printed `ok:` twice (CA passphrase typed once). New signer fingerprint: ____________ expires: ____________
- [ ] C2. Copy `rauc/signer.pem` to the exFAT transfer drive and `age -p -o <drive>/rauc/signer.key.age "$W/rauc/signer.key"`; `shred -u "$W"/rauc/signer.key`; CA stick back in its place
- [ ] C3. Online (Mac or Linux): `age -d rauc/signer.key.age | gh secret set ONEMIND_RAUC_SIGNING_KEY --env rauc-signing -R onemindos/ONEMINDOS` and `_CERT` from `signer.pem` (the keyring stays the CA); delete the `.age` file, erase the drive; next nightly shows `RAUC release keys: ok`
- [ ] C4. PR: the new `signer.pem` replaces `os/update/rauc-signer.pem` (and goes into `os/update/ceremony-records/<date>/`); merged; the next nightly's `root-expiry` job is green. Next reminder: 90 days before the new expiry (date: ____________)
