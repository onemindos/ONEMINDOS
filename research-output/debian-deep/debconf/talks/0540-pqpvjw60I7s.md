<!-- SPDX-License-Identifier: Apache-2.0 -->
# Fresh Upstreams, Daily Builds

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=pqpvjw60I7s |
| Event and speaker | DebConf21 (online); speaker gives his name as "Jan-Werf Nooy" (garbled by the speech-to-text, UNCERTAIN; real spelling not stated in the talk); he works on the Debian Janitor |
| Length | 21 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — shows how to auto-update packages to new upstream versions; our image pins old snapshots on purpose, but the packaging hygiene it asks for is worth copying |

## The answer first
A tool called new-upstream tries to bring a Debian package up to the newest upstream release or a daily Git snapshot with no human help, then builds it and runs its tests. OneMind pins package versions for reproducibility, so we should not use the daily builds on the box. The lesson for us is to keep our own packages tidy so such tools, and our own update scripts, work.

## What the talk says
- [00:45] A distribution adds review, licence checks and security updates on top of upstream code. The price is that packages lag behind upstream, because updating is manual bookkeeping.
- [04:10] The manual routine: download the tarball and signature, verify it, repack it, filter non-free files, read the changes, move the debian folder over, build, test by hand, upload.
- [06:40] Tools now make most steps automatable: Git for nearly everything, the Vcs-Git field and the vcswatch service, and debcheckout to find a package's repo.
- [08:35] DEP-12 (a YAML file, debian/upstream/metadata) records where upstream code, bugs and docs live. About 10,000 of roughly 30,000 packages ship one; the guess-upstream-metadata tool can draft it.
- [10:35] autopkgtest lets packages declare tests run on the installed package (about half the archive has them). Debian's CI runs them, so a bad update is caught.
- [11:35] The debhelper "dh" style needs little config and is easier for machines to edit than old makefile styles. That makes automatic updates feasible.
- [14:45] new-upstream merges the new release into the Git repo, refreshes patches, builds, adds missing build dependencies from the log, runs autopkgtest, and gives up if anything fails. It can use releases or daily snapshots.
- [17:20] Result across the archive (run by the Debian Janitor): in about 35% of cases the package was already at the latest release; about 20% of packages, near 2,200 of 30,000, updated to a new release and passed tests; about 5,500 worked as nightly snapshots. Failures come from patches that no longer apply and conflicts with upstream, and (at [19:15]) merge conflicts, transitions and new dependencies that Debian does not have yet. For about 20% of packages the tool cannot tell where upstream lives. About 8,000 such builds are offered in an apt repository.
- [01:30] Debian sets a minimum bar of review that a random package from a language registry does not have: licence review, Policy "must" rules, and promises about security updates. He notes malware has turned up in such registries in the last year.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Give every one of our own .deb packages a watch file, DEP-12 metadata, dh-style rules and an autopkgtest | Adapt | Our own .deb packages | Makes updating and testing cheap and lets Debian tools help (our note) |
| Do not put janitor daily-snapshot builds on a box | Not for us | Pinned snapshot image, A/B updates | We pin on purpose; moving daily builds would break reproducibility (our note) |
| Use the "build, run tests, give up if red" loop as a pattern for our own rebuild bot | Watch | CI, CVE scan gate | Only bumps that pass tests would reach a pull request (our note) |

## Debian packages, tools and commands named
- new-upstream, upstream-ontologist (guess-upstream-metadata)
- debhelper (dh), cdbs (old style), uscan and debian/watch, pristine-tar
- autopkgtest, debcheckout, vcswatch, qa watch
- DEP-12 (debian/upstream/metadata), Vcs-Git field
- Debian Janitor

## One line from the talk
"We don't end up with packages that are obviously broken."
