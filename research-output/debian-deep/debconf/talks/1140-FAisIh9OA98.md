<!-- SPDX-License-Identifier: Apache-2.0 -->
# 2 Years of Work of Paid Contributors in the Debian LTS Project

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=FAisIh9OA98 |
| Event and speaker | DebConf16 (from the archive link in the transcript header); speaker introduced as Raphael, who runs the company that pays the contributors |
| Length | 45 min |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — good background on how Debian keeps old releases patched, but it is about money and team rules, not technology we can wire in |

## The answer first
This talk explains how Debian LTS (Long Term Support) gives a Debian release five years of security fixes, and how a paid team made it work. It gives OneMind little to build. It does help us understand what "security support" means for the Debian 13 base we sit on, and what to expect after the normal support ends.

## What the talk says
- [01:20] LTS means five years of security fixes for each Debian release, so users can skip one release when upgrading (for example go from 7 straight to 9).
- [01:59] To make this possible the team limited the scope: fewer CPU architectures and some packages left out. LTS is its own team, separate from the main security team, with a few people in both.
- [03:30] Companies that want to keep servers longer pay into a common pool run by one company. That company turns the money into work hours and pays contributors against monthly reports. About 40 sponsors at that time.
- [04:34] The daily workflow uses the shared security tracker. Each known flaw (CVE) is marked: needs a fix, not affected, too minor to fix, package no longer supported, or already fixed. Fixes get a version suffix, are uploaded to the security archive, and announced as a "DLA" (the LTS version of a security advisory).
- [07:30] Testing is the hardest part, because people patch software they do not know and many packages have no test suite.
- [08:48] Over two years there were more than 500 uploads. Paid contributors did most, package maintainers second, the security team third. At [12:55] funding was 135 hours a month.
- [13:56] When Wheezy took over as the LTS release, updates moved to the normal security archive, so users did not need to change their sources list. The downside was weak integration with tools such as the package web pages [14:43]. Two more architectures (armel and armhf) were added at a sponsor's request [15:38].
- [16:28] For packages whose own upstream no longer supports them (Xen, and one more), the team asked outside companies to maintain a branch. The speaker called this an experiment with no good workflow yet.
- [17:49] Rules to avoid money trouble: public monthly reports, a private ledger for the paid team, open rules to join [22:45], hours split evenly, a minimum of about eight hours each if there are too many people [25:06], and always involving the package maintainer [27:35]. Q&A covers the "bus factor" [34:37] and whether Debian itself should hold the money [41:00].

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Know that Debian 13 gets about five years of fixes in total (our note: Debian 13 LTS should follow the normal security period) and plan our image rebuilds around that | Watch | Image build, update channel | Our pinned snapshots must still pick up security fixes, so we need a rebuild routine |
| Use the same sorting of CVEs (affected, not affected, ignore, fixed) in our scan gate | Adapt | CVE scan gate (Trivy) | Gives a clear way to record why a finding is accepted |
| Funding model and paid team rules | Not for us | none | We are not running a support service |

## Debian packages, tools and commands named
- Debian security tracker (shared text file of CVE status)
- dla-needed.txt (list of packages waiting for an LTS fix), data/CVE/list
- DSA and DLA advisories (Debian Security Advisory, Debian LTS Advisory)
- security.debian.org (the security archive)
- mutt (mail client used to send the announcement)
- ledger (plain-text accounting tool, used for the hours)
- Packages named as extra LTS scope for Wheezy: xen, qemu, firefox (iceweasel, heard as "iSdov"), libav, libvirt, zabbix (spellings UNCERTAIN)

## One line from the talk
"The world did not end yet."
