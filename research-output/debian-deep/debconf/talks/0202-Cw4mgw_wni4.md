<!-- SPDX-License-Identifier: Apache-2.0 -->
# Fixing CVEs on Debian: Everything you probably know already

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=Cw4mgw_wni4 |
| Event and speaker | DebConf24 (from the archive link in the transcript header). Speaker: Samuel Henrique, Debian developer since 2018, maintainer of curl and rsync in Debian, member of the security tools packaging team (not of the security team), works on the Amazon Linux security team. |
| Length | 42 minutes |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 4 — a practical method for judging and fixing security holes the Debian way; it confirms our CVE gate design and gives us a discipline for any patch we carry ourselves |

## The answer first

A CVE is a public ID number for a security hole. This talk explains how Debian decides whether a CVE matters and how it fixes one in a stable release without changing the software's behaviour.

For OneMind it does two things. It confirms that Debian's security tracker, not the raw CVE text, is the right source of truth for our scan gate (we already do this). And it gives a clear recipe for the few places where we carry our own patches. The most useful thing: adopt the speaker's three-step commit layout and patch-header notes for every patch we maintain.

## What the talk says

- [03:44] Two meanings of "CVE": the CVE program (a US-sponsored project) and the CVE ID it issues. The ID is shared by all distributions, so everyone talks about the same hole.
- [05:25] Two warnings. A CVE record changes over time (it can be rejected, disputed, reworded), so check when it was last edited. And it can be wrong or misleading. Always verify it yourself.
- [06:12] Debian's security team pulls CVE data in automatically and then assesses each one by hand. In 2023 there were on average about 80 new CVEs a day. Many do not touch Debian at all.
- [07:39] Anyone can fix a CVE in Debian. A fix may come with an "advisory" (a notice that says: fixed, please update). Types: DSA (stable), DLA (long-term support), BSA (backports, rarely used) and ELA (extended support by Freexian).
- [08:27] "Backporting" here means taking a fix written for the newest version and applying it to the older version Debian ships. It is not the same as the "backports" repository of newer packages.
- [09:22] Upstream projects (the original authors) respond in different ways: ship the fix mixed into a big new version; ship a small fix release but ignore old versions; or publish a full report with the commit that caused it, the commit that fixed it, the affected range and workarounds. The curl project is praised as the model.
- [11:22] Debian cannot put a big new version into stable; it would break users. It isolates the fix, applies it to the old version, and releases something like `4.0-1+deb12u1`. Testing and unstable just take the new upstream version.
- [12:36] The steps: find something to fix, confirm impact, identify the fix, apply and adapt the patch, document, test, submit, then keep watching for bug reports.
- [13:55] Where to start: the Debian security tracker website. Beginners should pick a "no-dsa" CVE (one judged not urgent enough for an advisory). Those go through "proposed-updates", run by the release team; DSA fixes go through the security team. When a DSA is due, fix the waiting no-dsa issues for that package too.
- [15:20] Check that upstream knows about the CVE and agrees it is a real hole. Two stories: the Python project did not know about a batch of CVEs filed against it; and a CVE filed against curl (CVE-2020-19909) was not a security problem at all yet was rated critical.
- [17:59] Cryptographic code is the riskiest to patch. A "timing attack" learns secrets from how long code takes to run. A GnuTLS example: the fix was removing a small branch that logged differently, and the flaw sat there for four years under experts' eyes. Timing also depends on compiler settings. Sometimes the right call is not to fix.
- [20:13] Confirming impact means understanding the code. Things to check: build options (the hole may be in the source but not in the built program; the tracker then marks it affected but "unimportant"); hardening (protective build settings), which usually turns a data leak into a crash and does not remove the hole; whether the faulty change was itself backported earlier as a fix; and copies of the code bundled inside other packages, found with Debian Code Search.
- [23:24] Do not trust "affected versions" in a CVE. A Wireshark record lists a range starting at 4.0; that does not prove 3.6 is safe, only that nobody checked an unsupported version. A CVE that tells users to upgrade to a newer upstream version confuses stable users, who will get a backported fix instead; the tracker is the place to look. [25:53] Even a precise version range is not enough: a curl hole only exists if curl was built with one feature (HSTS) switched on.
- [26:51] Finding the fix: see whether other distributions patched it (repology.org helps find their repositories) and whether they hit regressions (new breakage). Fresh fixes are more likely to hide regressions. Watch for behaviour changes: removed features, or new limits. [29:31] A FreeIPA example shows a follow-up commit a month later repairing the security fix. A large test suite proves nothing if none of its tests run the changed code.
- [30:51] Applying: use standard Debian git branch names (UNCERTAIN which standard; see below), push to Salsa, never let the editor reformat a patch. Commit one: the upstream patch untouched. Then the changes needed to make it fit (a tool, `gbp pq`, helps). Last: the changelog, on its own, so the fix can be copied to older releases. Be wary of copying in a whole new function the fix needs: who maintains it afterwards?
- [33:22] Document every change to the upstream patch in the patch header: who backported it and what was altered. Reviewing then means reading a change made to a change: first compare the header notes with the actual differences, look at the whole picture, then go line by line. [36:51] If a fix is announced and turns out not to fix the hole, a new CVE has to be issued for the mistake. [37:51] Ask whether the old version has more places needing the same change.
- [38:55] Testing: look for upstream regression tests; run the autopkgtest of a package that depends on yours; run any proof-of-concept exploit before and after, and know what result it should give (a crash is not always proof). Name the CVE ID in the changelog. Keep watching the bug tracker after release.
- [41:02] Question on projects issuing their own CVEs: since the Linux kernel became a CVE numbering authority, it issues a very large number (heard as 400 a day, UNCERTAIN), which he describes as treating every commit as a CVE without checking each one. He adds that this is why he quoted the 2023 daily average. He calls it an interesting experiment.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep Debian's security tracker as the source of truth for the CVE gate, not the CVE text or upstream version numbers | Take — we already do this | CVE scan gate (Trivy plus tracker-derived VEX statements) | The talk explains exactly why version-range matching misleads on Debian stable. |
| Check how our tracker-to-VEX mapping treats the "unimportant" state (source affected, built program not) | Take | CVE scan gate | The talk singles this state out as confusing. (our note) Our mapping lists never-affected, fixed and no-dsa; confirm "unimportant" is handled on purpose. |
| For every patch we carry: commit the upstream patch untouched, then our adaptations, then the changelog; write who changed what in the patch header | Take | Our patched components and our own `.deb` packages | Makes review possible and makes it easy to drop the patch when Debian catches up. |
| Prefer waiting for Debian's fix over backporting ourselves, especially for cryptographic code | Take | Security update policy | (our note) The talk does not say to wait; this is our Debian-native-first rule. The talk does show that even experts miss timing flaws and that sometimes the right call is not to patch. |
| Scan our own bundled code (Go modules, Python packages, container images) separately | Adapt | SBOM and scan gate for the gateway, daemon, Market apps | (our note) The talk warns about code copied into other Debian packages; we extend that to our own bundled code, which the tracker does not cover. |
| Make sure nightly snapshot picking also takes fixes that arrive without an advisory | Adapt | Snapshot picker and release channel | no-dsa fixes travel through proposed-updates and point releases, not security advisories. (our note) Verify our picker sees them. |
| Treat every security update as a possible regression: rely on health-checked rollback and watch bug reports after shipping | Take — we already have the rollback | RAUC A/B updates; live-bug loop | The talk's FreeIPA case: the fix itself was broken for a month. (our note) Rollback and the live-bug loop are our tools for the same risk. |
| Expect a flood of kernel CVE IDs and filter by tracker state | Watch | Scan gate noise for kernel and real-time kernel | Raw counts will look alarming and mean little. |

## Debian packages, tools and commands named

- Debian security tracker (security-tracker.debian.org) — Debian's per-package CVE status site; data is edited through merge requests on Salsa.
- Debian Code Search (codesearch.debian.net) — searches all Debian source code.
- repology.org — cross-distribution package index (outside Debian).
- oss-security mailing list (hosted at Openwall) — public security discussion list.
- git-buildpackage (`gbp pq`) — tool to manage a package's patch series in git.
- autopkgtest — Debian's after-install test system.
- proposed-updates — the route for non-urgent fixes into stable.
- BTS — Debian's bug tracker. Salsa — Debian's GitLab.
- curl, rsync, nmap, aircrack-ng, wireshark, gnutls, apache, cpython, freeipa — packages used as examples or maintained by the speaker.

## Open questions and things to verify

- UNCERTAIN: the speaker's figure for how many packages Debian has is heard as "more than 4,000"; this is probably a mishearing.
- UNCERTAIN: the branch-naming standard is heard as "Depth3". (our note) Debian's git branch layout standard is DEP-14 and its patch-header standard is DEP-3; the speaker may have meant either.
- The kernel CVE rate is given loosely in an answer; treat the number as an impression, not a statistic.
- The speaker says he is working with the security team on clearer labels for "source affected, binary not". Check whether the tracker changed.
- (our note) List every patch we carry today and check each has a header saying origin and changes.

## One line from the talk

"Do not trust the CVE description without verifying it."
