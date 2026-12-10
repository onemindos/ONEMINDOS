<!-- SPDX-License-Identifier: Apache-2.0 -->
# State of Stateless - A Talk about Immutability and Reproducibility in Debian

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=BmgY6mQiZMg |
| Event and speaker | A Debian conference (the transcript's archive link points to DebConf23, 2023). Two speakers, who say they are students; the host thanks them by first names heard as "Aaron and Arun" (UNCERTAIN). |
| Length | 46 minutes |
| Area | update |
| Transcript source | local speech-to-text (errors in names and terms are possible). The first ten and a half minutes are not usable: the speech-to-text produced only filler. |
| Worth for OneMind | 2 — a beginner's tour of tools we already decided against; the audience questions are the useful part |

## The answer first

This is an introduction to "immutable" systems (an operating system whose core files cannot be changed while it runs) and a tour of the tools other projects use: OSTree, Fedora Silverblue, Nix, Guix, containers. It does not show an immutable Debian. Its advice is modest: Nix or Guix for development, containers for deployment.

For OneMind it mostly confirms our path. We already have a read-only root, A/B updates with rollback, pinned versions and containers for apps. The one thing to take: the audience asked for a signed chain from firmware to the root filesystem, and for proof that an update survives a power cut. Both are worth an explicit test on our side.

## What the talk says

- [00:00] to [10:30] No usable transcript. The opening, the definitions and the first slides are lost.
- [10:57] The usable part starts inside a list of drawbacks of the Nix-style approach: dependencies get rebuilt often, disk use grows, and a small change can mean a rebuild from the ground up. Suggested cures are sharing identical libraries between packages and keeping a local mirror of ready-built packages. (Garbled passage, UNCERTAIN.)
- [12:19] Benefits for a developer: the whole setup is one text file with exact versions. It can be shared and automated, the same setup can be copied to hundreds of servers, a scanner can read the versions and look for known vulnerabilities, and a bad change can be undone by going back to a snapshot (a saved earlier state).
- [14:00] Benefits for an ordinary user: freedom to try things without fear of breaking the system, and atomic updates (an update either fully happens or not at all), which matters where power is unreliable.
- [15:03] OSTree (the library is called libostree) is described as "Git for operating system binaries": it stores versions of a whole file tree, and each deployed version becomes an entry in the boot menu. It is used by Endless OS, Flatpak and Fedora's immutable editions.
- [16:34] A demo of the ostree command on Debian (the speaker says it installs with apt): create a repository, commit a folder, list the history, list and print files from any commit, reset a branch to an earlier commit, check that commit out over the working folder, and export a branch as a tar archive.
- [20:30] Pros: built for exactly this job, feels like Git, has most needed features built in. Cons: it is a library meant to sit under a package manager, not a tool for end users; the documentation is thin; an existing system needs deep changes before it can use it.
- [22:20] Fedora Silverblue joins RPM (Fedora's package format) with OSTree through rpm-ostree. Apps come three ways: Flatpak for graphical apps, Toolbox for command-line tools, and "package layering" for drivers and other core pieces. Upgrade and rollback are single commands.
- [23:20] Nix: a package manager where every package lives in its own folder under a store, named with a hash (a fingerprint of its inputs). Each install creates a "generation" you can switch back to. A file named shell.nix lists a project's needs so a colleague gets the same environment.
- [26:23] Guix works much the same way. The speakers say it can be installed from Debian (heard unclearly, UNCERTAIN). Its standout feature for them is a single command that packs an application as a .deb or an RPM that runs on machines without Guix.
- [28:00] chroot (running programs inside a separate folder as if it were the whole system) and debootstrap (the tool that fills such a folder with Debian) are mentioned and judged not enough by themselves: too many folders to track by hand.
- [28:38] A thought experiment: what if apt could install a package into a project folder, as Nix does, with OSTree storing the snapshots? Related existing pieces are listed: btrfs (a filesystem with built-in snapshots), Flatpak sandboxes, and containers (Docker, Podman).
- [31:01] Their own motive: building one large piece of software pulled in a long list of packages they did not want on the main system. Their recommendation: Nix or Guix with the "pure" option for development; containers on a Debian base image for deployment. They run their college server that way.
- [33:43] The speakers admit the advice is controversial: people they met at the conference said Debian users prefer packages from the official Debian archive, and Nix brings software from a third party.
- [35:21] Question: what is the way forward for immutable Debian? Answer: make the root read-only, keep /var, /tmp and /home writable, record every package change as a snapshot, and list snapshots in the boot menu. They say this breaks long-held Debian habits and would likely need a derivative. Endless OS manages it by limiting users to Flatpak.
- [37:44] Question: if two applications need different versions of one library, are both installed, and does disk use grow? Answer: yes. Identical versions are shared in the store; different versions are each installed in full.
- [39:40] Question: immutability also exists to support Secure Boot and a chain of trust, including a signed initramfs (the small system that starts before the real one). Did they look at that? Answer: not really; checksums and the TPM (the security chip) are mentioned in passing.
- [41:13] Question: why not overlayfs (a filesystem that stacks a writable layer on a read-only one)? The questioner's own Debian-based system does that with one central tool and finds it simpler than OSTree. Answer: building it yourself ends up reinventing OSTree.
- [43:38] Question from chat: image-based systems with signed dm-verity (the kernel checks every block of the root against a signed fingerprint) cannot be subverted even by root. Does OSTree offer that? Answer: no, not by itself; checking is left to the package manager above it.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Stay with whole-image A/B updates (RAUC). Do not add OSTree. | Not for us | Updates | The talk's own list of OSTree drawbacks (deep changes, thin docs, needs a package-manager bridge) is what we avoid. We already do image-based updates with rollback. |
| Keep the writable set small and written down: only the data areas, never the root. | Take (we already do this) | Read-only root, data partition | It is the first step the speakers name for an immutable Debian. |
| Add (or confirm) a QEMU battery case that cuts power in the middle of an update and checks the box still boots the old slot. | Adapt | Testing (QEMU batteries), RAUC | Surviving a power cut is the talk's main promise to ordinary users. Our field boxes face exactly that. (our note: verify whether T4/T5 already cover it.) |
| Keep the chain signed end to end: Secure Boot, signed kernel and initramfs, verity-checked root and add-ons. | Take (we already do parts of this) | Secure Boot, kits (system extensions) | Two separate audience questions asked for it. The repo already restricts system extensions to signed ones and documents verity; the speakers answered that OSTree alone does not do this (see the caveat under open questions). |
| Keep the pinned version list as the input to the CVE scan. | Take (we already do this) | Versions lock, Trivy gate, SBOM | The talk names this as a core benefit of a declared system. |
| Nix or Guix for development environments. | Not for us | Developer tooling | (our note) House rule: Debian native first. The speakers themselves say Nix sits badly with Debian's habit of trusting its own archive. Our apps already ship as containers on k3s, which is the talk's deployment advice. |
| Watch overlay-based "add packages on top of a read-only root" designs. | Watch | Kits and offline packs | It is the same idea as system extensions; one questioner runs it in production. |

## Debian packages, tools and commands named

- ostree (libostree) — versioned storage and deployment of whole file trees — the talk says it is installable from Debian with apt.
- rpm-ostree — joins RPM packages with OSTree — Fedora tool; not said to be in Debian.
- Flatpak — sandboxed desktop apps, built on OSTree — not said whether in Debian.
- Toolbox — command-line containers on Fedora Silverblue — Fedora tool.
- Nix (nix-env, nix-shell, shell.nix) — package manager with a hashed store and generations — the talk does not say it is in Debian.
- Guix (guix shell, guix pack) — similar manager; can output a .deb or RPM — the talk says it is available in Debian (heard unclearly, UNCERTAIN).
- chroot, debootstrap — basic tools to make a separate Debian tree — standard Debian tools.
- apt — Debian's package installer — used throughout as the comparison.
- btrfs — filesystem with snapshots and subvolumes — named as an existing building block.
- overlayfs — stacked filesystem — raised by a questioner.
- Docker, Podman — container tools — recommended for deployment.
- Endless OS, Fedora Silverblue and Kinoite — existing immutable systems named as examples.
- dm-verity, TPM, discoverable disk images — raised in questions only.

## Open questions and things to verify

- The first ten and a half minutes are missing. Any definitions or claims made there are not covered here.
- (our note) The answer that OSTree has no built-in verification is incomplete: OSTree can sign commits, and newer work links it with file-level integrity checks. Verify before repeating the speakers' claim.
- (our note) The talk calls Guix a "new version" of Nix. It is a separate project built on similar ideas.
- Names heard unclearly: the two speakers, the questioner's overlay-based distribution, the chat questioner, and the software the speaker was compiling. All UNCERTAIN.
- The talk is from 2023; the state of immutable Debian work has moved since.

## One line from the talk

"So at this stage, you're just reinventing the wheel."
