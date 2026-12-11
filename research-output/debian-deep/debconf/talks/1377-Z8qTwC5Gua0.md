<!-- SPDX-License-Identifier: Apache-2.0 -->
# Debian Long Term Support

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=Z8qTwC5Gua0 |
| Event and speaker | DebConf14 (named in the archive link of the transcript header); the speaker is not named in the talk |
| Length | 27 min |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — lowered from 3: a 2014 snapshot of a brand-new, Squeeze-only programme; the lasting lessons are the trade-offs of long support and open uploads, not the details |

## The answer first
In 2014 Debian started "LTS" (long term support) for the Squeeze release: two extra years of security fixes, funded partly by companies, covering only two CPU types. For OneMind it is background for our "how long do we back a Debian release" question, and a warning about fixes that need whole new upstream versions.

## What the talk says
- [01:37] LTS stretches Squeeze from three to five years of support, until May 2016, in a separate archive suite. It covers only 32-bit and 64-bit x86. Users add one new line to their apt sources.
- [03:45] The programme is organised by a company (heard as "Friesian", probably Freexian, UNCERTAIN). The goal was 160 paid hours a month; about 36 were funded at that point ("I think"). Paid developers do the security updates; sponsors can steer which packages get priority. Only five people had applied, all in Europe, and there was no concrete fundraising plan ([20:24]).
- [05:30] The team keeps its own git repository for bookkeeping and a "find work" script (not public), and shares the security team's SVN repository and security tracker, which lists which fix (CVE) lands in which package version. The tracker did not yet know about LTS ([15:43]). The security team as a whole does not take part in LTS.
- [06:44] Any Debian developer may upload, with no review queue and no staging suite, to keep entry easy. A mail announcement is sent by hand.
- [07:10] Some packages are marked unsupported (a list shipped in a security-support package). Some are only fixable by moving to a newer upstream version, such as PHP 5, Tomcat and the browser.
- [16:15] LTS scope is wider than normal security: minor version upgrades can happen, which may change behaviour (PHP 5 was the example). Postgres was named as a package the security team had allowed minor upgrades for ([22:28]). Someone asked for a clear written policy on this.
- [18:15] An audience member said unrestricted uploads would push him to stay with Ubuntu. The speaker called the risk theoretical so far (all uploads good) and gave his own opinion that this should change ([19:57]).
- [25:00] No fixed end date was promised for the next one (Wheezy), since it depends on the next release date. Roughly five years total was the plan.
- [13:24] Someone asked why LTS is a separate suite rather than taking over the old one. The speaker kept it separate so users opt in, since he reviews LTS packages by hand before applying them; the cost is touching each system once.
- [09:08] Security support had been dropped for some packages before the normal end of support, when fixes could no longer be backported.

## What OneMind should do with it
| Action | Verdict | Part of our OS | Why |
|---|---|---|---|
| Decide and publish how long we support each OneMind release on top of a Debian release | Adapt | Release plan, NEXT-MAJOR-RELEASE notes | (our note) Debian's own security window is the floor; the talk's plan was roughly five years in total, for x86 only at first |
| Do not allow unreviewed uploads into our signed update path | Take | RAUC and TUF update pipeline | The talk shows the exact worry users raised; (our note) our "Opus reviews every merge" rule already covers it |
| Use the Debian security tracker data in our CVE gate | Adapt | Trivy CVE scan gate | (our note) tracker data tells you "fixed in LTS" versus "no fix"; helps avoid false alarms |
| Plan for packages with no backported fix, such as browsers | Watch | Image package list, kiosk and desktop | The talk says some need a whole new upstream version; (our note) pin or replace them rather than stay on old versions |

## Debian packages, tools and commands named
- apt sources.list (adding the LTS suite)
- Debian security support package (list of unsupported packages; exact package name not spoken)
- Debian security tracker and its shared repository
- PHP 5, Tomcat 6/7, Iceweasel, ffmpeg, Postgres, Drupal 6 (as package examples)
- backports (compared as another suite)

## One line from the talk
"no mechanism, no gatekeeping, nothing"
