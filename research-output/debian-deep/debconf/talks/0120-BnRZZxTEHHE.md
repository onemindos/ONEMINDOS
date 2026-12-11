<!-- SPDX-License-Identifier: Apache-2.0 -->
# The current state of PQC

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=BnRZZxTEHHE |
| Event and speaker | MiniDebConf Cambridge (named in the archive header); speaker Karthik (first name only) |
| Length | 34 min |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — good plain overview of post-quantum crypto; one concrete Debian 13 item (OpenSSH hybrid) |

## The answer first
Post-quantum cryptography (PQC) is new public-key maths meant to survive quantum computers. The talk says the standards are now mostly final, the libraries are maturing, and Debian should start planning. For OneMind: use the hybrid OpenSSH mode now, and plan long-lived signing keys with PQC in mind.

## What the talk says
- [01:14] The threat: a large quantum computer would break RSA and elliptic-curve keys (the keys behind most signatures and key exchange). The speaker guesses 5 to 8 years, and surely within 10 to 15, and says to start early because migration is slow.
- [03:41] Shor's method breaks RSA and elliptic curves; Grover's method only halves the strength of symmetric ciphers and hashes: AES-256 drops to about AES-128 strength and SHA-512 to about SHA-256 [04:44]. Elliptic curves fall first because their keys are small [06:44].
- [07:12] NIST has standardised three schemes and others are close. Different maths is deliberately chosen so a break in one family leaves an alternative. Governments are pushing migration deadlines.
- [11:25] Families: lattice (ML-KEM, formerly Kyber, for key exchange; ML-DSA, formerly Dilithium, for signatures; Falcon still draft), hash-based signatures (spoken as "FNDSA"/"Sphinx"; SLH-DSA is the standard name, UNCERTAIN), and code-based (very large keys, still in the final round).
- [14:23] Hybrid is the advice for now: combine a PQC scheme with a classic one (for example ML-KEM plus X25519), so safety holds if either survives.
- [15:28] The cost: keys and signatures are much bigger. Only Kyber 768 roughly fits one network packet; Dilithium and others do not. Code with fixed buffers may break, and CPU and bandwidth use rise [18:29].
- [20:05] Libraries: liboqs is for prototyping only, being turned into a production, audited project (PQ Code Package, Linux Foundation). That new project is not in Debian 13 yet; the speaker guesses 6 to 8 months [30:18].
- [26:16] OpenSSH 9.9, in Debian 13, supports a hybrid PQC key exchange, but it must be switched on with a flag [26:26]; the speaker described it as ML-KEM plus X25519 [32:35]. TLS 1.3 with PQC already works in Chrome and Cloudflare.
- [22:00] Debian-wide questions raised: effect on package signing and releases, SSH, mirrors, TLS and certificates, and the web of trust (keep old keys and add new ones, or start again) [24:07]. Advice: start generating new keys now and sign them with the old keys while classical crypto is still safe [31:15].

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Confirm the hybrid ML-KEM plus X25519 key exchange is on in the box's OpenSSH | Take | SSH access, remote management | Talk says it is in Debian 13 but must be enabled with a flag; protects recorded traffic against later quantum attack (our note) |
| Write down a PQC plan for the long-lived signing keys (update signing, TUF, Secure Boot) | Watch | Update signing, YubiKey ceremony | Keys signed today may live 10+ years; no PQC option in the tools yet, so only plan (our note) |
| Check size limits in our own protocols (NATS, WireGuard, Headscale) | Watch | Mesh, messaging | (our note) The talk warns bigger keys can break fixed buffers and packet limits; it never mentions NATS, WireGuard or Headscale |

## Debian packages, tools and commands named
- openssh (9.9, hybrid PQC key exchange, in Debian 13)
- openssl (version 3) with the oqs provider (liboqs)
- liboqs, PQ Code Package, Bouncy Castle (Java)
- Firefox and Chrome TLS 1.3 PQC support
- Standards: FIPS 203 (ML-KEM), 204 (ML-DSA), 205 (hash-based, name garbled in the transcript), 206 (Falcon, draft)

## One line from the talk
"The ECC will be the first one to go."
