<!-- SPDX-License-Identifier: Apache-2.0 -->
# How we maintain 1000+ servers: from security updates to newer Debian releases

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=pQw4Iw8gsN0 |
| Event and speaker | DebConf25 (the archive link names it). Speaker: Jeremy Lecour (spelling as heard) of Evolix, a French company that manages servers and infrastructure with free software; a co-speaker (Grégory, surname garbled) could not attend |
| Length | 43 minutes |
| Area | update |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — a clear, real-world fleet update routine; we update whole images, not packages, but the "freeze what you announced, roll in waves, watch closely" ideas carry over |

## The answer first

A small team keeps about 1,000 Debian servers patched with plain shell scripts, Ansible and a multi-window SSH tool, not a magic product.
Their core trick: decide on Tuesday exactly which packages will be installed, pre-download them, and on Thursday install only those, in waves of about 128 servers, with a human watching.
OneMind ships whole signed images instead of single packages, so most of the apt mechanics do not apply to the box.
The most useful thing to take: the discipline around a release. Announce exactly what will change, freeze it, roll out in waves with tighter monitoring, and make "do nothing" the default unless a human switches it on.

## What the talk says

- [01:04] Evolix runs about 150 clients and a little over 1,000 servers, almost all Debian, from single servers to customers with 80. Workloads are web (PHP, Java, Python), databases, mail and storage.
- [03:15] They still run some very old Debian releases (7 and 8) that will never be upgraded; over 60% are on stable or oldstable. They use official Debian and Extended LTS (security support for old releases, not explained in the talk) repositories, their own mirrors, and a small own repository. They almost never build from source.
- [05:24] Options they rejected as the main method: SSH by hand (does not scale), unattended-upgrades (automatic security installs; set and forget, so a bad update hits many servers at once), fully automatic Ansible runs (too disconnected from the operator), and apt-dater (a fleet update tool; useful, but does not scale to dozens at once).
- [06:37] Rule: automate the boring parts (refresh package lists, download, disk-space checks) but keep a human in control during the risky part. Real setups have ordering needs, such as never upgrading both load balancers at once.
- [09:08] Major upgrade = new Debian release (about every two years). Reasons to do it: new features, speed, better security defaults, and staying covered by the security team. They also often set up a new server and migrate the service; this talk covers only upgrading the same server in place.
- [10:30] Process: nag the client for a date, test on staging first, a 1-2 hour window with a maintenance page, then hand back to the users to check. Each release upgrade has its own page on their public wiki, built from the Debian release notes and the NEWS files of key packages.
- [13:03] Step 1 (automated, Ansible): a "dump server state" script saves a copy of /etc, the installed package list, running services, containers, VMs, firewall rules and open ports, a few megabytes as a reference point. Then apt prep: remove package holds, disable backports, move to the new deb822 sources format, switch to the non-free-firmware section on bare metal, and the cloud kernel on VMs.
- [14:47] Step 2 (manual): download everything first, then upgrade in small steps (no new packages, then new packages, then the full upgrade), keeping old config files so no questions are asked.
- [15:21] Step 3 (automated): config changes, such as splitting the SSH server config into drop-in files, which OpenSSH now supports. Step 4 (manual): reboot right away to catch surprises such as a renamed network interface, then sort out leftover config files.
- [17:39] Minor upgrades = security fixes and point releases inside one release, plus urgent data packages like tzdata and ca-certificates. They warn that some point releases carry new upstream versions (PostgreSQL, MariaDB), which sometimes break things.
- [19:29] Weekly rhythm: Tuesday morning prepare and notify clients (list of packages and services to restart, with a chance to postpone); Tuesday afternoon about 200 non-critical servers; Thursday evening the critical ones; Friday morning the rest. One to three times a month.
- [21:00] Emergencies (a zero-day with a fix): a dedicated Ansible playbook runs apt install with the only-upgrade option, which updates a package only where it is already installed. Typically within 24 hours, as fast as 30 minutes.
- [21:48] Freezing: a weekly script, switched on or off from a central URL by a human, makes apt use a separate state directory and pre-downloads the packages. On the day, apt runs with no download and no removal, so only what was announced gets installed.
- [23:11] Operators use Cluster SSH (cssh) or a similar tool to drive 16 terminals at once, up to eight batches (128 servers) per wave, pausing between waves. Alerts go straight to the person upgrading, with faster checks.
- [28:19] needrestart in batch mode lists services still using old libraries (such as glibc or OpenSSL) and whether the kernel changed; they do not handle reboots after minor upgrades in this talk. At [29:22] the script commits /etc to a local Git repository, an etckeeper-like step, so every change is traceable.
- [30:35] Numbers: minor upgrades take about an hour for 1,000 servers; major ones about 1,000 hours for 1,000 servers. The speaker's per-server-per-year figures (90 seconds and 30 minutes) do not match those totals, so treat them as UNCERTAIN.
- [31:40] Q&A: package rollback works for minor upgrades (the old .deb is usually still in a local cache, and snapshot.debian.org works again, [38:00]); a release (major) rollback is not possible and they have never needed one. For virtual machines they sometimes cut the DRBD disk mirror as a cheap snapshot [33:30], or take a normal VM snapshot. New servers: netinst ISO, mostly preseed (FAI also tried), then Ansible [39:20]. Monitoring: Icinga 2 [40:18]. Routers and firewalls use OpenBSD [42:07].

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Roll releases out in waves with a pause between them | Take (we already do this) | Update channel (TUF "rollout" percent, pause) | Their waves limit a bad update to about 100 servers; our staged rollout (10, 50, 100 percent, with pause) does the same per box (our note) |
| Announce exactly what changed before a release (package diff, services affected) | Adapt | Release notes generated from the SBOM diff between images | They give clients the list and a chance to postpone; our owners should see the same before an update (our note) |
| Freeze the release contents once announced | Take (we already do this) | Pinned snapshot.debian.org timestamp per build | Their custom apt state is a home-made version of our pinned snapshot |
| Save a small "box state" dump before an update | Adapt | onemindd before RAUC install; recovery kit | Their dump-server-state is cheap and gives a reference when something breaks after an update (our note) |
| Tighter health checks during the first hours after an update | Adapt | RAUC health gate and heartbeat | They raise alert frequency during upgrades; we could watch new-version boxes more closely |
| Fast emergency path for a zero-day fix | Watch | security-nightly pipeline, rollout set to 100% | Their 30-minute path is a good target to check against our nightly build time |
| unattended-upgrades, needrestart, apt-dater on the box | Not for us | — | Our root is read-only and updated as a whole image, so in-place apt upgrades do not happen on a box |
| Split config into drop-in files (sshd_config.d) | Take | Image config files | Drop-ins let our own settings survive package updates without editing Debian's files (our note) |

## Debian packages, tools and commands named

- apt / apt-get — Debian's package tool; options named: only-upgrade, no-download, no-remove, fix-missing, a custom state directory — in Debian
- unattended-upgrades — installs security updates automatically — in Debian
- apt-dater — terminal tool to update many hosts (heard as "AppDater"; spelling UNCERTAIN) — the talk does not say if it is in Debian
- needrestart — finds services still using old libraries — in Debian (implied)
- etckeeper — keeps /etc in Git — they use "an equivalent"
- clusterssh (cssh) — type into many SSH terminals at once — the talk does not say; a second tool was heard as "Xpaint" (UNCERTAIN)
- Ansible — configuration automation — the talk does not say
- deb822 sources format, non-free-firmware section, cloud kernel — Debian features they adopted
- tzdata, ca-certificates — time zone data and trusted certificates — Debian packages
- LXC — system containers, used to keep old PHP versions — the talk does not say
- DRBD — disk mirroring between machines — the talk does not say
- preseed, FAI — automatic Debian installation methods — named as tried
- Icinga 2, Nagios — monitoring tools
- snapshot.debian.org — archive of every past package — "working again"
- Debian Extended LTS — security support repositories for old releases

## Open questions and things to verify

- The talk does not cover reboots after minor upgrades (the speaker called it a different story); OneMind always reboots into the new image, so this gap does not apply to us.
- Their code and slides are said to be in a public repository; the address is not in the transcript.
- The second terminal tool name ("Xpaint") is UNCERTAIN; possibly a different multi-pane terminal.
- The share of servers per Debian release was shown on a slide; exact numbers are not in the transcript.
- (our note) Worth checking: do our release notes to owners list which apps or services will restart? That is the part clients valued most.

## One line from the talk

"Keep your servers and workstations updated all the time if possible."
