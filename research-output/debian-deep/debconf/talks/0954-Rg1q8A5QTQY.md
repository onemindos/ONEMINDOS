<!-- SPDX-License-Identifier: Apache-2.0 -->
# Report from the Debian EFI team about the support of Secure Boot on Debian

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=Rg1q8A5QTQY |
| Event and speaker | DebConf18, 31 July 2018 (from the archive link in the transcript header). Five speakers introduce themselves: Ansgar Burchardt (archive team), Helen (surname not said; signing service), Steve McIntyre, Tollef Fog Heen (Debian system administrators), Luke Faraone (archive team; heard as "Luke Ferron"). "Ben" (kernel maintainer) answers from the floor. An Ubuntu developer also speaks, not named. |
| Length | 40 minutes |
| Area | boot |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 4 — the clearest account of how Debian signs its boot chain and why; several of its safety rules apply directly to our own signing step and key ceremony |

## The answer first

Debian explains how it made Secure Boot work: a small Microsoft-signed first program (shim) trusts Debian's own key, and Debian's own signing service then signs GRUB, the kernel, kernel modules and the firmware updater.

OneMind's Secure Boot route is different (the owner's own keys in the firmware, a signed single-file kernel image, no shim; today on the main x86 board, while the GPU and real-time boards still start through GRUB), so we do not copy the chain. We should copy the discipline around the signing key: the machine that signs never runs code from what it signs, every signature is written to a public log, signing is kept apart from building so builds stay reproducible, and there is a plan for withdrawing a bad signature before it is needed. Check our release-signing procedure against those four points before the ceremony.

## What the talk says

- [01:19] The team reports on a work meeting ("sprint") in April in Fulda, Germany. Earlier there were several competing designs; there they agreed on one and got it working.
- [02:12] The start-up order: firmware (UEFI) starts the boot loader (GRUB), which starts the Linux kernel and its modules, then the rest of the system.
- [02:33] Why Secure Boot: to stop an attacker who got in over the network from changing the start-up programs, where malware would run before anything can check it. Each stage holds certificates and checks the next stage's signature. It does not stop someone with the machine in their hands. It is not "trusted boot" or "measured boot" (other schemes that record what started).
- [05:03] Only about half a dozen packages need signing, held on a whitelist. The honest main reason for the work: make installing Debian easier, because today users must switch Secure Boot off or enrol Debian's certificate by hand in unfriendly firmware screens, which is also bad for remote or automated installs.
- [06:37] Almost every PC ships with Microsoft's certificate. Microsoft will sign others' boot programs, but not code under the GPL version 3 licence (GRUB), and each signing is a manual web upload. So a small, rarely changing first-stage program is used: shim, written by Matthew Garrett. It holds Debian's Secure Boot certificate and lets owners add their own keys.
- [08:18] The chain: firmware checks shim (Microsoft's signature); shim checks GRUB; GRUB checks the kernel; the kernel checks its modules. The last three are signed with Debian's key. The same goes for other signed programs such as firmware updaters.
- [09:17] The signing design. A maintainer's normal build also produces a "signed template" package that lists which files need signatures. The signing service fetches it and the already built binary, makes detached signatures (signatures kept in separate files), and uploads a new source package holding only those. A build machine then joins binary and signature into the final signed package.
- [10:43] Two reasons for this shape: the signing service never runs code from the package, so a hostile package cannot steal the key; and the original build stays reproducible (anyone can rebuild it and get the same bytes).
- [12:47] Status in mid-2018: code public on Salsa, working in the "experimental" suite with a Debian key that is not yet the official one, run by hand for now. Every signature is recorded in a PostgreSQL database with public dumps. Still to do: better tests, a process for revoking signatures (withdrawing trust), other suites, a web view of the log.
- [11:05] The archive software passes each signing request to the service through a queue. The service's upload key is the only one allowed to bring a brand-new source package into the archive without the usual human review, which is accepted because it only carries signatures. Version numbers must not be reused between the security archive and the main archive, or the service breaks.
- [14:50] Package by package. shim: already Microsoft-signed, an old version, not yet reproducible, patches exist. fwupd and fwupdate (firmware update tools that place an EFI program on the EFI partition): signed variants added, pulled in by a "Recommends". GRUB: now one monolithic image with all modules inside, because signing modules one by one is a mess. Kernel: signing ready, in experimental only. systemd-boot: undecided.
- [17:29] A deliberate choice, unlike Ubuntu at that time: with Secure Boot on, GRUB starts only a signed kernel and never falls back to an unsigned one. The kernel likewise loads only signed modules; at 21:42 "Ben" says the UEFI standard does not demand this but Microsoft's signing rules seem to, so Debian plays safe. An owner can switch it off locally.
- [19:02] Next steps named: the installer, live and cloud images should also use the signed boot loader, and the tool that builds a base system (heard as "the bootstrap", likely debootstrap, UNCERTAIN) may need a change to pull the signed packages in by default.
- [20:20] Questions. The monolithic GRUB is around 10 MB (speaker's estimate); the installer makes the EFI partition 500 MB. At 23:42: the initramfs (the small start-up file system) is not checked at all, only the modules inside it. At 24:24: booting from a USB stick with Secure Boot works.
- [25:36] Hardware from Linux-friendly vendors: the team would gladly work with any vendor that puts Debian's key in firmware. A file with several signatures is allowed by newer UEFI versions, but the team knows nobody doing it and fears it would break older machines. Through shim's key manager (MOK, heard as "mock") owners can add their own keys.
- [27:24] Asked about bringing this to the current stable release ("stretch"): one speaker would love it in a point release; it depends on the other teams.
- [28:25] Expiry and revocation: certificate end dates are set far out (about ten years, the speakers are unsure) and are not actually checked for code signing. Revocation is an unsolved problem across distributions; the firmware's block list has limited space, and a Microsoft update once overflowed it.
- [30:09] Self-built kernel modules (DKMS, for example graphics drivers): either switch Secure Boot off, or build and sign them on a trusted machine with your own key and enrol that key. Derived distributions can run the same signing service themselves; everything is public.
- [32:25] Uploads by someone other than the maintainer get signed in the same way; Debian trusts its developers and would revoke if this were abused. Review before signing: Debian plans none after the trial period. The Ubuntu developer says Ubuntu keeps a human check, because once a bad binary is signed and published the only cure is revoking the certificate. A delay of 6 to 12 hours before signing is floated as a middle way (35:45). He adds that Ubuntu is about to enforce signatures all the way down too (35:09).
- [37:54] The design allows other signature types; arm64 GRUB will already be signed through it.
- [38:38] Last idea from the floor: publish the signing log in the Certificate Transparency format (public append-only logs used for web certificates) so others can mirror it easily. The team will look at it.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Check our release-signing procedure against Debian's rule: the signing step only reads files and signs them; it never runs scripts from the thing being signed | Take | Secure Boot signing, RAUC bundle signing, key ceremony | This is what keeps a hostile build from reaching the key. Our image build signs with sbsign (checked in os/secureboot); confirm the real-key path follows this rule. |
| Keep an append-only public log of every file signed with a release key (hash, date, which key) | Take | Release process, TUF metadata | Debian logs every signature and publishes the log. For owner-held keys it is the only way an outsider can check that nothing extra was signed. |
| Write the revocation plan now: what we do if a signed kernel image is found bad (firmware block list entry, key rotation, RAUC update that enforces it) | Take | Secure Boot keys, update system | The talk admits Debian had none and that the block list has limited space. (our note) Old signed images stay bootable forever unless blocked, and our A/B rollback makes this sharper: the old slot is by design still startable. |
| Never fall back to an unsigned kernel when Secure Boot is on | Take (we already do this) | Boot chain | Debian's deliberate choice in the talk. Our QEMU Secure Boot tests (SB2-SB4) already prove changed, wrongly signed and unsigned images are refused. Keep those tests as release gates. |
| Signed kernel modules for the GPU board: sign out-of-tree modules at image build with our own key and trust that key in the kernel | Adapt | x86 NVIDIA board, real-time kernel variant | The talk says self-built modules need the owner's signing key or Secure Boot off. (our note) Our read-only image lets us build and sign them once at build time, with no key on the box. |
| Our signed single-file kernel image covers the initramfs and command line; Debian's 2018 chain did not | Take (we already do this) | Boot chain | The talk confirms the gap: Debian's chain did not check the initramfs. (our note) This holds only on our signed single-file route; boards still on the GRUB route (GPU, real-time) have the same gap until they move. |
| Offer a shim plus Debian-signed path for boxes where the owner cannot enrol keys | Watch | Installer, old PCs | (our note) Our design rejects the Microsoft trust path on purpose. The talk's reason for shim is that enrolling keys in firmware is hard for newcomers; keep it only as a documented fallback idea for firmware that blocks key enrolment, a founder decision if ever needed. |
| A short human look or timed delay before a real-key signature | Adapt | Key ceremony | Ubuntu's point: a published bad signature can only be undone by revocation. (our note) Our ceremony is already manual with hardware keys, which gives this for free; keep it manual. |

## Debian packages, tools and commands named

- shim — small first-stage boot program signed by Microsoft, carries the distribution's certificate — in Debian (old version at the time).
- MOK ("machine owner key", shim's key manager) — lets owners add their own keys — part of shim.
- grub2 — Debian's standard boot loader; now built as one signed image — in Debian.
- linux (kernel packages, signed image and signed modules) — in Debian; signing in experimental at the time.
- fwupd and fwupdate — firmware update tools with EFI programs that need signing — in Debian.
- systemd-boot (formerly gummiboot, heard as "gamma boot") — a simpler boot loader; signing undecided — in Debian.
- dak (heard as "DAC") — the Debian archive software that queues packages for signing — Debian infrastructure.
- The signing service ("code signing") — Debian's own service, source on Salsa — Debian infrastructure.
- dput — upload tool the service uses to send results back — in Debian.
- DKMS — rebuilds extra kernel modules on the user's machine — in Debian.
- memtest86 — memory tester; not a UEFI program then, so it could not be started under UEFI at all — in Debian.
- debootstrap — may need a tweak to pull signed packages by default (heard as "the bootstrap", UNCERTAIN) — in Debian.
- PostgreSQL — holds the signing log — in Debian.
- Certificate Transparency — public log format suggested for the signing log — not a Debian tool.

## Open questions and things to verify

- This is the 2018 state. (our note) Debian has shipped Secure Boot by default since Debian 10, and the cross-distribution revocation scheme (SBAT) came later; our plan should use today's mechanisms.
- How does revocation work on our route with owner keys and no shim? Who updates the firmware block list on a box in the field, and can a RAUC update do it safely? Not answered by the talk.
- The GRUB image size (about 10 MB) was an estimate on stage.
- Certificate end dates "not checked": said for kernel module signing; behaviour of firmware varies (our note). Do not rely on expiry as a safety net.
- Spellings: "Helen" has no surname in the transcript; "Luke Ferron" is likely Luke Faraone; "Ansgar Burkhardt" is likely Burchardt; "Tolerfoggehirn" is Tollef Fog Heen. The Ubuntu speaker and "Colin" are not identified further.
- Whether the signing log really moved to a Certificate Transparency style format is not known from the talk.

## One line from the talk

"We will not fall back to an unsigned kernel."
