<!-- SPDX-License-Identifier: Apache-2.0 -->
# Debian Go packaging team BoF

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=ab8qhP-Srk0 |
| Event and speaker | DebConf19 (per the recording's archive address). A working meeting ("BoF") of Debian's Go packaging team. The moderator is not named and says he is not yet a Debian developer. One member joins remotely (name heard as "Tina", UNCERTAIN); a participant called Zigo speaks from the room. |
| Length | 41 minutes |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — an insiders' meeting with poor audio; one real lesson about security fixes for Go programs, the rest is Debian team housekeeping |

## The answer first

This is a team meeting, not a talk, and the recording starts in the middle of a discussion. The one thing that matters for OneMind: Go programs are built as one self-contained file, so a security fix in a Go library only reaches users when every program that uses it is rebuilt. In 2019 Debian could not do those rebuilds on its security archive, and the team says Go had no security support in Debian then.

What to do: for Go software on the box (our own daemon and CLI, and Go programs we ship such as k3s), do not assume Debian's security updates cover the libraries inside. Our own CVE scan and rebuild is the safety net.

## What the talk says

- [00:01] The recording opens mid-topic. Two linked problems: finding which programs must be rebuilt when a Go library changes, and the fact that the same will hit Rust and Haskell when they get security bugs.
- [00:15] Background term: "Built-Using" is a field in a Debian package that lists the source packages whose code was copied into the built program. It is how Debian finds what to rebuild. The team calls finding the rebuild targets the easy part.
- [01:45] The hard part, as one member explains (audio garbled, so this is our reading; UNCERTAIN): Debian's main archive and its security archive do not share source tarballs. So the release and security teams cannot order a "binNMU" (a rebuild of a package with no source change) for Go packages on the security archive. The limit sits in dak, the software that runs Debian's archive (heard as "DAC" and "dark").
- [02:07] Nobody on the Go team knows dak well, its code base is large, and the bug has been open for years.
- [03:58] The moderator's worry: for the archive team the easy answer is to keep Go out of the "testing" release. The Go team must show it is willing to do the work.
- [07:34] A workaround is proposed: write a tool that makes automatic no-change source uploads of every affected package to the security archive, in place of binary-only rebuilds. People agree it is worth trying.
- [09:36] Next topic, cross-building (building a package on one kind of processor for another). A patch from Helmut Grohne changes dh-golang (the helper that builds Go packages in Debian; heard as "H.Golan"). Using it would also need a new field in many source packages. The meeting agrees to try the patch in "experimental" first.
- [14:16] Next, dependency loops. Go forbids loops between modules, but not between repositories, and Debian packages follow repositories. So Debian ends up with package A needing B to build while B needs A. A Prometheus common library is the example.
- [16:37] Proposed fix: a "stage1 build profile" (a reduced first build used to break a loop). In stage one the library package would only copy the Go source files and run no Go build or test; the full build and tests run in stage two. One member doubts it works for Docker. dh-golang has no stage support yet. Only a few big packages are affected.
- [22:19] Packaging workflow. The team agreed on a new Git workflow at a DebConf in 2017 but never declared it final, so packages use a mix of styles. That makes mass changes across all Go packages hard, and mass changes are coming.
- [24:36] Decision: the new workflow is now the official one. Nobody objects. Follow-up: update the documentation, write a migration guide from the common git-buildpackage setup, and hold an online work session in a few weeks to test it from a clean setup.
- [32:25] Last topic, several versions of one library. Some Go library authors break compatibility often, and different programs need different versions. Two wishes: CI on Salsa (Debian's GitLab server) that reliably shows when a library update breaks its users, and a written policy.
- [34:08] Zigo reports from the session before: building every dependent package in CI needs a GitLab feature that is only in the paid edition, and Debian people are asking GitLab to open it.
- [36:26] Views differ. One member: several versions across the whole archive is too much work while the tools still use GOPATH (Go's older single source tree layout); "vendoring" (shipping a private copy of a library inside the program's package) is fine for one or two cases. The moderator: vendoring must be a rare, documented exception, or Go will never get security support. The remote member prefers a second source package for the other version, which looks like any other package to the security team.
- [37:17] A participant points out that Debian policy already allows two versions of a library at once, because that is how a transition from an old version to a new one is done.
- [39:31] Time runs out with no decision on the versions policy. It moves to the mailing list.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Treat every Go program on the box as "its libraries are baked in": a library CVE means rebuild and re-release that program | Take | Go daemon and CLI, CVE scan gate | The core fact behind the whole meeting. Our Trivy gate should scan the built Go programs, which record their module versions, not only the Debian package list. (our note) |
| Do not rely on Debian's Go library packages for our own Go code; keep building from our pinned go.mod and go.sum | Take | Go daemon and CLI build | The team itself describes loops, version clashes and no security support in 2019. Debian-native-first has a fair exception here: Debian has no settled native way for this. (our note) |
| For Debian-packaged Go programs we install, check the Built-Using field and feed it into the SBOM | Adapt | SBOM per image | Built-Using is Debian's own record of what code is inside a static program. Using it for the SBOM is our idea, not the meeting's. (our note) |
| Check how Debian 13 handles security rebuilds of Go (and Rust) packages today | Watch | Security updates | The 2019 state was "cannot rebuild on the security archive". This may have changed; we should know before trusting it. (our note) |
| One packaging workflow for all our own .deb packages, written down | Take | Our own .deb packages | The team lost two years to mixed styles and could not make mass changes. Cheap to avoid from the start. |
| Stage1 build profiles and dh-golang cross-build changes | Not for us | — | Internal to Debian's archive. We build Go with Go's own cross-compiler for x86 and arm64. (our note) |

## Debian packages, tools and commands named

- dh-golang — Debian's build helper for Go packages; in Debian.
- Built-Using — package field listing embedded sources; a Debian mechanism.
- dak — Debian Archive Kit, the software behind Debian's package archive.
- binNMU — binary-only rebuild of a package; a Debian procedure.
- security-master — the upload point of Debian's security archive.
- git-buildpackage (gbp) — the common Debian packaging-in-Git tool; named as the traditional workflow.
- Salsa and its CI — Debian's GitLab server and pipeline.
- GitLab enterprise edition — holds the feature needed to build dependent packages in CI at the time.
- Gobby — shared note-taking tool used in the meeting.
- Docker, Prometheus (and its common library) — Go software used as examples; described as packaged in Debian.
- GOPATH — Go's older source layout that the Debian tools still used.
- go build, go test, go install — Go's own build commands.
- "experimental" and "unstable" — Debian's staging releases.

## Open questions and things to verify

- The remote member's name was heard as "Tina"; it may be a mishearing. UNCERTAIN.
- The transcript does not mark who is speaking. Which statements come from the remote member and which from people in the room is our reading. UNCERTAIN.
- The exact bug number for the security-archive limit is not given.
- "No security support for Go right now" is a 2019 statement by the moderator. Verify the Debian 13 position in the release notes before repeating it. (our note)
- Whether the automatic source-upload workaround, the stage1 support and the versions policy were ever built is not in the recording.
- The audio is poor in places; several sentences from one member about Docker and stage one could not be followed with confidence. UNCERTAIN.
- For OneMind: which Go programs in our image come from Debian packages and which are our own or upstream builds? That list decides who must rebuild after a Go library CVE. (our note)

## One line from the talk

"we have enough issues in the Go ecosystem"
