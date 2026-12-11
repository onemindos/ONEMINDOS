<!-- SPDX-License-Identifier: Apache-2.0 -->
# Using FOSSology for license analysis in Debian

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=NXPqLTnd-xE |
| Event and speaker | A long-time Debian developer and former Debian Project Leader who works in HP's open source office (name garbled in the transcript, UNCERTAIN). The archive path in the transcript header points to DebConf9 (2009). |
| Length | 48 minutes |
| Area | legal |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — FOSSology is a real, packaged licence scanner we could use in our licence gate; the 2009 demo itself is dated |

## The answer first
FOSSology is a free tool that scans source code and lists which licences appear and where. It is a good first pass for a licence review, but it never replaces a human check. OneMind should look at a current version for its licence and AGPL tracking.

## What the talk says
- [00:30] FOSSology is a modular framework for studying source code. Its main job is licence detection: it finds licence texts and also "references" such as "this code is under the GPL".
- [02:13] It began inside HP, where an open source review board and lawyers must approve any product that ships open source. [09:00] HP released the tool as free software so other firms (Nokia and Siemens are named) could share the work.
- [09:42] How it works: you upload code (a file, a .deb, an ISO, or a link); it unpacks it, analyses it once, stores results in a database, and you browse them in a web page. Parts are a repository, a database, plugin "agents", a scheduler and a web front end.
- [16:20] Matching uses templates of known licences and shows a percent match. A comma instead of a dash gives 97 percent. It also hunts for telltale phrases and accepts false alarms, because lawyers prefer too many hits to missed ones.
- [24:00] Real example: a library under a GPL-incompatible licence had one GPL file that was linked into the rest of the code. Someone found it and the author agreed to relicense, but upstream apparently never changed it. Even when a scan shows mixed licences, you still need to read the code to see if files are truly linked.
- [28:20] You can group licences into your own categories (for example "free by Debian rules") and ignore that group when reviewing. The speaker noted Debian had no single official list at the time.
- [32:15] Ideas for Debian: scan uploads at the archive gate and help draft the copyright file. Today it cannot output a copyright file, and a human must check.
- [35:50] Planned: a new matching method, more flexible "buckets", showing files with no licence, and finding copyright holders and authors. [45:30] It can in theory scan binaries, but at the time mostly did source.
- [39:30] Two approaches exist: scan the code (FOSSology), or have an authoritative machine-readable file per package (like the Debian copyright format) that states owners, licences and exceptions. The speaker's firm needs scanning because such files are not there, but would prefer the file approach if it were available.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Try the packaged FOSSology (or a successor) on our own .debs and kits, to flag unknown or AGPL licences | Adapt | Licence tracking (DFSG, AGPL flagged) | Gives a per-file view our package-level labels lack |
| Define our own licence groups (allowed, review, blocked) and review only the non-allowed ones | Take | Licence gate in CI | Same method as the "ignore the free group" idea |
| Do not trust an automatic scan as final; keep a human sign-off | Take | Release checklist | The speaker says it is "not magic" |
| Check whether Debian 13 has a current scanner package before building anything | Watch | Debian native first rule | The demo is from 2009; tools have changed (our note) |

## Debian packages, tools and commands named
- fossology (said to be in Debian unstable at the time)
- Debian copyright file and the machine-readable copyright format
- rpm spec file licence field (comparison)
- Validos project in Finland (shared licence checking by several firms; spelling UNCERTAIN)
- Debian FTP master "new" queue (as a place to use scans)

## One line from the talk
"It's not magic."
