<!-- SPDX-License-Identifier: Apache-2.0 -->
# Leveraging Deterministic Updates to Improve the Customer Experience on Debian

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=xLsNiAJnvao |
| Event and speaker | The transcript header's archive link points to DebConf24 (2024). Speakers as they introduce themselves: Noah (long-time Debian developer, co-founder of the current Debian cloud team, now at Microsoft; surname not said) and Koshy John (technical lead for Linux patching in Azure). A third author, product manager Malik Shah (name UNCERTAIN), was absent. |
| Length | 46 minutes |
| Area | update |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 4 — it names the weak spots of snapshot.debian.org, which our image build depends on, and shows a small, Debian-native way to host our own frozen package views |

## The answer first

OneMind already builds from a pinned date on snapshot.debian.org. This talk says that service is slow, is one machine in one place, and that a made-up timestamp can quietly start meaning a different set of packages later. The fix shown is "snapshot lite": an ordinary Debian mirror that never deletes packages and keeps a dated copy of the package index each time it changes. The single most useful thing to do: make sure our lock file holds only real, existing snapshot IDs, and keep our own copy of every package a release was built from.

## What the talk says

- [00:46] The subject is how to keep quality when rolling package updates out to a large fleet (many machines that should all be the same) of Debian systems.
- [04:10] Security and availability pull against each other. "Install every patch at once" is only safe until one bad patch lands everywhere at the same moment. Testing, monitoring, spare machines and recovery plans are all needed but are not enough alone.
- [05:27] Staged rollouts (update in phases so a bad update hurts only one group) are the known answer. The speakers want this to be easy for everybody, not only for big teams.
- [07:13] Their four rules for a safe rollout: the same payload no matter which day you deploy; respect groups that must not all go down together; know whether the service is still healthy (a "probe" is a small automatic check); honour maintenance windows (agreed times when change is allowed).
- [08:24] Azure Guest Patching Service is Microsoft's free orchestration service that does this for cloud machines. Its in-machine part, the Linux patch extension, is said to be free and open source (said earlier, at 02:48). Its aim is to avoid a worldwide failure from one update.
- [11:06] A safe rollout needs the package source itself to answer "what was available on date X". Windows updates carry dates. Linux lacked a scalable equivalent for a long time.
- [13:37] Most outages in real life come from deployments: an intended change with an accidental regression (something that used to work and now breaks). Teams test their own software in pipelines but often do not treat operating system updates the same way.
- [15:23] The normal Debian archive does not give this control. The same upgrade command can give a different result tomorrow because a security update arrived. Pinning one version does not save you either, because the security archive deletes superseded packages.
- [16:54] snapshot.debian.org works like a time machine for the archive: give a date and time, get the archive as it was. It covers security, stable updates, backports, testing and unstable. Reproducible builds and the official Debian container images use it.
- [18:01] Its problems for fleets: slow, one system in one data centre (a single point of failure), too big to mirror (every package version back to 2004, served through a database), and most requests miss the content-delivery cache.
- [19:46] A deeper problem: you may ask for any timestamp and it maps to the nearest real snapshot. That mapping can change. During a hardware move no snapshots were made through June; a mid-June timestamp pointed at the end-of-May state, then snapshots were back-filled and the same timestamp suddenly showed two more weeks of updates.
- [21:23] The proposal, "snapshot lite": run a normal mirror for only the releases and CPU types you use, with small changes to the standard mirror sync scripts (ftpsync). Never delete from the package store (`pool/`). Each time the index (`dists/`, about 20 GB) changes, save a dated, unchangeable copy. Unchanged archives get a symbolic link to the previous copy. Old snapshots can be cleaned out later if space matters.
- [25:22] Every archive (main, security and the rest) is snapshotted at the same moment, even if only one changed. The service keeps a fixed list of real snapshots and does no "nearest time" guessing, so one snapshot ID is valid for all archives and always means the same thing.
- [27:11] To save disk, copy with rsync's link-dest option (unchanged files become hard links, meaning one file with two names) or use block-level deduplication. One web server rewrite rule (shown for nginx) sends every snapshot's `pool/` path to the one shared pool.
- [29:10] Pointing apt at it: on Debian 12 and earlier, put the dated URL in the sources file. apt 2.7 and newer (said to be in trixie) understands snapshots natively; you override its built-in knowledge of snapshot.debian.org with your own server per archive label and set a default snapshot ID in apt's configuration or on the command line. A bug at the time meant running the update step twice. Older snapshots need the "valid until" check switched off, because index files expire (about 10 days for security, the speaker was not sure).
- [32:06] Demo: a container image built from a fixed snapshot gets exactly the same package versions wherever and whenever it is built. From 36:24, a recorded Azure demo (made with Ubuntu; the speakers say Debian support is being built and should come soon) showed updates applied up to a safe "watermark" per region.
- [39:13] You can add your own internal package repositories to the same scheme. Microsoft is considering offering this as a public feature of the Azure Debian mirror. In questions: btrfs with a deduplication add-on also worked for a colleague; the rsync hard-link way was the easiest; the same technique works for any distribution that mirrors the Debian way.
- [41:26] A questioner asks whether hard links are needed, since the index already keeps files under their checksum ("by-hash"). The answer: those by-hash folders keep growing with each update, and hard links are what stop every dated copy from storing them again.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Check that the snapshot ID in our lock file is always a real, existing snapshot, never a rounded or invented time | Take | Image build (`os/versions.lock.yaml`, `os/update/pick-snapshot.py`) | We already pin snapshot.debian.org and switch off the valid-until check (we already do this). The talk shows an invented timestamp can change meaning later, which would silently break reproducibility. (our note: the value in the lock file today is an exact midnight time, which looks like a rounded time, not a snapshot the server lists; confirm it against the snapshot server's own list.) |
| Keep our own copy of every `.deb` and index file a release was built from (a small "snapshot lite" or at least an archived package cache) | Adapt | Image build, CI runners, release archive | snapshot.debian.org is slow and a single point of failure; it also stopped making snapshots for weeks. A release we cannot rebuild is a release we cannot patch. |
| Serve our own `.deb` packages and kits from dated, unchangeable index copies with a shared pool | Adapt | Our package repository, kits and offline packs | Same idea at our size: a kit built against "state X" keeps installing the same thing. One rewrite rule and hard links are enough; no new service to write. |
| Use apt's native snapshot support on trixie instead of hand-edited URLs, after testing the double-update bug (our note: the options are `APT::Snapshot` and `Acquire::Snapshots::URI::...`; verify names in apt's manual) | Watch | `os/rootfs/sources/configure-apt.sh` | Debian-native-first rule. Our current URL method works on every apt, so change only if it makes the lock simpler. |
| Keep the four rollout rules as the checklist for our update channel: same payload, never all hubs at once, health probe, owner's maintenance window | Take | RAUC updates, lab ring then live ring | We already have health-checked rollback and two rings (we already do this). A maintenance window and "not every box in one household at once" are the parts to confirm. |
| Azure Guest Patching Service itself | Not for us | none | Cloud-only orchestration; we are offline-first and owner-controlled. (our note) |

## Debian packages, tools and commands named

- snapshot.debian.org — dated history of the whole Debian archive — a Debian service, not a package.
- apt (2.7 and newer) — package manager with built-in snapshot support — in Debian; the talk says trixie and newer.
- ftpsync — the standard Debian mirror sync scripts — Debian's own mirror tooling (the talk does not say it is a package).
- rsync with link-dest — copy that hard-links unchanged files — in Debian (not stated, assumed known).
- nginx — web server used for the pool rewrite rule — not stated.
- FAI — automated Debian installer for bare-metal fleets — mentioned in passing.
- Ansible, Puppet — fleet configuration tools — mentioned in passing.
- btrfs with a deduplication add-on (heard as "B's", likely bees, UNCERTAIN) — file system level space saving — not stated.
- Docker / Podman build — used for the container demo — not stated.
- `sources.list` / `debian.sources`, `apt.conf.d`, the valid-until setting, `apt-get update` — apt configuration pieces shown.
- Azure Guest Patching Service, Linux patch extension, Azure Update Manager — Microsoft services; the extension is said to be open source; not in Debian.

## Open questions and things to verify

- Is the apt bug (update must run twice when overriding the snapshot server) fixed in the apt that Debian 13 ships? The talk only says they hope to fix it.
- The talk says snapshot.debian.org mirroring was being discussed with its team. Check whether an official mirror or a public "snapshot lite" on the Azure mirror now exists. (our note)
- The 20 GB figure for the index directory and the 10-day validity of the security index were said from memory; verify before sizing storage.
- Does our snapshot picker confirm that the chosen ID exists on the server for every archive we use (main, security, updates, firmware)? (our note)
- Speaker names: "Koshy John" and "Malik Shah" are as heard; Noah's surname is not given. UNCERTAIN spelling.
- The talk is about fleets of identical servers. How the idea maps to a few home boxes updating by whole image, not by package, is our own reading.

## One line from the talk

"Most availability issues are actually caused by deployments."
