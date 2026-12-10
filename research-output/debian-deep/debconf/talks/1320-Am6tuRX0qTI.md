<!-- SPDX-License-Identifier: Apache-2.0 -->
# Debian Package Infrastructure walk through

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=Am6tuRX0qTI |
| Event and speaker | DebConf15 (from the archive address in the transcript header). The speaker is introduced with a name heard as "Andy Bart" (UNCERTAIN spelling): long-time Debian member who worked on quality assurance, then release work, then infrastructure. |
| Length | 28 minutes |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — background on how a package travels through Debian's own servers; we do not run that machinery, but a few of its habits fit our own package and update publishing |

## The answer first

This talk follows one package from "a developer uploads it" to "it is on every mirror and in a stable release". It explains Debian's internal plumbing. OneMind does not run any of it: we take finished packages from pinned snapshots.

The useful part is a handful of design habits for the day we publish our own package repository and update feed: keep one copy of each file and link it into channels, name channels by codename not by "stable", hold stable changes in an approval queue, and use "stop files" to freeze automation during a release.

## What the talk says

- [01:01] The aim: explain the glue between Debian's well-known services. A colleague's summary is that it is mostly a lot of Python and Perl; the speaker adds many shell scripts.
- [02:10] Upload: more and more packages are now sent over SSH to an upload host, which forwards them to the main archive server ("ftp-master"). Anonymous FTP still works. A small program, the queue daemon, moves each upload into a holding folder called "unchecked". Extra upload hosts on other continents date from the days of slow links.
- [03:21] Install, old way: accepted uploads waited in an "accepted" folder and were added to the archive once a day in a big run called dinstall (heard as "deinstall"). If the archive changed in between, the run could fail. Later there were several runs a day.
- [04:32] Install, new way: an accepted package goes straight into the "pool" (the folder tree holding every package file) and is immediately visible on an "incoming" site. That site is now just a view of the archive's database, served from several machines so the main server is not overloaded.
- [05:16] The archive is driven by a PostgreSQL database. Each package file exists once and is linked into every suite that has it. A file with no links is deleted after about a day and a half, so an accidental removal can simply be undone in that window.
- [05:57] Not everything is installed. Brand-new packages wait in a "new" queue; some are rejected (for example an older version than the one already present); uploads with no valid GPG signature are dropped by the queue daemon before any mail is sent.
- [07:07] Extras around the queue: commands can be sent to the queue daemon to delete a wrong upload; a "delayed" queue installs an upload after a chosen number of days; and "policy queues" hold uploads for stable until the release team approves them.
- [08:03] After install: mails go to the maintainer, to the bugs named in the upload and to subscribers. Unstable and experimental are "fast autobuild" suites: building starts as soon as the upload is accepted. The database is copied (write-ahead-log replication) to a mirror host where developers can read but not write.
- [10:22] Mirrors: each archive run triggers a "push". The main server logs in to the first-tier mirrors over SSH with a single allowed command; they sync with rsync in a careful order so a mirror is not broken mid-sync, then trigger the next tier. Timestamp ("trace") files record how the update travelled. More and more, the SSH command only touches a file and a scheduled job picks it up later, so the network is not part of the actual work.
- [13:22] Suites and names: the scripts say "suite" (stable, testing, unstable), each with a codename (for example jessie). The stable-to-codename link is written in several files and databases, which makes release day fiddly. At release they place stop files so no script runs, change the links, remove the stop files and hope. Earlier, the build machines had the suite name hard-coded and were shut down for about a week; now they build for the codename.
- [15:29] Two kinds of suite relations: overlay suites (the "proposed updates" suites sit on top of stable or testing) and suites with a secondary (experimental builds against unstable; backports against stable).
- [16:35] wanna-build (the build scheduler, heard as "runner build"/"Vanabilt"): the check for new uploads runs every 15 minutes; updating the build database took about half of that at last measurement. Uploads to the other (non-fast) suites are only picked up at the archive run, so they need at least two runs before all built packages are in. Non-free packages are only auto-built when the maintainer marks them as legally safe to build, and everything is built only against dependencies from "main".
- [18:48] Bug tracker: bugs are recorded against package versions, and the tracker learns which version descends from which. "Is unstable affected?" is worked out from which versions are in that suite. The tracker also prepares bug lists for the release scripts.
- [19:53] Release side: the migration script reads testing, unstable and proposed updates, remembers the urgency of uploads, takes the bug lists, and hands a result file to an archive script, because only the archive team's scripts may write to the database.
- [20:47] Stable releases and point releases still need a lot of hand-holding (stop files, building install media), though it gets better each time.
- [22:43] Questions: many parts still talk to each other by email, because it works; build logs sent by mail are being moved to normal upload. Asked about Fedora's message bus or RabbitMQ, he says the package side does not use one yet, the system administrators use a messaging system for other jobs, and there is no master plan — things change when they hurt.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Run a Debian-style archive pipeline (queues, dinstall, wanna-build) | Not for us | — | (our note) Built for a whole distribution with many uploaders. We pin finished packages from snapshot.debian.org, so none of this timing touches our builds (we already do this). |
| When we publish our own apt repository for our .debs and kits, use a standard Debian tool with a pool layout: one copy of each file, linked into channels | Adapt | Our package/kit repository | Promotion from "lab" to "live" becomes a link change, not a rebuild, and an accidental removal is easy to undo. (our note) reprepro or aptly do this natively. |
| Name our channels by codename and treat "stable" as a pointer only | Take | Update channels, apt sources on the box | The talk shows the pain of hard-coding "stable": a week of stopped build machines. Boxes and build scripts should reference the codename. |
| Keep an approval queue in front of the stable channel | Take | Release process, update signing | Same idea as Debian's policy queues: nothing reaches stable boxes without a human approval. (our note) Fits our signed-release ceremony. |
| Use "stop files" to freeze all automation during a release or key ceremony | Adapt | CI, release scripts, unattended loops | A simple, visible switch that every script checks first. (our note) Cheap to add to our merge and release tooling. The speaker also admits the Debian version still ends with hoping nothing breaks, so test ours. |
| Trigger by "touch a file, a timer picks it up" instead of running work directly over a remote login | Adapt | Mirror/publish jobs, box-to-box sync | Narrow remote permission, and a dropped connection cannot break the job. (our note) A systemd path unit plus timer is the native way. |
| Publish a timestamp file with every repository or update-feed sync | Adapt | Update server, offline packs | Lets a box or a person check how fresh a mirror or USB pack is. (our note) TUF metadata already carries expiry; this is the human-readable twin. |

## Debian packages, tools and commands named

- ftp-master scripts (dak) — the archive software; heard as "FTP master scripts", command heard as "Duck LS" (probably `dak ls`, UNCERTAIN) — Debian's own service
- queue daemon (heard as "Q daemon") — moves uploads into the unchecked queue — part of the archive setup
- dinstall (heard as "deinstall") — the periodic archive run — Debian service term
- dcut-style commands (heard as "decod commandos", UNCERTAIN) — signed commands to remove a wrong upload
- wanna-build and the build daemons ("buildd") — schedule and run automatic builds — Debian service
- PostgreSQL — the archive database — named as used
- rsync, SSH with a forced command, cron — the mirror push mechanics — named as used
- incoming.debian.org, packages.qa.debian.org, release.debian.org, static.debian.org — Debian sites named
- Debian bug tracking system ("bugs master") — tracks bugs by package version — Debian service
- fedmsg, RabbitMQ — message systems raised by the audience — not used by the package side at the time
- GPG signatures on the changes file — required for any upload to be accepted

## Open questions and things to verify

- This is a 2015 description. (our note) Details such as anonymous FTP upload and the number of daily archive runs have changed since; treat it as history.
- UNCERTAIN: the speaker's name; the transcript spelling is unreliable.
- UNCERTAIN: the read-only database mirror host was heard as "Cochinella".
- UNCERTAIN: the exact lifetime of an unlinked file ("about one and a half days") was said in passing.
- The talk gives no diagram; the speaker says the full flow is too tangled to draw on one page.
- For us to decide: do we need our own apt repository at all, or do kits and offline packs cover it? If yes, which native tool, and who signs it.

## One line from the talk

"Why do components send email to each other? Because it works."
