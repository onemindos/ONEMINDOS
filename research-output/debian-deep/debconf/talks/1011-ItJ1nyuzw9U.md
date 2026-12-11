<!-- SPDX-License-Identifier: Apache-2.0 -->
# Boot Seguro no Debian, quando e como? (Secure Boot in Debian: when and how)

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=ItJ1nyuzw9U |
| Event and speaker | Mini-DebConf Curitiba 2018 (from the archive link in the header); speaker introduces themself as Ellen, a programmer at Collabora (transcript spelling "Collabra") |
| Length | 36 min |
| Area | boot |
| Transcript source | local speech-to-text (errors in names and terms are possible). The talk is in Brazilian Portuguese, although the header says English; this summary is in English. |
| Worth for OneMind | 4 — a clear plan for how Debian signs boot files, which explains why our own-keys Secure Boot path is needed and how a shim fits in |

## The answer first
The talk explains how Debian planned Secure Boot: a small Microsoft-signed first stage (shim) loads a Debian-signed GRUB and kernel, and a robot signing service keeps keys off developers' machines. For OneMind it explains the trust chain we will own ourselves, and why our own-keys ceremony on a YubiKey is the sound idea. It was a plan in 2018, so check what is real in Debian 13 today.

## What the talk says
- [02:27] Secure Boot: the firmware (UEFI) checks that the boot loader is signed by a trusted certificate, then the boot loader checks the kernel. It stops remote attackers who gain root and swap the kernel or loader.
- [03:11] It does not protect against someone with physical access. Trusted boot or measured boot is a different thing and does cover that (the talk does not name the TPM chip). Changing the certificate list needs physical presence at boot time.
- [06:43] Debian's goal: boot only Debian-signed GRUB and kernel. The private key must stay in a hardware token (a YubiKey Nano is named) and never be given to developers or copied.
- [07:49] Uses named: embedded boards (a talk by Free Electrons, now Bootlin, where the certificate sits in read-only fuses and even user space is checked), cloud servers, and laptops that ship with Secure Boot on.
- [09:20] Problem: PCs ship with Microsoft keys, not Debian's. Users must switch Secure Boot off or enrol a key by hand, which is hard for beginners. Many makers do allow owner keys in the firmware menu.
- [12:47] Solution: shim, a tiny EFI-only first-stage loader with a built-in certificate. Only shim is sent to Microsoft for signing, since it changes rarely. GRUB, kernel and firmware-update tool are signed by Debian. A Microsoft-signed shim was already in Debian unstable then; a Debian-signed GRUB and kernel did not exist yet [15:06].
- [15:42] Packaging design: for each package a second source package named "<package>-<arch>-signed" holds only the detached signatures, so the build stays reproducible. A robot (the signing service) makes it when the archive software (dak) tells it a new package was accepted, then uploads it like a maintainer would. Maintainers keep one source package that also builds a "signing template" package with a JSON list of files to sign.
- [24:30] Shim also has MOK (Machine Owner Key) to let the owner enrol their own key without touching the firmware menu. Shim's build was not reproducible then, since a key was made at build time; the plan was to use Debian-signed parts instead [25:20].
- [25:56] Status: APIs and signing-service code nearly ready; next step was a trial in experimental. An audit log of everything signed was built, so signatures could maybe be revoked later [34:17].
- [27:12] Q and A: Microsoft signs shim once the shim maintainers approve it on a review list. For MOK, the talk says the owner's key is kept in shim's own variable, changeable only at boot with physical access [30:33].

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep our own keys on YubiKey and never put them on build runners; sign in a separate step (our note on runners) | Take | Secure Boot ceremony, signed installer, CI | Same principle as Debian's token and signing robot |
| Use the "detached signature in a second package" idea so signing never breaks reproducible builds | Adapt | Image build (pinned snapshots), our .deb packages | Our builds must stay bit-identical; add signatures after (our note) |
| Use shim with MOK enrolment so a box owner adds our key at first boot | Adapt | UEFI, GRUB, first boot, recovery kit | Avoids a firmware-menu hunt on old PCs (our note: check Debian 13 shim, grub-efi-signed packages) |
| Do not mix up Secure Boot with TPM measured boot | Take | LUKS2 with TPM unlock | The talk only says the two are different; the LUKS2 and TPM link is our note. We need both |

## Debian packages, tools and commands named
- shim ("XIM" in the transcript), MOK (Machine Owner Key, "mock master owner key" in the transcript)
- grub (EFI), linux kernel, fwupd-style firmware update tool (transcript: "firmware update", UNCERTAIN)
- dak (Debian Archive Kit), ftp-master
- dpkg-genchanges, debsign, dput
- UEFI Secure Boot, YubiKey Nano, trusted/measured boot (TPM not named in the talk)
- Code-signing project on Salsa

## One line from the talk
"We resolved in one day what we didn't do in two years."
