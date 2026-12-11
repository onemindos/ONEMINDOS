<!-- SPDX-License-Identifier: Apache-2.0 -->
# Docker & Go packaging, an overview of the challenges

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=0sTrKiEdj88 |
| Event and speaker | DebConf18 (from the archive link in the transcript header, 2018). The speaker introduces himself as Arnaud, working at Collabora, new to Debian packaging. |
| Length | 25 |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — explains why Debian's Go/container packages lag upstream; backs our choice to pin upstream k3s binaries |

## The answer first
Packaging a big Go program like Docker "the Debian way" is very hard. Go programs carry
their own copies of libraries ("vendoring"), and Debian wants every library as its own
package. This makes Debian's Docker slow to update. For OneMind, the lesson is: for big Go
tools (k3s, Headscale, NATS) a pinned upstream binary with a written reason is a fair
exception to "Debian native first". Keep a record of what is bundled inside each one.

## What the talk says
- [00:58] The speaker worked on the Debian Docker package for his employer, which uses Docker and Debian internally and for customers. He says he is not a Debian contributor and was new to packaging.
- [01:21] At the time the Debian package was in bad shape: nothing in the stable release (stretch), stuck in unstable, about a year out of date.
- [02:22] There are two ways to get Docker on Debian: `docker.io` from Debian, and `docker-ce` from Docker's own repository. The Docker one has no Debian source package, but its build files are public.
- [02:51] Go makes statically linked programs (one file with everything built in), so the hard part is build dependencies, not shared libraries.
- [04:31] Docker's own package builds from a "vendor" directory: a copy of every library kept inside the source tree. Debian throws that directory away and builds against separate Debian library packages.
- [06:18] Numbers he gives: about 180,000 lines of Docker code versus about 600,000 lines of vendored code; Docker's package has 18 build dependencies, Debian's has 120. So upstream ships monthly and Debian falls behind.
- [08:25] First trap: what to package. The engine (now called Moby) and the command-line tool live in separate repositories, but they are merged into one "docker-ce" repository with a custom tool and cherry-picked commits, so the pieces cannot be packaged separately.
- [11:02] He spent days updating the containerd package (the container runtime under Docker; runc was already well kept in Debian). It was wasted: Docker needed an unreleased commit from containerd's development branch, not the tagged release he packaged.
- [12:35] Docker often pins a random snapshot of a dependency rather than a tagged release, because many Go libraries have few or no tags.
- [12:48] Second trap: circular dependencies. Docker's big components all depend on each other, so they cannot be built as separate packages.
- [14:12] The fix was a "multi upstream tarball" source package: one Debian source that fetches several upstream repositories (containerd, distribution, libnetwork, swarmkit and others) and builds them together. The idea came from Ubuntu's Docker package.
- [15:09] Go libraries rarely declare which versions they need and often have no version tags, so packaging means "build and see". Debian can hold only one version of each library.
- [16:13] Example: new Docker needed a newer Go systemd library than Debian had; updating it would break another package. So some vendoring had to stay.
- [17:39] In Go it is not even clear which folders of a project are meant to be a library; a wrong guess caused another circular dependency.
- [18:35] He hopes "vgo" (the then-coming built-in Go module versioning) will make this easier.
- [21:07] Q&A: someone asks about copying versions from CoreOS; an Ubuntu packager says Ubuntu's policies are closer to Debian's and its packaging can be shared. A Go packaging BoF was planned for that afternoon.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep k3s, Headscale and newer NATS as pinned upstream binaries, each with a written "not_debian" reason | Take (we already do this for some) | Image build, kits | The talk shows why Debian's Go/container packages can lag; a pinned, checksummed binary is the honest choice (our note) |
| List the vendored Go libraries inside each upstream binary in the image SBOM | Adapt | SBOM, Trivy CVE gate | Vendored code hides libraries from the package list; the CVE scan must see them (our note: tools like `go version -m` read this from Go binaries) |
| Do not mix Debian's `docker.io`/`containerd` with k3s's own bundled containerd on one box | Take | k3s, Market | Two runtimes and versions on one box is confusing to debug (our note) |
| For any Go tool we package as our own .deb, use one source with all dependencies vendored, not dozens of library packages | Adapt | Our own .deb packages | The talk shows per-library packaging is a huge job; for an appliance OS a vendored build is simpler (our note) |
| Check what Debian 13 now ships for Docker/containerd/runc before deciding anything new | Watch | Image build | The talk is from 2018; Go modules arrived since and Debian's state has changed (our note) |

## Debian packages, tools and commands named
- docker.io — Debian's Docker package — in Debian (unstable at the time, missing from stretch)
- docker-ce — Docker's own package from Docker's repository — not in Debian
- containerd — container runtime used by Docker — in Debian, outdated at the time
- runc — low-level container runner — in Debian, well maintained per the talk
- cloc — counts lines of code — talk does not say
- golang-github-coreos-go-systemd (UNCERTAIN exact name) — Go systemd library — in Debian, older version
- moby, docker-cli, docker-distribution, libnetwork, swarmkit, go-events, go-metrics — Docker parts fetched into the one source package — bundled, not separate
- vgo — early Go module versioning — upstream Go, not a Debian package

## Open questions and things to verify
- What versions of docker.io, containerd and runc does Debian 13 ship, and do they still use multi-tarball sources? (our note: verify on a trixie box)
- Go modules have replaced vgo since 2018; Debian's Go team practice may have changed. Verify current Debian Go packaging policy.
- Does our SBOM tool already read embedded Go module lists from k3s and Headscale binaries? Not checked.
- The speaker's figures (lines of code, 18 vs 120 build dependencies) are for 2018 Docker only.
- The exact Go systemd library version numbers he gave ("17" and "16") are UNCERTAIN from the audio.
- The talk never covers Kubernetes or k3s directly; our k3s conclusions are our own reading.
- Some component names in the multi-tarball list (heard as "Docker go events", "Docker leap network") are reconstructed from the audio and are UNCERTAIN.
- When k3s bundles its own containerd and runc, who tracks their CVEs: us through the SBOM, or only upstream? Decide and write it down. (our note)
- The questioner's idea of copying dependency versions from another distribution was not answered clearly in the talk.
- Is the planned Go packaging BoF from that afternoon recorded anywhere? Unknown.

## One line from the talk
"packaging Docker is just about building and see if it works"
