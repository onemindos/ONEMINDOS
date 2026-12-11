<!-- SPDX-License-Identifier: Apache-2.0 -->
# FOSSology and Debian

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=FFeAg3ixNMY |
| Event and speaker | DebConf10 (per the archive link in the transcript header); introduced as an upstream developer of FOSSology, its Debian package maintainer and a sysadmin at Riseup. The name is garbled in the captions (UNCERTAIN) |
| Length | 51 minutes |
| Area | legal |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — FOSSology is a ready Debian tool for our licence tracking (DFSG, AGPL flags); the talk also shows a good "scan, bucket, review changes" method |

## The answer first
FOSSology scans software for licences and copyrights and is packaged in Debian. It can open Debian source packages and an entire image, then sort licences into "okay" and "not okay" lists. OneMind could use it, or the same method, to back our licence tracking. The talk is from 2010, so check what the tool does today.

## What the talk says
- [03:30] Origin: HP's lawyers feared shipping open-source code by accident, so HP built a scanner that digs into whatever it is given (disk images, archives, tarballs) and reports licence risks for human review.
- [08:43] The first tool was one big program that had to rerun everything. It was redesigned into parts: an unpacker, a file store, pluggable "agents" (scanners), a database, a scheduler, a web page and command-line tools [09:35].
- [10:50] Agents named: licence scanners, a copyright scanner and a metadata scanner. Two licence scanners exist, Nomos and Bsam; Bsam is thorough but slow [24:37]. The copyright scanner carried a warning about many false positives [26:21].
- [12:00] New: it now treats a Debian source package (.dsc) as a container, so it also scans the Debian patch, where a licence line could have been changed.
- [14:02] In Debian: "apt-get install fossology" installs everything on one machine; parts can be split over several machines. The web server setup is left to the user.
- [27:00] The "bucket" feature sorts licences into your own categories (for example "ok for us" and "not ok"). The speaker wants Debian to agree such lists, as Fedora has [28:02].
- [41:00] Files are stored by hash, so a second scan of a newer image only re-scans changed files. This makes "what changed since last time" cheap [38:40].
- [27:43] The speaker knew of no agreed list of acceptable licences for Debian; the wiki page was written by a developer, not by the archive team. Fedora's documented lists were the model.
- [17:07] Idea: agents that run a virus scanner (ClamAV) or code checkers over an embedded device's software before shipping, as part of quality assurance. These were proposals, not built features.
- [43:40] Warnings from the audience: licence hits like autoconf helper files are real hits but harmless, so keep them visible but sorted, not hidden. Tools help people; they do not replace review [37:25].

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Try the Debian fossology package (our note: or newer command-line scanners) on one built image and one of our own kits | Adapt | SBOM and licence tracking | Gives an independent licence check beyond package metadata (our note: also look at the debian/copyright files and licensecheck) |
| Keep our own "ok / flag / blocked" licence buckets (AGPL = flag) as a written list | Take | Licence gate in CI | The buckets idea fits our rule that AGPL is flagged |
| Compare licence lists between image builds and review only the differences | Adapt | CI, release checklist | Review effort stays small as the image grows |
| Run the full web service on the box | Not for us | Box image | It is a server-side audit tool, not a box feature |

## Debian packages, tools and commands named
- fossology (web service, scheduler, agents)
- nomos, bsam (licence scanners)
- lintian (an agent was proposed)
- apache2 (needed for the web page)
- clamav, spamassassin (ideas for agents)
- Debian copyright file format (machine-readable, then proposed)
- NFS and SSH (for splitting parts over machines)
- Ultimate Debian Database (mentioned)

## One line from the talk
"this is not a crutch, this is a tool"
