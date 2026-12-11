<!-- SPDX-License-Identifier: Apache-2.0 -->
# Introduction to setting up the Debian Packaging Development Environment

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=5dU5HiUiKJ8 |
| Event and speaker | DebConf22 (from the archive link in the transcript header); speaker introduced as Raju, not yet a Debian Developer |
| Length | 22 |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 1 — a beginner demo of where to run packaging work; only the package cache tip is useful to us |

## The answer first
This is a short beginner talk, partly live demo, on the different places you can set up a Debian
unstable system to do packaging work: LXC containers, a virtual machine (VirtualBox or Vagrant),
Docker, or a plain Debian unstable install. It covers no packaging tools themselves. For OneMind the
one useful idea is apt-cacher-ng, a local cache so repeated builds do not download the same .deb
files again. Our image build already runs without root-level container privileges, which is the
problem raised in the Q&A.

## What the talk says
- [00:41] The talk is meant as a supplement to existing Debian packaging docs (a wiki page shown on screen), aimed at absolute beginners, covering only the development environment.
- [01:33] He plans to show several setups. He tried systemd-nspawn (a light container tool from systemd) but could not get it working, so it is skipped.
- [01:47] Packaging needs a Debian unstable ("sid") environment: the branch where uploads land first, then move to testing, which later freezes into stable.
- [02:43] Most options are containers; chroot (a changed root folder, "kind of a jail") is the odd one out. He uses pre-recorded terminal sessions because live demos often fail.
- [03:45] LXC (Linux containers): install lxc and its helper packages, create a container, then start it and attach to it whenever you want to work. Create a normal user, because packaging should not be done as root.
- [06:15] Virtual machines: many beginners come from macOS or Windows and use VirtualBox with a Debian ISO, then point `sources.list` (apt's list of package sources) at unstable and run a full upgrade.
- [07:15] Vagrant (a tool that sets up VMs from ready images) makes this easier: add your user to the libvirt group, init a Debian box image, `vagrant up`, `vagrant ssh`.
- [09:00] A live LXC demo hit a network problem; he fell back to an existing container with `lxc-ls` and `lxc-attach`.
- [13:21] Docker: install it from Debian's own `docker.io` package rather than Docker's website. Some teams publish images with common build tools already in them (he mentions JavaScript and Ruby teams).
- [15:03] The best setup, in his view, is a real Debian machine running unstable: install testing, change `sources.list` to unstable, update and upgrade.
- [16:17] Tip: apt-cacher-ng keeps a local copy of every downloaded package, so repeated builds are much faster. Containers or other machines on the network point to it on port 3142.
- [18:13] WSL on Windows is mentioned but not tried.
- [18:42] Q&A: Docker builds often need "privileged mode" (extra host rights). He found plain library builds do not, but building packages with special needs or installer ISOs did; Podman or LXC may avoid it.
- [20:48] Q&A: LXD (a manager on top of LXC) was suggested as easier; he has tried it but not documented it for packaging yet.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Put apt-cacher-ng in front of snapshot.debian.org on self-hosted CI runners | Adapt | CI, image build (our note) | Fewer repeat downloads from the snapshot service; check it does not break our pinned snapshot URLs or hash checks |
| Build without privileged containers | Take | Image build | We already do this: our base is made with mmdebstrap in chrootless mode under fakeroot, no privileged container needed |
| Install container tools from Debian's packages, not vendor repos | Take | Build hosts and dev machines (our note) | Matches our "Debian native first" rule; the talk recommends `docker.io` over Docker's own repo |
| Build our own .debs as a normal user in a clean unstable or trixie environment | Adapt | Our own .deb packages (our note) | Talk's point on not packaging as root; for releases use a clean build tool such as sbuild (not covered in the talk) |
| LXC, Vagrant, VirtualBox developer setups | Not for us | Developer docs | Beginner convenience; our builds run in CI, not on personal VMs |

## Debian packages, tools and commands named
- lxc, `lxc-ls`, `lxc-attach`, `lxc-start` — Linux containers — installed from packages in the demo.
- LXD — manager for LXC containers — mentioned in Q&A; Debian status not stated.
- systemd-nspawn — light container tool — tried but not shown.
- chroot — changed root folder — named.
- VirtualBox — desktop VM software — mentioned; Debian status not stated.
- Vagrant (`vagrant init`, `vagrant up`, `vagrant ssh`) with libvirt — VM setup tool — installed in the demo.
- docker.io — Docker as packaged in Debian — said to be fully packaged in Debian.
- Podman — container tool without a daemon — suggested in Q&A.
- apt-cacher-ng — local package cache, port 3142 — installed as a package in the demo.
- sources.list, `apt update`, `apt dist-upgrade` — apt's source list and upgrade commands — standard Debian.
- WSL — Windows Subsystem for Linux — mentioned only.

## Open questions and things to verify
- The talk is from 2022 and the wiki page it supplements is not named clearly in the transcript; the page may have changed.
- The talk does not cover the actual build tools (sbuild, pbuilder, debuild, lintian). Look elsewhere for those.
- The name of the Docker image with team build tools is not stated (UNCERTAIN which team publishes it).
- (our note) Check that apt-cacher-ng handles snapshot.debian.org URLs and `Valid-Until` behaviour before adding it to CI.
- (our note) Our Containerfile and CI runners should be checked for any step that still assumes privileged mode outside the base build.

- Part of the talk was live demo with network trouble, so some steps shown on screen are not in the transcript at all.
- The exact LXC helper packages he installed are not read out in the transcript (UNCERTAIN which ones).
- (our note) For trixie, Debian also ships Podman and LXD's fork Incus; neither status is stated in the talk, so check before relying on them.

## One line from the talk
"Docker is fully packaged in Debian"
