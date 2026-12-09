<!-- SPDX-License-Identifier: Apache-2.0 -->
# The first key ceremony, 2026-12-06: what we did, what went wrong, and how to do it again

**Who:** Zeus (founder, the only key holder) with Claude guiding over chat and photos.
**When:** 2026-12-06, about 4:30 PM to 9:04 PM ET (offline part on the laptop, then the online part on the Mac).
**Result:** done. The first signed release used these keys the next day (OneMind OS 0.1.20261207193752, Alpha).
**Decisions it carries out:** D-031 (root on 3 YubiKeys, 2 of 3 needed), D-010 (online keys in main-only GitHub environments), KEYS.md decision 1 option B (RAUC CA on two encrypted sticks for now).
**Public values only.** No PIN, PUK, passphrase or private key is in this file or anywhere in the repo. The full public record is `os/update/ceremony-records/2026-12-07/`.

Founder's verdict: "super simple, and the guided ceremony was powerful." This file exists so the next ceremony (root renewal, a new key holder, or Secure Boot enrolment) can be done the same way without this chat.

## 1. What a key ceremony is, in plain words
A key ceremony is the one time the master keys are made, on a computer that is never online, so no one can ever copy them off a network. Everything that ships later (updates, the installer, Secure Boot) is signed by keys that chain back to these. If the master keys are safe, a box can always tell a real OneMind update from a fake one.

## 2. What was made and where it lives now
| Key | What it does | Where it lives | Public check |
|---|---|---|---|
| Root (master) key, 3 parts A, B, C | Signs the list of who may sign updates. Any 2 of 3 can act | One part on each of the 3 YubiKeys (PIN + touch every time) | root.json sha256 `f3010598…e879324b`; key IDs A `6e7072d03e24004f`, B `6319d9ff598df4e7`, C `447155509a753e23` |
| 3 online update keys (targets, snapshot, timestamp) | Sign each update and the "freshness" file | GitHub environment `tuf-signing` (main only) | key IDs targets `ac2350432438e444`, snapshot `98c67cbaa012acec`, timestamp `619f5fa2ddc12e2b` |
| RAUC CA | The authority the box trusts for update bundles | Encrypted on CA sticks 1 and 2 | sha256 `70:53:87:18:…:0A:03` |
| Release signer ("OneMind release signer 2026") | Signs the update bundles; renew before 2027-12-07 | GitHub environment `rauc-signing` (main only) | sha256 `60:B8:CC:99:…:06:07` |
| Secure Boot PK, KEK | The owner keys for the firmware | Encrypted on CA sticks 1 and 2 | PK `18:EE:64:80:…:7F:43`, KEK `8F:15:E7:29:…:18:6D` |
| Secure Boot db | Signs the boot files | GitHub environment `secureboot-signing` (main only) + an encrypted backup on the CA sticks | `69:E3:4A:11:…:3B:EE`; owner GUID `5e2c6dcb-262d-42c4-9176-7059b380f739`; NOT enrolled in any firmware yet |

**Custody (do this once):** the 3 YubiKeys in 3 different places; CA sticks 1 and 2 in two of those places; the PIN/PUK paper apart from every YubiKey; a sealed succession note (who can act if the founder cannot). The Debian stick and the TRANSFER stick hold nothing secret and can be reused.

**Renewal calendar:** root expires 2027-12-06 → renew by about 2027-09-07 (90 days before); release signer expires 2027-12-07 → renew before then. Both need a small ceremony with 2 of the 3 YubiKeys.

## 3. What you need (the kit)
| Item | Used for | Notes |
|---|---|---|
| A laptop used offline (we used a Dell Latitude 5540 with Windows on its disk) | The ceremony computer | Its disk is never touched: everything runs from the live USB and is forgotten at power-off |
| 3 YubiKeys (YubiKey 5 series; ours had firmware 5.4.3) | The root key parts | Two USB ports at once (or a hub), because two keys sign together |
| USB stick #1 | Debian 13 live (XFCE) | Verify the ISO's SHA-256 and Debian's signature first |
| USB stick #2 "TRANSFER" (exFAT) | Carries public files and encrypted online keys to the Mac | Erased at the end |
| USB sticks #3 and #4 (CA1, CA2) | Encrypted copies of the RAUC CA and Secure Boot keys | Each with its own passphrase |
| Paper and pen | PINs, PUKs, passphrases, fingerprints | Never photograph the PIN paper |
| The Mac with `gh`, `age` and a Python 3.12 venv | The online part (Y10 to Y13) | Two "yes" moments in GitHub settings |

## 4. The steps we followed
The guide is `scripts/ceremony-guide.py` (offline: `--yubikey`; online: `--yubikey --online <TRANSFER folder>`), at the reviewed commit `4710be34026f2f1f6dbbb5ca1a120fb3f642bd7a`. It resumes where it stopped and skips finished steps. The step list is `os/update/CEREMONY-CHECKLIST.md` part Y; the background is `os/update/CEREMONY.md`.

1. **Before the day (Mac):** download the Debian live ISO, verify SHA-256 + the Debian CD signing key; write stick #1 (`sudo dd`, then `cmp` = SAME); format TRANSFER as exFAT and put `ceremony-live-prepare.sh` + `commit.txt` on it.
2. **Boot the laptop from stick #1** (F12 boot menu on the Dell). Log in as `user`, password `live` (the Debian live default) if the screen locks.
3. **Online once:** connect by cable, run the prepare script (installs the tools at pinned versions), then unplug the network for good.
4. **Offline part (Y0 to Y9), all by the guide:** fix the clock, check the reviewed commit (type its first 12 characters), trial on one YubiKey then reset it, set PINs/PUKs on the 3 keys, make the root (2 of 3) and test-sign with two keys, make the online keys, make the RAUC CA and release signer, make the Secure Boot keys (type `SB`), copy to CA1 and CA2, write TRANSFER (one transfer passphrase, used for every file), clean up, power off.
5. **Online part on the Mac (Y10 to Y13):** plug in TRANSFER; lock the 3 GitHub environments to `main` (Zeus's yes); the guide loads 8 secrets straight from the encrypted files into GitHub (the plain keys never touch the disk); type `WIPE`, erase TRANSFER (Disk Utility or `diskutil eraseDisk ExFAT TRANSFER GPT <disk>`), type `ERASED`.
6. **After:** open the root PR (public files only), merge it, then the first release.

## 5. What went wrong, and the fix (so next time is smoother)
| Problem | Fix |
|---|---|
| macOS blocked writing the USB stick from a script (privacy rules) | Zeus ran `sudo dd …` himself in Terminal (`! sudo dd …` in the chat), then `cmp` showed SAME |
| The Dell refused to boot the stick ("operating system loader has no signature") | Use the F12 one-time boot menu and the Debian entry; Secure Boot settings were left alone |
| The laptop clock was 5 hours behind (Windows keeps the hardware clock in local time) | `sudo date -u -s '<UTC time>'` before the ceremony; the guide checks it |
| A "wrong current PIN" on a new YubiKey | The default PIN is 123456; type it on the number row, not the number pad |
| Key B's PIN got blocked after 3 wrong tries | `ykman piv reset` on that key (it was before the root was made on it), then set the PIN again |
| A touch timed out during signing | Touch the YubiKey as soon as it blinks; the guide retries |
| Typos in commands (`unmount`, `cryptsetup luksformat`, `/dev/sbd`) | The correct words: `umount`, `cryptsetup luksFormat`, `/dev/sdb`. Copy commands exactly |
| "That folder does not exist" at the CA1 copy step | The encrypted stick was not opened yet. Open it by hand: `lsblk` (find the 57.7G usb disk, e.g. sdb) → `sudo cryptsetup open /dev/sdb ca1` → `sudo mkdir -p /media/user/CA1` → `sudo mount /dev/mapper/ca1 /media/user/CA1`; type `/media/user/CA1` in the guide. To close: `sudo umount /media/user/CA1` → `sudo cryptsetup close ca1` → unplug. Same with `ca2` / `CA2` |
| "Folder is on the same device as the work folder" | Same cause: the stick was not mounted, so the folder was on the laptop itself. Mount it first |
| The Mac froze when TRANSFER was plugged in | Finder and Spotlight indexing the stick; plugging it in again with no window open worked. Add `.metadata_never_index` to the stick |
| The guide asked for the first 16 characters of root.json's sha256 and the first 8 of fingerprints | Read them from the paper sheet; type hex without colons (for example `f301059857576d69`, `70538718`, `69E34A11`) |

**For next time (improvements to make in the guide):** auto-detect and open the CA sticks (no hand mount); show the exact `umount`/`close` commands at each "eject" prompt; warn about the number pad at the PIN prompt; print the clock check before anything else.

## 6. Where to get help
- **This repo:** `os/update/CEREMONY.md`, `os/update/CEREMONY-CHECKLIST.md` (part Y), `os/update/KEYS.md`, `docs/learning/founder/13-the-key-ceremony-explained.md`.
- **Yubico (YubiKey maker):** support.yubico.com, and the `ykman` documentation (docs.yubico.com/software/yubikey/tools/ykman/).
- **Debian live images and their checks:** debian.org/CD/verify and cdimage.debian.org.
- **The update security framework we use (TUF):** theupdateframework.io; **RAUC:** rauc.readthedocs.io.
- **People:** today, the founder is the only key holder and Claude guided. Before the next ceremony, name a second trusted person who knows where the sealed succession note is.
