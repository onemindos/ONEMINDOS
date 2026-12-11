<!-- SPDX-License-Identifier: Apache-2.0 -->
# Intro to SecureDrop, a sort-of Linux distro

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=ReCkDEvGQBs |
| Event and speaker | DebConf23 (from the archive file name). Kunal Mehta (online name heard as "Lego KTM", probably legoktm), Debian Developer, working at the Freedom of the Press Foundation (FPF) |
| Length | 38 min |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 4 — a small team running its own "sort-of distro" on Debian-family systems; their repository, signing, reproducibility and kernel lessons map directly onto ours |

## The answer first
SecureDrop is a whistleblower submission system that takes over whole machines, ships its own packages, its own apt repositories and once its own kernel, on top of Ubuntu, Tails and Qubes.
Its lessons for OneMind are practical: build packages the standard Debian way to get reproducibility almost for free, sign the production repository with an offline key and keep a separate test repository, check every new package with diffoscope/debdiff, and avoid carrying a custom kernel.
The single most useful thing: copy their three-repository pattern (test, staging, production with an offline key) for our own .deb packages and kits, and add a "diff against the last build" step in CI.

## What the talk says
- [00:26] The speaker has been a Debian Developer since 2018 (maintainer since 2017), maintains MediaWiki and Kiwix (offline Wikipedia reader; heard as "Qix") in Debian, and works at FPF, which also adopted the Dangerzone document-sanitising tool.
- [01:16] SecureDrop is free software (AGPL licence), reached only through Tor (an anonymity network), and is based on Debian via Ubuntu and Tails (a Debian-based live USB system that leaves no trace and routes everything through Tor). It began with Aaron Swartz's DeadDrop in 2011 and FPF has run it since 2013.
- [03:38] Architecture: an application server with two Python web apps (a public source interface only reachable as a Tor onion service, and a private journalist interface) and a monitoring server running OSSEC (intrusion detection that emails admins about logins, package updates and so on). Both ran Ubuntu 20.04 "Focal"; the speaker says he would have chosen differently.
- [05:22] Journalists download encrypted submissions on a Tails workstation, carry them on an encrypted USB drive to an air-gapped Tails machine holding the decryption key, and decrypt there, so malware in a submission cannot leak the key.
- [06:56] Hardware is two small Intel NUC computers behind a hardware firewall, physically inside the newsroom. FPF has no access. This gives legal protection: no cloud provider can be quietly served a secret court order. It only works where police respect newsrooms, and remote newsrooms make it harder.
- [09:05] Data is encrypted in transit (Tor) and at rest (GPG right on arrival), but not end-to-end. Metadata is minimised, there is no analytics and almost no logging. The stack is deliberately boring: Flask, SQLAlchemy, SQLite, Redis, Apache; GPG is being replaced by Sequoia PGP (a Rust OpenPGP library).
- [10:53] Install is a full machine takeover with an Ansible playbook (repositories, system settings, custom kernel, packages), started from Tails after cloning from git and manually checking the GPG signature. Landing-page rules help sources not leave traces (no subdomain lookups, no analytics, onion address not clickable); short onion names are a signed rule list Tor Browser downloads.
- [15:04] Packaging: the main package ships a Python virtual environment inside the .deb instead of depending on Debian's Python packages. Virtual environments hard-code their path; dh-virtualenv solved that but was buggy (the speaker fixed two release-critical bugs in it) and, as heard, missed the last two Debian releases (UNCERTAIN wording), so they replaced it with a one-line sed command.
- [16:15] The package is about 99% reproducible (byte-identical when rebuilt). The gap: Python wheels with compiled C code record pip's random temporary build directory. Their fix: build wheels themselves with a fixed SOURCE_DATE_EPOCH, a fixed umask and a fixed build path, store the wheels in git LFS, and check them in CI with reprotest. This was mostly done but not yet in use at the time of the talk. Using Debian's Python packages would avoid this, at other costs.
- [19:23] They used to build packages by calling a low-level Debian tool directly from an Ansible script (heard as "dpackage dev"; probably dpkg-deb, UNCERTAIN); switching to the standard dpkg-buildpackage fixed nearly all reproducibility issues at once. debhelper feels too magical to some colleagues (the speaker disagrees). Supporting both Focal and unstable is getting harder (debhelper compat levels, systemd unit installation). debdiff and diffoscope replaced a hand-written "are all expected files in the package" test.
- [21:21] Repositories: a test repository with nightly builds and release candidates signed by a key on a cloud VM; a production repository signed by an offline key; and a QA staging copy of production checked before publishing. They use reprepro and commit its output and the .debs to git LFS, so publishing is a git pull and metadata changes are reviewable as diffs. reprepro also mirrors Tor's own packages.
- [22:46] They ship a custom kernel with the grsecurity hardening patches. It is a maintenance burden and not reproducible; the long-term plan is to move to distribution kernels once mainline hardening is enough. They asked for help making kernel builds reproducible.
- [23:36] "Sort-of distro": they have a kernel, apps and packages, but no ISO installer and no formal upstream tracking. Staying close to upstream helps admins find answers with ordinary web searches.
- [25:08] Next: the SecureDrop Workstation on Qubes OS (security by isolation, each app in its own Xen virtual machine): an offline VM replaces the physical air gap, decryption is automatic, and updates arrive without waiting for Tails releases. Client VMs run Debian (bullseye, moving to bookworm); dom0 runs Fedora, and RPMs build fine on Debian. A late move from buster to bullseye caught them out by package removals, so they added the next release to CI before its freeze and found an RC bug.
- [28:46] Debian is pleasant to work on: no fighting with Ubuntu Pro, and Debian's security support covers the whole archive, not just the main component.
- [30:39] Q&A: keys are not in a TPM yet because everything lives on the Tails USB stick; GPG once took the service down for days rebuilding its trust database past a 60-second timeout, a reason to use Sequoia as a library; a Debian Pure Blend (a meta-package installing everything) is the speaker's long-term dream but hard for a full-machine appliance.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Three apt repositories for our own .debs and kits: test (online key), staging (QA), production (offline key) | Adapt | Our .deb repository, Market kits, YubiKey key ceremony | Same trust split as our signed updates; keeps the production key off any server. |
| Build every .deb with dpkg-buildpackage and debhelper, not ad-hoc scripts | Take | Our own .deb packages | Their single biggest reproducibility win; matches "Debian native first". |
| Run diffoscope (and debdiff) against the previous build in CI | Take | CI, SBOM gate | Reviewers see exactly what changed in a package or image. Pair with reprotest for a rebuild check. |
| Commit repository metadata so changes are reviewable | Adapt | Repo publishing (reprepro or similar) | Makes repo signing changes auditable; fits a public repo. |
| Prefer Debian's Python packages over a bundled virtualenv where they exist; if we bundle, pin build path and SOURCE_DATE_EPOCH | Adapt | Capability gateway packaging | Bundled wheels broke their reproducibility (talk); (our note) they also bypass Debian's security updates. |
| Stay on Debian's kernel (and the vendor kernel only where a board needs it) | Take (we already do this) | Kernel, boards | Their custom grsecurity kernel became a burden they want to drop; our images pin Debian and vendor kernel packages (our note). |
| Add the next Debian release to CI before it freezes | Take | CI | Caught them an RC bug and avoided surprise package removals. |
| Prefer libraries over shelling out to GPG (Sequoia, sqv) for signature checks | Watch | Update and kit verification | GPG's trust-database rebuild caused a multi-day outage; (our note) trixie's apt uses sqv for verification. |

## Debian packages, tools and commands named
- tor, Tor Browser — anonymity network and browser; Tor packages mirrored from the Tor project's repository.
- Tails — Debian-based live system. Debian derivative.
- Qubes OS, Xen — isolation-focused OS and hypervisor. Not Debian.
- OSSEC — host intrusion detection. Not stated.
- Flask, SQLAlchemy, SQLite, Redis, Apache — application stack. Not stated whether from Debian.
- gnupg (GPG), Sequoia PGP — OpenPGP tools; Sequoia replacing GPG. Not stated.
- dh-virtualenv — packs a Python virtualenv into a .deb; the speaker says it missed recent Debian releases.
- dpkg-deb (UNCERTAIN, see above), dpkg-buildpackage, debhelper — Debian package build tools. In Debian.
- reprotest — checks a build is reproducible. In Debian context.
- debdiff (devscripts), diffoscope — compare package contents. Praised by the speaker.
- reprepro — apt repository manager; used for their repos and Tor mirror.
- git LFS — stores large files in git.
- Ansible — installs SecureDrop.
- grsecurity — kernel hardening patch set in their custom kernel.
- rpm — packaged in Debian; builds RPMs on Debian.
- Dangerzone, Kiwix, MediaWiki, OnionShare — other projects mentioned.
- Debian Pure Blend — meta-package approach raised in Q&A.

## Open questions and things to verify
- The talk is from 2023: SecureDrop may since have moved servers off Focal, finished the Sequoia switch and launched the workstation; check current state.
- Which repository tool should we use for our own .debs (reprepro, aptly, or a static signed repo)? The talk only shows reprepro (our note).
- Does dh-virtualenv exist in Debian 13? The speaker said it missed releases; verify before considering it.
- The exact sed command for relocating a virtualenv was not shown in speech.
- How they keep the offline key ceremony practical for frequent releases was not explained.
- TPM storage of keys was raised but not explored; relevant to our TPM-unlocked LUKS design.

## One line from the talk
"We enjoy standing on the shoulders of giants."
