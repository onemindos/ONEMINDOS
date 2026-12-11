<!-- SPDX-License-Identifier: Apache-2.0 -->
# how to use 'apt-repos' to inspect multiple apt repositories

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=ZxSNrYA0jOY |
| Event and speaker | DebConf20 (2020), per the archive link in the transcript header. Speaker introduces himself as Christoph, formerly of the LiMux project at the Munich city administration |
| Length | 22 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — lowered from 3: a handy 2020 lookup tool, but it only lists versions, nothing in the talk covers snapshots, signatures or security, and Debian already has rmadison and apt-cache policy for simple version questions (our note); nice to have, changes no decision |

## The answer first
apt-repos is a Debian-packaged command-line tool that lets you look inside many apt repositories at once without adding them to your system.
It answers questions like "which version of package X is in each suite?" and "is my mirror the same as the original?".
For OneMind, it is a cheap way to compare our pinned snapshot.debian.org copy against current Debian 13 security, and to check our own apt repo.
Most useful thing to do: try apt-repos in CI to produce a readable "what changed between this build's snapshot and the last one" list, and keep that list in git, as the speaker did.

## What the talk says
- [00:12] The speaker wrote apt-repos while working on LiMux, Munich's city Linux distribution, which grew to about 15,000 PCs before the city decided in 2017 to end it.

- [01:45] As the team was going to shrink, they simplified their deployment and repository management so fewer people could run it; apt-repos came out of that. He still uses it in a new job at another company.

- [02:44] The problem: a Debian-based distribution tracks many "suites" (a suite is one named set of packages, like buster-updates). There are upstream main, security, updates and backports suites, third-party repos, PPAs, and your own suites for development, testing and production, plus mirrors.

- [04:53] Multiply by the previous, current and next release and one team can be tracking around 24 suites.

- [05:17] Typical questions: which suites make up our distribution, where is a package and in which version, which upstream did a package come from, which update packages do we ship, is a mirror up to date, and is there a changelog of a custom repository.

- [06:17] Option one is to browse a repository's dists and pool folders and unpack the Packages index files by hand; too slow.

- [06:52] Option two is the repository server tools (dak, aptly, reprepro, debmirror), but you must be logged in on the server and learn different syntax for each.

- [08:05] Plain apt can show versions, but you would have to add all 24 suites to your own machine's sources list, which nobody wants.

- [08:40] apt-repos uses the same apt library (heard only as "the lib apt package library") underneath, but reads its own JSON config files, builds a temporary sources list for the suites you pick, and offers apt-like subcommands: suites, ls (list), sources, show.

- [09:44] Demo: installed as a Debian package; config lives in /etc/apt-repos and in the user's own config folder. `apt-repos suites` lists known Debian and Ubuntu suites; you add your own repository by giving its URL and which suites interest you.

- [11:26] Suites can be selected with -s and grouped with your own tags, so "my distribution" can be one selector.

- [12:37] `apt-repos ls -s <debian suites> git` shows the version of git across a dozen suites, giving its history across releases. Searching all 31 configured suites for anacron showed Ubuntu bionic apparently reusing the Debian stretch package. Index files can be large (up to about a gigabyte).

- [15:52] Listing a whole suite with a regular expression (-r .) returned about 3,800 packages for Ubuntu focal-updates; output columns can be adjusted.

- [17:11] Comparing two suites with a diff option showed a German mirror of buster-updates matched the main archive; an external diff tool such as meld can be used for a side-by-side view.

- [20:26] There is no built-in changelog for a custom repository, but you can write the package list to a file in list format and commit it to git on each change; the LiMux team did this often.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Add an apt-repos config that knows our pinned snapshot.debian.org timestamp, current trixie and trixie-security, and our own apt repo (our note) | Adapt | Image build, security pipeline | One command shows where each package version differs; no server login needed |
| In CI, write the per-board package list of every published build to a text file in git (our note: we already publish the last build's package list as a channel asset; committing a diff makes history readable) | Adapt | os/update security pipeline | The talk's "changelog by git" trick gives a human-readable record of what each update changed |
| Use the suite-diff feature to check our future own apt repo (planned with reprepro and a +onemind suffix) against what the image actually pulled (our note) | Take | Our own .deb repo, kits | Catches a stale or half-published repo before an image build |
| Use apt-repos as a quick lookup tool when deciding "does Debian 13 have it?" across trixie, trixie-backports and forky (our note) | Take | House rule "Debian native first" | Answers version questions across suites in one go |
| Rely on apt-repos as a security scanner (our note) | Not for us | CVE gate | It only lists versions; Trivy and our CVE check remain the gate |

## Debian packages, tools and commands named
- apt-repos — tool to inspect many apt repositories at once — the talk says it is a Debian package
- apt — Debian's package tool (update, show, policy, search) — in Debian
- libapt-pkg — the apt library apt-repos builds on — in Debian (exact library name as heard; UNCERTAIN)
- dak (Debian Archive Kit) — Debian's own archive software — named as a server-side tool
- aptly — repository management tool — named
- reprepro — repository management tool — named
- debmirror — mirroring tool — named
- meld — graphical diff tool — named as an option for diffs
- Subcommands shown: `suites`, `ls`, `sources`, `show`; options -s (suites), -r (regex), a diff option and a diff-tool option (exact flag spelling UNCERTAIN)

## Open questions and things to verify
- Whether apt-repos is still maintained and present in Debian 13 is not stated (talk is from 2020) (our note: check before use).
- Whether it can read snapshot.debian.org URLs with a timestamp path cleanly is not covered (our note: likely, since it uses normal repository layout, but test it).
- Whether it checks repository signatures (Release.gpg/InRelease) when reading is not discussed.
- The exact names of the diff options were hard to hear (heard "minus diff", "minus DT"). UNCERTAIN.
- LiMux numbers (13,000 and 15,000 PCs, end date 2022) are as the speaker recalled them, not checked.

## One line from the talk
"why couldn't we just use the generic repository structure"
