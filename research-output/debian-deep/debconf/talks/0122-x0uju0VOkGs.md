<!-- SPDX-License-Identifier: Apache-2.0 -->
# Don't Fear the Secure Boot

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=x0uju0VOkGs |
| Event and speaker | Speaker: Steve McIntyre (introduced by name; he says he leads the volunteer shim review team). Event name and year: not stated in the talk. |
| Length | 55 minutes |
| Area | boot |
| Transcript source | YouTube auto-captions (errors in names and terms are possible) |
| Worth for OneMind | 4 — the clearest account of what breaks after you ship Secure Boot: revocation, old install media, key rollover and bad firmware. We have the signing built; this talk is the to-do list for the part we have not built. |

## The answer first

Secure Boot is not hard to turn on. It is hard to keep. Every signed boot file will one day have to be
banned ("revoked"), and when that happens old installer sticks and rescue sticks stop booting too.
OneMind signs with the owner's own keys, which the speaker says is the better choice than switching
Secure Boot off. The single most useful thing to do: write our revocation plan now, and make "reissue the
installer and the recovery media" a fixed step of every revocation.

## What the talk says

- [01:22] UEFI is a set of agreed interfaces between firmware (the program built into the board) and the operating system. It is not one product. The open reference version is EDK2, run by the TianoCore project.
- [03:15] The firmware offers "boot services" (early helpers for memory and disks) and "runtime services". When the boot loader calls ExitBootServices, the early helpers are gone for good.
- [05:01] Secure Boot has one purpose: to stop persistent malware that hides in the boot path, underneath the operating system. Each stage checks the signature of the next one before running it.
- [07:00] Secure Boot is a base for more: later stages can be measured, and a system can be locked down so only signed programs run. He says that is wrong for a general laptop but right for a kiosk or cash machine.
- [07:38] Key handling is the real problem. Most x86 PCs, and many arm64 machines, ship with Microsoft's keys, because nobody else wanted the cost and legal risk of being the signing authority. The firmware keeps four key lists: PK (platform key), KEK (the speaker calls it the key enrollment key; the usual name is key exchange key), db (allowed signers) and dbx (the ban list).
- [10:56] On PCs with the Windows logo, the owner must be able to change the keys and to switch Secure Boot off. So it is not a lock-out tool by design.
- [12:26] Linux uses shim: a small boot program that Microsoft signs and that then trusts the distribution's own key. Shim adds a fifth list, the MOK (machine owner key), so an owner can trust their own builds. Shim has a BSD licence; Microsoft will not sign GRUB because it is GPL.
- [15:03] Three routes: enrol your own keys in the firmware, add your key to the MOK list (needs someone at the screen on the next boot), or get your own shim signed. Own keys do not scale to thousands of unknown machines.
- [16:47] Getting a shim signed needs a reproducible build (anyone can rebuild it and get the same bytes), paperwork, and a review by a volunteer team that also checks your GRUB and kernel patches. It takes a long time.
- [20:44] Signing is never finished. Old boot files with security holes must be revoked. Debian has already done this: after the newest signed shim is installed, older Debian boot files no longer start.
- [22:19] The dbx ban list is a design flaw: it lists one hash per bad file, and the firmware's storage (he gives about 2 MB of flash) is too small for the thousands of files out there. SBAT replaces it: every boot file carries a "security generation" number, and one setting says the lowest number still allowed.
- [25:39] The hard consequence: after a revocation, old installer and live media stop booting. Long-support distributions must keep reissuing their media. Microsoft has had to tell large customers that their rescue media no longer works.
- [27:08] He says Secure Boot is worth it for most people, and that enrolling keys you trust is much better than switching it off. With Secure Boot on, the kernel also locks things down: hibernation, unsigned third-party kernel modules (the NVIDIA driver is the common case), kexec (starting a new kernel from a running one), raw memory access and unsigned device-tree files on ARM are blocked or need extra signing work.
- [32:06] Real problems: broken firmware that ignores boot settings or only boots Windows, vendors that shipped test keys or leaked private keys, and mishandled revocations.
- [33:59] Microsoft's two signing certificates will roll over soon, and machines sold today still use them. Nobody knows how every firmware will react at the rollover date; some do not check dates at all. Signing a file with both the old and the new certificate sounds simple, but some machines are known to fail on a file with two signatures.
- [36:01] Coming next: NX (memory that cannot be both written and run) will be required for signed shims and needs the whole boot chain to support it; UKIs (kernel, initrd and command line in one signed file), which Debian will probably offer next to the classic setup; and more use of the TPM. ASLR (address randomisation) in firmware is also coming.
- [39:06] Architectures: Debian's signed shim covers amd64; i386 was dropped; arm64 Secure Boot works on the small set of machines that enforce it and does no harm on the rest.
- [39:58] Better revocation is under discussion: distributions would ship signed revocation updates that are applied from the running system, which can see what else is installed and tell the user, instead of a silent change in early boot.
- [41:22] In questions, one listener argued at length that the scheme mostly harms users and helps corporate control. The speaker answered that the attacks are demonstrated and that the owner keeps the choice. They agreed to disagree.
- [50:31] A Windows update raised the minimum SBAT level to block the BlackLotus attack. A bug in its dual-boot check locked some Linux systems out. The documented way out was to boot once with Secure Boot disabled, which undoes the change; the speaker says telling people to disable it is not a good answer. Debian's fixed shim missed the 12.6 release by about two weeks. A "rapid" fix is not rapid once review and signing are in the loop.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep the owner-key route with signed UKIs and no shim | Take (we already do this) | Boot and trust (`os/secureboot`, D-019, D-043) | The speaker rates enrolling your own keys above turning Secure Boot off. He also warns that own keys do not scale to thousands of unknown machines, so every box needs an enrolment step. Skipping the shim review queue and Microsoft's timing is our gain (our note). |
| Write the revocation runbook before the first signed release, and make "rebuild and reissue the installer image and recovery kit media" a step in it | Take | Release, installer, recovery kit (work item O in `os/secureboot/README.md`, not built yet) | After a revocation, old media stop booting. A box owner in the field with only an old recovery stick is then stuck. |
| Decide how our SBAT number gets enforced when there is no shim | Adapt | UKI build (`os/assemble/uki.py` already writes an SBAT section) | In the talk, shim or Microsoft's boot manager does the enforcing. We have neither in our chain, so our number does nothing until we build the check (our note). |
| Add "bad firmware" cases to the hardware lab: firmware that accepts a boot variable and then ignores it, or only boots one fixed file path | Take | RAUC efi backend, A/B slot switch, old x86 PCs | The talk says some firmware accepts a boot setting and then ignores it. Our slot switch is the firmware's boot-entry list, and QEMU with OVMF will not show this fault (our note). |
| Check what happens on real boxes when a signing certificate passes its end date, ours and Microsoft's | Watch | Secure Boot keys (`os/update/cert-expiry.sh` checks only the RAUC certificates today) | The talk says some firmware ignores dates and some does not, and that files with two signatures break some machines. D-043 keeps Microsoft's keys enrolled next to ours, so their rollover reaches our boxes too (our note). |
| Sign the out-of-tree kernel modules (NVIDIA, any DKMS module) with our key before moving the GPU board to the UKI route | Adapt | GPU and real-time boards (still on GRUB today) | Under Secure Boot unsigned modules are refused. Hibernation and kexec are also limited; do not design features that need them. |
| Use the signed chain as the base for kiosk lock-down | Watch | Kiosk mode | The talk names kiosks as the case where allowing only signed programs makes sense. How far we go is our choice (our note). |
| Confirm our UKI and its stub are marked NX-compatible | Watch | UKI build | NX is becoming a hard rule for the shim world; stricter firmware may follow (our note). |
| Never make "switch Secure Boot off" the support answer | Take | Docs, rescue flow | The speaker calls that a mistake. Our rescue path must work with Secure Boot on (our note). |

## Debian packages, tools and commands named

- shim — small first-stage boot program signed by Microsoft — in Debian (the talk names the signed package as shim-signed and a 15.8 fix reaching unstable and testing).
- GRUB — boot loader, second stage after shim — in Debian.
- fwupd — firmware update tool — heard as "fupy" in a list of signed programs, and probably again as the future channel for revocation updates (UNCERTAIN).
- Linux kernel image and UKI (unified kernel image) — the talk says Debian will probably ship UKIs next to the classic kernel plus initramfs.
- EDK2 / TianoCore — open reference UEFI firmware — not stated whether in Debian.
- MOK list (machine owner key) — shim's own key list for the owner — part of shim.
- SBAT — generation-number scheme for revoking boot files — used by Debian's shim.
- dbx — the firmware's ban list — a UEFI feature, updated by firmware updates.
- TPM — security chip for keys and measurements — hardware, not a package.
- OpenSSL — its crypto code is built into shim — not discussed as a package.
- Microsoft boot manager — Windows' boot program, which can also enforce SBAT — not Debian.

## Open questions and things to verify

- The talk gives no dates for the Microsoft certificate rollover, only "soon". Check the current dates and what Debian 13 ships (our note).
- How do we enforce a minimum SBAT generation without shim: a signed policy checked in our own boot stub, or dbx only? The talk does not cover a no-shim chain.
- The speaker says revocations will "probably" be shipped through a tool heard as "fry". Most likely fwupd. UNCERTAIN; verify what Debian 13 actually does.
- The release names were heard as "bookor or bullar"; taken to be bookworm and bullseye. The point releases "12.6" and a hoped-for "12.8.1" were heard in a question and may be imprecise. UNCERTAIN.
- Which vendors shipped test keys or leaked keys is deliberately not named. Check our target PCs against the public lists (our note).
- The talk says Debian dropped i386 Secure Boot and that arm64 Secure Boot is enforced on only a small set of machines. Verify for Raspberry Pi 5 and Jetson, which do not use this chain by default (our note).

## One line from the talk

"Revocations are hard."
