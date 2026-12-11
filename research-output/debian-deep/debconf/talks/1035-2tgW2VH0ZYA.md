<!-- SPDX-License-Identifier: Apache-2.0 -->
# Let's use Ed25519 with GnuPG 2.1 and Gnuk Token!

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=2tgW2VH0ZYA |
| Event and speaker | DebConf17 (the speaker mentions the DebConf 17 key-signing list); speaker introduced as Niibe, the author of the Gnuk token. |
| Length | 24 min |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — short and dated (GnuPG 2.1), but it backs a sound choice for our key ceremony: modern Ed25519 keys on hardware tokens |

## The answer first
Use modern elliptic-curve keys (Ed25519 for signing) instead of big RSA keys, and keep the private key on a hardware token. The talk is a 2017 how-to for GnuPG. It supports our choice of Ed25519-style keys for the YubiKey ceremony and signed updates, but the details are about OpenPGP, which is not our main signing path.

## What the talk says
- [01:00] GnuPG 2.1 is the default in Debian stretch, so elliptic-curve keys (ECC) are easy to get today. The speaker's message: do not wait, because moving everyone to new keys takes years.
- [01:47] ECC gives the same strength with much smaller keys, which the speaker says saves energy. It is not safe against future quantum computers, just like RSA.
- [03:41] GnuPG offers two families: "classic" curves from standards bodies (NIST, Brainpool, and the Bitcoin curve), and "modern" curves (Curve25519). The classic ones are hard to implement correctly and some people doubt how they were chosen.
- [06:00] GnuPG supports Ed25519 for signatures and X25519 for encryption. Naming is confusing: the curve is Curve25519, the signing protocol is Ed25519, the encryption one is X25519.
- [07:07] At that conference only 4 of 142 people on the key-signing list had an Ed25519 key.
- [08:18] The Gnuk token (free-software USB token, 72 MHz chip) signs in about 0.1 s and is built to resist side-channel attacks. OpenSSH already accepts Ed25519.
- [10:16] Gaps in 2017: the OpenPGP standard update did not yet cover X25519; only a subset of SKS key servers handled ECC [11:10]; a web-of-trust graph tool did not [11:38]; SSH access to some Debian service (name garbled in the transcript, UNCERTAIN) did not yet accept Ed25519 keys [11:55]; and the Debian key ring did not yet, because part of the infrastructure ran an old stable release [17:08].
- [12:17] Recipe: use a throw-away GnuPG home folder, run gpg with the expert option, pick ECC for sign and encrypt with Curve25519, then add an authentication subkey for SSH. 
- [18:25] He recommends a separate new key for new algorithms, though an authentication-only Ed25519 subkey on an old key also works.
- [21:19] A token can be tampered with in the supply chain (even by the seller), so he advises building the firmware yourself with your own toolchain and flashing it [22:51].

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Prefer Ed25519 for owner and update-signing keys | Take | Key ceremony, TUF metadata, RAUC signing | Small, fast, widely supported (our note: TUF and RAUC support it; check YubiKey model support first) |
| Test key steps in a throw-away key folder before the real ceremony | Take | YubiKey ceremony (Step 5) | Cheap rehearsal avoids mistakes on the real key |
| Think about token supply chain: who flashed it, what firmware | Adapt | Recovery kit, ceremony checklist | Buy hardware direct, record serial numbers |
| Gnuk as our token | Not for us | Hardware | We already chose YubiKey |

## Debian packages, tools and commands named
- gnupg (GnuPG 2.1, gpg --expert, the addkey sub-command), libgcrypt, openssh, SKS key servers, the Debian keyring, Gnuk token (and its reference board, name garbled in the transcript, UNCERTAIN), GNUPGHOME, Ed25519, X25519, Curve25519.

## One line from the talk
"So having an ECC key is easy now."
