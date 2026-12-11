<!-- SPDX-License-Identifier: Apache-2.0 -->
# Software transparency BoF

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=n5eCbES-Xj8 |
| Event and speaker | DebConf19 (2019), per the archive link in the transcript header; speaker not stated in the talk |
| Length | 46 |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — shows the one gap our TUF updates still have (a stolen or forced signing key used against a few boxes) and how a public log closes it |

## The answer first
The BoF proposes adding an append-only public log (a "transparency log") to the Debian archive.
Then even someone holding the archive signing key cannot quietly show different packages to different users.
OneMind signs its updates with TUF and its plugins with Sigstore. The single most useful step is to record every update release we publish
in a transparency log (Sigstore's Rekor, or one we run), and have boxes or an outside monitor check inclusion. That way a split view (some boxes shown a different release) would be caught.

## What the talk says
- [03:14] Recap of today's Debian: the uploader signs the source package, the archive builds it, and a Release file listing the hashes of all packages is signed by one archive key and spread across mirrors.
- [04:28] Weak point: everything rests on that one key. If it is stolen, there is no second line of defence.
- [04:42] Proposal: a log server holding an append-only record (entries can be added, never changed or removed) of all Release files, metadata and source packages. This gives everyone one shared, global view of the archive.
- [06:24] apt (the Debian package client) would do two extra checks. An inclusion proof shows the Release file it received is in the log. A consistency proof shows the log's history was never rewritten.
- [07:08] The proofs can be made ahead of time and put on the mirrors. Only a machine offline for more than about a year would need to contact the log server directly.
- [09:07] A "monitor" (an outside checker) walks the whole log. It can test that every published package rebuilds reproducibly and that versions and source-to-binary links make sense.
- [13:00] You do not have to trust the log server: it keeps a hash tree (a Merkle tree, a tree of hashes) and signs its root, so anyone can verify its claims from outside.
- [16:49] Limits: if a maintainer puts malicious code into the source itself, the log cannot catch it. It only catches a mismatch between source and binary, or tampering in the release process.
- [18:43] An upstream author could run a monitor to compare their release against Debian's source package. Debian patches and maintainer scripts would still need a human to read them.
- [20:46] Someone in the audience notes a missing check: nothing confirms that an upload matches what is in the package's git repository. Comparing git-buildpackage upload tags with the archive was suggested.
- [23:13] The prototype uses the generic Trillian log server with a MariaDB database and an HTTP front end he wrote. [29:50] He replayed about two years of stretch-era testing data from snapshot.debian.org; the log came to roughly 390 GB. [32:54] Binary packages are not stored, only metadata and source, on the assumption that builds are reproducible.
- [31:13] Each proof is a few kilobytes. For a year of consistency proofs he counts 360 times 4 (four mirror updates a day, about 1,440) and then guesses "two thousand, three thousand or something".
- [35:22] Still to build: dak (the archive software) patches to submit to the log, and apt support to fetch the proof files and check them through its JSON-RPC hook (a plug-in interface) after the GPG check. The monitor needs a rewrite.
- [39:23] Adoption depends on the FTP masters, the Debian sysadmin team (DSA) and the apt maintainers. No date is given.
- [40:49] A blockchain or peer-to-peer design was considered and rejected as too complex and too costly in energy. A central log fits a distribution that already has a central archive.
- [43:00] If the archive and the log are compromised together, a third-party log (or a witness that collects tree roots) is needed to catch split views. He hopes to reuse whatever certificate transparency adopts for this.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep TUF with an offline 2-of-3 root and online timestamp/snapshot keys | Take (we already do this) | Update metadata | TUF already protects against freeze and rollback attacks, which plain Release-file signing does not (our note) |
| Record each RAUC bundle hash and TUF targets version in a transparency log (Sigstore Rekor, or a small Trillian-style log) | Adapt | Release pipeline, update server | Catches the attack the talk targets: a valid but secret release shown only to some boxes (our note) |
| Have boxes check an inclusion proof before installing, falling back to "warn" when offline | Watch | Go daemon update client | Field boxes are often offline; the talk's trick of pre-made proofs shipped alongside the update fits us (our note) |
| Run a small outside monitor that compares published releases with our reproducible rebuild | Adapt | CI, SBOM | Same as the talk's monitor role; works only once our image builds are reproducible (our note) |
| Check that every published .deb and image matches a signed git tag | Take | Our .deb packages, CI | The audience pointed out this gap for Debian; it is cheap for us to close (our note) |
| Use Sigstore inclusion for Market plugins | Take (planned) | Plugin/Market verification | Our plugin SDK plan already uses sigstore-go, which brings Rekor log entries with it (our note) |

## Debian packages, tools and commands named
- apt — Debian package client — in Debian; the talk proposes new verification hooks for it
- Release / InRelease, Packages files — signed archive metadata — part of the Debian archive
- dak — Debian archive kit, the archive software (heard as "dark"; UNCERTAIN) — Debian infrastructure
- snapshot.debian.org — archive of all past packages, used to replay data — Debian service
- git-buildpackage — packaging from git with upload tags — the talk mentions it, not its packaging status
- Trillian — generic transparency log server — the talk does not say it is in Debian
- MariaDB — database used by the prototype — the talk does not discuss its Debian status
- GPG — current signature check in apt — in Debian
- certificate transparency — the web PKI's log system that inspired the design — not a package

## Open questions and things to verify
- The speaker is not named in the transcript. The 390 GB figure is as heard; a questioner later says "350 gigs" (UNCERTAIN). The "two years of stretch" wording is also as heard.
- The blockchain-style alternative was heard as "contour"; it may be the CONTOUR paper (UNCERTAIN).
- The IRC questioner was heard as "M. Palmer" (UNCERTAIN); not important for us.
- This is from 2019. Did Debian ever deploy an archive transparency log? Check current status before citing (our note).
- For us: can Rekor's public instance be used for a self-hosted, offline-first product, or do we need our own log and witness? (our note)
- How do offline field boxes check inclusion without network access? Pre-shipped proofs, as in the talk, are one option to test (our note).
- Who would run an independent witness for our log, so that our own team being compromised cannot hide a split view? (our note)
- How would a transparency log interact with TUF's own snapshot and timestamp roles; is it extra protection or duplication? (our note)
- How should removals (for example a licence problem) be recorded without breaking the log, as the talk discusses? (our note)

## One line from the talk
"We want one globally unique view."
