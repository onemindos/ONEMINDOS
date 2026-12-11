<!-- SPDX-License-Identifier: Apache-2.0 -->
# OpenStack, update in Debian, Gerrit, Jenkins, and CI/CD for packages

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=IFnqM2l6MO0 |
| Event and speaker | DebConf16 (from the archive link in the transcript header); speaker not stated in the talk (a Debian OpenStack packager who works for a company that consults on OpenStack) |
| Length | 34 min |
| Area | test |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — the CI idea (build, install-test, then promote to a "tested" repo) is useful; the OpenStack news is not |

## The answer first
The speaker packages OpenStack (big cloud software) for Debian and proposes that every Debian package be built and checked by a robot after each proposed change, using a code-review gate. The part worth keeping for OneMind is the pipeline shape: build in a clean chroot, install everything on one machine, run real tests, and only then move packages to a "tested" repository.

## What the talk says
- [01:50] A tour of what is new in OpenStack that year: better IPv6, DNS integration, rolling upgrades for Nova and Cinder (upgrade a service without taking it down), and metering split into two projects.
- [06:40] 22 OpenStack services are packaged in Debian, more than any other distribution, and Ubuntu often takes them from Debian.
- [07:30] Port to Python 3: libraries, clients and most services pass their unit tests. Nova is about 72 percent done and Swift lags. The speaker will not switch services to Python 3 until functional tests also run on it, planned after the stretch release.
- [10:14] Plan: ship both Python 2 and Python 3 versions of each program and pick one with update-alternatives in the post-install script, so users are not broken during the move.
- [11:26] User survey lessons: most OpenStack use is in company data centres, Puppet and Ceph are popular, and Debian is only about 3 percent of the base OS, partly because one big vendor runs its packages on Ubuntu.
- [16:10] The pipeline: a patch is pushed to the Gerrit review system, Zuul (job scheduler) asks Nodepool for a fresh Debian VM, sbuild builds the package, and feedback appears in the review page. The speaker suggests adding checks such as adequate; they were not yet part of it.
- [18:20] After a build, all packages install on one all-in-one machine, real functional tests start VMs and networks, and only then are packages moved from the unofficial backports repository that Jenkins builds into a second repository marked as tested.
- [17:36] Status: still experimental. Only the tests inside the package build run; reverse-dependency checks are not done yet, though the speaker would like them in Debian.
- [23:05] The donated cloud machines are AMD64 only (no other CPU types).
- [27:42] A clean build machine is more trustworthy than a developer's laptop that may be polluted; if trusted enough, it could upload straight to the archive, if the archive team agrees (the speaker doubts they would).
- [21:00] Proposal: let any Debian developer fetch a package, add a review file, and push it for review. Only the maintainer may approve. Might use donated cloud compute, and Gitlab would also do. Questioners warn packaging patches must still reach upstream.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Add a "tested" repository stage: images and our .deb files are promoted only after an install-and-run test | Adapt | CI on GitHub Actions, image build, our .deb packages | Same gate idea, simpler tools |
| Build in a clean chroot (sbuild or mmdebstrap) and run adequate on every change | Adapt | Own .deb packaging | The talk uses sbuild and suggests adequate; mmdebstrap and lintian are (our note) |
| Ship old and new versions side by side with update-alternatives during a big switch | Watch | Python gateway upgrades | (our note) Useful pattern for risky migrations |
| Run OpenStack | Not for us | none | We use k3s |

## Debian packages, tools and commands named
- sbuild, adequate, update-alternatives, dget
- OpenStack services and clients, Python 3 and Python 2 packaging
- Puppet modules for OpenStack, Ceph
- Gerrit, Zuul, Nodepool, Jenkins, git-review, dgit
- GitLab (as an alternative review tool)

## One line from the talk
"Cloud is really just a level of abstraction in infrastructure." (said by an audience member in the Q&A)
