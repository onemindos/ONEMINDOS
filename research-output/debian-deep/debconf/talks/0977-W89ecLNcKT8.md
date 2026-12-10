<!-- SPDX-License-Identifier: Apache-2.0 -->
# Software transparency: package security beyond signatures and reproducible builds

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=W89ecLNcKT8 |
| Event and speaker | DebConf18, 29 July 2018 (from the archive address in the transcript header). The speaker's name is not stated in the talk. |
| Length | 38 minutes |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — a clear idea we could later apply to our own updates, but in the talk it is a research prototype with no shipped tool |

## The answer first

A signature only proves that the key holder signed a file. It does not prove that everyone got the same file.
This talk proposes a public, append-only log of everything the Debian archive publishes, so a stolen signing key cannot be used to send a bad package to one chosen victim in secret.
For OneMind the lesson is about our own update signing key: it is all-powerful, exactly like Debian's archive key.
The most useful thing to do: write down a public list of every release we sign (name, version, hash) from the very first signed release, so a later transparency log has a complete history to start from.

## What the talk says

- [00:20] The topic is the security of software distribution: making sure the software that reaches a user's machine is the software that was meant to be there. The proposal adds a layer on top of signed APT and reproducible builds.
- [01:11] Real incidents are listed: phished browser extension developers, bad container images on a public hub, compromised npm packages, a compromised distribution account on a code hosting site, and bad packages in a user repository.
- [02:11] How Debian works today: a person uploads, the archive signs, and mirrors pass packages and metadata to clients. The mirrors need not be trusted because of the archive signature.
- [03:27] The weakness: the archive signing key is all-powerful. If it is misused, nothing else stops it. Uploaders are also trusted.
- [03:54] Two goals. First, make it impossible to send a bad package to specific users only (a "targeted backdoor"), even if the archive is compromised. The speaker is clear that a bad package sent to all users cannot be prevented this way, only made visible. Second, make everything checkable from outside: source exists for every binary, the binary really comes from that source, the responsible maintainer is known.
- [05:35] The core idea: make sure everybody runs exactly the same software. Then an attacker must attack everyone at once, which is much easier to notice. One person's audit of a package then counts for every install.
- [06:50] A new part is added, the log server. It must not become another party you have to trust; clients can check its behaviour from outside.
- [08:27] The log uses a hash tree (also called a Merkle tree): each item gets a fingerprint, pairs of fingerprints are fingerprinted again, up to one top value, the tree root. Any change below changes the root.
- [11:07] Two things the log can prove cheaply: that a given item is in the log (inclusion proof), and that the log only ever grew and was never rewritten (append-only proof).
- [12:04] The full picture: the archive sends package metadata and source packages to the log. The APT client gets an "auditor" part that checks the release file is in the log and the log is consistent. Independent "monitors" watch the whole log and run deeper checks.
- [16:00] What the plan needs from Debian: the archive submits to the log and passes on the log's signed promises, regular releases, reproducible builds with the build record (buildinfo file) covered by the release file, source-only uploads, and the keyring of allowed uploaders as a package. Packages known not to build reproducibly could be put on an exception list.
- [17:39] Running the log: probably more than one log server, with read-only front ends. The speaker expects this to be easier than certificate transparency, because only the archive submits entries.
- [18:55] What monitors check: nothing missing in the metadata, source present for every package, version numbers always go up, uploads signed by an allowed key, and binaries really rebuild from their source.
- [20:32] Who benefits: maintainers can be told of every upload made with their key; the keyring team can confirm the keyring was obeyed; archive operators get proof their metadata is correct.
- [22:34] Status: prototypes exist for every part, but no patches for APT or the archive. A test with two years of Debian testing data before the stretch release gave about 270,000 log entries and about 400 GB of storage, mostly source packages. Rebuilding packages is the main cost for a monitor.
- [26:40] Question on log growth over decades: the speaker has no own proposal; certificate transparency seems to use separate logs per year.
- [27:36] Question on replaying old packages (a "freeze attack"): APT already limits this with the validity date in release files.
- [29:18] Question on who runs it and what if the log is compromised: only the speaker works on it so far. He imagines the Debian project running the log server, with monitors run independently. Misbehaviour of a compromised log should be detectable; details depend on the attack.
- [34:06] APT integration is not built. Options: ship the proofs most clients need through the mirrors, or have every client ask the log server.
- [35:31] Question on offline use: shipping proofs with the package is possible. Several generations of the small consistency proofs would be packed into one file; a client too far behind would still need to go online. The install phase is not worked out.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Treat our update signing key as the single all-powerful point and plan for its misuse | Take | Update signing, key ceremony | The talk's main warning applies to us one-to-one. (our note) Our TUF metadata already splits roles and sets expiry; keep the root key offline on the hardware keys. |
| Publish a public, append-only release ledger (version, board, hash of bundle and metadata) starting with the first signed release | Adapt | Release process, update metadata | (our note) Cheap first step towards the talk's goal that everyone gets the same software. A plain signed list in the public repository is enough to begin. |
| Have the box compare what it was offered with the public ledger before installing | Watch | Update client on the box | This is the "auditor" role from the talk. (our note) Needs an offline answer first, because our boxes must update from offline packs too. |
| Later, move the ledger to a real transparency log | Watch | Release infrastructure | (our note) Open tools for this exist today (for example Sigstore Rekor, Trillian-based logs, sigsum). Check licence and whether we can self-host with no outside account before choosing. |
| Keep reproducible builds as a hard requirement | Take — we already do this | Image build | In the talk, monitors rebuild packages to tie binary to source. (our note) Our build pins a Debian snapshot and has a reproducibility check. |
| Ship the build record (list of exact inputs) with every release | Take | SBOM, release artefacts | The talk relies on the buildinfo file to tie binary to source. (our note) Our SBOM per image plays this role; make sure it is signed and listed in the ledger. |
| Apply the same thinking to Market apps and kits | Watch | Market, kits, offline packs | (our note) A targeted bad kit is the same attack. Not needed for the first release. |
| Run a Debian-wide log ourselves | Not for us | — | (our note) That is Debian's job; we only consume Debian through pinned snapshots. |

## Debian packages, tools and commands named

- APT (called "secure apt" in the talk) — Debian's package tool with signed metadata — in Debian
- Release / InRelease file, Packages file — signed metadata listing package hashes — part of the Debian archive
- buildinfo file — record of the exact build inputs — used by reproducible builds
- Debian keyring package — list of keys allowed to upload — discussed as the authority
- Log server, auditor, monitor — the three new parts of the proposal — prototypes only, not in Debian
- Certificate transparency — the public log system for web certificates — named as the model
- Four further references were shown on a slide but not read out: a theory paper, another software-distribution security system, a similar idea for Firefox, and a new proposal — names not stated in the transcript

## Open questions and things to verify

- The talk is from 2018 and describes a prototype. (our note) We do not know from the talk whether any of it reached Debian; check the current state before citing it as a Debian feature.
- The speaker says the code is in Git but the address is not spoken.
- The speaker admits reproducible-build checking was not yet running in the prototype, and that the odd findings in the test data (missing source, missing version bump) were not yet investigated.
- UNCERTAIN: the release-file validity was given from memory as roughly seven days.
- UNCERTAIN: the second reference on the slide, a different security system for software distribution, may be TUF (which we use); the name is not spoken.
- For us to decide: how does a box that is offline for months check a ledger? The talk's answer (ship a bundle of small proofs with the package) is a sketch, not a design.
- For us to verify: what our current TUF setup already gives (role separation, expiry, rollback protection) and what it does not (proof that every box saw the same release).

## One line from the talk

"we want to make sure that everybody runs the exact same software"
