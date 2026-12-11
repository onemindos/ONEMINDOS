<!-- SPDX-License-Identifier: Apache-2.0 -->
# UEFI Secure Boot

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=dTLIXoTWXFc |
| Event and speaker | DebConf14, 2014 (from the archive link in the transcript header). A BoF (group working session), speakers not formally introduced. People named in the room include Matthew (explains shim; his kernel lock-down patches are discussed), Colin (Ubuntu's signing setup), Tollef (Debian system administration, HSM), Kees Cook (heard as "Case Cook", UNCERTAIN), and John Sullivan of the FSF. |
| Length | 50 |
| Area | boot |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — clear explanation of shim, MOK and kernel lock-down; confirms our no-shim owner-key path, and flags one check we have not written down |

## The answer first
This is the 2014 planning meeting for Secure Boot in Debian, copying Ubuntu's approach: a Microsoft-signed shim,
a Debian-signed GRUB and kernel, and the signing key kept in hardware. OneMind took a different road (owner's own keys,
no shim, signed UKIs), and this talk explains well what we give up and why that is fine for a box we sell set up.
The most useful takeaway is kernel lock-down: with Secure Boot on, root must not be able to change the running kernel.
We should prove in a QEMU test that lock-down is active on our Secure Boot boots.

## What the talk says
- [00:00] Ubuntu already has working Secure Boot; Debian has partial support that does nothing useful yet. The plan is to copy Ubuntu: shim, then GRUB signed with a Debian key, done on the archive servers, with the key protected like the archive signing key.
- [02:39] shim (a tiny first-stage boot loader) is the one piece Microsoft signs. It carries the distribution's own key inside and checks the next program itself, so the distro's key never needs to be in the firmware's key list (the "db").
- [03:47] shim also keeps a user-changeable key list (MOK, Machine Owner Keys). Adding a key, or turning checking off, needs someone at the console typing a confirmation password after reboot, to stop remote or social-engineering attacks.
- [04:20] GRUB asks shim to check the kernel, giving a signed chain up to the kernel. A verified initramfs and root file system are possible but not required; once user space starts, it is simply trusted.
- [06:08] SUSE wrote the key-management part, Red Hat most of the rest. New in shim: ARM support, 32-bit x86, and a fallback mode that restores lost boot entries.
- [07:05] Microsoft's signing service now needs an EV (extended validation) certificate, about 1,000 dollars for three years per the speaker, and the distro's embedded key should live in FIPS-compliant hardware, which includes simple smart cards or USB tokens. Ubuntu instead splits its master key into shares (3 of 7 needed), with informal approval from Microsoft.
- [10:12] shim now keeps the vendor certificate in its own section of the file. With reproducible builds, anyone can check that a signed shim matches the source except for that certificate; this may also speed up Microsoft's months-long review.
- [15:29] Asked about booting the kernel directly (EFI stub, no GRUB): shim does not care what it launches, but one speaker strongly advises against it because the initramfs would then sit on the EFI system partition.
- [12:49] Debian's GRUB already has patches for Secure Boot: a signed GRUB refuses to load modules outside its core image, so the signed image is built larger with everything inside. An automatic archive step would sign boot loader images with sbsign; the kernel should emit objects for signing the same way. The signing step should run unattended, with some allow-list on who may upload, so any single developer cannot get an object signed by Debian's key [20:13]. Ubuntu's compromise is a manual button-press for each signed upload [21:10].
- [17:47] Ubuntu's GRUB still allows unsigned kernels because their shim lacked MokManager; requiring signed kernels without it would block kernel developers. Step zero for signed kernels is MokManager.
- [22:05] Debian needs an HSM (hardware security module) or smart card for an RSA 2048 key, on a host separate from the archive machine. Fedora found no HSMs with fully free drivers and used smart cards; one attendee has an HSM with free drivers.
- [30:06] Downstream distros can reuse someone else's signed shim only together with that vendor's GRUB and kernel [31:12]. Adding a second key of one's own next to Microsoft's was tried and makes roughly 10 to 15 percent of machines refuse to boot [41:11].
- [33:40] Why ship a Microsoft-signed shim at all: an off-the-shelf PC only trusts Microsoft, and asking new users to enrol keys in odd firmware menus would drive them away from free software.
- [36:16] Kernel lock-down: under Secure Boot, root must be kept from changing the running kernel — module signatures, no /dev/mem or debug writes, no raw PCI access, no kexec (loading a new kernel from a running one). The patch set was out of tree; Kees Cook was taking it over. A kernel that lets people bypass this could get blacklisted.
- [39:44] Process: generate a key and self-signed certificate, embed it in shim, buy an EV certificate, wrap shim in a signed cabinet file, upload through Microsoft's website (which then only worked from Windows). 
- [44:11] Ubuntu uses a two-level key setup (an offline, roughly FIPS-grade master plus an online operational key) so it can revoke its own signatures without going through Microsoft; they have not used it, partly because they cannot write to dbx (the firmware's deny list) and old shim versions can simply be reused.
- [48:11] Signed packages get built in two steps: upload GRUB, let the archive sign it, then upload a separate "signed" package that fetches the signed image, checks it, and wraps it in a .deb. The same pattern is planned for shim, except it must wait for Microsoft's signature to come back. A September target for the key work is stated, aiming for Jessie (audio unclear on the exact date) [47:03].
- [42:22] Every step except the final upload to Microsoft can be done on Linux: extract the shim binary from the package, put it in a cabinet file, sign it with the EV certificate. The person controlling the hardware key would do this, so it ties key custody to whoever runs signing.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep owner keys, no shim, signed UKIs | Take — we already do this | Secure Boot, key ceremony | Our Secure Boot notes already choose owner-held PK/KEK/db with no shim; the talk confirms shim only exists to borrow Microsoft's trust. |
| Prove kernel lock-down is on under Secure Boot (our note: check `/sys/kernel/security/lockdown` shows integrity) | Take | QEMU test battery, kernel | We disable kexec by sysctl, but no test shows lock-down is active; Debian kernels turn it on with Secure Boot (verify). |
| Key in hardware, split among people | Take — planned | YubiKey ceremony, release signing | The talk accepts smart cards and shared keys; our YubiKey ceremony matches. Add an offline-master / online-signing split. |
| Two-step "build, then sign, then wrap" release flow | Adapt | Release CI, signed installer | Mirrors Debian's grub-efi-amd64-signed packaging; keeps signing keys away from build machines. |
| Keep a dbx revocation plan and actually rehearse it | Take — planned | Secure Boot rotation | The talk says Ubuntu built a revoke path but never used it. Our plan (work item O, not built yet, our note) should include a tested run. |
| Offer a shim-based path for buyers who will not enrol keys | Watch | Installer for old PCs | Only if we sell to people installing on their own PCs; our boxes ship pre-enrolled. |
| EFI-stub direct boot | Not for us as described | Boot | We use GRUB plus signed UKIs; the speaker's concern (initramfs on the ESP) is solved by UKIs (our note). |

## Debian packages, tools and commands named
- shim — Microsoft-signed first-stage loader; talk says Debian had partial support, someone offers to maintain the package.
- MokManager (shim's key manager) — needed before requiring signed kernels; packaging existed in Ubuntu.
- GRUB / grub2 — boot loader; Secure Boot patches are in Debian per the talk; a separate signed package is planned.
- sbsign (sbsigntool) — signs EFI binaries; named as the archive signing tool.
- dak — Debian archive software; would do the automatic signing.
- Linux kernel lock-down patches — out of tree at the time.
- kexec, /dev/mem — kernel interfaces that lock-down blocks.
- Smart cards, HSMs, EV code-signing certificate, cabinet (.cab) files — signing logistics.

## Open questions and things to verify
- 2014 state only. Debian shipped Secure Boot in buster (2019), lock-down went upstream in Linux 5.4, and SBAT replaced much of dbx use (our note). Check current details before quoting.
- Does our Debian 13 kernel set lock-down to integrity mode automatically when booted with our own keys? Test in QEMU (our note).
- The exact EV certificate price and Microsoft rules have changed since; do not rely on the figures here.
- Names "Matthew", "Colin", "Tollef" are as heard; surnames are not stated and some spellings are UNCERTAIN. "Lethysim" at the start is almost certainly "shim" (UNCERTAIN).
- The FSF conversation about GRUB upstream accepting the patches is left open in the talk.
- GRUB's own gcrypt-based module signing is mentioned as a future option; check whether Debian 13's GRUB uses it or still builds one large signed core image (our note).
- The talk's warning that a kernel which lets root bypass Secure Boot may be blacklisted applies to Microsoft-trusted kernels; with owner keys only we decide, but lock-down still protects the TPM-sealed disk key (our note).
- Our release flow holds the db key in a CI environment; the talk's advice to keep signing on a host separate from builders is worth re-checking against our ceremony plan.

## One line from the talk
"The blocker for everything is getting key organized."
