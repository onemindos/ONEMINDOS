<!-- SPDX-License-Identifier: Apache-2.0 -->
# Hello from keyring-maint

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=QtdbaiajgCw |
| Event and speaker | DebConf23 (named in the archive link of the transcript header). Speaker: Jonathan, known as "Noodles", of the keyring team. |
| Length | 28 min |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — useful background on how Debian trusts keys, but nothing we must build |

## The answer first
This is a status report from the small team that looks after the keys of Debian developers. It shows how Debian decides which keys to trust and how slowly and carefully key changes are made. It gives OneMind lessons about signing habits and key rotation, not new tools.

## What the talk says
- [01:10] Ten or more years ago the team was slow and blocked new developers; the talks exist partly to fight that old reputation.
- [02:08] The team has three people plus an outside crypto expert who is consulted on hard questions. One person alone was judged a risk (bus factor), so people were added.
- [03:19] They keep three keyrings (a keyring is a bundle of public keys): Debian Maintainers with limited upload rights, Debian Developers with full upload rights, and a non-uploading ring. Least privilege: no upload key unless you need one. Single packages can still be granted to a person one by one.
- [04:46] The team does not decide who joins Debian. Other teams (front desk, account managers) decide. The keyring team only checks the key itself: length, user IDs and so on.
- [06:06] Scripts help, but a human always looks at the result. They found bugs in GnuPG (keys growing forever) and in their own scripts. They update monthly, about the 24th, taking turns in a three-month cycle, and say they have kept this for roughly eight years.
- [08:42] Because Debian people live far apart, key signing in person is hard (COVID made it worse). So they now accept "endorsements": steady, long use of a key for signed mail and signed commits. What matters is the same person acting consistently, not a passport.
- [11:40] Open problem: replacing a lost or compromised key when you only have endorsements and no signatures. Today another developer must vouch.
- [13:00] Elliptic-curve keys work across Debian services now (30+ people use them). They are smaller than RSA for similar security.
- [14:31] Key servers are a mess: the old synchronising ones accept junk, and one key was inflated to about 136 MB; newer ones verify, but keys.openpgp.org drops third-party signatures. Debian defaults to the Ubuntu key server; its own internal server only holds Debian keys.
- [17:48] Idea floated: let new members bootstrap by uploading their key to Salsa (Debian's git site), which the new-member system could then read.
- [19:17] Post-quantum keys are only an internet draft, and the speaker says they are not going to be in Trixie. Keys will get much bigger.
- [20:27] Past key rolls: old v3 keys were switched off, then short 1024-bit DSA keys (SHA-1 broken) were retired in favour of 4K RSA or equivalent elliptic-curve keys.
- [23:39] All keyring changes and scripts live in git with signed commits by the team, and the new-member site checks those signatures before updating member status.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Plan for a key rotation story before the first release (old key signs the new one, a second person approves) | Adapt | TUF update-signing keys, YubiKey ceremony | Their open problem (replace a key with no trail) is ours too if a key is lost |
| Keep a human check on key changes and log them in signed git commits | Adapt | Update-signing procedure, recovery kit | Their model: scripts plus a human eyeball, all changes in signed git |
| Expect larger keys and signatures when post-quantum arrives; do not hard-code key sizes (our note) | Watch | Secure Boot, TUF, RAUC signing | The talk says size grows a lot |
| Debian developer keyring itself | Not for us | n/a | (our note) We trust Debian through apt and its archive keys, not by running this |

## Debian packages, tools and commands named
- GnuPG (gpg, gpg1 mentioned as old)
- OpenPGP, keyring.debian.org, keyserver.ubuntu.com, keys.openpgp.org
- SKS key server (old, synchronising)
- Request Tracker (RT) for key requests
- Salsa (Debian's git site) idea for bootstrapping keys
- Post-quantum draft with the Kyber algorithm (as heard; UNCERTAIN spelling)

## One line from the talk
"It's not gonna be in Trixie."
