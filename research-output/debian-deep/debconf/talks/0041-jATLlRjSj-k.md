<!-- SPDX-License-Identifier: Apache-2.0 -->
# Kubernetes in Debian: A Resurgence from the Ashes

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=jATLlRjSj-k |
| Event and speaker | A Debian conference session; event name and year are not stated in the talk. Speaker introduced as Arthur (no surname given; the closing thanks use a different name, likely a slip). He says he has contributed to Debian since 2019 and became a Debian Maintainer in the last year. His employer was not heard clearly. |
| Length | 21 minutes |
| Area | cont |
| Transcript source | YouTube auto-captions (errors in names and terms are possible) |
| Worth for OneMind | 2 — confirms that Debian ships only the kubectl client, not a way to run a cluster, so our k3s route stands; good background, little to build |

## The answer first

Kubernetes had rotted in Debian and was removed. A small new team brought back one piece properly: kubectl, the command-line client. The parts that actually run a cluster (kubelet, kubeadm) are plans, not packages.
For OneMind this means "Debian native first" cannot apply to our cluster yet: by this talk's account Debian packages only the client, not the parts that run a cluster, and nothing in the talk mentions k3s. (our note)
The single most useful thing to do: keep fetching k3s from upstream with pinned checksums as we do now, write down this talk as the reason, and re-check once a year.

## What the talk says

- [01:34] The Debian Kubernetes team was formed about a year before the talk. Its goal: one place to maintain the packages, and to stop "vendoring" — shipping private copies of other projects' code inside your own source.
- [01:57] It took over two years to package all the bundled dependencies as proper Debian packages, just to make kubectl build. About seven people reviewed; the Debian Go team helped.
- [02:26] Before: the Debian package sat at version 1.20.5, was unmaintained, had open security issues (CVEs) and packaging warnings, and had been removed from "testing", the pre-release branch.
- [03:08] Kubernetes is written in Go. Go projects often commit a `vendor` folder with copies of every library. Debian does not accept that: the folder is deleted and the already-packaged libraries are used.
- [03:49] Kubernetes keeps all its libraries in one giant repository. Upstream now mirrors each library to its own repository with matching tags, so Debian can package each one separately and have uscan (the tool that watches for new upstream releases) track them.
- [04:52] Key technique: a long "Files-Excluded" list that strips everything not needed when the source is imported. About 30,600 files went away and the source archive shrank from 14 MB to 3.2 MB.
- [06:13] Good side: a short copyright file and fewer build dependencies. Bad side: every upstream release needs a manual check for new folders, and updates must be done across many source packages in the right order.
- [07:39] The fix landed as one very large merge request (57 commits). The web view could not display it, so it was reviewed as plain patches.
- [08:24] Thanks to Salsa CI, autopkgtest and reproducible-build checks, Kubernetes code was tested on several architectures, the speaker thinks perhaps for the first time; problems, mainly on 32-bit systems, were found and sent upstream.
- [09:00] The package's test uses kind, a tool that starts a throwaway Kubernetes cluster inside Docker containers. The test makes two clusters, switches between them, creates a namespace, deploys nginx, scales it up and down, and cleans up. It needs a full virtual machine, root and internet access.
- [10:46] The package tracker page is now clean. The version lags the newest because of the release freeze. A team documentation page lists what Debian ships versus what you must still get from upstream.
- [12:16] Next: kubelet (the agent that runs on every node), then kubeadm (the tool that creates a cluster), so clusters can be built from Debian packages alone. Also planned: Kompose (turns Docker Compose files into Kubernetes files), k9s (a terminal dashboard) and Helm (a package manager for Kubernetes apps).
- [14:00] Summary: kubectl 1.32.3 is in Debian and aimed at the Trixie release, with bash, zsh and fish completions and manual pages included. Plan to move to 1.33.2 after the freeze.
- [15:36] Question: upstream releases about every six months with short support, which does not fit Debian stable. Answer: perhaps backports or a "fast track" channel; not decided.
- [16:30] Biggest current difficulty: finishing the remaining dependencies. Many Go libraries already in Debian are very old, so each new Kubernetes package first needs updates contributed to the Debian Go team's packages.
- [17:48] Size of the effort: around 40 packages, mostly new; three people doing the updates.
- [18:52] A Debian infrastructure person adds that they are considering Kubernetes for Debian's own services, but only if it stays in stable release after release.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep installing k3s from the upstream release with pinned checksums | Take (we already do this) | k3s on the box, image build | Per the talk, Debian has only the client. Our image build already downloads k3s and its offline images and checks pinned SHA-256 sums. Record "Debian has no native way" as the stated reason, as our house rule asks. (our note) |
| Do not swap our kubectl for Debian's package | Not for us | k3s, CLI | k3s brings its own kubectl at the matching version. Debian's lags, and upstream only supports a small version gap between client and cluster. (our note) |
| Re-check yearly whether kubelet and kubeadm reached Debian stable | Watch | k3s, Debian-native plan | If they land and stay, a Debian-native cluster becomes possible. Three volunteers and a six-month upstream cycle make this uncertain. |
| Copy the test idea: start a real small cluster, deploy, scale, delete | Adapt | QEMU boot batteries, Market app tests | A short end-to-end smoke test like theirs proves the cluster works after boot and after an A/B update. Ours should use k3s on the booted image, offline, not kind with internet. (our note) |
| Use "Files-Excluded" plus uscan if we ever package a Go program as a proper .deb | Adapt | Our Go daemon and CLI packages, licence tracking | Removing unused vendored code shrinks the licence review and the SBOM. For our own Go code we may keep vendoring, since we are not uploading to Debian. (our note) |
| Consider Helm, k9s or Kompose from Debian when they arrive | Watch | Market, CLI | Named only as plans in the talk. |

## Debian packages, tools and commands named

- kubectl — command-line client for Kubernetes — in Debian at 1.32.3 per the talk.
- kubelet — node agent — planned, not yet in Debian per the talk.
- kubeadm — cluster setup tool — planned, not yet in Debian per the talk.
- kind — runs Kubernetes inside Docker for testing — the speaker says he packaged it earlier.
- Docker — container engine used by the test — status not stated.
- Kompose (heard as "compose") — Docker Compose to Kubernetes converter — planned.
- k9s — terminal user interface for clusters — planned.
- Helm — package manager for Kubernetes apps — planned.
- uscan — checks for new upstream versions and applies Files-Excluded — part of Debian tooling.
- Files-Excluded — a field in the package's copyright file listing files to strip on import.
- autopkgtest, Salsa CI, reproducible builds — Debian's test systems, used on the package.
- debtree (heard as "dab tree") — draws a package dependency graph.
- help2man — makes a manual page from a program's help text — to be replaced by upstream's generator.
- Go ("Golang") — the language; the Debian Go team maintains its libraries.

## Open questions and things to verify

- The year is not stated. The talk refers to the freeze before the Trixie release.
- UNCERTAIN: the speaker says kubectl is in "stable" and in the same breath that it will "hopefully" be in the next stable (Trixie). Most likely it was in testing at the time. Check the version actually shipped in Debian 13.
- UNCERTAIN: the speaker's surname and employer; a figure of "51 people" for the merge request (possibly review comments, not people); the helper named "João Pedro" and "Samuel".
- The talk never mentions k3s, containerd or any container runtime in Debian. (our note) Check separately whether containerd and runc from Debian 13 could replace the ones bundled in k3s; that is a different question from this talk.
- No answer yet on how fast-moving Kubernetes will be kept current inside a stable Debian release.
- (our note) The Debian binary package name for kubectl is not said in the talk; look it up before citing it anywhere.

## One line from the talk

"that's a nightmare for us"
