<!-- SPDX-License-Identifier: Apache-2.0 -->
# git-debrebase - new tool for managing Debian packaging in git

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=iov10lD7tcg |
| Event and speaker | DebConf18 (the archive link in the transcript header, dated 2018-07-30). The host introduces "Ian and Sean"; the speaker later names himself "Dizzy" on IRC and Sean as "SP Witten" (as heard; UNCERTAIN spelling; most likely Ian Jackson and Sean Whitton) |
| Length | 37 |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a good way to keep our own changes on top of someone else's code, but we package little upstream code ourselves today |

## The answer first
git-debrebase is a tool that keeps a Debian package in one ordinary git branch, with your own changes to the upstream code kept as a clean, ordered list of git commits instead of patch files.
For OneMind it matters only where we carry our own changes on top of another project's source (today: one hardening patch on Tailscale; later: any Debian package we must fork).
The single most useful thing: if we ever fork a Debian package (for example the kernel or a boot tool), keep the fork in git with git-debrebase (or the older gbp pq) rather than hand-edited patch files, so rebasing onto new upstream versions is a normal git job.

## What the talk says
- [00:18] Two speakers present a new git workflow tool for Debian packaging. They place it in the wider toolset: dgit (a tool that publishes a package's git history to Debian users) is separate; neither needs the other.
- [01:12] It is an alternative to gbp pq (git-buildpackage's patch-queue mode), git-dpm, git-pkg and to using raw quilt (a patch-stack tool). Its job is the "delta queue": the changes Debian makes to upstream files, kept as git commits, not patch files.
- [02:19] It does not build, does not make source packages and does not upload. You build with whatever you like; dgit push-source (UNCERTAIN exact spelling) makes the source package for you at upload time.
- [03:01] Main selling point: you edit upstream files and packaging files together on one branch, in any order, with plain git commands (cherry-pick, git am, fixup commits). Other tools make you switch to a separate patch view.
- [04:40] The plain merge workflow from the dgit-maint-merge tutorial lets you edit the source directly, but it does not keep the Debian changes as a linear series, and the source package then squashes everything into a single Debian-changes patch. Keeping a linear queue is what this tool is for.
- [05:11] It stores no extra metadata, so nothing can drift out of sync. There is one branch per line of development; no temporary branches.
- [05:57] The working tree always has the changes applied, so you can build at once with dpkg-buildpackage, and git log and git blame show the true history of each line, upstream and Debian alike.
- [07:14] New maintainers do not need to learn quilt or the "3.0 (quilt)" source format (Debian's format that ships changes as a patch series). Some changes that format cannot represent will still cause trouble.
- [08:54] How it works: a "breakwater" holds unpatched upstream plus the debian/ folder; the delta-queue commits sit on top. Running git-debrebase -i (an interactive rebase) splits mixed commits: the packaging half goes into the breakwater, the upstream half into the queue.
- [12:43] New upstream version: git-debrebase new-upstream merges the new upstream commit (found by a version tag by default) via a special "anchor merge", adds a changelog entry and rebases the queue. Patches already taken upstream usually drop out on their own.
- [14:50] Publishing: it makes a "pseudo-merge" (a merge that keeps only one side's content) so the branch fast-forwards from what was pushed before, plus an auto-generated commit that writes debian/patches. The "stitch" or "conclude" step makes the branch pushable to Salsa (Debian's GitLab).
- [18:10] Conflicts during a new-upstream rebase look like normal git rebase conflicts; you can abort and lose nothing, since everything thrown away was generated.
- [19:51] Known gap: if two people edit the same branch in parallel and their branches diverge, merging them back is not handled; teams must coordinate. The tool warns when divergence is about to happen.
- [21:00] Demo on a real package (an Emacs add-on): commit a mixed change, run an interactive rebase, see it split and reordered, then conclude to make it pushable.
- [28:16] Status then: in Debian testing and stretch-backports, used for Xen security updates with many patches. Start with the tutorial man page in the dgit package; git-debrebase(5) has the data model, git-debrebase(1) the commands.
- [35:45] Q&A: a converter from gbp exists (convert-from-gbp) and back (convert-to-gbp). Warning: running git-debrebase on a gbp pq branch by mistake throws away its patches.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| If we fork a Debian package (kernel, GRUB, shim, a driver), keep the fork in git with git-debrebase or gbp pq, never as hand-edited patch files | Adapt | Our own .deb packages, kernel variants | New upstream versions become a normal git rebase; history and blame stay readable (our note) |
| Keep our Tailscale hardening change as a git commit on top of the pinned upstream tag, rebased each release, and export the .patch from it | Adapt | os/rootfs (we carry one patch file today) | Same delta-queue idea without needing Debian packaging; makes upgrades and review easier (our note) |
| Use dgit to fetch the exact git history of any Debian package we rebuild or audit | Watch | Image build, licence and CVE checks | dgit clone gives a git view of what is really in the archive (our note) |
| Put git-buildpackage, dgit and git-debrebase (dgit package) in the "Package and Image Builder" tool kit | Take | Signed tool pack for owners and CI | Our kit list already names git-buildpackage; dgit is the matching Debian-native git tool (our note) |
| Train our own packagers on plain git, not quilt | Adapt | Developer docs | The talk's point: git skills transfer, quilt skills do not |
| Agree one rule for our team: only one person rebases a package branch at a time | Take | Our packaging repos | The talk says divergent rebased branches are hard to merge back |
| When building from a fork, ship the generated patch series in the source package so reviewers see each change separately | Adapt | SBOM, licence tracking | Clean per-change patches make audits and CVE triage simpler (our note) |

## Debian packages, tools and commands named
Plain words: a "package branch" is the git branch holding one package's source; "upstream" is the original project.

- git-debrebase — keeps Debian changes as git commits on one branch — talk says it is in testing and stretch-backports; the talk places the tutorial man page (not stated for the tool itself) in the dgit package
- dgit — publishes and fetches Debian package history as git; "dgit push-source" uploads — in Debian (talk refers to its man pages)
- dgit-maint-debrebase(7) — tutorial man page for this workflow — in the dgit package
- dgit-maint-merge(7) — tutorial for a plain merge workflow — in the dgit package
- gbp pq (git-buildpackage) — patch-queue workflow the tool replaces — talk names it, does not say where it ships
- git-dpm, git-pkg — older alternatives — named only
- quilt — patch-series tool — named as the thing you no longer need
- dpkg-buildpackage — builds the package from the tree — standard Debian tool
- Salsa — Debian's GitLab server for team repositories
- git rebase -i, git cherry-pick, git am, git merge -s ours, git pull --rebase — plain git commands used in the workflow

## Open questions and things to verify
- The talk is from 2018. Check whether git-debrebase is still maintained and still in the dgit package in Debian 13, and whether the divergent-branch merge problem was ever solved.
- Exact subcommand names (new-upstream, conclude, stitch, convert-from-gbp, convert-to-gbp) were heard through speech-to-text; check the git-debrebase(1) man page. UNCERTAIN.
- Speaker names are not spelled out in the transcript (heard as "Ian", "Sean", "SP Witten"). UNCERTAIN.
- "Zen packages" in the transcript almost surely means the Xen hypervisor packages. UNCERTAIN.
- For OneMind: do we plan to fork any Debian package at all? If not, this stays background.
- The talk does not cover how the tool interacts with reproducible builds or signed tags; check if dgit's signed tags fit our TUF and SBOM chain (our note).
- The talk does not say how large a delta queue it can handle comfortably; the Xen example suggests many patches work.
- Check whether Salsa CI templates support git-debrebase branches out of the box (our note).

## One line from the talk
"you never need to use the quilt program"
