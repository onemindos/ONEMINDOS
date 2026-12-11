<!-- SPDX-License-Identifier: Apache-2.0 -->
# Sequoia-PGP, v5 OpenPGP, Authentication, and Debian

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=Xhy_a7mWamg |
| Event and speaker | DebConf22 (archive file name). Justus Winter, co-founder of Sequoia PGP (name heard as "Eustace"/"Justus Winter") |
| Length | 45 min |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — explains the modern replacement for GnuPG and how to trust keys sensibly; touches our apt and kit signing |

## The answer first
OpenPGP is the signing and encryption standard Debian uses to prove packages and package lists are genuine. Sequoia is a new implementation in Rust, built as a library first, with a drop-in replacement for gpgv (the signature-checking tool apt uses).
The talk also covers the then-coming revision of the OpenPGP standard (stronger defaults, older algorithms removed) and argues for trusting keys by delegating to someone you already trust, such as your organisation, rather than checking fingerprints by hand.
Most useful for OneMind: check signatures with a small, verify-only tool and lean modern algorithms (Ed25519), and use a scoped "organisation CA" idea for our kit and Market signing keys.

## What the talk says
- [02:11] Sequoia is an OpenPGP implementation written in Rust (a memory-safe language), about five years old. The team worked on GnuPG before and found it hard to change: few tests, tightly coupled parts, side effects while parsing.
- [03:27] Rust challenges in Debian: many small libraries mean more packaging work, and Rust does not yet support every Debian architecture. A GCC back-end for rustc and a Rust front-end for GCC should help.
- [05:19] Design goals: library first, command line second (GnuPG is the reverse, with gpgme wrapping the command line). The easy path should be the secure path. Strong docs, many tests, and use of the system's key stores, TPMs (the security chip in a PC) and OpenPGP smart cards.
- [08:29] Status: version 1.0 released in 2020 with a stable API. A stateless command-line tool, sq, aimed at power users like keyring maintainers. A certificate store and a secret key store (covering software and hardware keys) were in development. Network services: HKP and WKD key lookup, DANE planned. RPM's built-in OpenPGP code was replaced with Sequoia.
- [10:08] OpenPGP CA: a tool for an organisation to vouch for its members' keys. Users decide once to trust the organisation's CA (certificate authority, the party that vouches); the output works with GnuPG's web of trust (people vouching for each other's keys).
- [11:15] Hagrid runs keys.openpgp.org. It publishes user IDs only with the owner's consent, which can be withdrawn. It can host WKD for your own domain if you point DNS at it.
- [12:43] The OpenPGP interoperability test suite feeds about 1,100 test files into many implementations through SOP (Stateless OpenPGP, a common command-line interface). It had found at least 92 bugs.
- [13:41] Thunderbird's built-in OpenPGP uses the RNP library; Sequoia re-implements the RNP interface so Thunderbird can use Sequoia instead.
- [15:01] The "chameleon" project re-implements the GnuPG command line to break lock-in. It started with gpgv. The speaker uses his own gpgv replacement to check all his Debian package lists.
- [16:28] OpenPGP revision: RFC 4880 dates from 2007. A design team with members from every major implementation produced a new draft, then in IETF working group last call and expected later that year.
- [18:23] New in the revision: authenticated encryption (tamper-evident) everywhere symmetric encryption is used; Argon2 for passphrase-protected keys; non-deterministic signatures; padding to hide message size; SHA-256 fingerprints, which are much longer.
- [20:33] Algorithms: mandatory Ed25519/X25519 (EdDSA and ECDH); Ed448/X448 should be supported; RSA and ECDSA allowed; DSA and ElGamal out. MD5, SHA-1 and RIPEMD out. AES the only required cipher; OCB the required authenticated mode, GCM allowed for FIPS (US government rules) needs.
- [22:53] Authentication means linking a name or email to a key. Options: always trust (fails against an active attacker); TOFU, trust on first use like SSH, which gets stronger over time; delegation; or comparing fingerprints, which costs work for every contact.
- [25:53] TLS delegates to hundreds of strangers (commercial CAs). Better: delegate to someone aligned with you, like your organisation's IT person. Debian's keyring maintainers could publish such vouching for all Debian members. He demos a mock Debian CA with OpenPGP CA.
- [30:40] Bridging: organisations' CAs can vouch for each other, scoped so each CA can only vouch for its own domain. Future idea: encode roles too (for example "may publish source releases for this project") to protect the software supply chain.
- [37:02] Specs in progress: a shared certificate directory (one file per certificate, like Debian's keyring), a web of trust spec, key maintenance guidance. He closes (39:52) by urging people never to design their own crypto protocol.
- [41:23] Q&A: sq could not yet use hardware tokens directly; programs can use keys held by gpg-agent. At 42:45: post-quantum algorithms are not in this revision, because the draft had to be finished; work on them is mostly waiting on the NIST competition. At 44:00: porting apps from gpgme often gives smaller code.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Use Debian's own apt signature check as shipped; in Debian 13 apt checks repository signatures with sqv from Sequoia (our note, verify) | Take | Image build, apt sources | Debian native first; the speaker himself uses a small gpgv-style verify-only replacement for his package lists |
| Sign our own .deb repository and offline packs with an Ed25519 OpenPGP key, and avoid DSA, ElGamal, MD5 and SHA-1, which the revision drops (our note) | Take | Our .deb packages, kits | Matches the talk's lean modern algorithm list |
| Keep update metadata in TUF and RAUC as today; do not invent our own signature format | Take | Update pipeline | The talk warns against home-made crypto protocols |
| Model kit and Market publisher trust as a scoped CA: our root vouches for each publisher key, limited to that publisher's own kits (our note) | Adapt | Market, kits, capability gateway | The talk's scoped delegation is exactly what a Market needs |
| Use sq for key ceremony scripts where we handle OpenPGP keys (our note) | Watch | YubiKey key ceremony | sq could not use hardware tokens in 2022; check current support |
| Plan for post-quantum signatures later; not urgent (our note) | Watch | Boot and update trust | The revision left post-quantum out |

## Debian packages, tools and commands named
- Sequoia PGP — OpenPGP library in Rust — the talk does not say what is packaged in Debian
- sq — Sequoia's command-line tool
- gpgv — GnuPG's detached-signature verifier used by apt; Sequoia was re-implementing it
- GnuPG (gpg), gpg-agent, gpgme — the classic OpenPGP tool, its key agent and its library
- gmime — mail library that uses gpgme
- OpenPGP CA — tool for organisations to vouch for member keys
- Hagrid / keys.openpgp.org — consent-based keyserver
- HKP, WKD, DANE — ways to find someone's public key over the network
- SOP (Stateless OpenPGP) — common command-line interface for OpenPGP tools
- OpenPGP interoperability test suite
- RNP — OpenPGP library used by Thunderbird (heard as "RMP")
- RPM — package manager whose OpenPGP code was ported to Sequoia
- OpenPGP.js, GopenPGP, PGPainless, Bouncy Castle — other implementations
- MonkeySphere — tool to use OpenPGP for SSH access, mentioned as a future user
- Argon2 — modern password hashing

## Open questions and things to verify
- The revised standard was later published as RFC 9580 in 2024 (our note); details may differ from this 2022 draft, which the speaker called "v5".
- Confirm that Debian 13 apt uses sqv by default and what keys and algorithms it accepts (our note).
- Whether sq now supports OpenPGP smart cards and YubiKeys directly (our note).
- Whether Debian's keyring maintainers ever adopted the CA idea; the talk only proposes it.
- Names heard as "Eustace", "Bauhollandstiftung" and "PEP Foundation" are UNCERTAIN.

## One line from the talk
"Please don't roll your own crypto protocol."
