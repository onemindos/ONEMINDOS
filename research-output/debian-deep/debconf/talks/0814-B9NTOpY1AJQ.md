<!-- SPDX-License-Identifier: Apache-2.0 -->
# State of the Debian Keyring

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=B9NTOpY1AJQ |
| Event and speaker | DebConf19 (2019), per the archive link in the transcript header. Speakers: the Debian keyring team, introduced as Jonathan McDowell, Gunnar Wolf and John Sullivan |
| Length | 24 |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — lowered from 3: good habits for a key team (offline master, human check, emergency lane), but it is about Debian's developer PGP keyring, not image or update signing; the links to our ceremony are our own reading |

## The answer first
Debian's keyring team explains how they look after the OpenPGP keys that let developers upload and vote.
Their habits are directly useful for our own signing keys: every change gets a human eyeball check, the master key stays offline, routine changes go out on a fixed monthly schedule, and lost keys trigger an emergency update.
The single most useful thing for OneMind: rotate who performs the ceremony and signing steps so the procedure never goes stale, and write down a clear "my key is lost or stolen" path with a fast lane.

## What the talk says
- [00:36] The team is three people plus an outside adviser on OpenPGP and cryptography (named as Daniel Kahn Gillmor).
- [01:00] They manage three keyrings (lists of trusted public keys): Debian maintainers, uploading developers and non-uploading developers. These feed voting, archive uploads (dak, the archive software) and db.debian.org account changes.
- [01:36] Adding a key is requested by other Debian teams through RT (a ticket tracker). The keyring team only checks the key itself, not whether the person should join. Replacements can be signed by the old key if it is still trusted. Leaving members should say so, to shrink the attack surface.
- [02:52] Keys and helper scripts live in a Git repository, but every change gets a manual check by a person; they deliberately refuse to automate that away.
- [03:22] Adding a third member made a reliable monthly update possible (around the 24th-25th). They pushed one early update before a project election so people with expired keys could vote.
- [04:16] Elliptic-curve (ECC) keys, available since GnuPG 2 in stretch, are accepted. Benefits: much smaller keys and signatures, faster, and a different maths family from RSA. Infrastructure not coping with ECC is treated as a bug. No reason to drop RSA (4096-bit preferred).
- [06:02] The 2019 keyserver signature-flooding attack: keyservers accept any uploaded signatures, so one adviser's key grew to about 17 MB with about 55,000 signatures, and GnuPG struggled. Debian was not affected because its keyring is curated, which justified the month of delay.
- [07:12] The attack makes the web of trust (people signing each other's keys) harder to use for onboarding new members.
- [07:54] Alternative key lookup: WKD (Web Key Directory, fetching a key over HTTPS by a hashed email address) and DNS-based lookup (OPENPGPKEY records protected by DNSSEC). Debian's scripts can now produce both, alongside its classic HKP keyserver; the patches were still under review and full integration was expected within about a month.
- [09:27] Future ideas: upload by signed Git tag push (a "tag2upload"-style flow discussed with Ian Jackson), and CI on Salsa (Debian's GitLab) to warn people whose keys expire within two months.
- [11:54] Team practice: a published rota decided one or two months ahead; each member does a different step on a roughly three-month cycle so nobody forgets how.
- [13:10] Q&A on multiple keys per person: possible in LDAP but extra work; to try ECC, add ECC subkeys to an existing key rather than a second key.
- [15:37] Emergency uploads happen at once when a laptop is stolen or private key material is leaked. Requesters should say up front whether the old key is compromised, or the team assumes the worst.
- [17:10] Workflow: private staging Git repo, pushed to Salsa at each release. Routine changes (new expiry, subkeys, signatures) are just uploaded to keyring.debian.org and folded in monthly. Requests go to an RT queue that stays private until resolved.
- [19:52] Key hygiene advice: keep the master key offline (hardware token or offline computer) because losing it is the hardest to recover from; subkeys can be revoked and reissued. YubiKey has reasonable RSA support; Gnuk is an open token supporting ECC and RSA. Simon Josefsson's blog guides are recommended.
- [22:23] All keyring work runs on a private machine run by Debian's sysadmin team (DSA), who helped the adviser add the WKD and DNS publishing to Debian's scripts.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep root keys offline on hardware tokens, use separate online role keys | Take (we already do this) | TUF root, YubiKey ceremony | Our decision log already has an offline 2-of-3 root on YubiKeys with online role keys; the talk confirms the pattern |
| Require a human check for every change to trusted keys, never fully automate it | Take | TUF metadata, Secure Boot keys, kit signing | The curated keyring is why Debian shrugged off the flooding attack |
| Write a "key lost or stolen" runbook with an emergency lane and a "compromised yes/no" field | Adapt | Recovery kit, ceremony runbook | The team stresses that unclear requests force worst-case handling |
| Rehearse the ceremony and signing steps on a fixed schedule, rotating who does them | Adapt | Release process | Their three-month rotation keeps rare procedures fresh; with a sole key holder we should at least rehearse with throwaway keys (our note) |
| Add a CI check that warns before any signing key or TUF metadata expires | Take | CI, TUF metadata | Mirrors their Salsa CI expiry warning idea; TUF metadata has expiry dates (our note) |
| Pin apt repository keys per source and never rely on public keyservers | Take | Image build, add-on kits | Keyservers accept junk; ship our repository key in a keyring file and reference it per source (our note) |
| Consider ECC (Ed25519) keys where tools support them | Watch | Signing keys | Smaller and faster; check YubiKey and toolchain support before switching (our note) |

## Debian packages, tools and commands named
- gnupg (GnuPG 2) — OpenPGP tool; ECC support since stretch per the talk — in Debian
- debian-keyring — the developer keyrings the team curates (package name is our note; the talk says they upload the keyring to the archive)
- dak — Debian archive software that checks uploads against the keyring — Debian infrastructure, not a package claim
- db.debian.org (LDAP) — Debian's account database — infrastructure
- RT (Request Tracker) — ticket system for keyring requests — infrastructure
- Salsa — Debian's GitLab with CI — infrastructure
- WKD (Web Key Directory), OPENPGPKEY DNS records, HKP keyserver — key lookup methods Debian supports
- SKS keyserver network — the public keyservers hit by the flooding attack
- YubiKey, Gnuk — hardware key tokens; Gnuk source said to build with Debian tools
- Git push to upload (tag2upload-style, name UNCERTAIN) — proposed upload flow via signed tags

## Open questions and things to verify
- This is a 2019 snapshot. (our note) The SKS keyserver network has since largely shut down and Debian's tag2upload work has moved on; check current status.
- (our note) Which signature algorithms do our YubiKeys and TUF tooling support for root keys? The talk only says YubiKey had reasonable RSA support in 2019.
- (our note) Our ceremony has a single key holder; the talk's rotation idea assumes several people. How do we keep the procedure fresh with one holder?
- Names were reconstructed from garbled audio ("Daniel Khan-Gilmore", "Simon Josephson", the DSA host name) — UNCERTAIN spellings.
- The "dget push to upload" phrase is likely "git push to upload" — UNCERTAIN.
- The talk does not cover Secure Boot keys, TUF or update signing; the links to those are our own reading.
- (our note) Debian's apt repository signing keys are a separate system from the developer keyring discussed here.
- The exact schedule day (around the 24th-25th) was true in 2019; the current cadence is not known.

## One line from the talk
"we always want the eyeball check"
