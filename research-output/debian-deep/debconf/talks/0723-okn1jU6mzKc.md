<!-- SPDX-License-Identifier: Apache-2.0 -->
# Building Linux distributions for fun and profit

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=okn1jU6mzKc |
| Event and speaker | DebConf20 (held online in 2020). The speaker introduces herself as Marga, a Debian developer, chair of Debian's technical committee, and an engineer at a Berlin startup heard as "Kimfolk" (almost certainly Kinvolk, the makers of Flatcar Container Linux). |
| Length | 46 minutes |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — no new tool, but a first-hand comparison of three ways to run a Debian-based fleet, and strong support for our A/B update design |

## The answer first

This is a career talk with lessons, not a how-to. The speaker has run a Debian-based distribution at three sizes: about 300 office PCs, tens of thousands of Google workstations, and a container OS with a read-only system and A/B updates.

Her conclusion on updates matches what OneMind already builds: two system slots with automatic fall-back removes the "bad upgrade broke my machine" problem. The most useful thing to copy is from her Google years: every update run reports what it did, the team reads the failures each morning, and each fix becomes a new automatic test.

## What the talk says

- [00:23] The speaker has used Debian since 2000 and has been a Debian developer for about 15 years. The talk is her story first, then the lessons.
- [02:07] First job (a family company in Argentina, from 2003): old PCs reused as "thin clients" (a small machine that only shows the screen while a stronger machine runs the programs). The fleet grew to 300–350 computers with a team of two to five people.
- [04:23] Looking back, that setup was already a "Debian derivative" (a distribution built on Debian) in all but name: an internal package repository with patched or home-made packages, and all settings kept in Puppet (a tool that pushes the same configuration to every machine).
- [05:14] How she joined Debian: careful bug reports first, then a DebConf in 2004 showed her that package maintainers are ordinary people. The Debian Women project helped her start.
- [08:23] From 2012 she worked on Google's internal workstation distribution. A team of about 12 looked after tens of thousands of machines, more than 5,000 per person. At that size everything must be automatic: configuration, upgrades, health checks, log collection, and a reinstall that asks the user nothing.
- [10:47] Automation only works with tests. A broad test suite let the team push changes to the whole fleet every week.
- [12:25] The Google distribution first followed Ubuntu's long-term releases (it was called Goobuntu, heard as "GUBuntu"). Moving a huge fleet from one release to the next every two years was painful. She pushed for a "rolling release" (small updates every week, no big jump) that tracks Debian testing. In 2017 it was renamed gLinux.
- [14:45] In 2020 she moved to the startup and works on Flatcar Container Linux, a system made only to run containers. It descends from CoreOS, which came from Chrome OS, which came from Gentoo. Work moves in weeks there, not quarters.
- [16:49] In Flatcar the /usr partition (where the system's programs live) is read-only and there is no package manager at all. You can change settings in /etc and add software as containers, but you cannot change the system itself. Limiting for a person, ideal for a container host.
- [18:12] Lesson one, automation has a price. Compare the time to write and debug a script with the time it saves, times how often it will run before it is out of date.
- [20:03] Upgrades at three sizes. Small company: an "optimistic" script covered the common steps and a person fixed whatever broke. Google: an in-place upgrade tool written to be "pessimistic" (it assumes each step can fail and carries known repairs plus general healing steps). It reached about 95% success with no human help, even across the jump from Ubuntu to Debian testing.
- [23:47] What made that possible: an automatic test battery that ran the upgrade from many starting states, and automatic reports from each machine. The team checked a dashboard of failures each morning, added a fix, and the user could run the tool again from where it stopped.
- [26:15] Flatcar's way: two system partitions, A and B. A new release is written to the unused one. If the new one fails to start, the machine goes back to the old one. Problems still happen, but the machine keeps working.
- [21:18] Before that tool, Google moved between long-term releases by a fully automatic reinstall that each user started themselves before a deadline; users disliked it because they lost their own software and settings, which is why the in-place tool was built.
- [27:42] Lesson two, priorities. There is always more work than time. At the small company, invoicing came first; at Google, how many people a problem hit and how badly; at Flatcar, security comes before everything. Tell a bug reporter honestly when you will not get to their bug.
- [32:50] Debian tries to serve everyone, so each package maintainer sets their own priorities. That makes Debian a good base for a specialised system, but someone has to make the choices so it works out of the box.
- [34:33] Her view of the trend: distributions matter less. Language package stores (PyPI, RubyGems, npm), program add-on stores, and containers, snaps and flatpaks all go around the distribution. Faster, but with less quality control and weaker security updates.
- [37:53] Ideas for Debian: tools to update what is inside containers, tracking of what was installed from where, sharing duplicate files between containers, and allowing minimal images without packages marked "essential" (for example apt or Perl) when the image will never install packages.
- [41:37] In questions she says Debian would need to become more "immutable" (unchangeable while running) to be a good base for Kubernetes hosts, and that she knew of no Debian-based equivalent at the time.
- [29:48] Hardware lesson: Linux laptops brought Wi-Fi, touchpad, battery-drain-in-suspend and odd-resolution screen problems. They were a small share of the fleet, but the team had decided to support them, so they stayed a priority.
- [42:06] Weekly releases at Google went out only if the full test suite passed, on real hardware and on virtual machines.
- [43:32] In questions: she wrote the system that took in new packages from Debian testing. Each package was built, then tested, and entered the next weekly release only if the tests passed. It was never published because it depends on Google's internal software.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep the read-only root with A/B slots and automatic fall-back as the only update path | Take (we already do this with RAUC) | OS image, updates | The talk's strongest point: this design removes hours of recovery work per bad update. It confirms our choice. |
| Have every update attempt send a short result record (version from, version to, slot, pass or fail, reason) to the owner's hub, and review failures as a routine | Adapt | Update agent, hub dashboard | This is what took Google's upgrade tool to about 95% hands-free. Our fleet is the owner's own boxes, so the report must stay on the owner's hub, not go to us. (our note) |
| Add "upgrade from an older release" cases to the QEMU battery: start from each release we shipped, update to the new one, check health | Take | Testing (T1–T5 batteries) | The talk credits a battery of upgrade tests from many starting states. A/B makes this cheap for us to test. |
| Turn each field update failure into a new test before fixing it | Take (matches our bug loop: failing test first) | Live pipeline | The speaker describes: failure found in the reports, fix added to the tool, user reruns. Writing the test first is our own rule. (our note) |
| Gate every refresh of our pinned Debian package snapshot behind the boot battery: new package set in, build, test, and only then into the next release | Take | Image build, testing | This is the intake system she describes from Google [43:32]. How far our snapshot bump already does this is to be checked. (our note) |
| Do the automation maths before building tooling: hours to build versus hours saved times number of uses | Take | How we plan work | A plain rule that stops over-building for a fleet of a few boxes. |
| Say clearly when a reported bug will not be fixed soon | Take | Issue handling | Honest answers let the reporter plan around it. |
| Minimal images without "essential" packages such as apt or Perl | Watch | Image build | Still only an idea in the talk. Our image keeps dpkg data for the SBOM and CVE scan, so removing these needs care. (our note) |
| A Flatcar-style system with no packages at all | Not for us | Image build | We chose Debian packages inside a read-only image (Debian native first). The talk shows the other route works, at the price of leaving the Debian package world. |

## Debian packages, tools and commands named

- Debian stable, Debian testing — the release channels; the Google distribution moved to tracking testing.
- Puppet — configuration management tool; the talk does not say whether it is in Debian.
- apt — Debian's package installer; named as something a frozen image may not need.
- Perl — language that Debian's base system depends on; same remark.
- Cinnamon (heard as "Cinema") — desktop environment the speaker packaged for Debian.
- Flatcar Container Linux, CoreOS, Chrome OS, Gentoo — the container OS family; not Debian.
- Lokomotive (heard as "Locomotive with a K") — the startup's open source Kubernetes distribution; not Debian-based.
- Tectonic — CoreOS's earlier Kubernetes product, named in a question.
- Docker, snap, flatpak — container and app bundle formats; named as trends.
- PyPI, RubyGems, npm — language package stores outside the distribution.
- Ubuntu LTS releases (Lucid, Precise, Trusty) and Debian releases (Potato, Stretch, Buster) — named in the history.

## Open questions and things to verify

- The company name was heard as "Kimfolk"; Kinvolk is the likely name. UNCERTAIN from the audio alone.
- The speaker's full name is not given in the transcript, only "Marga".
- The 95% success figure is given as a round number ("around 95%", later "more than 95%") with no data shown. Treat it as an order of size.
- She expands "GA" in a way that may be a slip or a mishearing; the exact wording is UNCERTAIN.
- Since 2020 the field has moved: Debian-based image and A/B tooling now exists (our note). Her statement that she knew no Debian-based immutable Kubernetes host is a 2020 view.
- The talk does not say how the Google update reports were collected. For OneMind the design question is how to do this with no outside account and no data leaving the owner's boxes. (our note)

## One line from the talk

"Automation is not enough if it's not complemented with robust and thorough testing."
