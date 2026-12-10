<!-- SPDX-License-Identifier: Apache-2.0 -->
# Debian meets OSTree and Flatpak, a case study: Endless OS

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=XNDlCADG4ws |
| Event and speaker | DebConf17 (from the archive link in the transcript header; the speaker says it is his first DebConf and mentions 2017). Speaker: Cosimo Cecchi (heard as "Aschenki"), long-time GNOME contributor, GNOME board member, head of the engineering team at Endless. |
| Length | 55 minutes |
| Area | update |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 4 — the closest product to ours in this series: a Debian-based, image-style, offline-first OS for non-technical owners; it confirms our design and adds concrete lessons |

## The answer first

Endless OS is a Debian-based system for people with little or no internet. The whole OS ships as one tested, unchangeable unit that updates atomically (all or nothing); apps are separate. That is the same shape as OneMind, with a different engine (OSTree where we use RAUC A/B).

We should not switch engines. The most useful things to take are the surrounding practices: a three-step release path (internal, public beta, production), updates that refresh from a USB stick or a nearby machine, a plan for `/etc` and `/var` across updates, and fixed numeric IDs for system users and groups so two builds of the same image match.

## What the talk says

- [01:32] Three aims: explain Endless OS, show how a Debian file tree is delivered with OSTree, and propose that Debian itself offer an OSTree version of a desktop.
- [02:14] The company targets first-time computer buyers in places where internet is scarce or costly. He contrasts a typical phone data plan in emerging countries (about 300 MB) with what a desktop computer typically uses (about 60 GB).
- [04:09] The product answer: preload a lot of content and apps on the device, and refresh it whenever any source appears: internet, a USB key, or other computers on the local network that already hold the data.
- [05:26] The interface is built for people who know phones, not PCs: apps front and centre, an app store for installing and removing, a very short first-time setup. Their real rival is Android, not Windows. It ships preloaded on some Asus and Acer laptops in South-East Asia.
- [07:03] Under the hood: GNOME 3.22 with a custom shell, Debian jessie as the base (moving to stretch), their own packages on top built with Open Build Service, a kernel taken from Ubuntu for wider hardware support, x86-64 and ARMv7 builds. A major release every six months, a minor one every month.
- [10:21] The big difference from a normal distribution: the user never sees packages. apt refuses to install. The OS is one deliverable, as on a phone, and apps are managed apart from it (OS by OSTree, apps by Flatpak), so each can update on its own schedule.
- [12:16] Why: every mix of installed packages cannot be tested by a small team; everyone should get exactly the bits that were tested; package upgrades can break and need a terminal to fix; a power cut in the middle of a package install leaves an unknown state; and users can break their own system with one wrong command.
- [15:38] OSTree explained as a Git-like store for binary files. A whole file tree is committed to a repository with branches; clients download it and switch atomically, so the machine is always fully on the old version or fully on the new one, and can roll back. It needs only a plain HTTPS server, commits can be GPG-signed and checked on the client, identical files are stored once, keeping several versions is cheap, binary "delta" downloads between versions are built in, and it works with GRUB and U-Boot.
- [19:53] Flatpak in one breath: each app is a self-contained bundle, installed and removed on its own, confined using kernel namespaces and cgroups (ways to wall a program off from the rest of the system).
- [20:58] They still build the OS from Debian packages, because packages, their maintainers and their tooling are the best way to build a system. Their tool, deb-ostree-builder (heard as "DevOps Rebuilder"), runs in stages: check whether anything changed; debootstrap a tree and install one meta-package that lists everything wanted; commit the tree to OSTree and sign it; publish; run an error hook that can alert CI. Each stage has hooks, and settings vary per product, branch, architecture and platform. He warns the public copy is untested in this exact form. His stated requirements for the tool [22:10]: it runs without hand-typed commands, gives the same result when run twice (within the limits of packages that are not fully reproducible), works with existing packages, and allows changes outside the package system.
- [27:05] Every extra tree variant costs testing effort, so they keep few. One special variant carries a newer kernel for very new hardware; users opt in.
- [28:19] Release flow: Jenkins runs the builder on a timer (for example nightly) with packages from OBS. Builds go to an internal staging server for QA, then roughly every two weeks to a public beta, then to production at release time. Clients update automatically, but not over metered or mobile connections, and ask for a reboot at the user's convenience. He says the update itself has never failed in the field so far.
- [30:37] Developers still need packages, so there are escape hatches: a script that converts a machine back to a normal apt system, and an OSTree "unlock" command that puts a temporary writable overlay on the system until reboot. He is uneasy about both. Building Flatpaks from .deb packages was tried and went badly.
- [32:38] Lessons: software can only be truly tested as a whole; needing a terminal loses these users; phones set the quality bar; separating OS and app delivery was hugely valuable; quick, predictable releases matter with hardware makers; hardware work always brings surprises.
- [35:06] The proposal: Debian could publish a reference OSTree desktop built from a meta-package, and build a package-layering tool like Fedora's rpm-ostree so users can still add packages on top while keeping atomic updates. Reproducible builds would let different desktop trees share stored files.
- [43:15] Q&A, the price of Flatpak: it lets an app reach every distribution without each one packaging it, but it takes away things a distribution does well: making sure security updates arrive, controlling which binaries and library versions ship, and avoiding duplicate libraries. He calls it a trade-off.
- [45:46] Q&A, install: the Linux installer simply overwrites the chosen disk with the image. The Windows installer puts the whole OS in one file on the Windows partition and maps it at boot, so it can be removed like an app.
- [49:16] Q&A, state: `/var` is kept as-is across updates (Flatpak apps live there). `/etc` gets a three-way merge of old default, new default and the user's version. For rare cases they run systemd units after an update but before normal boot to fix up data. A group once got different numeric IDs in two builds; they now keep a fixed list of IDs and would prefer generating users at boot with systemd's mechanism.
- [51:23] Q&A, the direction for `/etc`: an audience member says the Project Atomic people are working towards an almost empty `/etc`, with program defaults read from under `/usr` and `/etc` holding only what the owner changed. The speaker agrees and says `/etc` handling in OSTree may still need improvement.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Stay on RAUC A/B; do not move to OSTree | Not for us (engine) | Update system | Both give "fully old or fully new". RAUC's signed whole-partition images fit our Secure Boot, verified read-only root and TUF metadata; OSTree's file-level model would reopen settled decisions. (our note) |
| Run three explicit release steps: lab/staging, a beta ring, then production, with promotion only after QA | Adapt | Update channels, lab ring and live ring | Their staging, demo, production flow is a proven shape for one small QA team. We have lab then live; a named beta step for the founder's own devices before any wider release is the missing middle. (our note) |
| Make "refresh from USB or from another box on the LAN" a first-class update path | Take | Updates, offline packs, kits, mesh | Their whole product rests on this. It matches our offline-first goal: a signed bundle should install the same from a stick, a hub on the LAN, or the internet. RAUC bundles and TUF metadata are files, so this is wiring, not invention. (our note) |
| Never auto-download large updates on metered or mobile links; ask for the reboot, do not force it | Take | Update policy in `onemindd` | Simple owner-respecting rule from field experience. NetworkManager exposes a "metered" flag we can read (our note). |
| Declare all system users and groups with fixed numeric IDs | Take (we already do this) | Image build (`sysusers.d` files) | Their bug: the same group got different IDs in two builds. Our `sysusers.d` file already pins numeric IDs; keep that as a rule for every new entry and for users created by Debian packages, since files on the data partition outlive the image. (our note) |
| Write down the `/etc` and `/var` contract: defaults live under `/usr`, `/etc` holds only owner changes, and a pre-boot migration unit handles data changes after an update | Take | Read-only root, persistent data, RAUC health gate | The Q&A is a checklist of what breaks stateful updates. A migration step that runs before services start, and is covered by the rollback gate, is the piece to confirm we have. (our note) |
| Keep image variants few; offer one opt-in "newer kernel" variant for very new hardware | Adapt | Board builds, kernel variants | Each variant multiplies testing. Their opt-in hardware-enablement tree is a tidy model next to our real-time kernel variant. (our note) |
| Provide a developer-only writable overlay mode that resets on reboot | Watch | Developer tooling, lab ring | Useful for debugging on a read-only root; systemd-sysext or an overlay can do it on Debian 13 (our note). Must never be reachable on a locked production box. |
| Build the root tree from one meta-package that lists the whole image | Adapt | Image build | A single dependency list is easy to review and diff. Our build already works from pinned package lists; a meta-package is an alternative form, not a need. (our note) |

## Debian packages, tools and commands named

- OSTree / libostree (heard as "OS3") — Git-like store and atomic deployment of whole OS file trees; an audience member says there is an ostree package in Debian and welcomes documentation patches.
- `ostree admin unlock` — temporary writable overlay on a deployed tree.
- Flatpak (heard as "flatback", "flakback") — sandboxed app bundles; a talk on Flatpak in Debian followed this one.
- deb-ostree-builder (heard as "DevOps Rebuilder", "dev OS3 builder") — Endless's tool that turns Debian packages into a signed OSTree commit; not stated to be in Debian. UNCERTAIN exact name.
- debootstrap (heard as "dboostrap") — creates a base Debian file tree; in Debian.
- Open Build Service (OBS) — builds their own packages.
- Jenkins — runs the nightly builds.
- eos-updater — Endless's client that fetches and applies OSTree updates; eos-convert-system — turns a machine back into a normal apt system; eos-boot-helper — units that run after an update, before normal boot. Endless tools, not stated to be in Debian.
- rpm-ostree and Fedora Atomic / Project Atomic — Fedora's package layering on OSTree; not Debian.
- GPG — signs each OSTree commit.
- GRUB, U-Boot — boot loaders OSTree integrates with.
- systemd; its user-generation mechanism (heard as "user generator", most likely systemd-sysusers, UNCERTAIN).
- GNOME 3.22, GNOME Software (app centre), Snappy and AppImage (named for comparison).
- apt, dpkg — present on the system for queries only; installing is blocked.

## Open questions and things to verify

- This is the 2017 state (jessie base, GNOME 3.22). Endless OS has moved on; check current facts before quoting.
- How updates from USB or LAN peers are verified and discovered is not explained in the talk; that detail is what we would need to copy the idea safely.
- The data-plan figures (300 MB, 60 GB) come from a slide with no source given.
- "It never failed so far" is the speaker's own claim, with no numbers.
- Did Debian ever ship a reference OSTree desktop or a ".deb layering" tool? The talk only proposes it. Nothing like rpm-ostree is standard in Debian 13 as far as we know (our note, to verify).
- Disk encryption, Secure Boot and signed boot chains are not discussed; the talk does not help with those parts of our design.
- The audience member's derivative was heard as "TangleDebian" (UNCERTAIN). The hardware chip was heard as "Amlogic S805" (UNCERTAIN).

## One line from the talk

"Software can only really be tested as a whole."
