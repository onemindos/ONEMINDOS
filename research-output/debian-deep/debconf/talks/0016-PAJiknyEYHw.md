<!-- SPDX-License-Identifier: Apache-2.0 -->
# Rethinking Cryptography in the Linux Kernel: Preparing for the Post-Quantum (PQC) Era

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=PAJiknyEYHw |
| Event and speaker | DebConf25 (named by the session chair); speaker introduced as Yoon Sung Kim (spelling may be wrong), a kernel security researcher who does fuzzing |
| Length | 41 min |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — good plain background on why RSA/ECC will age out, but almost nothing Debian-specific or kernel-specific is delivered |

## The answer first
This is a survey of post-quantum cryptography (PQC): which algorithms are at risk, which are safe, and which new standards exist. The title promises kernel details, but the kernel table at the end was only shown, not explained. For us it is background for a future signing-key and VPN plan, not a task today.

## What the talk says
- [01:35] Quantum computers attack the maths behind RSA and elliptic-curve (ECC) keys. The speaker says Secure Boot, kernel module signing and software distribution integrity all depend on those keys. The speaker states he is not a quantum expert.
- [03:02] Shor's algorithm breaks RSA, ECDSA and ECC. Grover's algorithm only halves the strength of symmetric ciphers and hashes, so AES-128 and SHA-256 stay fine. The practical rule is to replace public-key crypto first.
- [11:23] A machine able to do this (a "CRQC") needs tens of millions of robust physical qubits. Today's largest has about a thousand unstable ones. The speaker says it is unclear if or when one will be built; a rough estimate he cites is about 30 years if qubit counts double every two years. An analysis he cites [17:34] cut the need for RSA-2048 from about 20 million to about 1 million physical qubits. He also says the transition has no fixed deadline because capable attackers could appear unpredictably [36:11].
- [19:09] The real near-term risk is "harvest now, decrypt later": someone records encrypted traffic today and opens it once quantum machines exist.
- [20:00] Industry is moving: AWS, Cloudflare and Google use PQC. OpenSSH 10 (April 2025) uses a hybrid post-quantum key exchange by default [21:05]. The exact algorithm name was garbled (UNCERTAIN; likely the ML-KEM plus X25519 hybrid).
- [31:59] Standards: NIST published ML-KEM (key exchange), ML-DSA (signatures) and SLH-DSA (hash-based signatures) in 2024. FN-DSA was expected to follow in 2025, and HQC (a code-based key-exchange scheme) was selected in March 2025 [10:21]. The speaker says non-quantum-resistant public-key crypto will be deprecated in 2030 and 2035 [10:21].
- [30:51] Older stateful hash signatures (XMSS, LMS) exist, but the private key must never be copied out, which makes backups and hardware keys awkward.
- [34:17] European agencies are more cautious: they want "hybrid" use (classic plus post-quantum together) for now. Migration has no fixed end date [36:11]. Start with an inventory of crypto in use and the ability to swap algorithms ("crypto agility") [28:21].
- [18:47] Symmetric parts the kernel uses (AES-128, SHA-256, SNOW 3G, Keccak) are expected to stay secure, so the kernel work is mostly about replacing public-key pieces. The table of kernel crypto usage at the end was shown but not explained [40:05].
- [37:24] One of the four public-key uses he lists as at risk is the signature check devices make on firmware and software updates, which is the same trust our signed updates rely on.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Write a one-page crypto inventory (which keys sign what, which keys protect traffic) | Adapt | Update signing (TUF, RAUC), Secure Boot keys, YubiKey ceremony | The talk's first advice is inventory plus agility. Our keys are all RSA/ECC today. (our note) |
| Prefer hybrid post-quantum key exchange where Debian already ships it, such as SSH | Take | Remote access to hub and worker boxes | Free win from Debian's OpenSSH. Check the trixie version before claiming it. (our note) |
| Track post-quantum support in WireGuard, TPM and Secure Boot standards | Watch | Headscale mesh, LUKS/TPM, Secure Boot | Today these are RSA/ECC or Curve25519 only. Nothing to build yet. (our note) |

## Debian packages, tools and commands named
- OpenSSH 10 (hybrid post-quantum key exchange by default)
- liboqs, AWS-LC, s2n-tls, BoringSSL fork (as examples of PQC libraries)
- TPM (named as a place to keep stateful signature keys)
- Algorithms: ML-KEM, ML-DSA, SLH-DSA, FN-DSA, HQC, XMSS, LMS, AES, SHA-2, RSA, ECC

## One line from the talk
"Quantum is no longer a distant future. It's coming."
