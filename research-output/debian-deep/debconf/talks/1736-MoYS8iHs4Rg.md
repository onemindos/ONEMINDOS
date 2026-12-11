<!-- SPDX-License-Identifier: Apache-2.0 -->
# Stable/Volatile/Backports ecosystem

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=MoYS8iHs4Rg |
| Event and speaker | DebConf9 (2009), according to the archive link in the transcript header. The speaker is not named; from what he says he works on the volatile archive and with the release team. Audience members are mostly unnamed (one is called Micah, another Rafael is mentioned as being on IRC). |
| Length | 53 minutes |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — good background on why Debian has separate "update channels" next to stable, and on the "NotAutomatic" safety switch; the rest is a 2009 policy debate |

## The answer first

This is a discussion session about the extra package channels that sit beside Debian stable: security updates, "volatile" (fast-changing data), and backports (newer versions rebuilt for stable). The speaker wants one clear document that says which update belongs where. The room agrees the channels have different goals and argues about who must look after backports.

For OneMind the most useful point is the "NotAutomatic" flag: a repository can say "never pick my packages unless the user asks". We should use the same switch, plus pinning, whenever a box pulls anything from trixie-backports or from our own add-on repository, so a newer package never sneaks into the base system.

## What the talk says

- [00:05] He reviews the rules for each channel. Stable updates must fix a security hole, a critical bug, or an install or build failure; you mail the release team a patch that is already in unstable.
- [01:20] Volatile (an unofficial archive at the time) is for data that changes often, plus only the code changes needed to keep using that data. It is prepared with the package maintainer and is explicitly "not backports".
- [02:57] Backports policy: subscribe to the users' list, the version must already be in testing, and you must fix problems yourself, especially security ones. Plain rebuilds of the testing package with no changes are not accepted; users are told to pin (tell apt to prefer certain sources) and take such packages from testing directly.
- [05:07] Examples of volatile data: antivirus signatures and time zones.
- [05:50] Security works differently: anything not yet public must not leak, so you contact the security team first and they decide how to proceed. Issues they see as minor may be sent to a stable point release instead.
- [07:30] His goal: one joint policy document for developers (where to upload) and one for users (where to find updated software).
- [08:43] An audience question: the security team prefers source-only submissions so packages are built by Debian's own machines, to be sure the binaries match the source.
- [11:04] The hard case: packages that talk to outside services (an instant-messaging client, heard as "Pigeon" — almost certainly Pidgin; a Flash plugin installer that downloads binaries). When the outside service changes they stop working in stable. Pidgin's fix for a Yahoo protocol change went into volatile.
- [13:09] Plan: when volatile moves into the main archive as its own suite, fixes could land there first and later be folded into a stable point release. The Flash installer was kept out of lenny because upstream changes broke it too often. A "volatile-sloppy" suite exists but is unused.
- [16:07] He finds the "no unchanged testing packages in backports" rule bad for users, who end up juggling stable, security, volatile, backports and testing with pinning in one sources list.
- [17:10] Audience: backports should become official; another says it soon will be, as backports.debian.org. The bug tracker does not yet know backports or volatile versions; that will come once they live on the main archive.
- [21:19] Backports are now shown in the security tracker, but one volunteer is chasing open issues alone. Several people say many developers stop caring about a package once stable is released.
- [25:20] Counterpoint: relaxing backports rules led to packages uploaded once and abandoned; making it "official" could give users a false sense that a security team covers it. A security-team view: security is a joint job with the maintainer, not something the team does alone.
- [38:45] Micah proposes an automatic backport builder that tries every new upload and mails the uploader on failure; others prefer triggering on migration to testing, or worry about wasted builds and a backports archive that is a copy of unstable. One speaker (probably the presenter, not certain) dislikes it: backports are meant to be picked one or two at a time.
- [46:01] An FTP-master view: the archive software should support many suites with different policies run by different people; a web-apps suite could be one, kept off the main mirrors.
- [48:15] Answer to "should apt avoid backports by default?": it already does. One line in the repository's Release file, NotAutomatic: yes, stops apt choosing those versions unless asked.
- [48:56] Closing debate on whether every maintainer must also support backports of their package; one maintainer flatly refuses to support backports he did not make. Talk ends with no decision; follow-up goes to mailing lists.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep trixie-security and trixie-updates in every pinned snapshot | Take — we already do this | Image build, snapshot picker | Volatile later became stable-updates (our note); time zone and similar data fixes arrive there |
| Never put trixie-backports in the base image; when a pack needs it, use the Release file's NotAutomatic behaviour plus an explicit pin for just the named packages | Take | Kits and offline packs (Power Desktop, AI engines) | Stops newer packages leaking into the base; matches our "backports only in packs" rule |
| Set NotAutomatic: yes and ButAutomaticUpgrades: yes on our own add-on apt repository | Adapt | Own apt repo, kits | Our packages install only when a kit asks, then follow updates (our note: ButAutomaticUpgrades came after this talk) |
| Treat anything we take from backports or rebuild ourselves as ours to watch for CVEs | Take | Trivy CVE gate, SBOM | The talk shows backports security relied on volunteers; nobody else will watch it for us |
| Write one short page saying which update channel each kind of change uses (security, data, new features, kits) | Adapt | Update docs, RAUC/TUF release notes | The speaker's main ask; useful for a non-technical owner deciding what to install |
| Software that depends on outside online services should ship as Market apps or kits, not in the read-only base | Adapt | Market (k3s), kits | Such software breaks when the service changes and needs faster updates than the base image |

## Debian packages, tools and commands named

- stable, testing, unstable — Debian's release suites
- debian-volatile / volatile-sloppy — fast-changing-data archive and its looser twin; volatile was being moved into the main archive (our note: later became stable-updates)
- backports.org / backports.debian.org — newer versions built for stable; becoming official at the time
- security archive and security tracker — security fixes and the tracker of open issues
- apt pinning — preferring or blocking package sources
- NotAutomatic: yes — Release file flag so apt ignores a repo unless asked
- clamav data (heard as "CLAMAF", UNCERTAIN), tzdata (time zones, named only as "time zones") — volatile data examples
- pidgin (heard as "Pigeon", UNCERTAIN) — chat client fixed via volatile
- flashplugin-nonfree — installer that downloads Flash at install time; kept out of lenny
- BTS (bug tracking system), DDPO (developer package overview mails), buildd (build daemon), NM (new member process)

## Open questions and things to verify

- The speaker is not named in the talk.
- Everything here is 2009 state. Since then volatile became stable-updates and backports became official (our note); check current backports rules before relying on any rule mentioned here.
- Whether backports today still forbid unchanged rebuilds from testing; and how security support for trixie-backports works now (our note: verify on the backports site).
- How our planned apt repo handles NotAutomatic, ButAutomaticUpgrades and TUF-signed metadata together (our note).
- "Pigeon" and "CLAMAF" are mishearings; Pidgin and ClamAV data are the likely meaning (UNCERTAIN).

## One line from the talk

"It's one line in the release files that says not automatic yes."
