<!-- SPDX-License-Identifier: Apache-2.0 -->
# Ceremony day: the easy guide

**Asked by:** the founder, 2026-12-06 ("make it as easy as possible for me").
**Serves:** REL-01 ([#153](https://github.com/onemindos/ONEMINDOS/issues/153)), D-031 (the first ceremony runs on your three YubiKeys), D-010 (three root keys, any two sign), Step 5 of M-LIVE (#234).
**The source of truth stays** [`os/update/CEREMONY-CHECKLIST.md`](../../../os/update/CEREMONY-CHECKLIST.md) part Y (print it) and [`os/update/CEREMONY.md`](../../../os/update/CEREMONY.md). This page tells you what you will see and what to press. Why the ceremony exists: [note 13](13-the-key-ceremony-explained.md).

**Needs** [#1788](https://github.com/onemindos/ONEMINDOS/pull/1788) (the fixes, `scripts/ceremony-live-prepare.sh` and the optional Secure Boot part) on `main` before the day.

**Tested before you do it.** On 2026-12-06 Claude ran the whole guided ceremony on Debian 13 (the same system as your live USB), with software stand-ins instead of YubiKeys, a script typing the answers you would type, and fake USB sticks. Every step passed. The problems a person would have got stuck on were fixed in the same pull request. What only your real YubiKeys can prove is listed at the end.

## The rules for the whole day

- **You type every PIN, PUK and passphrase yourself.** The screen shows nothing while you type; that is normal. No AI ever sees them. Never say them in the chat, never photograph them.
- **Never type a secret into the chat with Claude.** Claude only needs to hear things like "it says ok" or a screenshot of an error.
- **When the guide says STOP, you stop.** Nothing bad has happened at that point. Take a photo of the screen and tell Claude.
- **You can pause at any time** (close the lid, take a break). To go on, type `sh ~/onemind-ceremony.sh` again: it continues where it stopped. Only one thing must never happen before step 13: powering the laptop off. It forgets everything when switched off.

Words you will see: **PIN** = a 6 to 8 digit code for each YubiKey. **PUK** = an 8 digit code that unlocks the PIN if you mistype it three times. **Passphrase** = a long password (a few random words). **Stick** = a USB memory stick. **Transfer stick** = the stick that carries the finished files to the Mac.

## 1. What to have on the table

| Thing | Notes |
|---|---|
| The **Dell Windows laptop** and its charger | Windows and its disk are never touched (step 3 explains why) |
| The **Debian USB stick** | Claude makes it on the Mac (step 2) |
| The **transfer stick**, labelled TRANSFER | Claude erases it as exFAT on the Mac and puts the start script on it |
| **Two empty USB sticks** for the "RAUC CA" key | They get erased. Label them **CA 1** and **CA 2** |
| Your **three YubiKeys** | Label them **A**, **B**, **C** with tape. They must hold nothing you need in their "PIV" part (your passkeys are safe: see the questions at the end) |
| Two free USB ports on the Dell, or a small hub | At two moments two YubiKeys are plugged in together |
| The printed **checklist part Y** and the **PIN sheet** | Claude prints them. The checklist has the code number and the Yubico number pre-filled for you to compare |
| A pen, an envelope, your phone | The phone shows the correct time and gives Wi-Fi if needed |
| Your **Wi-Fi password** | Needed for ten minutes only, at the start |
| Your **BitLocker recovery key**, just in case | From aka.ms/myrecoverykey on your phone. You will almost certainly not need it (step 3) |
| The **Mac**, for the last part | Claude prepares it |

Plan about **2 to 3 hours**. The slow parts are reading and typing PINs carefully.

**Before the day, Claude does (you only say yes):** downloads the Debian 13 live image and checks its signature; writes it onto the Debian stick (you plug the stick into the Mac; the Mac asks for your Mac password once); erases the transfer stick as exFAT and puts `ceremony-live-prepare.sh` and `commit.txt` on it; prints the checklist with the reviewed code number and the Yubico number filled in; sets up the Mac for the last part (`age` and the pinned tools).

## 2. The Debian USB stick

Nothing for you to do except plug in a stick when Claude asks and type your Mac password when the Mac asks. Claude downloads the Debian 13 "live GNOME" image, checks it against Debian's signed checksum list, and writes it to the stick. A live stick runs Debian from the stick itself, entirely in memory, and forgets everything when switched off.

✅ **You should now have:** a stick labelled **DEBIAN** and a stick labelled **TRANSFER**.

## 3. Start the Dell from the Debian stick

**Why this is safe for Windows.** The Dell only borrows its screen, keyboard and memory. Debian runs from the stick; nothing is written to the Dell's own disk. Windows and BitLocker (the Windows disk encryption) are not affected, because the Windows disk is never changed and you only use the **one-time** boot menu, which changes no setting. Debian's live stick is signed for Secure Boot (Debian's signed "shim", the same one Linux distributions use), so **Secure Boot can stay on**.

1. Shut the Dell down completely (Start → Power → Shut down). Plug in the **DEBIAN** stick.
2. Press the power button, then tap **F12** about once a second until a menu titled something like *One-Time Boot Settings* appears.
3. Use the arrow keys to pick the line with **UEFI** and the stick's name (for example *UEFI: SanDisk*), press **Enter**.
4. A black menu appears (Debian's boot menu). Press **Enter** on the first line, *Live system*.
5. Wait about a minute.

✅ **You should now see** the Debian desktop (GNOME), already logged in. If it ever asks, the user is `user` and the password is `live`.

⛔ **If you see** "Secure Boot violation", "Image failed to verify", or the stick is not in the F12 list: stop and tell Claude. (Usually a Dell setting called *Enable Microsoft UEFI CA* is off. Changing BIOS settings can make Windows ask for the BitLocker recovery key once at its next start; that is why the key is on the table. Claude will walk you through it; do not change settings on your own.)
⛔ **If Debian shows the Windows disk** in the Files window (a lock icon, "encrypted volume"): never click it. Ignore it all day.

## 4. The one online step (about 10 minutes), then the network goes off for good

1. Top-right corner of the screen → click → **Wi-Fi** → pick your network → type the Wi-Fi password.
2. Plug in the **TRANSFER** stick. A window may open; you can close it.
3. Open the terminal: press the **Super key** (the Windows key), type `terminal`, press **Enter**. A window with a text prompt opens.
4. Type exactly this line and press **Enter** (Claude tells you the stick's name if it is not TRANSFER):

   ```
   sh /media/user/TRANSFER/ceremony-live-prepare.sh
   ```

5. It installs the tools, fetches OneMind at the reviewed code, installs the checking tools and downloads Yubico's certificates. Lines starting with `==>` and `ok:` scroll by. At the end you see a box with **READY**.

✅ **You should now see** a box with two numbers: `commit:` and `Yubico CA file sha256:`. Compare the first 12 characters of each with your printed checklist. They must match.
⛔ **If you see** `STOP`, an `E:` line from apt, or the numbers do not match: stop and tell Claude.

6. Now switch the network **off for good**: top-right corner → Wi-Fi **off**, and turn **Airplane mode on**. Unplug any network cable.
7. Unplug the TRANSFER stick for now (right-click it in the Files window → *Eject*, or just leave it plugged in: the guide asks for it later).

## 5. Start the guide

Type this and press **Enter**:

```
sh ~/onemind-ceremony.sh
```

First it runs a **rehearsal on fake keys by itself** (about a minute). It prints `REHEARSAL PASSED`. Then the real guide starts. From now on **the guide talks to you**: it says what to plug in, what to type, and checks every result. Read each message to the end before you press anything.

The guide asks, in order:

| The guide asks | You do |
|---|---|
| "Press Enter to begin" | Press **Enter** |
| "Type the first 12 characters of the commit hash written on your checklist" | Type them from the checklist, press Enter |
| A big box with the "Yubico PIV CA file sha256", then "Type the first 16 characters ... from your paper" | Compare the box with the checklist, type the first 16 characters |
| "clock (UTC) ... Does this UTC time match your phone within a minute? Type SAME" | Look at your phone's world clock for **UTC** (London in winter). If it matches, type `SAME` |
| "Did ... --rehearsal print REHEARSAL PASSED on this machine? Type PASSED" | It did (step 5 above). Type `PASSED` |

⛔ **If you see** "refusing: this computer can reach a network": the Wi-Fi is still on. Switch it off and run `sh ~/onemind-ceremony.sh` again.

## 6. The trial on YubiKey C (Y1)

You have no spare YubiKey, so the guide first tries everything on one of your three, then wipes it again. **Use C for the trial.** Nothing from the trial is kept.

1. "Plug in ONLY the YubiKey you choose for the trial" → plug in **C** only, press **Enter**.
2. "Type that serial (printed on its back)" → the guide shows the serial; check it against the back of C and type it.
3. "Type TRIAL to confirm" → `TRIAL`.
4. "Resetting YubiKey ... ykman asks you to confirm; type y" → when you see `Proceed? [y/N]`, type `y` and Enter.
5. **PIN, PUK, management key** (the same three questions come again later for A, B and C):
   - "Enter the current PIN" → `123456` (the factory PIN). Then "Enter the new PIN" twice → for the trial use any 6 to 8 digits, for example the one you plan for C.
   - "Enter the current PUK" → `12345678` (factory). Then the new PUK twice (8 digits).
   - Management key: it asks for the **PIN** you just set.
6. "the trial key ON the YubiKey" → it asks for the PIN again. **When the YubiKey's light blinks, touch the gold disc** (within about 15 seconds).
7. It builds a throwaway root and checks it. It asks for C's PIN once more and wants **one touch**.

✅ **You should now see** `ok: attestation OK`, then `ok: the trial root passed check 2 3`, then `ok: YubiKey ... is reset`.
⛔ **If you see** "attestation FAILED", "PC/SC not available", or anything with STOP: stop and tell Claude. This is exactly what the trial is for.

## 7. The real keys: A, B and C (Y2 and Y4)

**Write each PIN and PUK on the PIN sheet as you choose it.** The PIN sheet is never kept with any YubiKey.

**Prepare each YubiKey (Y2).** The guide calls them one at a time: "Plug in ONLY the YubiKey you will call A". Plug in only A (then B, then C), press Enter, type the letter it asks for, and answer the same PIN / PUK / management key questions as in the trial (factory PIN `123456`, factory PUK `12345678` for B; for C, the trial PIN and PUK you chose, because the reset put the factory values back — the guide says "the current PIN is 123456" after a reset, so try `123456` first). Each ends with `ok: YubiKey A (...) is prepared. Unplug it.`

**Make the key inside each YubiKey (Y4).** "Plug in ONLY YubiKey A (serial ...)". It asks for A's PIN (maybe twice) and wants a **touch** when the light blinks. Then B, then C.

✅ **After each key you should see** `ok: YubiKey A: attestation OK` and a line *Write on the checklist (Y4): A serial ..., root key ID ...*. Copy the serial and the first characters of the key ID onto the checklist.
⛔ **If you type a wrong PIN:** slow down. After 3 wrong PINs the PIN locks (the PUK unlocks it; tell Claude before you try). After 3 wrong PUKs that YubiKey's PIV part must be reset: tell Claude.

## 8. Sign the master file with A and B, test C (Y5 to Y7b)

1. Y5 makes the "online keys" by itself: `ok: six online key files made`.
2. Y6: "Plug in YubiKeys A and B TOGETHER. C stays away." Plug both in, press Enter. It asks for A's PIN, then B's (each prompt shows the YubiKey's **serial**: look at your checklist to see which is which). **Touch each YubiKey when it blinks.**
3. Y7: the guide checks the result and prints a big box: **sha256 of root.json**. Copy all 64 characters onto the checklist line Y7, in groups of four, carefully. Then it asks you to type the **last 4** characters from your paper.
4. Y7b: "Plug in B and C TOGETHER. A stays away." B's PIN, C's PIN, a touch on each.

✅ **You should now see** `ok: root.json and 1.root.json written`, `threshold 2 of 3`, about `365 days left`, and `ok: TEST-SIGN PASSED`.

## 9. The RAUC CA on the two CA sticks (Y7c)

This key signs the yearly key that signs every update file. It lives only on the two CA sticks, never online.

**First, make the two CA sticks (only once, here on the Dell; a Mac cannot do this).** Open the **Disks** app (Super key, type `disks`). Pick the **CA 1** stick on the left (check the size so it is not another disk!). Click the gear/menu → *Format Partition* → name `CA1` → *Internal disk for use with Linux systems only (Ext4)* → tick **Password protect volume (LUKS)** → Next → type a **stick passphrase** twice → Format. Do the same for **CA 2**. Write the stick passphrase on the PIN sheet. ⛔ If you are not sure which disk is the stick, stop and ask Claude: Disks can erase the Windows disk too.

Then in the guide:

1. It explains "KEYS.md decision 1 ... option B". Typing `OPTION-B` is **your decision** that the RAUC CA lives on two encrypted sticks for now (see the questions at the end). Type `OPTION-B`.
2. "openssl asks for a NEW CA passphrase twice, then once more" → choose a **CA passphrase**, type it **three times** (two to set it, one to use it), then **once more** for the yearly signer. Write it on the PIN sheet.
3. Copy the two fingerprints it shows onto the checklist (the first and last 8 characters are enough to compare later).
4. **Optional, the Secure Boot keys** (see the box below). "Type SB to make the Secure Boot keys now as well, or SKIP" → `SB` (or `SKIP` to leave them for another day). With `SB`, choose one **Secure Boot passphrase**, write it on the PIN sheet, and type it each time something asks for a "PEM pass phrase" (about ten times: twice for PK, twice for KEK, once for each of five signed lists, twice for the db backup). Copy the owner GUID and the three fingerprints onto the checklist.
5. "Plug in CA stick 1 ONLY, unlock it": plug in CA 1; Debian asks for the stick passphrase; type it. The guide says "seems to be mounted at /media/user/CA1. Press Enter to use it" → press **Enter**.
6. If it says "this user may not write to it yet ... Type FIX" → type `FIX`. (A freshly formatted stick belongs to the administrator; this fixes that.)
7. "Now eject it" → in the Files window click the **eject arrow** next to CA1, unplug it, press Enter.
8. The same for **CA 2**.

✅ **You should now see** `ok: CA stick 1 holds rauc-ca.key and rauc-ca.pem` (with `SB`: "and the Secure Boot PK, KEK and db backup"), `compared`, and the same for stick 2.

> **The Secure Boot keys: made today, put into the Dell later.** Secure Boot is the PC's own check at every power-on: it only starts a system signed by a key it knows. OneMind needs three keys for it: **PK** (the owner of the PC's key lists), **KEK** (allowed to change the lists) and **db** (signs every OneMind system). *Making* them is just like the other keys today: files on the offline laptop, PK and KEK locked with your passphrase on the two CA sticks, db into GitHub's locked box so the nightly can sign. Nothing about any computer changes. **Putting them into a computer's firmware ("enrolment") waits**, and is a separate step later, on a box that already runs OneMind stable, because it is the one risky part: a mistake there can leave a PC that will not start, or a Windows that asks for its BitLocker recovery key. It is also not needed for OneMind to run: OneMind's signed system starts with Secure Boot off too, and a box can switch it on later without reinstalling. The plan is in [KEYS.md](../../../os/update/KEYS.md#secure-boot-keys-proposed-needs-zeus) and is still "Proposed, needs Zeus"; typing `SB` is your yes to making the keys that way.

## 10. Copy to the transfer stick (Y8) and clean up (Y9)

1. Plug in the **TRANSFER** stick. "seems to be mounted at /media/user/TRANSFER. Press Enter" → **Enter**.
2. It copies the public files by itself.
3. Then four times (five with the Secure Boot keys): "Enter passphrase" and "Confirm passphrase" from `age`. Choose one **transfer passphrase** for today and type the **same one every time** (twice each). Never leave it empty. Write it **only** on the paper sheet line *Transfer passphrase*; that line is destroyed at the end.
4. It checks the stick and shows its contents.
5. "Eject the drive now" → eject arrow in Files, unplug, Enter.
6. Y9 deletes the private files from the laptop by itself.

✅ **You should now see** `ok: no plain .key on the drive`, then the **paper sheet** on screen, then `OFFLINE PART COMPLETE`.
⛔ **If you see** "the transfer drive is NOT right": do not take it to the Mac. Tell Claude.

Now: copy anything missing from the paper sheet onto the checklist, then power the Dell off (top-right corner → power icon → Power Off). Take out the DEBIAN stick. The Dell starts Windows normally next time.

## 11. The transfer stick to the Mac (Y10 to Y13)

Claude has the Mac ready and gives you **one command** to paste into the Mac's Terminal. Plug in the TRANSFER stick.

1. It shows the **sha256 of root.json** again: type the first 16 characters from your checklist (Y7).
2. It checks the root again with the Mac's internet clock (about 365 days left), and asks for the first 8 characters of the RAUC CA fingerprint from your checklist (and of the Secure Boot db fingerprint, if you made those keys).
3. It writes the public files for the pull request into the repo. **Claude opens that pull request** from these public files (you do not need git).

**The two GitHub "yes" moments:**

4. **Yes number 1, the locked boxes in GitHub** ("environments" called `tuf-signing` and `rauc-signing`, plus `secureboot-signing` if you made the Secure Boot keys, each usable only by `main`). The guide prints what to set. Either you click it in GitHub (Settings → Environments → New environment → name → *Deployment branches and tags* → *Selected branches and tags* → add `main`; no reviewers), or you tell Claude "yes, create the two environments" and Claude does those clicks for you. Then type `DONE`. The guide checks each one and only goes on if each says *main only*.
5. **Yes number 2, putting the keys into those boxes.** "This sets 3 secrets in tuf-signing and 3 in rauc-signing (and 2 in secureboot-signing) ... Type SET" → `SET`. Then `age` asks for the **transfer passphrase** once per private file (four, or five with Secure Boot). Each line ends with a ✓.
6. "Type WIPE" → `WIPE` (deletes the encrypted files from the stick). Then erase the whole stick: Claude does it (Disk Utility → Erase) or you do. **Tear up the transfer-passphrase line** on the paper sheet. Type `ERASED`.

✅ **You should now see** `ONLINE PART COMPLETE`.

After that Claude takes over the computer work: the pull request with the public root, the test run in GitHub, and later the first signed update on the box.

## 12. Where everything goes

| Thing | Where |
|---|---|
| YubiKey **A**, **B**, **C** | Three different places that only you control (for example: home safe, bank box, a locked drawer at another address). Never two in one place |
| **CA 1** and **CA 2** sticks (they also hold the Secure Boot PK and KEK if you typed `SB`) | Two of those three places, not both in the same one |
| **PIN sheet** (PINs, PUKs, CA passphrase, stick passphrase, Secure Boot passphrase) | Sealed envelope, in a place where **no** YubiKey and no CA stick is. Or your password manager. Never in a photo, never in the repo |
| **Succession note** (who may act if you cannot, and where things are) | Sealed envelope, never in the repo (D-010) |
| **Checklist and paper sheet** | Keep them. Only public numbers are on them once the transfer-passphrase line is torn up |
| **Debian stick** and **transfer stick** | Keep both for next year's renewal. They hold nothing secret |

**Calendar now:** root renewal 90 days before the date printed on the sheet (renewal = two YubiKeys, about 30 minutes, checklist part B). Signer renewal each year (one CA stick, part C). The nightly also turns red 60 days before.

## Questions you asked, answered from the code

**Does the ceremony only use the PIV part of the YubiKeys? Will my passkeys, FIDO2 and OTP keep working?**
Yes. A YubiKey has several separate parts (Yubico calls them applications): **FIDO2/passkeys**, **OTP** (the one-touch codes), **OATH** (authenticator codes), **OpenPGP** and **PIV** (the smart-card part). Every command the ceremony runs is a `ykman ... piv ...` command: `piv reset`, `piv access change-pin`, `change-puk`, `change-management-key`, `piv keys generate 9c`, `piv certificates generate 9c`, `piv keys attest 9c`, `piv certificates export f9` ([`scripts/tuf-bootstrap-root.sh`](../../../scripts/tuf-bootstrap-root.sh), `yubikey-key`; [`scripts/ceremony-guide.py`](../../../scripts/ceremony-guide.py), `reset` and `prepare`), and signing goes through `libykcs11`, Yubico's PKCS#11 module, which talks only to PIV. **`ykman piv reset` erases only the PIV part** (all PIV keys and certificates, and it sets PIV's PIN, PUK and management key back to the factory values); Yubico's ykman documentation describes it as resetting the PIV application. Your passkeys (FIDO2), OTP and authenticator codes are not touched. The **PIV PIN is a different PIN from your FIDO2 PIN**; changing one does not change the other. Two cautions: if you ever used the PIV part for something else (for example logging in to a Mac with the YubiKey as a smart card), the reset erases that; and the trial on C resets C twice, which again only affects PIV.

**Are encrypted USB sticks enough for the RAUC CA for now, compared with YubiKeys? What is the difference?**
For now, yes; that is the proposal ([KEYS.md, decision 1](../../../os/update/KEYS.md), option B "now", option A "later"), and typing `OPTION-B` at the table is your confirmation of it. The difference:
- **On a YubiKey** the key is made inside the device and can never be copied out. To misuse it someone needs the device, its PIN (three wrong tries lock it), and your finger on it for every signature.
- **On encrypted sticks** the CA key is a file. It existed for a short time in the offline laptop's memory, and each stick holds a full copy, protected twice: the stick's LUKS passphrase and the key file's own passphrase. A thief who steals a stick **and** learns both passphrases has a working copy, and can try to guess passphrases offline as long as they like, without a three-tries limit. That is why both passphrases should be long (a few random words) and never stored with the sticks.
- **Why it is acceptable for now:** this CA signs only one thing, once a year, offline: the certificate of the yearly signer. The yearly signer is what signs updates, and it expires after a year. TUF's root (the more important trust) **is** on your YubiKeys. And the tool that would let a YubiKey sign the yearly certificate is not built yet (KEYS.md, option A, "not built yet").

**Can a better ceremony be done later? What would it look like?**
Yes, all three key families can be upgraded later without re-installing any box:
1. **TUF root (on YubiKeys from day one).** Each year it is *renewed* (same keys, new date: [CEREMONY.md, Renewing the root](../../../os/update/CEREMONY.md#renewing-the-root)). If you ever want new keys (a lost YubiKey, newer devices), it is a *root rotation*: a new `root.json` version 2 that must be signed by **2 of the 3 old keys and 2 of the 3 new keys**; boxes check both and follow by themselves ([CEREMONY.md, Rotate the root](../../../os/update/CEREMONY.md#rotate-the-root-onto-hardware-keys-rel-02-272); `tuf-bootstrap-root.sh rotate-root`, rehearsed with `rehearse-rotate`).
2. **RAUC CA, from sticks to YubiKeys** (option A). The plan in KEYS.md is a "planned keyring rotation": an ordinary update, signed by today's signer, puts the **new CA next to the old one** in every box's keyring; once every box has it, new signers come from the new CA; a later update removes the old one. Not built yet: the tool for a YubiKey to sign the certificate, and RAUC accepting a two-certificate keyring is UNVERIFIED (KEYS.md, option A).
3. **Secure Boot keys** can now be *made* at this same ceremony (type `SB` in step 9; D-043's default is "the one key ceremony makes every key, Secure Boot keys included", still "Proposed, needs Zeus" in [KEYS.md](../../../os/update/KEYS.md#secure-boot-keys-proposed-needs-zeus)). PK and KEK can move onto YubiKeys later by the same kind of rotation, once a tool signs the firmware lists with a YubiKey (not built: [CEREMONY.md, Secure Boot keys](../../../os/update/CEREMONY.md#secure-boot-keys-lane-s-rehearsal)).

**Why make the Secure Boot keys now but enrol them later?** Making them is safe and uses the same table, laptop and sticks as today, so doing it now saves a whole second session. Enrolling them changes a real computer's firmware: done wrong it can stop a PC from starting or make Windows ask for its BitLocker key, and Secure Boot is optional per box anyway (OneMind's signed system also starts with it off). So enrolment waits until the box runs OneMind stable, and is done box by box.

**What a later session would look like:** (a) **Enrolment on one box** (the Dell or the R530, once stable; 30 minutes, at the box, Claude guiding): firmware setup mode, the box takes OneMind's `PK.auth`, `KEK-append.auth`, `db-append.auth` from the installer stick (the *append* forms keep Microsoft's keys, which graphics cards need), Secure Boot on, the recovery key typed once because the measurement changes ([os/secureboot/README.md](../../../os/secureboot/README.md)). (b) If the YubiKey CA tool exists by then: a new RAUC CA made inside two YubiKeys (retired PIV slot 82), its certificate shipped next to the old one. (c) Optionally the yearly root renewal with two YubiKeys at the same table. Same rules as today: you type every secret, the guide checks every step.

## What still needs your real YubiKeys (software cannot prove it)

The rehearsal used SoftHSM, a software stand-in that speaks the same language (PKCS#11) as a YubiKey. These parts only the trial on C (step 6) proves:
- the **touch** (the guide waits while the YubiKey blinks) and the PIN being asked for every signature through `libykcs11`;
- the **attestation** on your YubiKeys' firmware: newer YubiKeys (firmware 5.7.4 and later) use Yubico's newer certificate chain; the certificate file the prepare script downloads covers both, but which link signs your keys is only seen on the day;
- **two YubiKeys signing in one command** (steps 8.2 and 8.4);
- the smart-card service (`pcscd`) answering the live desktop's terminal (Debian allows it for the person at the screen; the rehearsal, which came in over the network, was refused, as expected);
- the exact wording of `ykman`'s questions (the stand-in asks none), and Disks making the LUKS sticks;
- for the Secure Boot keys: nothing about the ceremony needs hardware (they were made and checked in the rehearsal with the same Debian tools); whether the Dell's firmware takes them is the later enrolment step.

---

## One-page checklist (print this)

```
CEREMONY DAY                                   Date: __________
Code number (commit), first 12: ____________   Yubico number, first 16: ________________

BEFORE (Claude, with your yes)
[ ] Debian stick made    [ ] TRANSFER stick erased + start script    [ ] Checklist part Y printed
[ ] Mac ready (age, tools)    [ ] BitLocker recovery key on your phone

ON THE TABLE
[ ] Dell + charger  [ ] DEBIAN stick  [ ] TRANSFER stick  [ ] CA 1 + CA 2 sticks (empty)
[ ] YubiKeys A B C (labelled)  [ ] hub / 2 ports  [ ] checklist + PIN sheet + pen + envelope  [ ] phone

DELL
[ ] 3  Shut down, DEBIAN stick in, power on, tap F12, "UEFI: <stick>", Enter, "Live system"
[ ] 4  Wi-Fi on; TRANSFER in; Terminal; sh /media/user/TRANSFER/ceremony-live-prepare.sh
       READY box: commit + Yubico number match the paper   -> Wi-Fi OFF, Airplane mode ON
[ ] 5  sh ~/onemind-ceremony.sh   (REHEARSAL PASSED, Enter, commit, Yubico 16, SAME, PASSED)
[ ] 6  Trial on C: serial, TRIAL, y, PIN/PUK/mgmt, touch       -> attestation OK, reset
[ ] 7  A, B, C: prepare (PIN/PUK on the PIN sheet), make key, touch -> attestation OK x3
       Serials  A ________  B ________  C ________
[ ] 8  A+B together: 2 PINs, 2 touches. sha256 copied (Y7), last 4 typed. B+C: TEST-SIGN PASSED
[ ] 9  Disks: CA1, CA2 (LUKS). OPTION-B. CA passphrase x3 +1. SB (or SKIP): SB passphrase ~10x, GUID +
       3 fingerprints on the checklist. CA 1 in, Enter, (FIX), eject. CA 2 same
[ ] 10 TRANSFER in, Enter, transfer passphrase x8 (x10 with SB, same one), eject. OFFLINE PART COMPLETE. Power off

MAC
[ ] 11 Claude's command. sha256 16, CA 8 (db 8). Yes 1: environments (DONE). Yes 2: SET + passphrase x4 (x5)
       WIPE, erase the stick, tear up the passphrase line, ERASED. ONLINE PART COMPLETE

AFTER
[ ] 12 A / B / C in three places: ____________ / ____________ / ____________
       CA 1 / CA 2 in two of them: ____________ / ____________
       PIN sheet sealed, away from every key: ____________   Succession note sealed: ____________
[ ] Calendar: root renewal (90 days before expiry): __________  signer renewal: __________

ANY "STOP", "FAIL", "refusing", or something you did not expect: stop, photo, tell Claude.
```
