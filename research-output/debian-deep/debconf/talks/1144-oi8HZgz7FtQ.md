<!-- SPDX-License-Identifier: Apache-2.0 -->
# Virtualisation and Containerisation BoF

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=oi8HZgz7FtQ |
| Event and speaker | Not stated in the talk (the archive link in the transcript header points to DebConf16, 2016). An open discussion with many voices, no single speaker. |
| Length | 35 min |
| Area | cont |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a 2016 group chat; the questions (signed updates, sandboxing services) are still ours, but few answers are given |

## The answer first
This is an open discussion, not a presentation. It gives OneMind a list of good questions: how to ship security updates for containers, how to sign them, and how to sandbox services without Docker. Most answers are "nobody knows yet". Our design already covers more than this room did.

## What the talk says
- [02:00] Security updates for containers have no good community tooling so far. One participant argues that if Debian supports containers by default, it should have an answer ready for users, starting with good build tools that plug into automated build and release pipelines.
- [02:52] A Dockerfile cannot be read to learn what is installed in the image. One participant prefers a plain manifest (apt sources, package list, pins) so the build gives an exact package list that can be checked after a repository change. This means moving away from Docker builds.
- [05:30] Signing of container updates is weak. Docker's Notary uses the TUF idea (The Update Framework), but trusts the keys on first download only. The speaker compares that with apt, which gives much stronger guarantees. Rocket may have taken signing more seriously.
- [08:00] Running systemd inside a locked-down container is hard, because it wants many kernel capabilities (privileges), such as mounting sysfs and managing cgroups. Starting the daemon directly avoids this but makes the build custom.
- [16:00] Some argue systemd's own container tools or LXC give more security knobs than Docker. A warning from another voice: containers share the host kernel, so people wrap them in a VM, or use "clear containers" (hardware isolation).
- [18:10] The Sandstorm sandbox is praised: tiny containers with seccomp (system call filter). A claim is passed on that most recent kernel bugs would not reach apps inside it.
- [23:00] A call to ship Debian services with systemd sandboxing on by default: read-only root, private network when no network is needed. The blocker is social: many maintainers resist, and it creates bug reports.
- [30:03] Go tools (Docker, Rocket) are statically linked, so one library fix means rebuilding every program that uses it. Debian had no answer yet, and the speaker warns that without one there would be no Go packages (so no Docker or Rocket) in the next release, stretch. Haskell packages already schedule automatic rebuilds after a library update, which is named as a model.
- [27:38] Asked about other distributions: Ubuntu uses AppArmor by default and Red Hat puts effort into SELinux, many production sites run it enforcing. A participant says Debian is behind here.

## What OneMind should do with it
| Action | Verdict | Which part of our OS | Why |
|---|---|---|---|
| Sandbox our own services with systemd options (read-only paths, private network) | Take | Image build, capability gateway, Go daemon units | The talk urges services to ship with these on by default (our note: fits our read-only root; "no new privileges" is our addition) |
| Keep a package-list manifest for every image and app and re-check it after repository changes | Adapt | SBOM, CVE scan gate (Trivy), Market kits | Same idea as an SBOM with a rebuild trigger |
| Require signed updates for apps, not trust-on-first-use | Adapt | TUF metadata, kit signing | The talk says first-use trust is the weakness of Docker's signing (our note: TUF root keys avoid it; rollback is our addition) |
| Static Go binaries need a rebuild plan when a library has a CVE | Watch | Go daemon and CLI | The talk names this as an open problem for Go (our note: our own Go daemon needs a rule to rebuild on every dependency fix) |

## Debian packages, tools and commands named
- docker, notary (TUF-based signing), rocket (rkt)
- lxc, systemd-nspawn, systemd
- apt, apt pins
- seccomp, AppArmor, SELinux
- sandstorm, clear containers
- binNMU (automatic rebuilds), dh-golang

## One line from the talk
"Debian kind of is behind the world in this regard."
