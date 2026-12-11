<!-- SPDX-License-Identifier: Apache-2.0 -->
# Upstream Guide BoF

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=fcyqWI1IS34 |
| Event and speaker | Not stated in the talk (the archive name points to DebConf14). A group discussion (a "BoF", a free-form working session) led by an unnamed host |
| Length | 59 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a working discussion on how to write Debian's advice for software authors; mildly useful for packaging our own code, thin on concrete rules |

## The answer first
Debian keeps a guide that tells software authors ("upstreams") how to make their code easy to package. This session reviews that guide: how to word it kindly, what is missing, and why fast-moving language communities avoid Debian. For OneMind we are the upstream of our own gateway, daemon and CLI, so the guide's habits (plain declarative packaging, no bundled libraries, clean builds, a stated support policy) apply to us directly.

## What the talk says
- [00:48] Upstreams should not be creative with packaging. Use the language's standard declarative packaging, which acts as a contract, and accept patches from distributions.
- [02:15] Tone matters: frame the advice as a service (Debian tests your build on many hardware types, for example S390) and explain why a rule exists, with positive recommendations instead of a list of "don't" items [08:07].
- [06:41] The archive team objects to the waf build system (Samba was guessed as a user); the guide also warns against bundling third-party libraries, because Debian tracks security per library. If you must bundle, make it easy to switch off at build time [09:11].
- [11:06] Explain why Debian has a slow, stable release and what that means for the author. Suggested checklist [21:31]: do you plan stable releases, security support, for how long, what is your current stable release and what is next? Agree the version with the packager so they are not stuck supporting a development snapshot for two years [17:44].
- [14:45] Packages can upgrade system-wide data but not settings and data in user home folders. The group saw this as a general upstream problem tied to having stable releases and migration notes, not only a Debian one [15:20].
- [12:24] Idea for fast-moving web apps with short security cycles: keep them in testing and backports but out of stable, and tell authors that option exists.
- [31:41] Newer languages (Ruby, Node.js) often lack stable interfaces; their communities showed little interest in Debian's needs [35:30]. Haskell is built by static linking, so a library security fix means rebuilding every program that used it [33:37]; the Debian Haskell team does rebuild all reverse build-dependencies [34:47]. A speaker's impression was that Haskell and Go get little security review [34:27].
- [37:23] Language communities route around Debian with their own tools (gems, Bundler, virtualenv) because Debian is slow for fast development (new-package queue). Ideas: treat Debian stable as production only, keep a separate development setup [45:15], and ease entry for new software [44:19].
- [50:23] Work with other distributions together (Fedora was named) to pick one long-term version [50:10]; introduce yourself on the upstream mailing list as the Debian packager [53:56]. Also: fix build warnings so toolchain breakage is visible [56:23].
- [51:16] Example of a derivative: HP took snapshots of testing to build its own distribution (heard as "HLinux") and wanted to work with Debian; the group asked how its release cycle could fit Debian's. HP said its developers asked for testing.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Follow the guide's rules for our own code: standard declarative packaging, a source tarball, no bundled third-party libraries, warning-free builds, a written support policy per release | Adapt | Our own .deb packages (gateway, Go daemon and CLI, kits) | We are an upstream and also the packager, so we can meet Debian's bar from day one (our note: read the current version of the guide, this is a 2014 discussion) |
| (our note) Record every statically linked Go dependency in the SBOM and rebuild when any one has a CVE | Adapt | SBOM per image, Trivy CVE gate | The talk (about Haskell) says static linking means one library fix forces many rebuilds; applying it to Go is our reasoning |
| (our note) Prefer Debian-packaged Python libraries over pip downloads in the image | Take | Capability gateway (Python/FastAPI) in the read-only image | Debian native first; the talk only describes language tools that route around Debian, it does not say this |

## Debian packages, tools and commands named
- waf and scons (build systems the guide discourages), automake, pybuild (dh-python)
- gems, Bundler, virtualenv, CPAN, PyPI (language package systems)
- Vagrant, mono, tcpcrypt (examples), Homebrew (Mac comparison)
- chroot for a separate development area (heard as "astroot", UNCERTAIN)
- Debian terms: stable, testing, unstable, backports, the NEW queue

## One line from the talk
"it's a service we give to them"
