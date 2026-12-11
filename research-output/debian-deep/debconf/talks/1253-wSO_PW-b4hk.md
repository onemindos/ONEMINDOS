<!-- SPDX-License-Identifier: Apache-2.0 -->
# GnuPG Packaging BoF

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=wSO_PW-b4hk |
| Event and speaker | DebConf15 (from the archive link in the transcript header); speakers not named in the talk. It is a working discussion (BoF) of the Debian GnuPG packaging team |
| Length | 46 min |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a packaging-team planning session for GnuPG 2.1; useful as background on signing tools and key handling, not a source of work for us |

## The answer first
The team plans to make the newer GnuPG 2.1 the default "gpg" command in Debian and keep the old 1.4 line only as a legacy package. For OneMind this is background: we sign things with other tools (TUF, RAUC, Secure Boot keys), but we do use GnuPG-checked Debian archives.

## What the talk says
- [01:00] Plan: in the experimental archive first, make the "gpg" command come from the GnuPG 2.1 package, and move the old 1.4 program into a separate legacy package. A call for testers would follow.
- [01:47] The installer's tiny packages (udebs) should be built from the 2.x source. This is tricky because one source is built several ways. The team also wants better news notes for users, for example about the switch from keyring files to the newer "keybox" file format.
- [04:10] Naming debate: keep source package names, make the old one a legacy binary. Binary name idea: a package called "gnupg-legacy" (name UNCERTAIN, speech-to-text garbled it) with the command "gpg1". The reason to keep 1.4 at all: some people must talk to old systems or read old data that 2.x no longer supports. Renaming source packages would force bug reassignment and break git clones, so the team leans to leave them alone.
- [13:28] Key server access: the default pool address is a name pointing to the SKS key server pool. The idea is to use the encrypted HKPS variant by default and ship the pool's own certificate authority file in the gnupg package's own folder (not in the general CA bundle), used only when the key server string matches that one address exactly. Concern: that gives only limited protection, since anyone meeting a technical bar can join the pool. They will ask the pool operator.
- [22:00] Libraries libksba and libgcrypt are kept by the GnuTLS packaging team. libksba would be easy to take over; libgcrypt is a separate project, seen as scarier, and is also used by systemd and others, so the maintainer keeps both for now. The old gnupg docs package is out of date and likely to be dropped.
- [24:53] Smart-card udev rules (device permission rules) now live in the 1.4 package. The team prefers GnuPG 2 to own smart-card support, and someone volunteered to ask the udev maintainers to take the rules. Do not block the cutover on that: for now the rules stay in the legacy package during the experimental cutover [30:55].
- [32:49] The team may differ from upstream for hardening (for example the agent turning off core-dump ability), but wants to avoid big default changes. Testing and bug triage help is requested.
- [38:34] A backport of 2.1 for Debian's own infrastructure was asked for (a Debian developer offered to help); the name swap makes backporting scarier.
- [40:38] Hardening ideas raised: a privilege-separated agent running as its own user, a confirm-before-use flag for a forwarded agent (as SSH has), and an agent confirmed through a hardware signal that desktop software cannot fake.
- [43:54] Elliptic-curve keys should not be encouraged for new keys yet, but people should test verifying and encrypting with them.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Check our image and CI scripts call the right gpg binary and keyring format on trixie | Take | Image build and snapshot verification | The 2.1 cutover changed defaults; trixie has fully moved on (our note) |
| Do not ship the legacy gnupg1 package | Not for us | Image package list | Only needed for old systems and old data |
| Watch agent-forwarding and confirm-before-sign ideas for the human-approval rule | Watch | Capability gateway and YubiKey ceremony | Same goal as "AI never acts without approval" (our note) |

## Debian packages, tools and commands named
- gnupg, gnupg2 (version 2.1), gnupg1 (legacy 1.4), gpg-agent, scdaemon
- libgcrypt, libksba, gnupg-doc
- udev (udev rules for smart cards), systemd
- Debian installer udebs
- keyservers: hkps pool (sks-keyservers), keybox file format
- Debian bug tracker (BTS)

## One line from the talk
"We need to be writing better news files instead of just announcing stuff."
