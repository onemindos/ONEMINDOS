<!-- SPDX-License-Identifier: Apache-2.0 -->
# A vision of backups in Debian

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=ajCKj4BHb4g |
| Event and speaker | DebConf15 (named in the archive link of the transcript header); speaker addressed only as "Lars" by the chair; he says he wrote a backup program (name heard as "Obnum", probably Obnam, UNCERTAIN) |
| Length | 45 min |
| Area | other |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — a clear checklist of what "backups that just work" must do; no code, but it matches our restic and recovery-kit goals |

## The answer first
This is a wish-list talk, not a tool. The speaker wants Debian to ship backups that set up once, then run, verify and report on their own, with restores as easy as copying a file. For OneMind it is a useful checklist for our restic backups and the "per-destination backup status" we still owe.

## What the talk says
- [02:40] A modern OS should come with backups the way it comes with mail, cron and printing. Today most people, and family members who rely on a tech helper, have none that they trust.
- [06:12] The grand vision: install, say where backups go, and everything else happens. Backups run and are checked automatically; the user can look at status but does not have to.
- [08:37] Targets can be a USB drive, a server on the home network (backs up when the laptop is home), or a remote server. Several targets at once should be supported.
- [10:48] One shared way to configure backups, whatever program does the work, with good defaults (for example skip browser caches). Backups to remote places should be encrypted by default [27:28].
- [13:25] Regular checks are needed: the stored backup is still valid, is internally consistent, and matches the live data. If it needs paid tape-swapping or stacks of discs, ordinary people will fail.
- [14:22] Restores happen under stress, so they must be simple: backups shown in the file browser, one per date (yesterday, last week, last year), and you copy what you need [30:26].
- [19:13] Hard cases from the audience: databases (they cannot just be copied; the speaker leans towards each program installing its own backup handler, undecided), and a huge new file blocking everything behind it [20:20] (queue it last, tell the user, ask only in exceptional cases [22:09]).
- [34:23] Machine state matters: at home or travelling, limited bandwidth, low battery, giving a presentation. The speaker agrees a backup should not start if the battery will run out [36:31]; an audience member suggests a D-Bus announcement that lets other programs tell the backup to stop [36:53].
- [23:23] Ideas from the floor: packages declare what not to back up (such as the database directory under /var/lib) and may supply a dump script run at backup time [42:15]; programs that follow the XDG spec keep caches in .cache, and a "cache directory tag" file marks cache folders [26:10]. Snapshots (LVM, Btrfs) are not a full answer because an app can be mid-write [39:23]; another speaker wants a quick "good enough" backup option [27:37].
- [17:12] Target: if enough people help, this could land for the Debian release after the 2015 one (stretch), with plain files first and databases and hooks later [44:19]. The speaker has done no design yet; this is a request for helpers.
## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Add automatic verify runs and a plain status per destination (last good backup, last check) | Take | restic backups, box status screen | Matches the talk's "verified automatically, notify on trouble" and our open follow-up |
| Let each Market kit declare data to skip and a pre-backup dump hook | Adapt | k3s apps, Market kits, backup config | Same idea as package-declared excludes and hooks; fits our signed kits (our note) |
| Queue large new files last and ask the owner only for exceptions; skip on low battery or metered link | Adapt | backup scheduler, leaf and field boxes (our note) | Prevents one big file from starving the important data; low-battery skip comes from the talk |
| Show past backups as dated browsable folders for restore | Watch | Files screen, recovery kit | Good restore design; needs our own UI (our note: restic can mount a repository) |

## Debian packages, tools and commands named
- obnam (heard as "Obnum", UNCERTAIN), tar, cat (joked as a backup tool)
- cron, exim4 (default mail server), systemd, ifupdown hooks, D-Bus
- LVM snapshots, Btrfs snapshots and send/diff, full disk encryption
- PostgreSQL, MySQL, Akonadi (KDE contacts database, heard as "EconADI")
- XDG base directory spec (.cache), CACHEDIR.TAG, Debian wiki page on XDG

## One line from the talk
"It will just run."
