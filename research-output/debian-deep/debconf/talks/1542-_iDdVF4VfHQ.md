<!-- SPDX-License-Identifier: Apache-2.0 -->
# OpenPGP discussion and skillshare

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=_iDdVF4VfHQ |
| Event and speaker | DebConf12 (from the archive link in the transcript header); speaker introduced as Daniel, nicknamed dkg (surname garbled in the transcript, UNCERTAIN) |
| Length | 44 min |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — good plain lessons on key handling (offline master key, subkeys, revocation) that apply to our YubiKey ceremony; the rest is 2012 GnuPG detail |

## The answer first
This is a hands-on talk about how to use OpenPGP keys well. For OneMind the useful part is the key-hygiene advice: keep the main key offline, do daily work with subkeys, and make a revocation certificate on day one. It maps straight onto our owner-key ceremony and recovery kit.

## What the talk says
- [02:14] An OpenPGP certificate is about identity. Identity is the base for secrecy (who can read) and integrity (who wrote it). Debian uses it for votes, uploads, new-member checks and the archive signing key.
- [07:28] A "key" is really a bundle: a main (primary) key, one or more user IDs, subkeys, and signatures tying them together. Do not mix up "key ID" with "user ID".
- [09:19] Short 8-digit key IDs are easy to fake; collisions can be made in hours. Use the full fingerprint, or at least 16 digits. Old v3 keys are being dropped by GnuPG.
- [18:35] Separate "signing data" from "certifying" (vouching that a key belongs to a person). Do not use one key for every purpose; use subkeys for encrypting and for signing so an attack in one area cannot be replayed in another.
- [21:06] Uploading a key to the public key servers is permanent, and signatures reveal who has met whom. Sign only after you have checked the person; it means "identified", not "friend".
- [25:59] "Validity" means you believe a key belongs to a person. "Trust" means you accept that person's vouching for others. Trust stays private on your machine; revocations are public.
- [31:51] Keep the secret key safe and also reachable. Keep the main key offline; smart cards help but wear out and have had extraction attacks (the speaker's view, 2012).
- [37:21] A certification can carry an expiry date (a soft one-year vouch that you can renew) instead of being forever.
- [38:10] Make a revocation certificate at once and store it apart (USB or paper). You can also name another key, or a trusted friend, who may revoke yours. Config tips: fetch keys over HKPS (needs gnupg-curl), show the long key ID, avoid phone-home key fetching, and make certifications with SHA-512. Debian has sway with the GnuPG maintainers and may change defaults itself if upstream will not [42:56].

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep the root signing key offline on the YubiKey; sign day-to-day work with subkeys or lower keys | Take | YubiKey key ceremony, TUF-signed update metadata | Same principle: a stolen daily key must not equal a stolen root |
| Pre-make and store a revocation or recovery path for every signing key | Adapt | Recovery kit, update-signing key procedure | The talk's lesson: losing the key without a revocation leaves it valid forever |
| Always show full fingerprints, never short IDs, in our tools and docs | Take | Signed installer image, kits, CLI | Short IDs are forgeable |
| Web of trust and key servers | Not for us | none | We use TUF and our own key, not a public web of trust |

## Debian packages, tools and commands named
- gnupg (gpg, gpg.conf, "gpg --edit-key", trust command)
- gnupg-curl (heard as "gpg-curl", for HKPS)
- SKS key server (other key server names garbled in the transcript, UNCERTAIN)
- HKP and HKPS (key server protocols)
- nettle library (has some OpenPGP parsing)
- Gobby (shared notes)

## One line from the talk
"Keeping your secret key material secret is actually really critically important."
