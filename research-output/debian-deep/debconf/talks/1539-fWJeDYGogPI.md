<!-- SPDX-License-Identifier: Apache-2.0 -->
# EFI in Debian

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=fWJeDYGogPI |
| Event and speaker | Speakers not named on the recording; the organiser says he will implement much of it, and an Ubuntu developer called "Steve" explains Ubuntu's plan and gives the demo. The archive link files it under DebConf12 (2012) |
| Length | 47 min |
| Area | boot |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — the 2012 Secure Boot debate; useful background for why we use owner-held keys, but no Debian decision is reached |

## The answer first
This is a 2012 discussion session (a "BoF", an open meeting) on how Debian should handle UEFI boot and the new Secure Boot rule that Windows 8 PCs ship with it switched on.
It sets out three paths: refuse Secure Boot, sign one small loader once (Ubuntu's plan), or sign the whole chain down to kernel modules (Fedora's plan). No decision is made.
For OneMind the key ideas still stand: owners must be able to enrol their own keys, a key that only one distribution can use limits derivatives, and Secure Boot can be tested in QEMU with OVMF firmware and self-made keys.
We already do the last two (owner-key plan, OVMF Secure Boot tests with throwaway PK/KEK/db), so this talk mostly confirms our direction.

## What the talk says
- [00:00] The organiser calls it a discussion, not a lecture. Plain UEFI install and boot (UEFI is the modern PC firmware that replaces BIOS) is only a matter of programming; Secure Boot (firmware that only runs boot code signed by a trusted key) is the hard part.
- [01:43] Two existing approaches: Fedora, described by Matthew Garrett, signs kernels and boot media with Microsoft's key; Ubuntu does something different.
- [02:41] Steve explains: Windows 8 certified x86 PCs must ship with Secure Boot on by default, so a normal user's Debian USB stick would simply be refused. Microsoft offers to act as signing authority (CA) for other systems.
- [04:38] Ubuntu's two differences: on legal advice it avoids a GPLv3 bootloader (GRUB) in the signed chain, fearing a court could order the signing key disclosed, and uses efilinux with an added menu instead; and it does not require signed kernel modules, because that would break DKMS (locally built kernel modules) and gives little extra security in their view.
- [06:30] An attendee notes the FSF (GRUB's upstream) disagrees with that GPLv3 reading; the Ubuntu speaker declines to discuss it further.
- [08:23] The Ubuntu speaker says Canonical's concern ties to its preinstall business, which Debian does not have, so Debian need not follow it.
- [09:50] Microsoft's rules require an off switch on x86 but not necessarily a way to add user keys; how to enrol your own keys will vary greatly between vendors. The UEFI spec is detailed, the Secure Boot parts less so.
- [15:53] Steve will attend a UEFI "plugfest" (vendors testing their products together) to show firmware bugs; he says showing real bugs is the best lever on OEMs. Bad press already led Microsoft to change or clarify its x86 rules; on ARM, Microsoft is not the dominant supplier and the off-switch rule does not apply to Windows-logo devices [18:27].
- [21:19] An attendee speaking for his employer (heard as "Bidel"; UNCERTAIN) says the real driver is customers, including governments, who want to know exactly what code booted and to stop firmware-level malware; the hard part is who may sign and revoke what.
- [26:09] Practical questions: firmware storage (NVRAM) is too small for many keys, so asking each vendor to add a Debian key is unrealistic; a binary can carry only one signature; a neutral body signing a generic Linux loader was floated but had no traction.
- [33:29] Microsoft's Windows 8 logo rules require x86 makers to provide a switch to turn Secure Boot off, but not an easy-to-find one; the reason given is that older Windows versions cannot use Secure Boot. For ARM there is no such rule, but ARM hardware not meant for Windows is unaffected [35:15]. Big companies may forbid users from turning it off [34:41].
- [29:55] Ubuntu says its first efilinux binary signed through Microsoft's program has come back.
- [31:19] A Debian member argues a Debian-only trusted key breaks the promise that derivatives get the same rights: anyone should be able to make their own key with Debian tools and have it count equally.
- [36:41] Another suggestion: treat a signed loader whose key cannot be shared as a non-free item, the usual Debian compromise; the organiser notes standard media would then never work with Secure Boot.
- [37:52] Demo: QEMU/KVM with OVMF (open UEFI firmware for virtual machines, based on TianoCore), self-made test keys loaded into PK, KEK and db (the firmware's key slots) by an expect script over the serial console, and a locally signed efilinux (he thinks the keys also went into the PK). NVRAM settings did not persist between boots and the demo partly failed.
- [44:16] Time runs out before alternatives are discussed. Someone says legal advice is needed before choosing; a speaker (probably the Ubuntu one, UNCERTAIN) stresses Debian must add UEFI boot to the installer and CDs regardless [45:36]. The organiser hopes for basic EFI boot in wheezy. "Restricted boot" is proposed as a fairer name.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep owner-held Secure Boot keys (PK/KEK/db from the YubiKey ceremony) as the default trust story | Take (we already plan this) | Secure Boot, key ceremony | The derivative-rights argument in the talk is exactly our "the owner holds the keys" promise |
| Keep testing Secure Boot in QEMU with OVMF and throwaway keys, including refusal of unsigned images | Take (we already do this) | QEMU boot batteries | The talk's demo is the 2012 version of our SB1-SB9 tests; Debian's ovmf package provides the firmware (our note) |
| Plan for vendor-specific key enrolment on real hardware (setup mode, menus differ) | Adapt | Installer, hardware lab | The talk warns every vendor does enrolment differently; test on each lab machine and document per model |
| Keep Microsoft's UEFI CA enrolled next to ours where option ROMs need it | Watch | Secure Boot on x86 PCs | Not in the talk, but follows from its point that firmware trust lists are small and vendor-controlled (our note; our plan already says this) |
| Use Debian's shim + signed GRUB path for a "boots anywhere" installer | Not for us (for now) | Signed installer image | Debian later adopted shim signed by Microsoft (our note); it conflicts with owner-only trust, so only consider it for a convenience installer |
| Do not require signed kernel modules unless we drop DKMS-style builds | Watch | Kernel, NVIDIA/Jetson drivers | The talk's DKMS concern is real for us; Debian today signs its own modules (our note) |

## Debian packages, tools and commands named
- (Talk-level note) The session names few packages; it is about policy and trust, not tools.
- GRUB — bootloader, GPLv3 — in Debian
- efilinux (heard as "FE Linux") — tiny Intel EFI loader Ubuntu planned to use — talk does not say it is in Debian
- DKMS — builds kernel modules locally — talk names it as a distribution feature
- QEMU / KVM — virtual machine software — used in demo
- OVMF (TianoCore) — UEFI firmware for virtual machines — used in demo; talk does not say whether it is in Debian
- expect (Python expect script) — automates typing into a console — used in demo
- Debian installer, debian-cd — install media builders — talk says they lacked UEFI boot then
- Not packages: PK, KEK, db (Secure Boot key slots), NVRAM, the UEFI firmware shell

## Open questions and things to verify
- Everything is 2012. Since then Debian ships shim signed via Microsoft and signed GRUB and kernels (from Debian 10, our note); check current Debian Secure Boot wiki before relying on any detail here.
- Speakers are not named in the recording. The organiser is probably Steve McIntyre and the Ubuntu speaker probably Steve Langasek; both UNCERTAIN.
- "Bidel" (also heard as "B-Dell", "Vidal") is possibly Bdale Garbee; the talk gives no employer. UNCERTAIN.
- The GPLv3 key-disclosure concern was disputed in the room and never explained; treat it as a 2012 opinion, not settled law.
- The OVMF NVRAM persistence problem in the demo is long fixed in modern OVMF with separate VARS files (our note).
- The talk says any given binary can carry only one Secure Boot signature; modern PE signing tools can add more than one signature, so verify before relying on this (our note).
- The room asked how to enrol owner keys automatically on first boot; we plan setup-mode enrolment with .auth files, which needs testing on each lab machine (our note).
- Government buyers worried about a foreign company holding the root key; that concern supports offering a mode with only the owner's keys (our note).
- ARM: the talk says Windows RT devices have no Secure Boot off switch; our arm64 boards (Pi 5, Jetson) use their own boot chains, so check each board's verified-boot options separately (our note).
- Debian's later decision is not in this talk; read later DebConf Secure Boot talks for what was actually built.

- Ubuntu's plan to sign only the loader (not modules) was later revised in practice; check current Ubuntu and Debian kernel lockdown behaviour (our note).

## One line from the talk
"instead of calling it secure boot, be calling it restricted boot"
