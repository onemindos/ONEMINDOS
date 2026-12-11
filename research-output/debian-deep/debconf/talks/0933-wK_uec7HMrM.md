<!-- SPDX-License-Identifier: Apache-2.0 -->
# Debian sandboxes for users and developers

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=wK_uec7HMrM |
| Event and speaker | A BoF (open discussion), hosted by Nico, a Debian contributor on the AppArmor team, with members of the apt team and others joining in. The host mentions the DebConf18 IRC channel. |
| Length | 48 |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — lowered from 3: an undecided 2018 discussion, and our k3s plus Trivy plan already covers its main gap; it does name the right building blocks (namespaces, bubblewrap, portals, overlay on tmpfs) and the real gap: knowing when sandboxed images need security updates |

## The answer first
This is a group discussion about running untrusted code (apps, build scripts, pip installs, third-party .deb files) without giving it your whole system. Nothing was decided, but the group agreed on the problems: sandboxes are slow to set up, desktop apps need careful access to sound, screen and files, and nobody tracks security updates inside container images. For OneMind, the one thing to take is the last point: every image or sandbox we ship (Market apps, build containers) needs an automatic "this has pending security fixes" check, and desktop apps in kiosk mode should get files and camera only through portals.

## What the talk says
- [00:18] The host wants a better experience for sandboxing (isolating a program so it cannot touch the rest of the system) for both users and developers. He dislikes running random internet code with all his permissions.

- [01:40] Round of introductions: an apt team member wants to install untrusted .deb files safely; one person wants to turn the Debian archive into Flatpaks (an app format that runs apps isolated); others want isolated build environments, or use Docker and Kubernetes; one (from Collabora, working with Valve) works on runtime shared-library isolation; one is on the kernel team.

- [05:49] schroot (a tool that gives you a separate Debian root folder) is the closest Debian has to on-demand sandboxes, but it is a weak security boundary. Modern kernels offer better: namespaces (separate views of processes, files, network), seccomp filtering (limits which system calls a program may use) and security modules like AppArmor (the host is on that team).

- [07:13] sbuild is slow because it updates apt and installs packages each time, taking most of a minute. The apt team member said skipping maintainer scripts breaks desktop apps (for example gsettings databases need updating); suggested running with eatmydata (skips disk syncs) and one sync at the end.

- [08:55] Using tmpfs (a RAM disk) as the writable top layer of an overlay filesystem over a shared base image makes setup much faster, at the cost of RAM.

- [10:19] Real use: long-lived chroots for risky libc patches (kept because they are slow to recreate); one company tags a chroot per release so builds and developers use the exact same package set. Getting in and out is slow because compressed images must be unpacked; a participant thought lz4 compression would be faster than gzip but was not sure.

- [14:26] Pain point: desktop work needs graphics and sound devices mounted in, but mounting everything lets a package install touch real services; a missing mount once made PulseAudio lock up during a demo.

- [16:27] The host's main complaint: no tooling tells you that a chroot, Flatpak, Snap or Docker image has pending security updates, which is dangerous in production. Someone noted the Snap store emails publishers about outdated bundled packages, but not for code built from git.

- [18:36] Faster setup ideas: pbuilder with cowbuilder uses hard-linked copies of a base root (an older trick; overlayfs is better); stacked pre-built layers (base, desktop, build tools) stored in OSTree (a git-like store for system files); caching environments that were built before.

- [22:25] Another idea: install normal .deb packages on the host, then run apps in a container that bind-mounts the host's /usr, tightened with AppArmor or SELinux, so apps keep Debian security support. bubblewrap (the sandbox tool Flatpak uses) can do this from the command line; it worked for command-line apps.

- [24:27] Portals explained: instead of giving a sandboxed app your whole home folder, a helper outside the sandbox shows the file dialog and hands back only the chosen open file. Similar portals ask the user before webcam or microphone access.

- [28:01] Proposal to build Flatpak runtimes from Debian packages using OSTree (deduplicates files by SHA-256 hash), for sandboxing plus easy backports and keeping old removed packages. Worry: scaling to thousands of apps; the host said he had heard second-hand that Endless OS, which he believed Debian-derived, uses OSTree at scale.

- [34:08] Someone asked whether apt can install into another root like dpkg --root; the apt team member thought it was not directly supported but could be worked around with apt's root directory option and passing the root option to dpkg, and was unsure how to configure it.

- [33:00] An attendee warned that container runtimes slowly become distributions, multiplying security work across many runtime versions.

- [39:27] Language package managers: pip install runs setup scripts from the internet. Idea: build in one sandbox with no home access, run with different, tighter rules. The host recalled a recent npm attack where a stolen account pushed a linter that stole upload credentials, and said it could happen to Debian tools like lintian too.

- [44:41] Third-party .deb files often have reckless maintainer scripts (one deleted cache in the home folder and killed processes by name). One participant (probably the apt member; UNCERTAIN) described a vision of declarative maintainer scripts (describe what to do, no free shell code) plus app sandboxing, giving .deb packages the safety of Snaps and Flatpaks. A summary was promised to the DebConf discussion list.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Add a check that flags pending security fixes inside every Market app image and build container, not just the base OS | Take | Market, CVE gate (Trivy) | The talk's main unsolved gap; Trivy can scan images, so run it on a schedule, not only at build time (our note) |
| Run Market apps with namespaces, seccomp and an AppArmor profile (k3s pods: seccomp RuntimeDefault, AppArmor) (our note) | Adapt | k3s, Market | The talk names these kernel features as the real boundary, unlike plain chroot |
| Give desktop and kiosk apps files, camera and mic only through xdg-desktop-portal | Adapt | Wayland desktop, kiosk | Portals give access per item with a user prompt (talk); that fits our "human approves" rule (our note) |
| Use systemd sandboxing settings (ProtectSystem, PrivateTmp, SystemCallFilter) on our own services (our note) | Take | Go daemon, capability gateway, NATS | Debian-native way to get the same namespace and seccomp protections |
| Build our Python and Go dependencies in a sandbox with no secrets or home access | Take | CI, capability gateway build | The npm credential-theft story applies directly to pip installs in our CI |
| Never install third-party .deb files with unreviewed maintainer scripts into the image; review or repack them | Take | Image build, kits | Maintainer scripts run as root with no limits |
| Use overlayfs over a tmpfs layer for fast throwaway build and test roots | Watch | CI runners, QEMU battery | Fast setup trick discussed; may speed self-hosted runners |

## Debian packages, tools and commands named
- schroot — separate Debian root folders on demand — Debian tool
- sbuild — clean package builder using schroot — Debian tool
- pbuilder, cowbuilder — older package builders using hard-link copies — Debian tools
- eatmydata — skips disk syncs to speed installs — Debian tool
- overlayfs, tmpfs — layered filesystem and RAM disk — kernel features
- AppArmor, SELinux, seccomp, namespaces — kernel security features; the host says no security module is on by default (in 2018)
- bubblewrap — the sandbox tool behind Flatpak
- Flatpak, Snap, Docker, Kubernetes — container and app formats discussed
- OSTree — git-like content store for system trees
- xdg portals (heard only as "portals") — helpers that grant access per file or device
- gsettings — desktop settings database needing maintainer scripts
- dpkg --root, apt RootDir — install into another root (apt support unclear at the time)
- PulseAudio, Evince, LibreOffice, Firefox — example desktop apps
- lintian — Debian package checker, used as an attack example
- pip, npm, cargo — language package managers

## Open questions and things to verify
- The talk is from 2018. Debian now enables AppArmor by default (since buster); the "none on by default" remark is outdated. (our note)
- Did the promised summary reach the DebConf discussion list, and did declarative maintainer scripts progress? (verify)
- Whether apt now supports installing into a different root cleanly; at the time it was unclear. (our note: mmdebstrap solves this for us)
- The claim that Endless OS is Debian-derived and scales with OSTree came second-hand from an attendee. UNCERTAIN.
- "lc4" in captions read as lz4; "Evians" as Evince; "AppHomo" as AppArmor.
- Which tool scans k3s workloads continuously for pending fixes on a field box with no internet. (our note)

## One line from the talk
"basically create declarative maintainer scripts would be the first step"
