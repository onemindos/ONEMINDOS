<!-- SPDX-License-Identifier: Apache-2.0 -->
# GnuPG 2.1 Explained for Everyone

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=hv5gG1NfN4w |
| Event and speaker | DebConf17 (from the archive link). The speaker, not named in the transcript, says he has been a Debian developer since 2005 and a GnuPG developer since 2011. His family and a friend act out the GnuPG programs on stage. |
| Length | 24 minutes |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a clear, friendly picture of how GnuPG splits work between programs (gpg, gpg-agent, dirmngr, scdaemon, pinentry); useful background for signing our own package repository, not a change to our plans |

## The answer first

This is a short beginner talk from 2017. Its message: GnuPG 2.1 is not beta software, it became the default `gpg` in Debian 9 "stretch", and it is built from several cooperating programs. The private key lives only inside gpg-agent; the passphrase prompt is a separate program; key download is another; smart cards are handled by yet another.

The single most useful thing for OneMind: when we sign our own .deb repository or kits with OpenPGP, the private key should stay inside an agent or a hardware token and never be read by the build script itself. That is the same "key never leaves its keeper" idea as our YubiKey ceremony.

## What the talk says

- [00:00] The host thanks the speaker for explaining the new GnuPG 2.1, which had puzzled many people.
- [01:02] The speaker introduces himself: Debian developer since 2005, GnuPG developer since 2011. He plans a short explanation, then a live acted demonstration.
- [03:19] Main message: 2.1 is not beta. Version 2.1.0 came out over two years earlier; some people still avoid it. 2.1.23 had just been released, and 2.2 was expected later that year.
- [05:02] Everyone depends on GnuPG directly or indirectly: Linux distributions check package integrity with it, and Debian developers sign their uploads with it.
- [05:51] Debian 9 "stretch" (heard as "storage") ships GnuPG 2.1 as the default. The migration was hard; he thanks the Debian GnuPG maintainers (heard as "DKG and Eric") and everyone who reported problems. The GnuPG developers (six at the time) also use Debian as their infrastructure.
- [07:50] In stretch the `gnupg` package is 2.1 and `gpg` means 2.1. The old 1.4 is still available as the `gnupg1` package with the `gpg1` command, and both can be installed together.
- [08:36] Upstream had three branches: 1.4 "classic" (one program, still reads the old PGP 2 format), 2.0 "stable" (where gpg-agent only cached passphrases; support ending 31 December 2017) and 2.1 "modern".
- [10:12] In 2.1 the private key is controlled only by gpg-agent, a per-user background service. In stretch it is started by systemd automatically at login. dirmngr (the "directory manager", which talks to key servers) is now part of the GnuPG package instead of a separate project.
- [11:20] New in 2.1: elliptic curve cryptography (smaller, faster keys; covered in a following talk), TOFU (trust on first use, remembering the first key seen for an address), and experimental Web Key Directory lookup and a disk-encryption tool (g13). Most users do not need these.
- [12:14] The public and private key storage formats both changed in 2.1.
- [12:49] Architecture: 1.4 was one program talking to key servers and smart cards. 2.1 moves shared code into libraries (libassuan, libksba, libgcrypt, libgpg-error, npth) and runs separate programs: gpg, gpg-agent, dirmngr, scdaemon (smart card and token helper) and pinentry (the passphrase prompt).
- [14:25] The acted demo. Receiving a key: the user asks gpg, gpg asks dirmngr, dirmngr fetches the public key from a key server.
- [17:43] Verifying a signature: gpg alone does it, because gpg holds public keys and gpg-agent holds private keys.
- [18:42] Making a signature: gpg passes the request to gpg-agent; the agent finds the private key locked, asks pinentry to ask the user for the passphrase, unlocks the key, signs, and hands back only the signature. scdaemon would join in only when a smart card or token is used.
- [21:37] Summary: knowing which program does what helps when something goes wrong. A short plug for GnuPG's fundraising campaign closes the talk.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Sign our own .deb repository and kit indexes with a key kept in gpg-agent or on a hardware token, never as a file the CI script reads | Adapt | Our .deb repo, kits, release | Agent design means only signatures leave the keeper; matches our ceremony principle (our note: decide token type) |
| Keep the update root of trust on YubiKey PIV (PKCS#11), not OpenPGP | Take (we already do this) | TUF, RAUC, key ceremony | Our ceremony runbook uses PIV and PKCS#11; GnuPG is only needed where Debian tooling expects OpenPGP (our note; the talk does not cover it) |
| Verify Debian archive signatures with a keyring file per source (Signed-By), not a global trust store | Take (we already do this) | Image build | Our apt setup already uses Signed-By and gpgv-style checks of InRelease (our note; the talk does not cover it) |
| Check that Debian 13's APT verifies with sqv (Sequoia) and that our repo signature passes it | Watch | Our .deb repo | Not in the talk; the signing chain changed after 2017 (our note) |
| Do not install gnupg on the read-only box unless a feature needs it | Take | Rootfs | Smaller image; boxes only verify, they never sign (our note) |

## Debian packages, tools and commands named

- gnupg — GnuPG 2.1, default `gpg` — talk says it is the default in Debian stretch
- gnupg1 — legacy 1.4 branch, command `gpg1` — talk says available in stretch
- gpg-agent — per-user service that holds private keys — part of GnuPG; started by systemd in stretch
- dirmngr — fetches keys from key servers — talk says now part of the GnuPG package
- scdaemon — smart card and token helper — part of GnuPG
- pinentry — passphrase prompt program — part of GnuPG
- libassuan, libksba, libgcrypt, libgpg-error, npth — GnuPG libraries (names heard roughly; spelling corrected)
- gpg --recv-keys (heard as "receive key") — fetch a public key by fingerprint
- g13 — experimental disk-encryption tool — named only
- systemd — starts gpg-agent at login in stretch

## Open questions and things to verify

- The speaker's name is not given in the transcript; from the details he is probably NIIBE Yutaka (UNCERTAIN).
- Version facts (2.1.23 latest, 2.2 coming, 2.0 end of life end of 2017) are from 2017. Debian 13 ships a much newer GnuPG; check before relying on any behaviour (our note).
- Since then Debian 13's APT verifies repository signatures with Sequoia's sqv rather than gpgv (our note; verify against the trixie release notes).
- Names of the Debian maintainers were heard as "DKG and Eric" (probably Daniel Kahn Gillmor and Eric Dorland, UNCERTAIN).
- Whether we want OpenPGP smart card signing for our repo, or a cloud KMS or PIV route instead, is a design question the talk does not touch (our note).

## One line from the talk

"GPG 2.1 is not beta software."
