<!-- SPDX-License-Identifier: Apache-2.0 -->
# Sequoia PGP, sq, gpg-from-sq, v6 OpenPGP, and Debian

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=qSGKNWH9EnY |
| Event and speaker | DebConf24 (from the archive link); Justus Winter of the Sequoia PGP project |
| Length | 47 |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — explains the OpenPGP tools that check Debian package signatures, and why to avoid locking into GnuPG-only tooling |

## The answer first
OpenPGP is the signing system Debian uses to prove packages and package lists are genuine. Sequoia is a newer, Rust-written OpenPGP toolset that can stand in for GnuPG, including a small signature-checker that apt can use.
For OneMind: anywhere our build or update tooling checks a Debian signature, use a narrow, stateless checker against a pinned key file, not a full GnuPG keyring (our note: Sequoia's sqv is such a checker; the talk names a gpgv-like variant and the SOP tools sqop and gosop).
Also expect longer v6 fingerprints and do not hard-code fingerprint lengths.

## What the talk says
- [00:37] Agenda: a short intro to Sequoia, what changed in two years, its front ends (command-line tools on top of the library), and the OpenPGP standards fight.

- [01:16] Sequoia is a roughly seven-year-old OpenPGP implementation in Rust, founded by three former GnuPG developers. Funding has come from several sources (a privacy company, NLnet, SDF) and is a constant worry; the current funding was running out at the end of that year.

- [03:27] Users so far: RPM (the package manager; the talk does not name Fedora) replaced its own home-grown OpenPGP code with Sequoia; SecureDrop's server side; a Swiss medical-data service; also Qubes and Proxmox in some way.

- [05:13] Lessons from GnuPG: its 25-year-old code is hard to change, and its library (GPGME) can do less than the gpg program, so developers end up calling the gpg binary directly, which is fragile and unsupported.

- [07:33] Sequoia's approach: many tests, an OpenPGP interoperability test suite comparing all implementations, library first, low-level interfaces with easier high-level ones on top, and safe defaults.

- [09:45] The library can sit on several crypto back ends (Nettle, OpenSSL, Botan, Windows CNG, pure-Rust crypto). RPM uses only the core library because it has its own key store.

- [11:03] The core library, released in 2020, has kept a stable API since 2020; a 2.0 release breaking the API was planned for later that year to support the revised standard (RFC 9580).

- [12:24] sq, the main tool, uses git-style subcommands: encrypt, decrypt, sign, verify; inspect (identifies any OpenPGP data); cert (other people's public certificates); key (your own secret keys); pki (web of trust checks); network (fetch certificates from WKD, key servers, DANE, or a URL, remembering where each came from).

- [17:00] A shared certificate directory, being standardised at the IETF, so all OpenPGP programs see the same certificates, like the system CA certificate store does for TLS. A key store with plug-in back ends can use keys held by gpg-agent, including on hardware tokens; OpenPGP card and PKCS#11 support were planned.

- [19:42] sq is heading for a 1.0 with a stable command interface; a machine-readable output mode (JSON or similar) is wanted later but not for 1.0, so scripts should not parse its text output yet.

- [20:36] The Sequoia Chameleon re-implements the gpg command line so the many programs that shell out to gpg can switch without being ported. It also has a gpgv-like signature-only checker, which he says apt has been able to use for some time.

- [25:36] Testing the Chameleon: run real GnuPG as a reference, record all outputs, compare by edit distance and only allow improvement; also record gpg calls from downstream test suites such as password-store and dpkg-sig verification (UNCERTAIN which Debian tool he named).

- [29:16] Octopus re-implements the part of the RNP library that Thunderbird uses.

- [30:35] SOP (our note: short for "Stateless OpenPGP"; the talk does not spell it out) is a small, vendor-neutral command interface any implementation can provide. Being stateless (no keyring) suits servers and apt-style checks: this key file, this signature, this text, yes or no. He names sqop and gosop as production-ready in Debian.

- [34:50] The revised OpenPGP standard (replacing RFC 4880 from 2007) was nearly published: authenticated encryption, Argon2 password hashing, non-deterministic signatures, padding, and SHA-256 fingerprints that are 32 bytes long.

- [37:23] Why "v6", not "v5" (the speaker is a co-author of the revision, so this is one side's account): GnuPG's author published a competing spec (LibrePGP) and shipped GnuPG 2.4 with its own v5 format, so the working group moved to v6 to avoid clashing formats. He says GnuPG 2.5 repeats this with its own post-quantum format on a code point likely reserved for the IETF version.

- [43:26] He asks Debian to say "OpenPGP key", not "GPG key", and asks packagers to make software work with other implementations through vendor-neutral interfaces. Q&A: OpenPGP uses almost no ASN.1, only byte-matched OIDs.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Verify Debian snapshot Release files with a stateless checker (sqv or an SOP verify) against one pinned keyring file | Take | Image build (mmdebstrap from snapshot.debian.org) | The talk says stateless checks suit apt-style "this key, this signature, this text" checks; (our note) the repo shows no Sequoia use today |
| Confirm which verifier apt uses on our trixie image and pin that choice in the image manifest | Take | Rootfs, apt config | (our note) apt in Debian 13 is expected to use sqv by default; verify on a built image before relying on it |
| Do not hard-code OpenPGP fingerprint length anywhere (kits, recovery kit, CLI) | Take | Go CLI, kit signing, recovery kit | v6 fingerprints are 32 bytes, longer than today's |
| Keep our update trust in TUF and our own signing keys; use OpenPGP only to trust Debian's archive | Adapt | RAUC, TUF update metadata | (our note) OpenPGP is how Debian signs; it need not be how we sign our own bundles |
| Watch post-quantum OpenPGP and the GnuPG vs IETF split before choosing formats for long-lived keys | Watch | YubiKey key ceremony | The talk says competing formats already diverge |
| Use OpenPGP-card hardware keys through Sequoia | Watch | Key ceremony | Planned in the talk, not shipped then |

## Debian packages, tools and commands named
- sq — Sequoia's main OpenPGP command-line tool — Debian packaging not explicitly stated.

- gpg-from-sq / Sequoia Chameleon — gpg-compatible front end built on Sequoia — talk title names it; a follow-up talk covers Debian adoption.

- sqv-style signature verifier (gpgv equivalent) — signature-only checker — talk says apt can use it.

- sqop — Sequoia's SOP implementation — talk says it is in Debian.

- gosop — Go SOP implementation — talk says it is in Debian.

- GnuPG (gpg), gpgv, gpg-agent, GPGME — the classic OpenPGP tools and library — in Debian.

- RNP / Octopus — Thunderbird's OpenPGP library and Sequoia's replacement for it.

- rpm-sequoia — RPM's OpenPGP back end.

- password-store (pass), notmuch, gmime — downstream programs using gpg, mentioned as examples or test sources.

- Nettle, OpenSSL, Botan — crypto libraries Sequoia can use.

## Open questions and things to verify
- The talk says the RFC "could happen any moment"; (our note) RFC 9580 was published in 2024, and Sequoia 2.0 status should be checked.

- Exactly which apt version made the Sequoia verifier the default is not stated. Verify on Debian 13.

- The Debian tool used as a Chameleon test source sounded like "dpkg-sig" or "debsig-verify". UNCERTAIN.

- The talk gives one side of the LibrePGP dispute; the other side's view is not presented.

- Funding of Sequoia "running out at the end of the year" may have changed since.

## One line from the talk
"the default thing should be the right thing and the secure thing"
