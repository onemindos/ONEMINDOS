<!-- SPDX-License-Identifier: Apache-2.0 -->
# Lintian as a analysis framework

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=2RQ3EoqXZRU |
| Event and speaker | DebConf13 (from the archive path of the recording); session run by "Niels", a lintian contributor since 2010 (likely Niels Thykier, UNCERTAIN) |
| Length | 39 |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — shows lintian can carry your own house-rule checks; useful idea, but a 2013 discussion with little detail |

## The answer first
This is a BoF (an open discussion session) about lintian, Debian's package checker. The main
point: lintian accepts "third-party checks", so a team can write its own rules and run them next
to the standard ones. For OneMind that means our packaging rules (for example "every OneMind .deb
ships a copyright file and a systemd unit with hardening") could live as a lintian profile, run in CI.
Most useful step: first add plain lintian to our package CI, then add a small OneMind profile.

## What the talk says
- [00:11] The session asks why teams do not yet write their own lintian checks, now that lintian
  supports checks shipped outside lintian itself (for a team, a language, or a domain).
- [01:11] Checks cannot be written in Python. A separate "lintian4python" package exists; the speaker
  says it is mostly Perl and reuses lintian's engine (heard "lenitian for Python", UNCERTAIN).
- [03:01] A team-specific check (for example for Go or Perl packaging conventions) may not belong in
  lintian proper. The web report site runs from a git checkout, so outside checks would not show there.
- [04:12] There is no stable programming interface for checks yet; the speaker wants to learn what
  people need first. One outside check package pins exact lintian versions to stay safe.
- [07:20] Checks run on every package; a check must itself decide whether a package is relevant, for
  example by maintainer address or build-dependencies. There is no general way to detect "a Java package".
- [08:24] Design limits: lintian is deterministic (same input, same result) and does not look at the
  apt cache (what is installed). Third-party checks may break those rules if they want.
- [10:12] Writing a check is small: code that emits a tag, plus a description file naming the check,
  each tag's severity and certainty, and the text shown by `lintian-info`.
- [14:02] Lintian cannot run on an unpacked source tree yet, because it cannot tell build leftovers from
  wanted files. Lintian ships its own unit-test helpers to check that a new check loads and its
  description is valid.
- [16:14] Ideas: a check for backports uploads that forgot the `-v` changelog option; a personal check
  for a changelog still marked UNRELEASED (lintian proper refused it because it annoys incremental builds).
- [18:08] Suggestion: optional checks you switch on by config. Possible, but someone must maintain them.
- [23:33] Biggest complaint from the floor: lintian is slow, especially on large compiled packages (Go was
  named) and in its own test suite. The author says it is now "slow rather than horribly slow", and a
  thousand man pages add time because of man-db [25:03].
- [27:48] Two optional Perl libraries speed it up: an autodie version (2.18 or newer) cuts startup cost, and
  a gzip IO module cuts the number of external gzip runs (heard names, UNCERTAIN).
- [28:43] Lintian is called the main teaching tool for newcomers. Debate on "pedantic" tags: some say they
  need judgment, others say they show newcomers that lintian is guidance, not law.
- [31:53] Which tags cause automatic upload rejection is decided by the FTP masters (archive admins),
  not lintian.
- [35:07] Overrides (marking a tag as accepted) are not reviewed one by one; the author only skims the
  list, and found about one in five overrides on the archive site was for cross-compile object files.
- [36:11] Lintian often runs ahead of Debian Policy: new checks (such as for systemd) later become Policy.
- [37:51] The group shows interest in a lintian sprint (at least five or six hands).
- [08:54] Hard limit of the engine: it can only process a binary package together with its source, and
  only one version at a time. Useful to know before planning checks on our own .debs.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Run lintian on every .deb we ship, in CI, failing on errors | Take | CI, our own .deb packages | (our note) Our CLI .deb is built and smoke-tested but not linted today. Native Debian tool. |
| Add a small OneMind lintian profile (vendor profile plus a few custom checks) for our house rules | Adapt | CI, kits and add-on packages | (our note) Lintian supports vendor profiles and include dirs; encodes rules like copyright file present, no setuid, hardened systemd units. |
| Keep any lintian overrides in the package with a written reason, and review them | Take | Our own .deb packages | The talk notes overrides are rarely reviewed; ours should be few and explained. |
| Use deterministic checks only in the release gate | Take | CI gate | (our note) The talk says lintian keeps checks deterministic by choice; the same input giving the same result keeps our gate reproducible, like our pinned image build. |
| Do not treat pedantic tags as blocking | Adapt | CI | Talk shows they need judgment; report them, do not fail on them (our note). |
| Watch lintian runtime on large Go binaries | Watch | CI | The talk names large compiled packages as slow; our Go daemon and CLI are big static binaries. |

## Debian packages, tools and commands named
- lintian — Debian package checker — in Debian.
- lintian-info — explains a lintian tag — part of lintian.
- lintian4python — Python-focused add-on checks — said to be a separate package (name UNCERTAIN).
- debhelper — compared for size of bug load — in Debian.
- dput — upload tool that warns about UNRELEASED — in Debian.
- pbuilder — clean builder, mentioned in a question — in Debian.
- man-db — slow on many man pages, slowing lintian — in Debian.
- file — file type detection used by lintian — in Debian.
- libautodie-perl, libperlio-gzip-perl — optional speed-ups (names heard approximately, UNCERTAIN).
- debian backports — the `-v` changelog option for backport uploads — Debian service.

## Open questions and things to verify
- Lintian changed a lot after 2013 (large internal rewrite, new check layout); the way to write custom
  checks today may differ (our note; read the current lintian user manual before writing any).
- Whether trixie's lintian loads checks from an extra include directory the same way (our note, verify).
- Whether lintian is fast enough on our large Go .debs for every pull request, or only on release trains.
- Speaker names heard as "Niels", "Jacob Wilk", "Thomas", "Michael", "David", "Paul", "Ross" are
  partial or misheard (UNCERTAIN).

## One line from the talk
"Lintian is often ahead of the policy in many regards."
