<!-- SPDX-License-Identifier: Apache-2.0 -->
# Configuration file handling

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=3eMG_WpdNQ4 |
| Event and speaker | The archive link points to DebConf7 (2007); the talk itself does not name the event or the speaker. The speaker says he develops a backup program. One audience member says he maintains the xine media player in Debian. |
| Length | 59 minutes |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — an old debate, but its core idea (split config, user data and cache so backup and reset are clean) maps straight onto our box |

## The answer first

The talk is a proposal, plus a long room debate, about tidying the files programs keep in a user's home folder. The idea: sort everything into three kinds — settings, things the user made, and throwaway cache — so a backup tool knows what to save and a "reset this app" button knows what it may delete.
For OneMind the lesson is the same but at box level: every service on the box should keep its settings, its real data and its cache in clearly separate places. Then restic backs up only what matters, and a reset never deletes the owner's files.
The most useful thing to do: write down a three-way classification (config / data / cache) for every OneMind service and wire backup includes and the reset flow to it.

## What the talk says

- [00:00] The talk is about a "filesystem hierarchy standard for the home directory". The FHS (Filesystem Hierarchy Standard, the rule book for where files go on Linux) says nothing about what programs do inside a user's home folder.
- [01:43] The speaker's motive is backup. A backup tool cannot tell user content from settings from temporary junk, because it is all mixed in hidden files.
- [02:58] Why tell them apart: an email program may break after a settings change, but you still want your old mail back. So you restore the mail, not the settings. Settings change rarely; mail changes daily, so they deserve different backup policies.
- [03:59] A second benefit: one uniform way to reset a program. Delete its settings folder and it returns to defaults, with no user data lost.
- [04:54] People pointed him to the existing freedesktop.org "XDG Base Directory" specification (a standard that splits home data into data, config and cache folders, with environment variables to move them). He says it is at version 0.6 and unchanged since 2004, seen as complex, and adopted by few programs.
- [07:12] His plan for Debian to lead: (1) write a simpler new version of the spec, (2) fake it first with an LD_PRELOAD library (a shared library loaded before a program that can intercept its file opens) that redirects old paths to new ones, (3) push real changes upstream and finally into Debian Policy.
- [08:35] His "version 1" idea: three data classes (configuration, user data, temporary), rules for each, defined folders, guidance for programs that share data, and a migration path.
- [09:28] Two layouts were considered: one folder per type holding all apps (like the XDG spec today), or one folder per app holding its config, cache and data (like Mac OS X application bundles). He prefers one folder per app.
- [11:35] His definitions: configuration is anything you can delete and the program still works, just with defaults. User data is what the user created and never saved elsewhere (mail, photo tags). Software must never need user data deleted to work again. Temporary data (web cache, thumbnails, often hundreds of MB) can vanish at any time. Saved passwords are a grey zone.
- [17:55] The audience asks about GConf (GNOME's settings database of that era). Debate: one side says GConf scatters settings away from the app; the other says each app's settings sit under one tree and can be reset with one command. A middle view: treat GConf as one app whose store counts as configuration.
- [28:19] He suggests per-app folders could also hold plugins, binaries and a menu entry, so users could "install" a program by unpacking an archive, Mac-style. An audience member notes that per-user menu entries already work via the `.local/share/applications` folder.
- [34:18] Migration plan repeated: a central LD_PRELOAD "path rewrite" package first, then make the spec a Policy requirement over a couple of Debian releases.
- [36:38] Strong pushback: first prove it on one big application; Debian Policy records common practice, it does not force change. Forcing it would create many release-critical bugs and upstreams would refuse. The xine maintainer says xine is adopting the existing 0.6 spec.
- [48:03] Technical doubts about LD_PRELOAD: relative paths and directory changes confuse it, it does not catch statically linked programs, and he recalls that some architectures (MIPS) may not support it.
- [49:59] An audience member asks the spec to mark secrets (passwords, keys) as a special class so security tools such as AppArmor or SELinux can restrict who reads them. The speaker likes this.
- [52:36] OpenSSH is the counter-example: the SSH server, not the user, reads `.ssh/authorized_keys`, so moving it breaks login unless done in the source. Consensus at the end: show real benefits first, introduce it as a "should" in Policy, and expect it to take years.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Classify every box service's files as config, data, cache (and secrets as a fourth class) in one table (our note) | Adapt | onemindd, docs | The talk's three classes, plus the secrets class the room asked for, give backup, reset and permissions one source of truth. |
| Drive restic include/exclude rules from that table: back up config and data, never cache (our note) | Adapt | restic backups | Directly the speaker's goal; saves space and restore time on small boxes. |
| Use systemd's native StateDirectory=, CacheDirectory=, ConfigurationDirectory= and LogsDirectory= in our unit files (our note) | Take | systemd units in the image | Debian-native way to get the talk's split at system level; folders under /var/lib, /var/cache, /etc are created for us. |
| Make "reset an app" mean "delete its config, keep its data" in the Market and kiosk flows | Adapt | Market apps on k3s, capability gateway | The talk's uniform reset idea; protects the owner's files. Needs human approval, like all destructive actions. |
| Treat keys and tokens as a separate, encrypted, tightly permissioned class | Take | recovery kit, LUKS2/TPM, AppArmor profiles | Matches the room's point that only the owning agent should read a key. |
| Do not use LD_PRELOAD path tricks to relocate files | Not for us | image build | The talk lists why it breaks (static binaries, relative paths, daemons such as sshd). |
| Follow XDG Base Directory for user-facing desktop apps on the Wayland desktop (our note) | Take | desktop / greetd session | Today's desktop apps mostly honour it; it keeps per-user backups simple. |

(our note) We already keep a separate data layout with its own snapshot and rollback units (onemind-data-layout, onemind-data-snapshot, onemind-data-rollback), so the box-level split exists; the per-service classification table looks missing after a quick look.

## Debian packages, tools and commands named

- XDG Base Directory specification — freedesktop.org standard for data/config/cache folders — not a Debian package; the talk says only a few programs implemented it then.
- FHS (Filesystem Hierarchy Standard) — where files go on Linux — Debian follows it; the talk says it ignores the home folder.
- Debian Policy — Debian's packaging rule book — Debian document.
- LD_PRELOAD — mechanism to load a library before a program — part of the C library loader.
- fakeroot — fakes root ownership for builds — mentioned as a comparable intercept trick; in Debian.
- GConf — old GNOME settings database with an XML backend — was in Debian at the time.
- `.local/share/applications` — per-user menu entries folder — freedesktop desktop entry spec.
- xine — media player; maintainer says it was adopting the XDG spec.
- OpenSSH (`.ssh/authorized_keys`) — remote login — in Debian.
- AppArmor, SELinux — security frameworks — mentioned as enforcers for secret files.
- Evolution, Firefox, Thunderbird — example apps (Thunderbird heard as "Thrandeburg").

## Open questions and things to verify

- The talk is from 2007 (per the archive link). The XDG spec has since been updated and is widely adopted; GConf was replaced by GSettings/dconf. Check the current XDG version before citing it.
- The speaker's "version 1.0" proposal: we do not know if it was ever published or adopted.
- The claim that MIPS does not support LD_PRELOAD was stated as a vague memory. UNCERTAIN, and not relevant to our x86/arm64 targets.
- (our note) Confirm which of our services already use StateDirectory=/CacheDirectory= and whether restic excludes cache paths today.
- "Mail" and "Marco 6" in the transcript were heard for "Mac OS X"; "Gconf3" is likely "GConf tree". UNCERTAIN wording, meaning clear.

## One line from the talk

"Software should not be breakable by the user data."
