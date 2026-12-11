<!-- SPDX-License-Identifier: Apache-2.0 -->
# Status of the Debian OpenPGP keyring

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=7DkkDxnEWxM |
| Event and speaker | DebConf14 (from the archive link in the header); speakers are the Debian keyring maintainer team, individual names not stated in the talk |
| Length | 49 min |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a good lesson on retiring weak keys and forcing key expiry, but it is about Debian's own developer keyring, not about boxes |

## The answer first
This talk explains how Debian cleans up the list of people allowed to upload packages: it dropped old PGP v3 keys and is about to disable 1024-bit keys. It gives OneMind a few ideas for our own signing-key rules, but nothing to build.

## What the talk says
- [00:25] The keyring team keeps the files that say who is a Debian Developer, a Maintainer or a non-uploading developer. Old "role key" files (for example the archive key) now live in other teams' packages [01:16].
- [03:15] Goal: no weak keys that could change what is in the archive. PGP v3 keys were removed because their fingerprint is easy to forge (it is a hash of the key's two numbers, so you can re-split them to fake it) [42:21].
- [04:30] Some people never moved, so 17 v3 keys were simply removed.
- [05:00] A 1024-bit key gives roughly 73 bits of security (table from a 2012 European crypto report, ECRYPT), which the team calls far too short for upload rights. Web certificate authorities already refuse such keys, so Debian is behind [07:00].
- [08:56] The recommendation is 4096-bit keys; 2048 is allowed. Early OpenPGP smart cards were one reasonable excuse for short keys. Only the main key length was counted, not subkeys.
- [11:12] 517 developer keys were still short. 253 of those people were already known to the "missing in action" (MIA) team [11:47]; the speakers think most are not active, but being on the MIA list does not mean they are gone.
- [14:38] Plan: after the end of the year, all 1024-bit keys are disabled. Mail everyone first; an audience member suggested giving one month for special cases to speak up and disabling after two [19:14]; for people who cannot travel, the team considered paying to fly someone to sign their key in person rather than signing without meeting [19:24]. Disabled people are not thrown out, they just need a new key [18:25].
- [28:20] Ideas floated by the team: require keys to expire (you extend the date to prove you still hold the key), and keep the main key apart from signing keys. An audience member asked for a best-practice guide [27:31]; the team said they are not the right people to write beginner documentation [36:43]. A tool called hokey lint checks a key [38:32].
- [32:36] Requiring expiry also gives a known window for future algorithm changes (for example elliptic curves), so everyone expects the switch from the start.
- [39:41] Future: elliptic curve keys are coming slowly, but Debian cannot accept them until every tool in the archive can verify them [41:00].
- [42:00] OpenPGP v4 fingerprints use SHA-1; this is judged not urgent because the worry is pre-image resistance, not collisions. A newer format with a different hash is being discussed, with no decision yet [43:14].
- [44:00] Signed mail is awkward because the request tracker re-encodes messages and rewraps lines, which breaks signatures.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Set a minimum key strength and an expiry rule for our update-signing and kit-signing keys, written down before the first release | Adapt | TUF update signing, YubiKey ceremony, signed kits | Debian took years to remove weak keys; setting the rule on day one avoids that |
| Plan a way to rotate to a new algorithm later (our note: TUF supports key rotation) | Watch | Update metadata, Secure Boot keys | The talk shows a new algorithm cannot be used until every verifier supports it |
| Debian's keyring package for developer uploads | Not for us | Image build | We do not accept uploads from Debian developers |

## Debian packages, tools and commands named
- gnupg (GnuPG 1 and 2, 2.1 beta with elliptic curves)
- the Debian keyring files (developer, maintainer, non-upload); exact package name not stated in the talk
- hopenpgp-tools (hokey lint)
- parcimonie (refreshes keys slowly over Tor; heard as "parsimony", UNCERTAIN spelling)
- Request Tracker (RT), used by the keyring team for key-change mails

## One line from the talk
"We're living in a post-Snowden world."
