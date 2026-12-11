<!-- SPDX-License-Identifier: Apache-2.0 -->
# Secure Boot for Debian Linux

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=2tp2q_IokxA |
| Event and speaker | DebConf13 (from the archive link in the transcript header). Chaired by a person introduced as "Ben Hedgings" (UNCERTAIN spelling); the first contributor speaks of work on Ubuntu (name heard as "Colton Watson", UNCERTAIN). Several others join the discussion. |
| Length | 33 min |
| Area | boot |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — an early, clear picture of the Secure Boot chain (shim, GRUB, signed kernel, owner keys) that we now build on; dated but still a good primer |

## The answer first
This is an open discussion from 2013 about how Debian could boot with UEFI Secure Boot. It explains the pieces: a signed first-stage loader called shim, a hardened GRUB, and a way for owners to add their own keys.
It confirms our design choice (owner keys instead of the Microsoft key) and shows why a "machine owner key" matters.

## What the talk says
- [01:00] The Ubuntu side explains the stack: a signed bootloader, GRUB hardened so it loads no unsigned code, installer changes, and a signing step in the archive that asks a human to confirm before signing.
- [03:40] Users must be able to install their own keys, otherwise Secure Boot is unfree. But typing keys into firmware menus is painful, so Ubuntu accepted having one small piece signed by Microsoft.
- [04:44] That piece is "shim": a tiny signed program that carries its own key list. It starts a loader it trusts and lets that loader check the kernel. Only shim needs Microsoft's signature, and it changes rarely.
- [07:34] Debate on kernels: the spec only forbids unsigned code before the firmware hands over control. Ubuntu lets unsigned kernels boot. The speaker says Secure Boot protects the firmware from the OS, and that it is not meant to stop you running your own OS (that job belongs to TPM-style trusted boot).
- [11:51] The new shim has a "machine owner key": you add a local key, then sign your own kernels and boot them with Secure Boot on.
- [19:30] Freeness worry (raised by a Debian developer): a package in the main archive holding a signature Debian cannot reproduce is fine only if the user can replace the matching public key. At that time, machines with the Microsoft key were said to let users install their own key (a Windows logo rule); ARM was said to be less clear. The plan floated was to sign now and stop if it proves a problem.
- [23:05] A tool package (named "FE tool", UNCERTAIN, likely efitools) can make a personal key set and a lock-down program, so you can drop Microsoft keys and use only your own. Idea: automate this and sign new kernels with a hook.
- [02:11] The GRUB hardening patches (written with Fedora) are already in Debian but switched off by a build-rules option that is easy to turn on.
- [18:15] Signed objects are built in two stages: one source package does the normal unsigned build, and a second package fetches the signature and installs it. Ubuntu's GRUB package produces two signed images, one for normal disks and one for removable media (30:50).
- [28:21] Open items: module signing for out-of-tree modules, keeping the signing master key offline, and installer and live image changes. The shim signing key must be 2048-bit RSA.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep our own-keys model, and also ship the Debian-signed shim path as a fallback for users who skip enrolment (our note) | Adapt | Secure Boot with owner keys, YubiKey ceremony | Talk shows why shim plus a machine owner key is the easy path for non-experts |
| Keep the signing master key offline and sign operational keys from it | Take | YubiKey key ceremony, update signing | Matches the offline master key advice given here |
| Plan module signing for out-of-tree modules (our note: relevant for NVIDIA, Jetson, real-time kernel variants) | Watch | Kernel and hardware support | Talk flags this as unsolved; Debian now has signed kernels and DKMS tooling (our note) |
| Use efitools and sbsigntool to generate and enrol keys | Take | Key ceremony, installer | Named in the talk as the building blocks |

## Debian packages, tools and commands named
- shim, GRUB (grub-installer), debian-installer (d-i, udeb)
- sbsigntool (sbsign, detach and reattach signatures)
- efitools (spelled "FE tool"; makes keys and a lockdown EFI binary) (UNCERTAIN)
- Machine owner key (MOK)
- DAK (the Debian archive software), Launchpad (Ubuntu side)

## One line from the talk
No direct quote used.
