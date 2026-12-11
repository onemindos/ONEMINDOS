<!-- SPDX-License-Identifier: Apache-2.0 -->
# salsa.debian.org state of affairs

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=lsv8UsegTlc |
| Event and speaker | A Debian mini-conference in Hamburg (the speaker mentions a sprint "here in Hamburg"; the recording header gives May 2018); speaker introduced only as Alexander, a mailing-list admin and backports FTP master. The talk is from 2018 (it speaks of Debian's old host being switched off that June). |
| Length | 48 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — useful background on Debian's GitLab (Salsa) and its CI, but it is about Debian's own infrastructure, not about our OS |

## The answer first
Salsa is Debian's GitLab server. It replaced the old Alioth host in 2018. For OneMind it matters only as the place Debian package sources and CI live, and as a short lesson in how to run a GitLab-style CI for Debian packages. Nothing here changes how we build the OS.

## What the talk says
- [03:49] Alioth, the old Debian project host, ran on an old Debian release (Wheezy, near the end of security support) [05:24] and used Git at file-system level, so a pushed hook could run code as another user. That was a security problem and a reason to replace it.
- [06:51] After a community survey, the team compared Pagure, GitLab and Gogs/Gitea; Pagure was not stable enough, Gitea too small for tens of thousands of repositories.
- [08:21] GitLab was chosen at an August 2017 sprint because it already had CI, code review, wiki and runners, and scales. After talks, GitLab's contributor licence agreement was replaced [10:35].
- [10:59] Salsa was set up twice, then moved to a Debian-admin-run machine and installed as an unprivileged user with Ansible. It went to public beta at Christmas and official status in late January.
- [13:41] Numbers then: about 23,700 repositories, 3,200 users, 400 groups, about 90 GB. On Alioth, new projects were stopped in May, Bazaar, Mercurial, Darcs and project websites were switched off [12:10], the remaining version-control systems were due by month end, and Alioth ends 1 June [13:27].
- [20:46] What users gained: merge requests (also by mail), issues with boards, webhooks (IRC bots, "tag pending" for bug reports, calling outside CI), a web editor, and two-factor login with security keys or one-time codes.
- [29:19] GitLab CI: a YAML file in the repo drives jobs in Docker containers on two shared runners (one on a cloud, one sponsored hardware). Examples: build packages with git-buildpackage, run autopkgtest, publish static sites with GitLab Pages. A warning: importing an upstream repo that has a CI file will run it on Debian's runners.
- [40:30] The API covers nearly everything the web page does. Use a library rather than raw curl, so paging works.
- [14:14] Open wishes: own Docker registry, more runners, a Kubernetes instance for GitLab's DevOps feature [15:48], and a new single-sign-on back end for guest users [16:28].
- [18:15] Trade-offs: no shell access, no custom server-side hooks (webhooks instead) and no custom domains for Pages. Hosting is fine for anything open source and Debian-related [35:56].

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Know that Debian sources and packaging CI live on Salsa (GitLab) | Watch | Own .deb packages | If we patch or rebuild a Debian package we may follow its Salsa repo (our note) |
| Package-build CI pattern: git-buildpackage plus autopkgtest in a container | Adapt | Our .deb packages, CI on GitHub Actions | Same idea, different host; useful template for our own package pipeline |
| Do not run unvetted upstream CI on shared runners | Take | Self-hosted runners | Our self-hosted runners should not run untrusted workflow files from forks |
| Self-hosted GitLab | Not for us | Hosting | We use GitHub already |

## Debian packages, tools and commands named
- GitLab (and GitLab CI, GitLab Pages), git-buildpackage (gbp), autopkgtest, Ansible, KGB and an IRC bot (webhook targets), Docker, Hugo, curl, TOTP and U2F keys, the Debian Bug Tracking System (BTS), Kubernetes.

## One line from the talk
"We won't give anyone a shell on Salsa Debian Org."
