<!-- SPDX-License-Identifier: Apache-2.0 -->
# The security of Debian - An introduction to advanced users

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=y1iNuwbdnR4 |
| Event and speaker | Samuel (surname unclear in the captions; his site is spelled out as samueloph.dev), a Debian developer since 2018, maintainer of curl, member of the security tools packaging team, engineer on the Amazon Linux security team, speaking as a Debian developer. He says he spoke at DebConf in Busan the year before; the year of this talk is not stated. |
| Length | 44 minutes |
| Area | sec |
| Transcript source | YouTube auto-captions (errors in names and terms are possible) |
| Worth for OneMind | 4 — explains exactly how Debian handles security holes, which is the data our CVE gate already reads; it tells us how to read that data correctly |

## The answer first
Debian does not ship new versions to fix security holes. It copies only the fix into the old version ("backporting").
So a version number alone never tells you if a box is safe: the Debian security tracker does. We already feed that
tracker into our scan gate. The most useful thing to take: treat a Debian Security Advisory (DSA) as the "update now"
signal, and treat the long tail of other CVEs as mostly noise that the tracker explains.

## What the talk says
- [03:10] Scope: only vulnerabilities in Debian packages. Not covered: Debian's own infrastructure, the integrity of
  the build and delivery chain, incident response.
- [05:20] CVE (a worldwide ID for one vulnerability) comes from a programme run by MITRE since 1999, funded by the US
  government. Anyone can request an ID. The same flaw has the same ID on every system.
- [06:50] NVD (a US government database) adds a severity and a score using CVSS, a formula based on how the attack
  works and what it damages; the result is 0 to 10 and low, moderate, high or critical. CWE is a catalogue of
  weakness types (for example use-after-free).
- [09:30] Other sources exist: GitHub advisories, language-specific advisory databases for Rust and Go that are
  machine-readable down to the affected function, and regional alternatives. None has the reach of CVE yet.
- [11:05] Support promise: three years from the security team, then two more years (the LTS period; he does not say
  who provides it), with no change needed on the machine. After that, five more years from ELTS, run by the company Freexian from an external repository;
  it is free to use, paid by customers. Ten years in total. The oldest release still covered is Debian 9, from 2017,
  supported until 2027.
- [12:50] Triage: an automated feed imports new CVEs into a queue. People check which Debian versions are affected by
  finding the commit that introduced the flaw, then whether Debian's build is really affected (architecture, build
  options). About 40,000 CVEs were published in 2024.
- [15:20] Embargo: distributions learn about serious flaws in private (the best-known private list is hosted at
  Openwall) so fixes are ready on disclosure day. Assume one is always in progress.
- [17:00] The security tracker website shows, per package, open, resolved and "unimportant" issues, and per CVE which
  releases are affected, the fixed version and notes explaining decisions. It also tracks issues without a CVE ID.
- [18:00] Backporting: the fix arrives under the old upstream version with a Debian suffix such as "deb12u1", because
  a new upstream version could break users' setups.
- [19:45] Two delivery routes. Serious fixes get a DSA and come at once through the security repository, which is on
  by default. Lesser ones go through proposed-updates and reach users at the next point release, roughly every two
  months. Testing and unstable have no formal security support but are usually fixed quickly.
- [23:05] Reasons not to fix: the fix is riskier than the flaw; it is not important; it is not a real vulnerability
  (for example a fuzzing result that cannot be reached from outside); or the upstream fix removes a feature, which
  Debian will not do in stable unless the flaw is severe.
- [26:10] Known weakness: the tracker sometimes marks binaries as affected when only the source contains the flawed
  code. A fix was implemented at the conference and awaits review. The speaker measured about 20% such false
  positives on the Debian container image.
- [28:55] Numbers for 2024: of about 40,000 CVEs, only a few hundred were covered by DSAs for stable (the exact
  figures are garbled, UNCERTAIN); in the US agency CISA's list of flaws known to be exploited (KEV), at least 93
  entries were for non-Debian products and 56 were left that matter to Debian. He adds that CISA has sometimes taken
  three or four months to list a flaw, and that CVEs outside the list still matter.
- [31:00] How to investigate: start at the tracker, follow its links to NVD and news, check the package changelog if
  the tracker lags by a few hours, look at mitigating factors, and distrust upstream text such as "affected versions"
  or "upgrade to X": unlisted old versions may still be affected, and Debian backports instead.
- [31:30] Spotting the serious ones: they reach the tech news fast and often get a name and logo. They were usually
  under embargo with Debian involved, so the fix is normally already published when the news appears.
- [34:50] On other distributions: ones built on Debian pull their fixes from Debian, but some miss fixes or take too
  long, and users notice only when it is too late. He says the well-known ones are fine.
- [35:30] Good practice: update often (unpatched machines are a bigger risk than zero-days); know when a reboot or
  service restart is needed, because a running process keeps the old code in memory; be aware that plugins and
  extensions from outside Debian change your risk; remove software you installed and do not use.
- [38:50] Q&A: Debian used to fix fewer CVEs than some other distributions and may now be level; he wants fewer open
  and falsely reported CVEs, above all for container images. Which architectures get ELTS depends on what Freexian's
  customers ask for.
- [40:30] Q&A: scanners that guess from version banners are wrong; good scanners read the tracker's machine-readable
  data. Upstream projects can become a CNA (an organisation allowed to issue CVEs) to stop junk CVEs, as curl,
  Python and the Linux kernel did.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep the security tracker JSON as the source of truth for the CVE gate, with Trivy fed by a VEX file made from it | Take (we already do this) | Update pipeline, scan gate | This is exactly what the speaker tells scanner vendors to do; version guessing gives false alarms. |
| Make a new DSA for a package in our image the trigger for a release build | Adapt | Security nightly, snapshot picker | DSAs are the small set (hundreds, not tens of thousands) that Debian itself rates urgent. The speaker warns that distributions built on Debian sometimes pick up fixes late; we are one, so the time from DSA to our release is worth measuring (our note). |
| Add the CISA KEV list as a priority flag in the scan report | Adapt | Scan gate, release notes | A cheap "known exploited" signal; the speaker warns it can lag by months, so it raises priority and never lowers it. |
| Expect "no DSA" fixes to arrive in bulk at each point release; plan a snapshot bump after every point release | Take | Pinned snapshot, release calendar | Explains why some open CVEs close only every two months; do not chase them one by one. |
| After a RAUC update the box reboots, so OS fixes take effect; check the same for kits and k3s app images | Adapt | Kits, Market apps, k3s | Updated files do not help while old processes run; containers and kits are outside Debian's backport process (our note). |
| Write down the support window for trixie and when we move to the next release | Take | Roadmap, docs | Three years of security team support, then LTS; we should not rely on ELTS for a new product (our note). |
| Watch the tracker's source-versus-binary fix | Watch | VEX generation | When it lands, our open-CVE count should drop without any change on our side. |
| Becoming a CNA for OneMind | Not for us (yet) | Project governance | Only worth it once outside researchers file CVEs against our own code. |

## Debian packages, tools and commands named
- Debian security tracker — website and git data with Debian's verdict per CVE, also machine-readable — Debian service
- Security repository (stable-security) — where DSA fixes are published — enabled by default
- stable proposed-updates — repository holding fixes queued for the next point release — optional to enable
- DSA / DLA / ELA — advisories for stable, LTS and ELTS
- Freexian ELTS repository and tracker — extended support outside Debian's own infrastructure
- NVD, CVSS, CWE, CISA KEV — outside databases and scoring schemes
- GitHub advisories; Rust and Go advisory databases — alternative sources
- curl, rsync, xz, wireshark, vim, bash, openssh, firefox — packages used as examples
- A script by the speaker that produces the 2024 statistics — linked from his slides, name not spoken

## Open questions and things to verify
- The speaker's surname and the name of the embargo mailing list were garbled (UNCERTAIN); "Freexian" was heard as
  "friction".
- The counts (255 DSAs, 246 CVEs fixed, "5%", 93 and 56 in KEV) were read quickly and may be misheard (UNCERTAIN).
- Has the source-versus-binary change been merged into the tracker since the talk?
- A point release roughly every second month is the speaker's observation of recent years, not a promise.
- Our own check: LTS does not cover every architecture; confirm arm64 coverage before promising five years (our note).
- Our own check: does our nightly job tell apart "fixed in security repository" from "waiting for point release"?

## One line from the talk
"A lot of CVEs are just noise as well."
