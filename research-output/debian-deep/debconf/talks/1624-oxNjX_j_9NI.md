<!-- SPDX-License-Identifier: Apache-2.0 -->
# Debian as though cryptographic authentication mattered

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=oxNjX_j_9NI |
| Event and speaker | DebConf11 (from the archive link of the recording); the host introduces the speaker as "Daniel Carl Gilmore" (probably Daniel Kahn Gillmor, UNCERTAIN spelling), who says he is part of the MonkeySphere project |
| Length | 42 |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — no tool to adopt, but sharp design rules for how a box should know who it is talking to; the tools named are dated |

## The answer first
The talk argues that Debian uses strong cryptography in many places (SSH, apt, TLS, email) but each piece keeps its own separate list of trusted keys, so users cannot manage trust in one place.
It proposes one user-controlled "who is this peer" service that every program asks.
For OneMind the lasting value is the design rules, not the tools: one owner-controlled trust store, scoped trust, and "identity is not permission".
Most useful step: keep the owner's root key offline, make revocation possible from day one, and keep "this key belongs to Zeus" separate from "Zeus may do X" in our gateway.

## What the talk says
- [00:43] "Cryptographic authentication" here means binding a public key (the shareable half of a key pair) to an identity, in a way maths can check. Plain DNS, Tor .onion names, Bitcoin addresses and shared-password schemes such as Kerberos are left out.
- [02:48] Why public keys: you cannot grant permission (authorisation) without knowing who someone is, and you cannot keep a secret without knowing who you are talking to. Shared secrets and one giant central authority do not scale, and the network is hostile.
- [04:14] Debian already uses public keys for TLS, SSH, OTR chat, email, package uploads, package downloads (secure apt) and new-maintainer checks, but each in its own separate way.
- [05:08] Current models and their flaws: X.509 certificate authorities (the "cartel" of companies that sign website certificates) are too big to fail; the OpenPGP web of trust is too hard for most people; per-protocol handshakes (ZRTP, OTR's SMP) only help one protocol.
- [05:51] DANE (putting keys in DNS, protected by DNSSEC) would just move the "too big to fail" problem to DNS registries, which governments can pressure.
- [08:09] Debian's setup is scattered: trust is configured in many places, and there are too many TLS libraries to audit.
- [08:55] Other systems centralise X.509 trust in system and user keyrings, but they lack "scoped delegation": trusting an authority only for certain names (for example an SPI-run authority for Debian sites only).
- [10:34] Key claims: there can be no single trusted authority for everyone, because threat models differ; and "protocols don't matter, endpoints do", so you should know it is the same person across web and email.
- [13:35] What Debian has: ca-certificates (all-or-nothing per authority, X.509 only), GnuPG (powerful but with poor defaults and a hard interface), separate SSH and OTR key handling, and many TLS libraries with their own often-flawed checks and weak revocation (OCSP and CRL, the ways to cancel certificates).
- [15:24] What is needed: a friendly identity manager the user controls, with a common API that all programs call to check a peer, and sensible defaults. The speaker says Debian, as an integrator, is well placed to build it.
- [17:12] Tools: MSVA (MonkeySphere Validation Agent) answers "is this key valid for this peer over this protocol?"; libmsv lets C programs ask it; p11-kit (PKCS#11 module handling) was being packaged; dirmngr (GnuPG's helper) tracks certificate revocation.
- [20:02] Call to maintainers: if your package talks over the network, check that it validates the remote side, and reuse a shared validator rather than writing your own.
- [21:44] Q&A: ssh-agent manages your own keys, not other people's. The speaker says gpg-agent then only cached passphrases, so gpg itself saw the secret key; he says GnuPG 2.1 was promised to change this.
- [33:42] Q&A: an SSH key can be attached as an OpenPGP subkey signed by your primary key; revoking the primary key then cuts it off everywhere. Generate a revocation certificate in advance; keep the primary key on a smartcard, on paper, or off the daily machine and work with subkeys.
- [36:53] A former Debian sysadmin says Debian distrusts its own LDAP and copies keys into files on each server. A Debian "role key" that certifies servers is floated in the discussion, so a first SSH login needs no manual fingerprint check; the speaker finds it useful but argues an identity signature should stay a statement of identity, not permission, with a separate list of who may enter.
- [37:42] Audience point: when you first log in to a new machine you get a fingerprint to check by hand, which almost nobody does. [40:27] The speaker also worries that a public web of trust exposes a social graph, another reason to keep certifications to "I met this person".
- [41:44] The talk ends by pointing to the MonkeySphere mailing list and IRC, related work in the FreedomBox project, and a distributed naming BoF.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep "who is this key" separate from "what may it do": keys prove identity; the capability gateway's rules grant actions | Take | Capability gateway, approvals | Speaker's main warning; our approval levels already work this way (our note, we already do this in design) |
| Owner root key offline on the YubiKey, daily work with sub-keys, revocation prepared at the ceremony | Take | Key ceremony, Secure Boot, update signing | Matches the talk's advice; our Secure Boot plan keeps PK and KEK offline and plans dbx revocation (we already do this in part) |
| Give boxes a box-level key signed by the owner key, so a new box or phone can trust it without reading fingerprints | Adapt | Mesh (Headscale, WireGuard), SSH, box pairing | The "role key certifies servers" idea; OpenSSH certificates are the Debian-native way today (our note) |
| One trust store per box for internal TLS, with a box-only CA scoped to box names | Adapt | NATS, gateway TLS, Market apps on k3s | Scoped trust: our own CA should never be able to vouch for outside sites (our note: X.509 name constraints) |
| Do not depend on DANE or MonkeySphere | Not for us | Networking | The speaker himself doubts DANE; MonkeySphere is an old project (our note: check if it is still in Debian) |
| Audit each OneMind service that talks over the network: does it really verify the other side? | Take | Go daemon, CLI, gateway, sync, backups | The talk's direct call to maintainers; cheap review item (our note) |

## Debian packages, tools and commands named
Names are as heard and corrected; the talk gives no Debian 13 versions.
- ca-certificates — system list of trusted certificate authorities — named as a Debian package.
- GnuPG (gpg, gpg-agent, dirmngr) — OpenPGP tools; dirmngr tracks revocation — named.
- OpenSSH, ssh-agent — remote login and its key holder — named.
- OTR — encrypted chat protocol — named.
- p11-kit — loads PKCS#11 modules (smartcard and token access) — speaker says he was packaging it.
- MonkeySphere, MSVA, libmsv — web-of-trust validation for SSH and TLS — speaker's project; Debian status not stated.
- libnss (NSS) — Mozilla TLS library, mentioned for Fedora's plan — named.
- DANE, DNSSEC, OCSP, CRL, X.509, WebID (FOAF+SSL), ZRTP — standards discussed, not packages.
- gitolite — Git server access control, from an audience member (heard as "Git Alite", UNCERTAIN).

## Open questions and things to verify
- The talk is from 2011. GnuPG 2.1 and later moved secret keys into gpg-agent (our note), so the gpg-agent criticism is outdated.
- Is MonkeySphere still maintained or in Debian 13? Not stated; verify before mentioning it anywhere (our note).
- p11-kit later became the common trust-store layer on many distributions (our note); check how Debian 13 wires ca-certificates and p11-kit before building our own trust store.
- Should box-to-box trust use OpenSSH certificates, our Headscale node keys, or a small internal CA? The talk gives principles, not an answer (our note).
- How should a OneMind owner revoke a lost phone or YubiKey across SSH, mesh, gateway and backups at once? The talk's "revoke once, cut off everywhere" goal is worth a design note (our note).
- Which TLS libraries do our own components use (Go crypto/tls, Python ssl, NATS)? Each may read trust differently, the problem the talk names (our note).
- The role-key idea was discussed but no decision was recorded.
- Speaker surname and some audience names came from speech-to-text; "Bonski Dvor" (venue) UNCERTAIN.

## One line from the talk
"Protocols don't matter. Endpoints do."
