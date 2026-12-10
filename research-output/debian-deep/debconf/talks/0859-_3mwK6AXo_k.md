<!-- SPDX-License-Identifier: Apache-2.0 -->
# Secure Boot. In Debian. In Buster. Really.

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=_3mwK6AXo_k |
| Event and speaker | DebConf19 (per the archive link in the transcript header); Steve McIntyre ("Sledge"), introduced by name; he says he is on the Debian EFI team and on the group that reviews shim builds |
| Length | 41 min |
| Area | boot |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 4 — explains how Debian signs its boot chain and confirms that our "owner's own keys" route is an intended, supported path, with its costs named |

## The answer first

This talk explains how Debian 10 "buster" got Secure Boot working, and what you give up when it is on.
For OneMind it confirms two things. First, the UEFI rules let an owner remove the factory keys and enrol only their own, which is our sovereign mode. Second, Secure Boot turns on kernel "lockdown", which blocks hibernation, unsigned kernel modules and some debugging tools.
The most useful thing to do: write down, in the Secure Boot notes, the list of features that stop working under lockdown, and test each one we rely on (NVIDIA modules first).

## What the talk says

- [01:50] Secure Boot is a way for the firmware (the small program built into the computer that starts it) to check that each boot program carries a valid signature before running it. Its job is to stop boot-time malware. It is not meant to lock the owner out.
- [03:34] It is on almost every modern x86 machine and can be switched off. The speaker's view is that it is useful and Debian should take part.
- [03:51] The Linux world agreed on one small program, shim, started by Matthew Garrett. Shim is a tiny first-stage loader that is signed by Microsoft's certificate authority and then checks the next program with keys built into it.
- [04:50] Microsoft asked the shim maintainers to review each distribution's shim before Microsoft signs it. The speaker is one of those reviewers, with people from Red Hat and Canonical.
- [06:07] Microsoft will not sign GRUB because of its GPL version 3 licence, so each distribution's shim carries that distribution's own public key. Debian's shim carries a Debian key, which signs GRUB, the Linux kernel and the firmware-update tools.
- [06:40] MOK, the "machine owner key", lets the owner add their own key to shim. The owner can also turn off everything else and have the machine trust only their keys.
- [07:39] With Secure Boot on, you lose things: unsigned kernels will not boot, non-free kernel modules will not load unless you sign them yourself, and hibernation is refused because the saved memory image cannot yet be trusted on wake-up.
- [09:59] Buster is the first Debian release with all of it in place, on three architectures: amd64, i386 and arm64. The installer and live images boot with Secure Boot on. Cloud images were close but not finished.
- [11:18] The signed packages are pulled in as "Recommends" (suggested, not forced). Anyone who installs with recommends switched off will not get them.
- [12:48] How Debian signs: a package that needs signing also builds a "template" package. A signing service run next to the archive software (dak) reads only metadata from it, runs no code from it, signs the built files with keys kept in an HSM (a hardware box that holds keys and never gives them out), and sends back a new source package with the signatures. This needs two build passes. Everything signed must be reproducible.
- [16:30] It took seven years because five or more Debian teams had to agree on one design. A face-to-face sprint in Germany the previous April settled it in minutes instead of weeks.
- [19:03] The signing tools have very few users worldwide, so they have rough edges. The speaker hit bugs in both pesign and sbsigntool during the buster cycle. More firmware code also means more firmware bugs.
- [21:28] Non-free drivers (NVIDIA is the common case) are still awkward. Ubuntu has automated signing of locally built modules, and Debian plans to copy that work.
- [27:15] Signatures for other architectures (ppc64 and s390x were asked about) did not exist yet. A team member adds that the signing service is pluggable: once a signing method works by hand, it can be added the same way.
- [27:59] On arm64, large machines use EDK2 (the reference UEFI firmware) and small boards use U-Boot, which is gaining UEFI and Secure Boot support.
- [36:12] On arm boards the vendor's firmware build carries the public keys, as on x86. How to verify the device tree (the hardware description file) was still being worked out; whoever can change it can point a driver at any memory.
- [30:40] Audience idea: let DKMS (the tool that rebuilds extra kernel modules after a kernel update) sign modules with a local key kept on the machine. The speaker warns this is a trade-off: anything that gets root can then sign a module that survives a reboot.
- [33:22] Lockdown patches also restrict tools that can change kernel memory, and kexec (starting a new kernel from a running one) is a problem under Secure Boot.
- [36:39] To trust your own kernel: build it, sign it with a key you control, and enrol that key in MOK or directly in the firmware key stores (PK and KEK). You could also copy Debian's whole signing service; the speaker did not know of anyone who had.
- [38:17] Rebuilding Debian's packages yourself gives the unsigned versions by default. You then sign them by hand with your own key on a machine you control; no signing service is needed for that.
- [38:52] The installer kernel is split into many small module packages, and every module has to be signed separately. That is why Debian wanted the signing automated.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep the owner-keys route: enrol our own keys in the firmware and sign boot files with `sbsign` | Take (we already do this) | Secure Boot, key ceremony | The talk confirms the UEFI spec requires that owners can replace the factory keys. Our repo already signs with `sbsign` and plans a sovereign mode without shim. (our note) |
| Keep signing keys in hardware, never on the build machine | Take (we already do this) | Key ceremony (YubiKeys) | Debian keeps its signing keys in an HSM for the same reason: a stolen key defeats everything. |
| Copy the signing-service rule: the signer reads metadata only and runs no code from what it signs | Adapt | Release signing, kit and offline-pack signing | A signer that runs build scripts can be tricked. Ours should take finished, reproducible files and only add a signature. |
| Sign the NVIDIA modules at image build time, with a key that is not left on the box | Adapt | x86 NVIDIA board, DKMS step | The talk says unsigned modules will not load under Secure Boot. Our NVIDIA board notes list module signing as still open. Because our root is read-only and modules are built at image time, we can avoid the "key on the machine" risk raised in the Q&A. (our note) |
| Write a "what lockdown blocks" list and test it in the QEMU battery | Take | Secure Boot tests, docs | Hibernation, unsigned modules, kexec and some tracing tools stop working. The founder and support need to know before a box ships with Secure Boot on. |
| Do not use hibernation; use suspend or shutdown | Take | Desktop, power settings | The kernel refuses hibernation under Secure Boot (as of this talk). |
| A Microsoft-signed shim path for people who will not enrol keys | Watch | Installer | It would let the installer boot on any PC without a firmware visit, but it means a shim review and a different trust story. A founder decision, not a default. (our note) |
| Secure Boot on arm64 boards through U-Boot | Watch | Raspberry Pi 5, Jetson | The talk says this was still being defined; device-tree checking was unsolved. |

## Debian packages, tools and commands named

- shim — small first-stage boot loader signed by Microsoft — in Debian (the talk names shim and shim-signed).
- grub (GRUB 2) — the boot loader shim starts — in Debian, with signed and unsigned variants.
- linux (kernel packages) — signed binaries, with a separate unsigned source — in Debian.
- firmware update tools — signed by the Debian key — in Debian (the talk gives no package name; likely fwupd, UNCERTAIN).
- pesign — tool for signing EFI programs — named as a toolchain with bugs; Debian status not stated.
- sbsigntool — another tool for signing EFI programs — same as above.
- dak — the Debian archive software the signing service runs beside — Debian infrastructure.
- MOK (machine owner key) — the owner's key list held by shim — feature, not a package.
- DKMS — rebuilds extra kernel modules after kernel updates — used by an audience member on Debian.
- EDK2 — reference UEFI firmware — named for arm64 servers.
- U-Boot — boot loader for small boards — named as adding UEFI and Secure Boot.
- ARM Trusted Firmware (ATF) — low-level firmware on arm boards — named in a question.
- coreboot — open firmware used on an audience member's laptop — named in a question.
- kexec, eBPF, SystemTap — kernel features limited by lockdown — named in questions.
- apt `--no-install-recommends` — install option that skips the signed packages.

## Open questions and things to verify

- The talk is from the buster era. Hibernation under lockdown, module signing automation and arm64 Secure Boot have all moved since. Check the Debian 13 state before writing rules. (our note)
- Debian 13 shim uses SBAT (a generation number used to revoke old boot programs). The talk predates it. Our repo already adds an SBAT section to its boot images; check it matches current practice. (our note)
- The names of the people thanked near the end were partly garbled by the speech-to-text (UNCERTAIN: "Tollef", "Ansgar", "Ben Hutchings" are likely; others unclear).
- "Gobi document" is most likely Gobby, the shared note-taking tool (UNCERTAIN).
- The claim that Ubuntu's GRUB once booted unsigned kernels and later changed is the speaker's account; not verified here.
- Does our signing step meet the "reads metadata only, runs no code" bar today? Worth a short review.

## One line from the talk

"User freedom really matters."
