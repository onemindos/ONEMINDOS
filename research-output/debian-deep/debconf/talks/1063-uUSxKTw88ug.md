<!-- SPDX-License-Identifier: Apache-2.0 -->
# Signing package contents: why and how

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=uUSxKTw88ug |
| Event and speaker | DebConf17 (from the archive link in the transcript header). The speaker introduces himself as Matthew "Garris" (most likely Matthew Garrett; UNCERTAIN spelling), working on security of internal Linux desktops at Google at the time |
| Length | 47 |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — clear explainer of IMA file signing and kernel keyrings; for our read-only image, dm-verity and the signed command line matter more, IMA is a later layer for writable areas |

## The answer first
Package signatures prove where a .deb came from, but not that each file on disk is still the same when it runs. The Linux kernel's IMA (Integrity Measurement Architecture) can check a signed hash of every file at the moment it is run, and refuse it if it was changed.
The talk explains IMA, how to restrict which keys are trusted using kernel keyrings, and a plan to ship per-file signatures inside .deb files using an "mtree" metadata file.
For OneMind, whose root is read-only and will be protected as a whole by dm-verity, the single most useful lesson is a gap the speaker points out near the end: a locally generated, unverified boot configuration lets an attacker add a kernel parameter that disables IMA, so the command line must be protected. We already sign it inside our UKI; finishing dm-verity on the root is the next step.

## What the talk says
- [00:47] Why sign files, not just packages: a file installed at one time may be swapped later; you want to verify its current state. debsums (checks files against package hashes) helps, but a nightly check leaves a gap: a file can be swapped between the check and its use (time-of-check to time-of-use). Signatures can also cover security metadata the kernel uses to grant privileges.
- [03:14] IMA "measures" files: by policy, it hashes a program when it is first run in a boot and records the hash in the audit log or in the TPM (security chip), so a remote party can later check what ran. A file change bumps a version counter so it gets re-measured. Measuring alone does not block anything. Almost nobody in the room had deployed IMA.
- [05:24] IMA appraisal stores the expected hash in an extended attribute (extra metadata next to a file) and compares on use; by policy it logs or blocks. You can exclude areas like /proc and /sys. He compares it with dm-verity, which does something similar for read-only filesystems; IMA works on read-write ones.
- [07:27] Plain hashes can be rewritten by an attacker, so newer kernels support signed hashes: the kernel checks the extended attribute is signed by a trusted key before comparing.
- [09:00] Freedom worry (as with Secure Boot): signing can lock users out. Kernel keyrings answer this: you can create a root-certificate keyring and an .ima keyring that only accepts keys signed by a root key, using the keyctl tool. He advises reading the kernel docs, as the keyctl man page is pure reference.
- [14:00] Example: Debian could sign main, contrib and non-free with separate keys; a user could load only the main key and lock the keyring, so the system runs only Debian-verified free software (and nothing self-built).
- [15:11] Getting signatures onto systems is the hard part. A .deb holds tar archives, and classic tar cannot store extended attributes. The pax format can, but via an extension in the Schilling namespace; dpkg maintainers were reluctant, and IBM's earlier pax patches for dpkg went nowhere.
- [19:15] New plan, agreed with the dpkg maintainer: put an mtree file (a plain-text list of paths with size, hash, owner and extra attributes, common on BSD) in the control part of the package. dpkg applies the listed extended attributes as it unpacks. His proof-of-concept was about 30 lines in dpkg; the maintainer hoped to use mtree more widely, aiming at dpkg 1.19.0 or 1.19.1.
- [25:31] Signatures are made with evmctl (which then did not build with current OpenSSL) or are easy to reimplement. They can be added after the build, even to an existing .deb at archive time, and they do not change the binary, so reproducible builds still hold.
- [28:02] Nothing is enforced unless the user chooses. A kernel can be built with trusted keys baked in, which would stop users adding their own; he suggests Debian should not do that. The default IMA policy only measures.
- [29:33] Example enforcing policy: appraise on program execution, and also on any file mapped as executable (catches shared libraries and dropped code). Rules can match SELinux labels, so packaged programs get full rights while locally built code runs more restricted.
- [33:33] Gaps: SELinux labels are not themselves signed; EVM (Extended Verification Module) signs labels too but includes the inode number, so it can only be made after installation. [36:31] Interpreted languages (for example Python reading a script) bypass execute-based checks.
- [37:32] Configuration matters: if the boot configuration is generated locally and not verified, an attacker can add a kernel parameter that disables IMA. He points to TPM-based measures as part of an answer. IMA improves security but does not make an insecure system secure.
- [38:58] Q&A: reproducible builds still verify since data.tar is unchanged; signatures belong outside the payload (as RPM's embedded signatures showed). IMA can also appraise firmware and kernel modules before loading. One audience member says GNU tar has stored extended attributes for years and asks for a fuller answer; another warns that deterministic (non-random) signatures are not best cryptographic practice.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep the kernel command line inside the signed UKI so nobody can add a parameter that disables integrity checks | Take (we already do this) | Boot and trust, os/secureboot | The talk's key warning; our UKIs already carry root and slot settings in the signed file |
| Finish dm-verity on the read-only root and put the root hash in the signed command line | Take | Image, RAUC slots, Secure Boot | Our secure-boot notes list this as open; the talk itself says dm-verity is the read-only way to do what IMA does |
| Add IMA measurement (no enforcement) into the TPM to record what ran, for later remote checks of a box | Watch | Boot and trust, TPM, fleet health | Useful for "is this box still clean?" checks; needs policy design and testing first (our note) |
| Consider IMA appraisal only for writable areas that run code (for example k3s or kit paths), not for the root | Watch | k3s, kits | Root is already covered by verity; interpreted code and containers are the gaps the talk names (our note) |
| Use the keyring idea: separate signing keys per purpose (base image, kits, Market) chained to the owner's root key | Adapt | Key ceremony, kit signing, update signing | Mirrors the main/contrib/non-free example; one leaked kit key should not sign the base (our note) |
| Never bake vendor-only trusted keys into our kernel in a way that blocks the owner | Take | Secure Boot with owner keys | Matches the speaker's freedom warning and our owner-keys design |
| Keep running debsums-style checks only as a report, not as our trust anchor | Adapt | Health checks | The talk explains the check-then-use gap (our note) |

## Debian packages, tools and commands named
Plain words: an "extended attribute" is a small labelled note the filesystem keeps next to a file.

- IMA (Integrity Measurement Architecture) — kernel feature that hashes, logs and can block files — kernel, not a package
- EVM (Extended Verification Module) — kernel feature that signs IMA and security labels together
- evmctl — tool to make IMA/EVM signatures — talk notes a build problem with OpenSSL then; does not say it is in Debian
- keyctl — command to manage kernel keyrings — talk names it; does not state the package
- debsums — checks installed files against package hashes — Debian tool
- dpkg — the package installer; mtree support planned for 1.19.x — Debian
- tar, pax — archive formats; pax can carry extended attributes
- mtree — plain-text file metadata format from BSD; a Go mtree implementation is mentioned
- dm-verity — kernel feature verifying a read-only filesystem
- SELinux — label-based security module; IMA rules can match its labels
- debhelper, dpkg-buildpackage — named as possible places to add signing at the end of a package build
- RPM — named as a format that embeds signatures inside the package, which hurt reproducibility checks
- TPM — security chip that can hold measurements

## Open questions and things to verify
- Did dpkg ever ship mtree metadata with extended attributes, and do Debian packages carry IMA signatures today? The talk is from 2017; check current dpkg (our note).
- Is evmctl (ima-evm-utils) packaged in Debian 13 and current? (our note, verify)
- Does Debian 13's kernel enable IMA appraisal and signed-hash checks, and which keyrings can the owner load? (our note)
- How would IMA interact with our A/B images, sysext kits and container layers in k3s? Not covered.
- The dpkg maintainer's name was heard as "William"; likely Guillem Jover. UNCERTAIN.
- "Schilling namespace" refers to the pax extended-header names from star's author. UNCERTAIN spelling.
- An audience member disputed that deterministic signatures are good practice; check what IMA signing uses today (our note).

## One line from the talk
"This does not turn an otherwise insecure system into a secure system."
