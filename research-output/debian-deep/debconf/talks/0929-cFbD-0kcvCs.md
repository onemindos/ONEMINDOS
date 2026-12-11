<!-- SPDX-License-Identifier: Apache-2.0 -->
# Gnuk+GnuPG Explained for Debian Developers and Users

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=cFbD-0kcvCs |
| Event and speaker | The speaker says he designed and wrote Gnuk; his name is not stated in the talk. The archive link points to DebConf18 (2018); he mentions a similar talk "last year in Montreal". |
| Length | 26 |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — lowered from 3: a clear picture of how GnuPG uses a hardware key, but our ceremony uses YubiKey PIV and X.509, not OpenPGP, and the talk is from 2018 and partly out of date |

## The answer first
The talk explains, with a live family role-play, how GnuPG talks to a hardware key: the private key never leaves the token, and a chain of small programs passes the request and PIN along. It then argues for modern elliptic-curve keys (Ed25519 for signing, Curve25519 for encryption): small, fast and resistant to common side-channel attacks. For OneMind, the useful part is the principle: keep the offline signing key on the hardware token, never on a disk. The talk is about OpenPGP on a Gnuk token; our own files say the TUF root sits on the YubiKey's PIV slot as ECDSA P-256 (our note), so the Ed25519 advice applies only where we use OpenPGP or software keys.

## What the talk says
- [00:25] Last year's version put the demo at the end and video viewers missed it, so this time the demo comes first.

- [00:58] GnuPG (the GNU privacy tool for signing and encryption) is several programs: gpg (front end, public key work), gpg-agent (handles all private key work), scdaemon (smart card daemon, talks to the token) and pinentry (the small window that asks for your PIN).

- [01:41] Live role-play with family members and a Debian developer acting as the user. A signature request flows: user to gpg, gpg makes a hash (fingerprint of the file), gpg-agent, scdaemon, back to pinentry for the passphrase, then the token signs and the signature travels back.

- [04:31] Normally the private key sits in a file on disk; here it lives inside the Gnuk token and never comes out.

- [07:05] Gnuk is free-software firmware for a USB token made only for GnuPG. The FST-01 is its reference free hardware design. Goals: users control their own crypto, smallest possible attack surface, and anyone can rebuild it.

- [08:02] All documents are public and only free tools are used (KiCad for the board, the GNU toolchain for firmware, OpenOCD to flash it). No NDA is needed, which helps avoid hidden backdoors.

- [08:42] One token with the key inside can be used on several computers: work, home, travelling.

- [09:19] In Debian since stretch: GnuPG 1.4 is "classic" (package gnupg1, command gpg1); the "modern" 2.1/2.2 provides the gpg command. Stretch has 2.1.18; buster gets 2.2.9, the upstream version at the time. The 2.0 line reached end of life.

- [11:03] Big change in 2.1/2.2 (described in the package's README.Debian): gpg-agent handles all secret keys, scdaemon all smart card access, dirmngr (directory manager) all network access, and a new private key format.

- [11:49] New algorithms: classic NIST curves are supported, but he recommends modern ECC: Ed25519 to sign and Curve25519 to encrypt. Fast, small keys and small signatures (he says 32 bytes; UNCERTAIN, see below), and immune to many common side-channel attacks (leaks from timing, power or radio noise), though still weak against quantum computers.

- [13:23] He believes Gnuk is the only product on the market with modern ECC whose implementation you can inspect. OpenSSH also supports Ed25519, so gpg-agent plus Gnuk can hold your SSH key.

- [14:11] Two migration paths: conservative (keep the RSA master key for the web of trust, add an Ed25519 authentication subkey for SSH, optionally signing and encryption subkeys) or radical (a second, all-new ECC key set).

- [16:13] Q&A on side channels: many RSA implementations are not constant-time, so radio emissions or timing can leak key bits; typical Ed25519/Curve25519 code is constant-time. Timing attacks can work over the network; radio or power attacks need a nearby device or another process on the same machine.

- [18:30] OpenPGP card PINs are not limited to 6 or 8 digits; Gnuk accepts long input.

- [20:47] A Debian developer in the audience said the intent is that ECC keys work everywhere now that GnuPG 2.1 is in stable. He was not certain, but believed the Debian sysadmin team had updated LDAP and db.debian.org, and said one developer has a pure-ECC key in the keyring.

- [22:20] The prototype board looks fragile. Nitrokey in Germany sells a version (Nitrokey Start); the FSF sells the FST-01 with different firmware; the newest firmware is on his site and on salsa.debian.org. An audience member asked for a sturdier case, noting YubiKey lacked ECC then.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep offline keys (Secure Boot PK/KEK, TUF root) on the YubiKey, never on disk | Take (we plan this) | Key ceremony, Secure Boot, TUF | The talk's whole point: the key stays inside the token and only signatures come out |
| Use Ed25519 for software or OpenPGP keys where the format allows (our note: TUF online keys are already ed25519; the TUF root on the YubiKey is ECDSA P-256 via PIV, per our key notes) | Take | TUF online keys, our apt repo, SSH | The talk argues Ed25519 is small, fast and constant-time; hardware PIV slots may not offer it |
| If we sign our own apt repo or kits with OpenPGP, use an Ed25519 signing subkey on the token (our note) | Adapt | Kits, offline packs, package repo | Same design as the talk's conservative path: master key offline, subkey for daily work |
| Note that Secure Boot db/PK/KEK keys must stay RSA (our note) | Take | Secure Boot | UEFI firmware expects RSA-2048 certificates; Ed25519 does not apply there |
| Write the ceremony doc with the gpg, gpg-agent, scdaemon, pinentry chain explained plainly | Adapt | Recovery kit, ceremony docs | Helps the owner understand where the PIN goes and why the key cannot be copied |
| Consider an open-firmware token (Nitrokey Start / Gnuk) as a second backup key | Watch | Key ceremony | Free and inspectable; but the talk itself says the hardware is not robust |

## Debian packages, tools and commands named
- gnupg / gpg — modern GnuPG 2.1/2.2, the gpg command — in Debian (2.1.18 in stretch, 2.2.9 for buster, per the talk)
- gnupg1 / gpg1 — classic GnuPG 1.4 — in Debian as a separate package
- gpg-agent — handles private keys — part of GnuPG in Debian
- scdaemon — smart card access — part of GnuPG in Debian
- pinentry — PIN prompt window — part of the GnuPG stack in Debian
- dirmngr — network access for GnuPG — part of GnuPG in Debian
- Gnuk — free firmware for a GnuPG token — sources on salsa.debian.org per the talk
- FST-01 — free hardware reference token (sold by the FSF per the talk)
- Nitrokey Start — commercial Gnuk-based token
- OpenSSH — supports Ed25519 keys
- KiCad, GNU toolchain, OpenOCD — tools used to design and flash the token
- OpenSSL — mentioned as a timing-attack example for TLS servers

## Open questions and things to verify
- The talk is from 2018. YubiKey firmware has supported Ed25519 for OpenPGP since about 2019, so the "YubiKey lacks ECC" remark is out of date. (our note, verify on our exact YubiKey model)
- Debian 13 apt verifies signatures with sqv (Sequoia) rather than gpgv by default; check our repo key type works with it. (our note, verify)
- The speaker's name is not said in the transcript.
- The exact signature size he stated is unclear in the captions ("32 bytes"; Ed25519 signatures are 64 bytes). UNCERTAIN.
- He mentions NIST P-256 and "P-512"; the real curve is P-521. UNCERTAIN, likely a mishearing.
- The FST-01 firmware difference was said to relate to the random number generator and export control. UNCERTAIN.

## One line from the talk
"to minimize the attack surface as small as possible"
