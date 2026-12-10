<!-- SPDX-License-Identifier: Apache-2.0 -->
# Software transparency: improving package manager security

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=vA0Krd5UyWM |
| Event and speaker | DebConf19 (from the archive link in the transcript header); speaker introduced as Benjamin Hof, Technical University of Munich |
| Length | 25 min |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 4 — names the one weakness a signature cannot fix (a stolen or forced signing key used against one chosen box) and shows the design that closes it |

## The answer first

A signature proves who published an update. It does not prove that everyone got the same update. If our signing key were stolen or forced, an attacker could send a bad update to one chosen box and nobody else would ever see it. This talk describes the fix: a public, add-only log of every release, which the box checks before installing, plus independent watchers. The single most useful step for OneMind is to plan such a log for our own update metadata, so that every signed release is publicly recorded and a box refuses a release that is not in the log.

## What the talk says

- [00:24] The topic: improving the security of the Debian archive beyond signatures, and combining it with reproducible builds (rebuilding from source gives the identical file).
- [00:56] Why care: update systems themselves have become a way in for attackers. The example given is the ASUS case: malicious software went out through the real update system, correctly signed with the real keys, and 500 users (the figure as heard) were picked out by their network card addresses.
- [02:18] How APT works today: an uploader signs a source package; the archive builds binaries and signs the Release file (the top-level list of checksums covering all packages); mirrors carry it; clients verify the signature.
- [03:51] The weak point: all security rests on the archive's signing key. If it is compromised, everything is lost. The talk argues we can keep some protection even then.
- [04:20] The core goal: every installation must see the same release files. Today a compromised archive could sign two versions and show the bad one only to a targeted group.
- [05:13] What this buys: targeted backdoors become detectable. An attacker must attack every user at once, which is far more likely to be noticed. And any check done once (for example, that a package builds reproducibly) then holds for every user, because everyone has the same binaries.
- [06:11] Extra uses: a cryptographic record of where things went wrong; each developer can audit which uploads were made with their key; keyring maintainers can check the archive obeyed the keyring.
- [06:51] The design adds a log server. It keeps a hash tree (a tree of checksums, also called a Merkle tree) forming an append-only list: entries can be added, never changed or removed. The archive submits the release file, its signature, the package index and the source packages.
- [07:34] The APT client gets a small extra component that checks proofs from the log. The proofs can come from the log directly, or the archive can fetch them and place them on the mirrors, so clients need no new connection.
- [08:36] The client checks two things: that the release file it just downloaded is in the log (inclusion), and that the log's history was only extended, never rewritten (consistency).
- [09:27] Monitors: independent watchers that read the whole log. They check the log behaves correctly and inspect the content: suspicious duplicate releases and whether packages rebuild reproducibly. One honest monitor is enough, because it will hold a signed proof of who misbehaved, the archive or the log.
- [11:29] How proofs work: each file is a leaf; each node above is the checksum of its children; the log signs the top value. To prove one file is included, the log hands over a few sibling checksums and the client recomputes the top. A similar short proof shows a small older tree is contained in a newer larger one. So the log does not have to be trusted; it is checked from outside.
- [15:28] Progress since the previous year: an Ansible setup for test installs; a new log server implementation; proofs distributed over mirrors; a design that should allow defences against equivocation (showing different histories to different people); versioned data structures; patches for the archive software (heard as "dark", likely dak, UNCERTAIN) not finished; a test mirror carrying the proofs. Two years of Debian testing were fed into the log as a trial.
- [16:45] Still missing: APT itself cannot yet download or verify the proofs; the monitor exists only as a prototype. Submitting to the test log needs the speaker to allow your address.
- [19:29] Questions: the main case is a compromised archive. Because all code Debian distributes goes into the log, nothing can be shipped that others cannot see or fetch. For the end user nothing changes; a failed check looks like today's error for an outdated or wrongly signed release file. Monitors also check that releases arrive at the expected rate and that no two releases for the same date differ. When a monitor finds a problem, people investigate by hand, guided by the signed evidence.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Write a threat note: "our release key is stolen or forced, and one box is targeted" and say what catches it today | Take | Update signing, key ceremony docs | The talk's central point. Our owner-held keys and TUF metadata prove origin, not that all boxes see the same release. Today nothing in our repo logs releases publicly. |
| Publish every release's signed metadata checksum to a public, add-only log | Adapt | TUF update metadata, release process | Same idea, far smaller scale: we have one image per board, not a whole archive. (our note: existing open transparency logs such as Sigstore's Rekor, or a self-run log, are candidates; self-run fits the sovereign rule but then needs outside watchers.) |
| Have the box verify an inclusion proof shipped alongside the update before RAUC installs it | Adapt | RAUC update flow, Go daemon | The talk puts the proofs next to the files on the mirrors, so the client needs no extra connection. (our note: that should also let it work offline and from a USB offline pack, which matters for a field box.) |
| Run at least one monitor outside the build system that alerts on an unexpected or duplicate release | Adapt | CI, lab server, community | The talk says one honest watcher is enough. (our note: the owner's own box could also be a watcher for its fleet.) |
| Tie the log to our rebuild check: a release is "good" only if logged and independently rebuilt to the same checksum | Adapt | Image build, release gate | The talk shows the two ideas need each other: same file for everyone, and that file matches the source. |
| Log signed kits and offline packs the same way | Watch | Kits, Market | Third-party kits are the more likely place for a targeted bad update. Do after the core image. |
| Wait for transparency support in Debian's own APT for the Debian packages we consume | Watch | Image build | Not finished in the talk. Our pinned snapshot checksums already fix which Debian packages we use, which limits targeting at build time. |

## Debian packages, tools and commands named

- apt — the Debian package client; would get a proof-checking component; in Debian.
- Release / InRelease file — the archive's signed top-level list of checksums.
- Packages index file — per-suite package list (heard garbled in the transcript).
- dak — Debian's archive software; patches in progress (heard as "dark", UNCERTAIN).
- Log server — the project's own append-only hash-tree server; a new implementation; not stated to be packaged.
- Monitor — the project's watcher component; prototype only.
- Ansible — used to set up the test installations.
- JSON-RPC interface in apt — the likely place to hook in proof checking.
- .buildinfo files — build records, named in the last answer.
- Salsa — Debian's GitLab service; the code was being moved there.
- reproducible-builds mailing list — where to discuss it.

## Open questions and things to verify

- The talk is from 2019 and describes a research prototype. Whether APT in Debian 13 has any of this is not stated and should be checked (our note: do not assume it landed).
- Who would run the log and the monitors for Debian, and what happens to users if the log is down, was not covered.
- How quickly a targeted attack would be noticed depends on monitors actually running; the talk gives no timing.
- The ASUS figure of 500 targeted users is as heard in the transcript; the talk gives no source for it — UNCERTAIN.
- For us: a log only helps if someone outside the project watches it. With a small user base that needs a deliberate plan.
- For us: does TUF's snapshot and timestamp design already cover part of this? It protects against old or mixed metadata, not against a key holder signing a second, private release (our note; verify against the TUF specification).

## One line from the talk

"All the security rests in the signing key of the archive."
