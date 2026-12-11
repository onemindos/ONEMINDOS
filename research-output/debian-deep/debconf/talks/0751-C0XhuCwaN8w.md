<!-- SPDX-License-Identifier: Apache-2.0 -->
# Retour d'expérience : mise à jour de milliers de terminaux Debian (Lessons from upgrading thousands of Debian devices)

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=C0XhuCwaN8w |
| Event and speaker | The speaker says he has been in Debian since 2004, a Debian Developer since 2008, has worked on "Debian Sœur" since 2012 (UNCERTAIN, probably debian-installer), and runs a Debian consulting company. The archive file name in the transcript header points to Mini-DebConf Toulouse 2017 and Cyril Brulebois. |
| Length | 54 min |
| Area | update |
| Transcript source | local speech-to-text, French (errors in names and terms are possible) |
| Worth for OneMind | 3 — a real field story of upgrading about 2,500 remote boxes; it confirms our image-based design and gives good rollout rules |

Language: the talk is in French. This summary is in English.

## The answer first
A company had about 2,500 remote x86 network boxes still on Debian 6, long out of support. Hand-run maintenance had made almost every box slightly different, and a written upgrade checklist failed twice in testing, once cutting off SSH for good.
What worked: measure how boxes differ, push them back to one standard, automate each step with checks (Ansible), pre-download packages, and upgrade only to frozen, tested repository snapshots.
For OneMind, the big lesson is that our read-only image plus RAUC A/B updates removes most of this pain by design. The one thing to add: every update must be tested against a frozen snapshot and rolled out in waves, and must never risk the box's remote access path.

## What the talk says
- [00:34] The job: plan the upgrade of more than 2,500 fairly similar remote devices. Four parts: Debian background, the Debian 6 to 8 migration, automation, and a conclusion.
- [05:03] Debian's release cycle: unstable, then testing, a freeze, a new stable about every two years. The old stable gets about one more year of support. Security fixes arrive at any time; point releases (small stable updates, for example 9.0 to 9.1) come every one to three months.
- [08:54] He was hired for a 7 to 8 upgrade, then found the boxes were on Debian 6, already unsupported for months.
- [09:47] The fleet: x86 boxes, 32-bit and 64-bit, base Debian plus in-house packages for networking. A "master" image is copied to disk, then each box is provisioned (IP address, customer number, logins). After that, 5 to 10 people maintained boxes by hand over SSH, each with their own favourite tools.
- [12:20] Hard rules: the sites are remote, SSH is the only way in, and losing SSH means a person drives out to swap the box. A service outage of an hour or two is fine; losing control of the box is not.
- [14:20] Step 1, make the fleet uniform. Ansible was used only to collect data: installed packages with versions, the list of files in /etc, and symlinks. Each output was checksummed and boxes were grouped by checksum.
- [16:22] Result: many "snowflakes". One group of 1,410 identical boxes, then smaller groups, and 145 groups of fewer than 10. Causes: two architectures, several master image versions, backports pulled at different times, security updates applied or not, tools installed by hand.
- [18:32] He wrote a filter listing allowed versions per package, and what to install or remove everywhere, agreed with the maintenance team. Repeating collect, compare, fix brought 167 groups down to 2 (one per architecture). Old init script links in /etc/rc*.d had to be ignored with wildcards [21:27].
- [22:55] Fix actions are kept and re-run later, because some boxes sit behind flaky ADSL and miss a window, and new boxes still in boxes carry the old image.
- [23:53] Step 2, the upgrade path: read the release notes first, remove obsolete and local packages, review in-house packages, then go 6 to 7, reboot for the new kernel, then 7 to 8. Never skip a release: installing a new udev on an old kernel stops everything.
- [26:23] Checks: save the package list at each stage, and read APT's term.log (the log of everything printed during the upgrade).
- [30:37] Test ladder: VM first, then a physical lab box that is fully provisioned (this found extra bugs), then production with the maintenance team standing by. Rollout went one box, then a few, then tens, then the rest [33:47].
- [26:54] Testing in a VM (libvirt, with a second network card) was cheap and gave easy snapshots to roll back to. A real bug turned up: ulogd2 tried to take over a config file owned by ulogd without the needed package relationship (Breaks/Replaces). Fix: a fake "ulogd" package made with equivs, so an in-house package's dependency stayed satisfied.
- [29:08] Also: apt-get autoremove to keep the image from growing; decide for each config file prompt whether to keep the local or the new version. The tc traffic tool crashed mid-upgrade, which was fine because SSH stayed up.
- [32:26] The written procedure took 1-2 hours per box and had many steps. A developer told to follow it like a robot skipped a step; autoremove then removed init-system-helpers and with it openssh-server. Remote access lost.
- [34:51] A maintenance person skipped whole paragraphs; he noticed warnings before rebooting, so it could be fixed by hand, but it cost half an hour to an hour for 2-3 people. Conclusion: a text procedure does not scale.
- [35:52] Step 3, Ansible playbooks: each step checks that the previous ones succeeded, stops on any error, can resume after a network drop, runs in parallel, and reports green or red. Later upgrades were added as dated steps.
- [38:10] For slow sites, all needed .deb files were bundled and copied ahead while the box still worked; the upgrade then ran fully local.
- [39:00] The target moved: during months of careful rollout, Debian 8 point releases changed and the procedure broke. Fix: private repositories built with reprepro holding validated snapshots of Debian, Debian security and in-house packages, created daily by cron, identified by date. reprepro synced only the already-validated package list, not the whole archive [48:03]. Boxes move from one tested snapshot date to the next.
- [44:00] Q&A: the first phase took about 5 + 3 days.
- [47:30] Tools installed on boxes during development: apt-forktracer (UNCERTAIN, heard as "APT for Tracer") and aptitude ("aptitude why" shows why a package is installed). He prefers apt-get to aptitude [49:50].
- [48:35] Plain remove can also drop in-house packages that depend on the removed one, so they used Essential: yes packages, which then changed the vim upgrade path from Debian 8 to 9 (not yet reported as a bug).
- [51:07] A central Ansible server is used because the maintainers mostly run Windows.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Ship the whole OS as one read-only image and update it as a whole with RAUC A/B and rollback | Take (we already do this) | Image, RAUC updates | Removes the "snowflake" problem and the skipped-step problem at the root. |
| Tie each update release to one frozen snapshot.debian.org timestamp and test that exact image before rollout | Take (we already do this, via pinned snapshots) | Image build, update channel | The talk's update broke because Debian moved under a months-long rollout. |
| Roll out in waves: lab box, then a few, then tens, then everyone, with a stop on failure | Adapt | Update channel, TUF metadata | His staged rollout caught fatal bugs before the fleet. Our channel metadata can gate waves (our note). |
| Make the health check after an update include "remote access still works" (mesh, SSH or gateway reachable) before the new slot is marked good | Adapt | RAUC health check, WireGuard/Headscale | Losing remote access was the one unacceptable failure in the talk. |
| Download the full update bundle first, verify it, then install offline | Take | RAUC, offline packs | Same trick he used for weak ADSL links; fits field boxes. |
| Collect a small fingerprint per box (image version, changed files in writable /etc overlay) and compare across the fleet | Adapt | Go daemon, hub | Shows drift early; our writable state is small, so this is cheap (our note). |
| Hand-run multi-step upgrade checklists | Not for us | Operations | The talk shows they fail; we automate. |
| Use equivs for "fake" packages only as a last resort in our own .deb kits | Watch | Our .deb packages | A useful escape hatch when a dependency blocks an upgrade, but it hides real problems. |

## Debian packages, tools and commands named
- Ansible — agentless automation over SSH — talk does not say if in Debian.
- dpkg -l — lists installed packages and versions — in Debian.
- apt-get update / upgrade / dist-upgrade / autoremove — package upgrade commands — in Debian.
- /var/log/apt/term.log — APT's record of upgrade console output — part of APT.
- reprepro — tool to run your own Debian repository with snapshots — recommended over apt-ftparchive.
- apt-ftparchive — older repository tool — speaker advises against it.
- equivs — builds dummy packages to satisfy dependencies — in Debian.
- ulogd, ulogd2 — netfilter logging daemons; the conflict example — in Debian.
- udev — device manager; reason not to skip a release — in Debian.
- init-system-helpers, openssh-server — removed by mistake in the failed run — in Debian.
- dnsmasq-base, module-init-tools, iproute (UNCERTAIN), tmux, strace (UNCERTAIN, heard as "Estras") — examples of version drift or hand-installed tools — in Debian.
- tc — traffic control tool (part of iproute2, our note) — crashed during upgrade.
- aptitude (aptitude why) — alternative package manager; shows why a package is installed — in Debian.
- apt-forktracer (UNCERTAIN) — finds packages not from official sources.
- libvirt — VM manager used for test runs.
- cron — runs the daily snapshot job.
- Puppet — mentioned as the speaker's earlier automation tool.

## Open questions and things to verify
- From 2017: tools and release behaviour have changed. Debian now also has LTS and ELTS beyond the one-year oldstable window (our note).
- Our A/B update health check: does it already test remote reachability (mesh up, gateway answers) before committing the slot? Verify in the RAUC health-check code.
- Do we ever do in-place apt upgrades on a box (for example kits)? If yes, the conffile-prompt and autoremove lessons apply directly.
- "APT for Tracer" is probably apt-forktracer; "Estras" probably strace. UNCERTAIN.
- The Essential: yes plus vim upgrade bug was not yet reported at talk time; outcome unknown.

## One line from the talk
"on passe de N à N plus 1 et pas N plus 2" (go from N to N+1, not N+2)
