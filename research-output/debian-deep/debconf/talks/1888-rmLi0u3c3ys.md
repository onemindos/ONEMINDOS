<!-- SPDX-License-Identifier: Apache-2.0 -->
# Security Support in Debian

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=rmLi0u3c3ys |
| Event and speaker | The recording's archive link places it at DebConf7 (2007). Speakers: Moritz Mühlenhoff of the Debian security team (he introduces himself), then a second speaker on the security tracker, heard as "Micah" (also "Michael" and "Maike" in the transcript; surname not stated in the talk, UNCERTAIN). |
| Length | 118 minutes |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 4 — explains the Debian security tracker data our CVE gate already relies on, and names the habits that make a distribution supportable: no embedded code copies, a standard patch system, hardening flags, a clear scope of support |

## The answer first

Debian fixes security bugs by backporting only the fix into the stable version, not by shipping new upstream versions. A small team decides what matters by real-world impact, not by CVE labels. The Debian security tracker is a public, plain-text record. For every CVE (public vulnerability ID) it says whether Debian is affected and in which package version it was fixed. Tools like debsecan read it.

The single most useful thing for OneMind: keep the tracker's "fixed in version" data as the source of truth for our CVE gate and on-box checks. We already do this. Add the two habits the talk warns about most: no vendored (embedded) copies of libraries in our own packages, and a written scope of what we support with security fixes.

## What the talk says

- [00:25] In 2006 the Debian security team issued 316 security updates. In 2007 there were fewer advisories, but each fixed more bugs (up to 12).
- [01:07] Debian backports only the security fix into the existing version. He says it is the only community distribution doing this consistently, like Red Hat and SUSE enterprise products.
- [01:47] Regressions caused by updates were few. Web applications had a high share, because a missing semicolon in a script is not caught by a compiler.
- [03:24] The team then had five to six people. Mail to the team may wait; re-pinging is welcome.
- [04:49] Where security information comes from: maintainers told by upstream (about a fifth), public lists such as Full Disclosure and Bugtraq, user bug reports, the private vendor-sec list shared by distributions (another fifth), CERT (rarely), and the CVE feed from MITRE. Only about 20% arrives under embargo (a secret period before the public date).
- [07:22] Do not trust vulnerability websites or news sites for affected versions; they rarely research. Check the source yourself. Linux Weekly News is named as the one reliable exception.
- [08:49] How maintainers help: prepare and test patches, talk to upstream, explain unusual technology, and say which releases are actually affected.
- [11:17] He warns that team maintenance can make security work everyone else's job. He suggests a named security contact per team and dropping poorly maintained packages.
- [12:46] Bug severities in the bug tracker do not drive their decisions, but the tracker is the right archive; copy the security team. Use versioned bug closing so the right release is marked fixed.
- [14:52] Triage is by impact, not install count. Example: a rarely used Kerberos build of OpenSSH was fixed first because its bug allowed code injection, while the common build only faced a crash.
- [16:14] Crash-only bugs: fixed for exposed servers (one request crashes Apache), often not for clients like a browser crashing on a bad page. He advises designing setups so one crashing part cannot harm the rest.
- [18:26] Not every "vulnerability" gets an advisory. Each update costs admin attention and carries regression risk. Examples: a libpng crash in syslinux's boot logo code, a GDB bug on malformed binaries.
- [20:36] non-free gets no real security support. He cites wireless and NVIDIA drivers and Flash as risky non-free code, and suggests a volunteer group for it or dropping it.
- [23:36] Building updates: a separate security build network builds every architecture. Maintainers should send a source diff, not upload directly. Slow architectures (m68k, arm) delayed releases.
- [27:18] Subscribe to the debian-security-announce list; the web pages are secondary and sometimes lag. Advisories have no severity on purpose: impact depends on your setup. He is against proposed new APT features (not described in detail) because users should read each advisory: some fixes change behaviour (a sudo example).
- [31:34] A new archive queue separates embargoed issues from public ones, with a public status page.
- [33:33] Testing security support improved tracking but was not production quality yet. debsecan (Debian Security Analyzer, already in the archive) is to replace per-issue advisories for testing.
- [35:30] Hardening: Debian then had fewer hardening features than Fedora or Red Hat. He proposes FORTIFY_SOURCE and GCC stack protection for the next release (lenny), notes some hardening features are not available on all architectures, and warns hardening can turn code injection into a crash, not remove the bug. He says the security team cannot run this alone; volunteers would need to coordinate it.
- [38:23] He asks for maintained errata (known problems in a stable release that will not be fixed) and source-level archive search. He notes an archive-wide scan for embedded copies of a vulnerable xpdf library.
- [40:58] Archive growth: about 15,000 packages. Avoid packaging the 18th minimal web server, buggy pre-releases near a freeze, or software upstream will not support for about 30 months (18-month cycle plus a year). [44:26] He says each advisory takes at least two hours, up to about 20 for a hard one (the PHP updates).
- [47:02] Web applications are the worst: unclear upstream patches, inexperienced upstreams, few other distributions to share fixes with. Some can be supported only in a limited setup (SQL-Ledger only behind an authenticated web zone).
- [51:32] Special cases: PHP (scope in README.Debian.security, PHP 4 being removed); Mozilla (Debian moved to upstream point releases because one release fixed 38 issues); the kernel (now mostly local denial-of-service bugs). Updated kernel and X for newer hardware were planned to get security support roughly 9 to 12 months after the etch release (not decided yet).
- [58:05] Enterprise-length support (5-7 years) is possible only for a subset of packages and with outside funding.
- [61:04] Embedded code copies (a library bundled inside another package) are a major problem: a phpmailer bug needed up to eight extra updates. Derived distributions often have no security support at all.
- [63:37] Best practice: use a standard patch system (dpatch, cdbs or quilt). A home-made one must stop the build if a patch fails; one case was found days after release.
- [65:49] The tracker speaker: in 2006 they went through about 8,000 CVEs; most were not Debian's, about 1,500 affected Debian packages. The tracker is a plain text file in a public Subversion repository anyone can edit, not a ticket system.
- [72:03] CVE entries come from MITRE. Descriptions are thin and version ranges unreliable. "Version X and earlier" does not prove later versions are safe. Each entry must be checked against the real source.
- [78:45] Workflow: a cron job imports new CVEs, each gets a "check" to-do, and a person marks it NOT-FOR-US, an ITP, reserved or rejected, or adds the package, fixed version and a rough severity. Distribution tags cover releases that differ from unstable. DSAs are cross-referenced by hand.
- [88:12] The tracker keeps a list of known embedded code copies to check next time. Removing them was suggested as a release goal; a policy bug was filed. contrib and non-free are not tracked.
- [90:00] debsecan reads the tracker and tells you which installed packages are affected. It was still noisy then (one kernel bug listed for many binary packages). The kernel is tracked separately in kernel-sec, partly shared with Ubuntu.
- [96:41] Transparency: almost everything in the tracker is already public; only about 1% is embargoed and kept out. [100:10] Anyone, not only Debian developers, can help; ten people doing one CVE a week each would add a lot. [101:36] Maintainers should put CVE IDs in changelogs.
- [102:30] Q&A: errata via release notes; proposed-updates; vendor-sec is where distributions share kernel analysis. Static analysis tools (Coverity) found few serious bugs; fuzzing is more fruitful for parsers. The teams had about four to six active people each.
- [105:40] A proposed-updates fix once left a sendmail package not installable for people who had pulled it in, which is why packages there need careful review.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep the Debian security tracker JSON ("fixed in version", per source package) as the source of truth for our CVE decision and VEX | Take (we already do this) | Update pipeline: check-security, debian-vex, Trivy gate | The talk shows CVE version ranges from outside sources are unreliable; Debian's per-version triage is the real data |
| Ship debsecan (or our own equivalent) so the box can report its open issues to the owner | Take (we already install debsecan in the tools image) | Go daemon and CLI, owner dashboard | The talk's own tool for "what on my system is affected" |
| Ban vendored library copies in our own .debs and kits; depend on Debian's packaged library instead; list any unavoidable copy in the SBOM (our note) | Take | Our .deb packages, signed kits, Market apps | Embedded copies multiply security work and hide from scanners |
| Build our own C/C++ code with Debian's hardening flags (dpkg-buildflags, hardening=+all) and check with blhc or hardening-check (our note) | Take | Go daemon, any native code in our packages | The talk proposes FORTIFY_SOURCE and stack protection; these are now standard Debian tools |
| Write a clear security support scope: what gets fixes (base OS, our daemons) and what does not (non-free firmware blobs, some Market apps) | Adapt | Docs, Market, firmware policy | Debian does not support non-free; we ship non-free firmware, so owners must know the limit |
| Triage our own advisories by real impact on a box, not by CVE score; publish advisories as text the owner reads | Adapt | Security channel, release notes | Matches the team's "no blanket severity, read the advisory" practice |
| Keep an errata list for each OneMind release (known issues we will not fix) | Adapt | Release process | The talk names missing errata as a gap |
| Add fuzzing for our parsers (gateway inputs, kit and bundle metadata) rather than relying on static scanners | Watch | Capability gateway, kit installer | Talk reports fuzzing finds more real bugs than static tools |

## Debian packages, tools and commands named

- Debian security tracker (security-tracker.debian.org) — public record of CVEs and fixed versions — Debian service
- debsecan — checks installed packages against the tracker — said to be in the Debian archive
- kernel-sec — separate kernel CVE tracker shared with Ubuntu — Debian/Alioth project
- debian-security-announce — mailing list for advisories (DSAs) — Debian
- DSA — Debian Security Advisory — Debian
- dak — Debian archive software; new unembargoed queue added — Debian
- BTS (bugs.debian.org), PTS — bug tracker and package tracking pages — Debian
- proposed-updates, stable point releases, volatile — Debian archive suites — Debian
- dpatch, cdbs, quilt — standard patch systems named as best practice — Debian tools
- README.Debian.security — per-package file giving security scope (PHP example) — Debian practice
- popcon (heard as "Popcorn") — package popularity statistics — Debian
- FORTIFY_SOURCE, GCC stack-smashing protection (ProPolice) — compiler hardening — proposed for Debian
- CVE, OVAL — MITRE vulnerability IDs and assessment language — not Debian
- ClamAV — virus scanner, used once for an archive-wide scan — named
- Coverity — commercial static analyser — not Debian
- Packages named as examples: openssh, php4/php5, iceweasel, xulrunner, libpng, syslinux, gdb, sudo, samba, xpdf, phpmailer, drupal, gallery, sql-ledger, ffmpeg (libavcodec), mplayer

## Open questions and things to verify

- Second speaker's surname is not clear ("Maike in Los Angeles" at the start is garbled); the full name is not given in the talk (UNCERTAIN).
- Team member names in the transcript (Joey Schulze, Noah Meyerhans, others) are as heard; spelling unverified.
- Much has changed since 2007 (our note, to verify): the tracker moved from Subversion to git on Salsa, vendor-sec was replaced by the distros list, hardening flags are now default through dpkg-buildflags, and the tracker publishes JSON our pipeline uses. Check current tracker docs before relying on details.
- Does debsecan still give noisy per-binary output for the kernel in Debian 13? Worth testing on a box image (our note).
- How we scope security support for non-free firmware and Market apps is not written down that we found; confirm in docs/DECISIONS.md.

## One line from the talk

"Check the source for yourself."
