<!-- SPDX-License-Identifier: Apache-2.0 -->
# GnuPG: Past, Present and Future

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=Bkwd7Vcq7d4 |
| Event and speaker | Werner Koch, main author of GnuPG (introduced at the start). The event is not stated in the talk; the archive name points to DebConf15 |
| Length | 51 min |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — good history and one useful idea (remote signing with a key kept on your own machine), but little that changes our build |

## The answer first
This is a history-and-roadmap talk by the author of GnuPG (the tool Debian uses to sign and check packages). It gives OneMind background on why GnuPG is built as it is, and one practical idea: sign things on a server while the secret key stays on your own machine or smart card.

## What the talk says
- [01:07] PGP, the first usable public encryption tool, appeared in 1991. Patents (RSA, IDEA) and US export rules made it hard to share and led the speaker to write a free replacement.
- [07:09] The PGP file format was published as an open standard (OpenPGP, RFC 2440 in 1998, updated as RFC 4880). So anyone can build compatible tools.
- [10:04] GnuPG started in December 1997 as a Unix pipeline tool with no patented algorithms.
- [18:42] Debian uploaded it two months after the first release. In 2000 the speaker was asked to add a small verify tool so that dpkg could check package signatures; it took four more years until archive release signing really worked [19:13].
- [17:17] A later redesign split the private key into its own program, gpg-agent (works like a smart card), apart from the encrypting program. A separate crypto library (libgcrypt) came out of the same split.
- [22:04] Version plan: the 2.1 line (released the November before) is becoming the standard; 2.0 is in maintenance and gets no elliptic-curve backport; 1.4 stays alive forever for old data and odd systems. The 2.1 line was to be renamed 2.2 as stable at year end.
- [24:56] The OpenPGP standards group restarted. Goals: new elliptic curves (not the NIST ones), tamper-proof ("authenticated") encryption, retire weak MD5, prefer AES over triple-DES, and a stronger fingerprint method because SHA-1 is ageing.
- [31:01] Remote signing: with OpenSSH 6.7 or later you can forward the agent socket, so a server runs gpg but the key and the passphrase prompt stay on your desktop or smart card. Good for signing big files without downloading them.
- [29:41] Curve 25519 signing is already in the 2.1 line, though not yet allowed by the OpenPGP standard (a gentleman's agreement); encryption with it waited for libgcrypt 1.7.
- [33:41] Funding was thin until the Linux Foundation grant ($5,000 a month) and about 300,000 euros of donations (over 200,000 from individuals) arrived. The money paid for a second full developer, because one person is a risk [36:56].
- [41:24] The new focus is helping against mass surveillance, not targeted attacks, and making GnuPG nearly invisible. "Trust on first use" (like SSH host keys) should become the default trust model, since the web of trust is too hard to explain [44:15].

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Sign release files from CI or a build host with a forwarded gpg-agent socket, key on the YubiKey, never on the server | Adapt | Release signing, YubiKey ceremony, signed installer image | Matches our rule that the owner's key never sits on a shared machine (our note: TUF and RAUC keys need their own checks) |
| Verify the Debian archive keys with Debian's own tooling, not custom code | Take | Pinned snapshot.debian.org image build | Debian native first; the talk confirms package signing is a core Debian path (our note: Debian 13 apt uses its own newer verifier) |
| Trust-on-first-use idea for pairing boxes (remember a peer, warn on change) | Watch | WireGuard/Headscale mesh, box-to-box trust | Same model SSH uses; simple for non-experts |
| Web of trust and key-signing parties | Not for us | Whole OS | The speaker himself calls it too hard for normal users |

## Debian packages, tools and commands named
- gnupg (versions 1.4, 2.0, 2.1), gpg-agent, pinentry, libgcrypt
- gpgsm (S/MIME), a small signature-verify tool built for dpkg
- openssh (socket forwarding, 6.7), smart cards
- Windows installer GPG4Win and a mail add-on for Thunderbird (heard as "Enigma", probably Enigmail, UNCERTAIN); neither is a Debian package for us

## One line from the talk
"Basically, it should be mostly invisible."
