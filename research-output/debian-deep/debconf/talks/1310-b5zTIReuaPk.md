<!-- SPDX-License-Identifier: Apache-2.0 -->
# The Debian Long Term Support Team: Past, Present and Future

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=b5zTIReuaPk |
| Event and speaker | DebConf15 (from the video archive link); the speaker's name is lost in the garbled introduction; he says the paid LTS offer is run by his own company (heard as "Friction", most likely Freexian, UNCERTAIN) |
| Length | 36 min |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 4 — explains how long Debian keeps a release safe and how CVEs are sorted; this sets our support promise and our CVE gate |

## The answer first
Debian LTS (Long Term Support) stretches security fixes for a Debian release to about five years in total. It covers fewer CPU types and fewer packages than normal security support.
For OneMind this sets the outer limit of how long one Debian 13 based OneMind release can stay safe, and it shows that some packages get no fixes at all.
The single most useful thing: plan our support window around Debian 13's LTS end date, and show box owners which installed packages have limited or no security support.

## What the talk says
- [00:30] The talk has three parts: how the team works, statistics from its first year, and the future (with a separate discussion session later that week).
- [01:20] Goal: extend support for every Debian release to five years, to match what companies expect (the speaker names Ubuntu's offer as the yardstick). Normal support ends one year after the next stable release, about three years in all.
- [02:16] A side benefit: users can skip a whole release, upgrading two releases in one go so downtime comes once every five years. Not officially supported, but it often works on simple servers.
- [02:58] Five years of fixes is hard, unglamorous work. Volunteers prefer new features over backporting (applying a fix to old code). The security team could not take on double the work, but helped start LTS.
- [04:12] To make it doable, scope was cut: only the two most-used CPU types (amd64 and i386; ARM was asked for but not covered), and some packages were excluded because they have too many security bugs or upstream will not cooperate.
- [05:16] Excluded in squeeze LTS: Xen, KVM/QEMU (no virtualization host support, guests only), Rails, and the browsers (Iceweasel, Chromium). The speaker hopes to do better for wheezy.
- [05:51] LTS is a separate team from the security team, with its own mailing list (debian-lts) and IRC channel, different policies and separate infrastructure.
- [06:38] First idea: companies already doing in-house support (EDF, a French power company, pushed for this) would pool their work. Few joined, and their share fell over time.
- [07:28] What worked: companies pay money, and Debian contributors are paid for LTS work. Most of it runs through his company: about 85 euros funds one hour of work. Paid workers must publish a monthly public report before they are paid.
- [10:00] Numbers then: seven paid contributors, about 30 sponsors, over 300 uploads in roughly 13 months (almost one a day), and close to 80 funded hours a month.
- [13:22] Maintainers are now asked first whether they want to make the LTS update themselves. Paid contributors proved more proactive than volunteer companies.
- [15:10] He prefers many small, steady sponsors over one big one.
- [26:56] He caps each paid person at about 20 to 30 hours a month, so no one's living depends on LTS and LTS does not depend on one person.
- [16:04] Future: support more packages (a browser, virtualization). Stop needing a separate "squeeze-lts" line in the sources list: reuse the security archive after the security team leaves a release. A separate suite also adds delay while mirrors catch up.
- [17:23] Hard cases: MySQL 5.1 is no longer supported upstream and the vendor does not say which old versions are affected. Sometimes a newer upstream version is brought in instead, as was done for Wireshark.
- [19:11] The workflow (LTS members check squeeze; security team members check wheezy and jessie): new CVEs (public security bug IDs) go into a text file (data/CVE/list) in the security tracker repository. Each is checked per release. The result is "needs an update" (added to data/dla-needed.txt), "not affected", "ignored" (unsupported or too minor), or "already fixed". The maintainer is told.
- [21:07] To fix: find a patch (upstream best, also Red Hat or Ubuntu), backport if needed, use a "+deb6uN" version suffix. Testing is the hardest part; when unsure they ask the list and users to test before uploading.
- [22:45] Each fix gets an announcement called a DLA (Debian LTS Advisory), made from a template by a script and sent signed to the debian-lts-announce list. Everything is visible on security-tracker.debian.org, linked from the package tracker. Any Debian developer can write to the tracker data.
- [24:31] Q&A: for MySQL, an idea is to keep the old client library but run a newer server that still gets security fixes. He has not tried it and has little spare time; squeeze reaches end of life in February. Usage numbers are unknown because LTS sits on normal mirrors. Hosting companies mostly wanted QEMU/Xen support. Bringing in newer upstream versions is accepted more in LTS than in normal security support.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Publish an end-of-support date for each OneMind major release, tied to Debian 13's regular and LTS end dates | Take | Release policy, update channel metadata | LTS is the real outer limit for our base (our note: check the dates on the Debian LTS wiki) |
| Wire debian-security-support (check-support-status) into the image scan and the box's status screen | Take | CVE scan gate, box UI | Shows packages with limited or ended support, like the excluded list in the talk; our master plan lists it but the image does not run it yet (our note) |
| Keep reading security-tracker.debian.org states (fixed, not affected, no-dsa, ignored, postponed) for the gate and VEX | Take — we already do this (check-security.py, debian-vex.py) | CVE scan gate (Trivy), SBOM | The talk explains where those states come from |
| Make sure our snapshot pins include the trixie security suite for the whole LTS period | Adapt | Image build, snapshot pinning | Since later releases, LTS fixes go into the normal security archive, the change the talk asked for (our note, verify) |
| Treat QEMU/KVM and browser support length as a risk for the desktop and VM features | Watch | Wayland desktop, lab VMs | These were the first things cut from LTS (our note: check the current trixie list) |
| Consider sponsoring Debian LTS (through the paid-LTS company or another sponsor; our note) once we have revenue | Watch | Business, upstream relations | Our product depends on these fixes for its whole life |

## Debian packages, tools and commands named
- Debian LTS — long-term security support team — part of Debian.
- debian-lts, debian-lts-announce — mailing lists — Debian.
- squeeze-lts — separate archive suite used then — Debian.
- security.debian.org — security archive — Debian.
- security-tracker.debian.org, data/CVE/list, data/dla-needed.txt — CVE tracking data and site — Debian.
- DLA — Debian LTS Advisory announcement — Debian.
- bin/gen-DLA (spoken "bin-gan-dla") — script that makes the DLA template — in the tracker repository.
- debian-security-support (spoken "Debian security support package") — lists packages with limited support — in Debian.
- Xen, QEMU/KVM — virtualization — excluded from squeeze LTS.
- Iceweasel, Chromium — browsers — excluded from squeeze LTS.
- Ruby on Rails — web framework — excluded.
- MySQL 5.1 — database — kept but hard to support.
- Wireshark — network analyzer — moved to a newer upstream version.
- OpenSSL, PostgreSQL, NSS, Linux kernel — packages mentioned in passing.
- package tracker — Debian package overview site.

## Open questions and things to verify
- The speaker's name is not clearly stated (the introduction is garbled). The transcript says "Friction" for his own company, probably Freexian; UNCERTAIN.
- All numbers (85 euros an hour, 7 contributors, 30 sponsors, 300 uploads, 80 hours) are 2015 figures and have surely changed.
- The talk predates Extended LTS (paid support beyond five years) and the move of LTS into the security archive; check both for Debian 13 (our note).
- Which CPU types does Debian LTS cover for trixie? Our boxes need amd64 and arm64; the talk only says amd64 and i386 were covered then (our note: verify arm64).
- "Christopher Biddle", "Guyen Kong", "Torsten, Olga" and other names are as heard; UNCERTAIN.

## One line from the talk
"We wanted to extend the support period of all Debian releases."
