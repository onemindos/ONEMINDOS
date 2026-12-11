<!-- SPDX-License-Identifier: Apache-2.0 -->
# autoforwardportergit, automating the merging of downstream changes

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=Bh0ZTvtdtFo |
| Event and speaker | Peter Green, co-founder of Raspbian (he says so). The archive link points to the 2019 Mini-DebConf in Marseille; the talk itself does not name the event. |
| Length | 38 |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — useful only if we start carrying changed copies of Debian packages; today we mostly avoid that |

## The answer first
A downstream (a distribution built on Debian, like Raspbian) often changes a few Debian packages. Every time Debian updates them, someone must re-apply the change. This talk shows a tool, autoforwardportergit, that does that merge automatically with git and dgit. For OneMind the lesson is mostly a warning: every Debian package we patch is a forever chore. Keep that list tiny, give our changed versions a clear version marker, and, if the list grows, automate the merge the way this tool does.

## What the talk says
- [00:02] The speaker co-founded Raspbian. He built a tool to keep slightly changed Debian packages up to date with new Debian versions, because doing it by hand gets tedious after a few rounds.

- [00:36] Most changes are small: compiler flags, turning off test suites, makefile edits. Real code changes are rare.

- [01:24] The first version (2015) used diff and patch. It was hard to extend to harder cases: patch either works or fails, and when it fails there is no good place for the next automation step to start. Patch also fails when your change was already taken upstream.

- [02:05] After talks with Ian Jackson, creator of dgit (a tool that treats the Debian archive as a git repository), he rebuilt it around dgit, and in 2017 moved Raspbian-specific settings into a config file so others can use it.

- [02:45] Terms: "upstream" is where you get packages (Debian, or Ubuntu); "downstream" is you; a "version marker" is a tag added to the version number, like +rpi for Raspbian or +ubuntu, so your packages are recognisable and sort correctly.

- [03:58] Step one: pull both upstream and downstream packages into a local repository using reprepro (a tool that runs a small Debian package archive). A package whitelist controls which ones.

- [04:46] Step two: his tool pool-to-git (earlier called dsc-dir-to-git) imports source packages into git with a sensible history. It insists on the direct parent for downstream versions but is relaxed for upstream ones.

- [05:52] If an old common ancestor version is missing, it fetches it from snapshot.debian.org (Debian's archive of every past package). Without that shared ancestor, git cannot merge sensibly.

- [07:06] Git merges most files fine. Known trouble files get custom fixers: debian/changelog (always conflicts; their own tool, or merge-changelog), debian/patches/series (treated as a loosely ordered list), debian/control (dropped build dependencies whose versions Debian bumped), and symbols files (lists of library functions that differ per architecture).

- [09:35] When it cannot auto-resolve (debian/rules is the usual case), it writes the conflicting file list at the top of debian/changelog so the package cannot build by mistake, commits the conflict markers to a special private branch, and a human finishes the job.

- [11:00] dgit works on "patches applied" trees, so the quilt patch list can drift out of line. The tool removes fuzz (dpkg-source refuses fuzzy patches, quilt accepts them), drops patches that no longer apply, and lets dgit create one patch for whatever is left.

- [12:54] It can then build binaries with sbuild (a clean-room Debian package builder). Raspbian needs this because it has no builders for architecture-independent (arch-all) packages, so the tool must also produce those. It can optionally publish real git history with dgit push, which needs a dgit server, so that is off by default.

- [13:49] Live demo: an old "hello" package from snapshot.debian.org is patched to fake a downstream version and forward-ported to the current sid version. The config file holds paths, the version marker, a revert marker, sbuild and dgit push switches, suite names and the working branch. It failed once because a temporary folder did not exist, then worked.

- [28:30] Q&A: he knows of no other users yet and is unsure whether to package it for Debian. A Kali developer asked about merging from upstream sources; the speaker said it needs the right common ancestor and a changelog plan.

- [32:41] Asked about autopkgtest (Debian's tests that run against installed packages), he admitted Raspbian mostly ships "if it compiles", though build-time tests do run via sbuild. Without a dgit server the tool still works, with messy git history.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep a written, short list of any Debian packages we modify, and prefer config or a separate add-on package instead (our note) | Take | Our own .deb packages, house rule | Each patched package is a merge job on every Debian update; the talk shows how much work that is |
| Give any rebuilt Debian package a version marker such as +onemind1 (our note) | Take | Package repo, SBOM | Makes our changed builds easy to spot in the SBOM and keeps version order right |
| Keep fetching old versions from snapshot.debian.org when we need history | Take | Image build | We already build from pinned snapshot.debian.org with mmdebstrap; the talk confirms snapshot is the right source for common ancestors |
| If we ever carry more than a few patched packages, use dgit-based merging like this tool | Watch | Packaging CI | Proven by Raspbian, but only one user and maybe not packaged in Debian |
| Run build-time tests (sbuild) and autopkgtest on anything we rebuild (our note) | Adapt | CI, CVE/test gate | The speaker admits Raspbian mostly ships once it compiles (build-time tests do run); that is not enough for a box that updates itself |
| Use reprepro or a similar small archive for our own packages (our note) | Watch | Kits, offline packs | The talk uses reprepro as the local store; worth comparing with what we use |

## Debian packages, tools and commands named
- autoforwardportergit — the tool in the talk, runs from a git checkout — the speaker says it is not packaged in Debian yet
- pool-to-git (formerly dsc-dir-to-git) — part of the same tool, imports source packages into git — not in Debian as far as the talk says (UNCERTAIN spelling)
- dgit — treats the Debian archive as git — a Debian tool (the talk does not say how widely it is used)
- dgit push — publishes git history alongside uploads; needs a dgit server
- reprepro — small local Debian archive manager — talk uses it, does not state Debian status
- snapshot.debian.org — archive of all past Debian package versions
- merge-changelog — merges debian/changelog files (UNCERTAIN exact name; heard as "merge changelogs")
- quilt — patch stack tool
- dpkg-source — builds and unpacks source packages; refuses fuzzy patches
- sbuild — clean-room package builder
- git-buildpackage — mentioned for fake merge points with upstream tarballs (heard as "Git build package")
- autopkgtest — Debian's installed-package test runner (raised in Q&A)

## Open questions and things to verify
- Is autoforwardportergit still maintained, and was it ever packaged for Debian? The talk dates from 2019 (per the archive link).
- Does OneMind modify any Debian package today, or only add our own packages? If none, this talk is background only. (our note)
- Debian has since grown more git-based tools (for example tag2upload and dgit improvements); a newer approach may fit better. (our note, verify)
- "Auto Forward Portaget", "Digit", "eGIT" in the captions were read as autoforwardportergit and dgit.
- The revert marker feature was only briefly explained; its exact behaviour is UNCERTAIN.

## One line from the talk
"if it compiles ship it"
