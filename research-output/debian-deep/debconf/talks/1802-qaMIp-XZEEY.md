<!-- SPDX-License-Identifier: Apache-2.0 -->
# Debian technical policy update

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=qaMIp-XZEEY |
| Event and speaker | The recording's archive link places it at DebConf8 (2008). The host introduces the speaker as Manoj (surname misheard; likely Manoj Srivastava, then a Debian Policy editor, UNCERTAIN). |
| Length | 42 minutes |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a 2008 wish list for Debian Policy, not a report of finished work; the useful idea is how to write rules (with reasons and an automatic check), which we can copy for our own packaging rules |

## The answer first

Debian Policy is the rulebook every Debian package must follow. In this talk one of its editors says little was done that year. He spends the time on where the rulebook should go. It should change slowly, stay short, and say when a rule gets stricter over time. It should be split into modules so a reader sees only the rules for their kind of package. Each rule should carry its reason and a link to the lintian check that tests it.

The single most useful thing for OneMind: when we write our own packaging and kit rules, give every rule a short reason and, where possible, an automatic check in CI. A rule without its reason outlives the reason.

## What the talk says

- [00:17] The talk was meant as a progress report. He says not much was done on policy by him that year, so he turns it into a discussion of direction.
- [01:09] People: Russ (heard as "Albury"; the surname Allbery is our reading, UNCERTAIN) has done most of the recent work and made the last release. About a dozen people may commit to the policy repository, but only three ever have. Policy work is described as unstructured, contentious and thankless.
- [02:28] Improvements made: user tags on policy bugs, and a written process for moving from "we need a rule" to discussion, wording and acceptance. It is based on a git repository open to everyone.
- [03:08] He asks for volunteers. A good way in is to lead discussion on the policy mailing list, triage bugs and answer questions.
- [04:52] Policy should be conservative. It is not the place for design decisions. Ideally at most one update per quarter, or two a year, so maintainers are not chasing weekly changes.
- [06:03] Policy should be minimal, but it is too long and reads unevenly. It began as Ian Jackson's dpkg documentation and grew by small additions for 12 years. He wants a full editorial review: consistent severities, no contradictions, nothing that does not belong.
- [07:20] He thinks the rule "only write down accepted practice" has gone too far. Sometimes a draft rule is needed to push development forward.
- [08:01] Policy has no idea of time. You cannot say "a warning now, a normal bug next release, release-critical the release after". He wants to be able to state such transitions.
- [09:09] Policy should be filterable: a packager of an X library should see only general rules plus X and library rules. Missing a relevant rule is worse than seeing an extra one.
- [10:09] Derived distributions and Custom Debian Distributions (CDDs, such as Debian Edu or Debian Med) should be able to add or drop rules. Today Ubuntu must patch the document. The release team should be able to review rules by severity.
- [11:44] Newcomers treat policy as holy writ, but each rule is a compromise based on its time. His example: a rule that documents over 4K had to be gzipped, written when Debian came on floppy disks. Rules should carry their rationale and the alternatives considered.
- [14:00] There are many separate policy documents (Perl, menu, Python, Java, web apps, a hardening one). He proposes a "book of books" framework holding the Developer's Reference, technical policy, sub-policies and drafts.
- [15:05] He wants lintian (Debian's package checker) tied to policy modules. You tell it which policy set you follow and it runs only the matching checks.
- [17:36] Audience question about absolute versus relative symbolic links. He explains the old rule came from sites mounting /usr over network file systems. If that changed, propose a revision on the list.
- [20:27] Audience point: policy repeats or defines much of dpkg's behaviour, and it is unclear which one leads. His answer: policy is not a how-to or best practice. It should define the standard package interface, with dpkg as the reference implementation, so a compatible tool could replace it.
- [24:04] Question: why not start draft rules as "may" and raise them to "should" and "must"? He prefers a git-like model: each rule is an object, the policy is a tree of them, and drafts are branches that can be checked with lintian before being merged.
- [27:25] Questions: make the upgrade checklist machine-readable, and let sub-policies (an OCaml policy author asks) change quickly. Answer: domain experts get weight; sub-policies that still change monthly are not mature enough; a "draft" tag would let lintian check them without release consequences.
- [31:41] His design: rewrite policy in a DocBook subset. Each rule is an XML entity with a name, a default severity, the normative text, a rationale, an informative note on alternatives, and the ID of the matching lintian test. Teams keep their own trees and ask the policy team to pull, like the Linux kernel.
- [31:20] An audience member says linking policy rules to lintian checks would help him write lintian tests for the results of toolchain hardening (hardened compiler options).
- [35:01] Open floor: he asks for team members, DocBook reviewers and help on open policy bugs. One comment is that the direction is right but machine-readable policy linked to lintian is moving too slowly.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Write a short OneMind packaging and kit rulebook where each rule has: rule text, severity, reason, and the CI check that tests it | Adapt | Our own .deb packages, signed kits, Market apps | The talk's main idea; stops rules surviving after their reason is gone |
| Run lintian on every .deb we build and map our own rules to lintian tags or custom checks (our note) | Take | CI on GitHub Actions | The talk wants policy and checker linked; lintian is the native Debian tool |
| State rule changes with a timeline: "warning now, CI failure from release N" | Adapt | Kit and package build gate | Policy lacked a way to phase in stricter rules; we can avoid that gap |
| Follow current Debian Policy for our own packages rather than inventing our own layout (our note) | Take | Packaging | The talk says policy should define the standard packaging interface, with dpkg as the reference implementation |
| Keep a reason for every decision in docs/DECISIONS.md (we already do a decision log) | Take (we already do this) | Docs | Same lesson as the gzip example: keep the why with the rule |
| Modular XML/DocBook policy rewrite | Not for us | none | A 2008 Debian-internal proposal; nothing we need to build |

## Debian packages, tools and commands named

- debian-policy (Debian Policy Manual) — the rulebook for Debian packages — Debian document, discussed throughout
- Developer's Reference — Debian's guide for developers — Debian document
- lintian — package checker — Debian tool, proposed to link to policy rules
- dpkg — the low-level package tool — Debian tool; policy began as its manual
- debiandoc (heard as "Debian doc") — the markup policy was written in then — Debian tool
- DocBook — XML documentation format — proposed replacement markup
- git — version control; the policy repository is in git — named
- PTS — Debian's package tracking pages — asked to show the policy upgrade checklist
- Sub-policies named: Perl, menu, Python, Java, web app, OCaml, a hardening policy, Ruby on Rails (draft idea)
- Debian Edu, Debian Med — Custom Debian Distributions — named as users of extra rules
- tdebs — named as a possible user of modular rules (UNCERTAIN what was meant)

## Open questions and things to verify

- Speaker's surname is misheard ("Frivasava"); likely Manoj Srivastava (UNCERTAIN, our note).
- "Zach" added to the policy group and "Clint" helping with triage are first names only; not verified.
- "Bedell's suggestion" about a draft tag: the name is unclear (UNCERTAIN).
- What happened later (our note, to verify): the modular XML policy was not adopted in that form; Debian Policy moved to reStructuredText and Sphinx. Check current state before relying on any of this.
- Whether Debian Policy today has a formal way to phase in rules over releases is not covered here (our note: check the current policy process document).

## One line from the talk

"Policy is not best practices."
