<!-- SPDX-License-Identifier: Apache-2.0 -->
# It's not LAMP: Web app packaging in Sandstorm

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=czFxDCVaU-0 |
| Event and speaker | DebConf16 (from the archive link in the header). Speaker name not stated in the talk; he says he works on the Sandstorm team and is a Debian developer |
| Length | 47 min |
| Area | cont |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — a clear model of one-click app install with tight sandboxing and access checks in front of every app; good background for our Market and gateway |

## The answer first
Sandstorm is a self-hosted platform where each document or app instance runs in its own locked-down sandbox, and the platform checks access before any request reaches the app. For OneMind it is a design reference for Market apps and for "AI never acts without approval", not something to install. (Our note: Debian's kernel already has the sandbox pieces; we would need to wire them.)

## What the talk says
- [00:24] Goal: a private, self-hosted alternative to web services, as easy as a shared online document editor, for people who never open a terminal.
- [05:28] Every document, mailbox or chat is a "grain": a fresh process of the app, with its code mounted read-only, a private writable data folder and a temporary folder wiped on exit.
- [06:55] All web traffic goes through the platform first. It checks permissions and passes the user name and rights to the app as headers. Sharing links can be made and revoked outside the app [10:59].
- [12:06] An app package (.spk) is signed by an app key that doubles as its identity. Lose the key and you cannot publish updates. Debian signs at the archive level instead.
- [14:35] Packaging uses a Vagrant-based tool: pick a platform stack, run the app in a VM, and the tool records which files it touches (via a FUSE overlay) to keep packages small. The catch: files never used during the test run are missing later. A saved file list and an "always include" setting reduce this.
- [25:20] Sandbox layers: file-system, process, host-name and IPC namespaces; no /dev or /proc; only a loopback network; a single unprivileged user; no-new-privileges; a seccomp syscall filter. The only way in or out is one Unix socket using Cap'n Proto.
- [30:04] Idle grains are stopped after 15 minutes, like Android reclaiming memory, and wake again on the next visit. Sandstorm is single-server only.
- [31:15] Attackers only reach apps they already have access to. A study found over 95% of documented web-app bugs were mitigated, and he believes at least 75% of kernel CVEs from the past year and a half were blocked (no setuid, no unprivileged user namespaces, blocked syscalls).
- [20:16] Updates: app authors upload to a central app index; each server checks it daily and shows an update button. An update stops the grain and restarts it on new code with the same data folder.
- [22:41] Every app package is a Debian-derived mini distro (Etherpad is about 18 MB compressed), unless the author bundled from another distro. Their packaging tools target Debian Jessie stable (46:54).
- [46:06] Open problem: no tracking of Debian security fixes inside bundles (not a focus for the team for a year or two, since the sandbox is meant to make that less critical). His idea is to compare file hashes with files superseded by Debian security updates. A questioner noted that tracing files in a VM does not give a reproducible build.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Mediate every request to an app through a gateway that checks rights | Adapt | Capability gateway, Market | Same idea as our human-approval gateway; headers carrying rights are a simple pattern |
| Apply the same hardening list to Market apps (read-only code, private data dir, seccomp, no-new-privileges) | Adapt | k3s pod security | (our note) k3s supports seccomp, read-only root and runAsNonRoot settings |
| Scan bundled apps for old Debian files by hash | Watch | CVE gate (Trivy), SBOM | He names the same gap we cover with Trivy and SBOMs |
| Adopt Sandstorm itself | Not for us | n/a | (our note) Single-server design, and the talk's own Q&A noted that bundled-file tracing is not reproducible |

## Debian packages, tools and commands named
vagrant (and vagrant-spk), capnproto (Cap'n Proto), etherpad, fuse, namespaces, seccomp-bpf, no-new-privs, debian-policy, mentors.debian.net, fpm (packaging tool he contrasts with Debian tools), xdg-app and snappy (mentioned as other app formats)

## One line from the talk
"Sandstorm is a more private Google Docs."
