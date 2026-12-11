<!-- SPDX-License-Identifier: Apache-2.0 -->
# Debian@Toradex: como, onde e porque (Debian at Toradex: how, where and why)

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=kkBXbIPhmDI |
| Event and speaker | MiniDebConf Belo Horizonte 2024 (from the archive link in the transcript header); speaker introduces himself as Charles, a Debian Maintainer who works at Toradex |
| Length | 38 minutes |
| Area | cont |
| Transcript source | local speech-to-text (errors in names and terms are possible); the talk is in Portuguese |
| Worth for OneMind | 2 — a real company's way of mixing a small base OS with Debian containers and a signed Debian package feed; useful as a pattern, not a change of plan |

## The answer first
Toradex makes small ARM computer modules. They run a lean Yocto-built OS (Torizon) and let customers put Debian-based containers on top. The part that matters for us is how they package vendor GPU code as .deb files, build them on ARM in CI, and serve them from a signed package feed. The talk is a company story, light on technical depth.

## What the talk says
- [01:59] The speaker says he is a Debian Maintainer (DM, an official but limited packager role) who started packaging in 2020. At [03:15] he says he was hired at Toradex partly because he already knew Debian packaging.
- [05:17] Toradex builds ARM "computer-on-module" boards: a chip, RAM and flash on a small card that plugs into a customer's own base board. At [07:57] he lists customer products: medical, robotics and automation, transport, farm machines, energy.
- [09:03] Their own OS, Torizon, is built with Yocto (an embedded build system he calls hard to learn). They add a container runtime so customers can use Debian, which everyone already knows, for their apps ([10:48]).
- [13:57] Containers can reach hardware pins and the screen: one container runs Weston (a Wayland display server), shares its socket, and other containers draw on it. Device access needs the right cgroup rules and the device exposed under /dev ([14:31]).
- [16:17] Reasons he gives for Debian: very stable, secure and familiar; security fixes for stable and old-stable; three years of support by default, up to five with LTS, and some companies sell five or ten years.
- [18:22] They start from the Debian base container images, which he says are made not officially but by people tied to the project, add what they need, and publish ready images for customers.
- [19:44] Chip vendors (NXP and Texas Instruments named) ship forked kernels and graphics code. Toradex repackages these as .deb files so GPU acceleration works inside Debian containers. The packages he lists at [25:15] are libdrm, the graphics stack, gstreamer, OpenCV, TensorFlow, Weston and Chromium.
- [21:18] Their packaging toolchain is Debian's own: Salsa CI pipelines run on their own servers (with ARM builds switched on, which he says Debian does not do by default), sbuild and git-buildpackage. He also names a checker the transcript spells "LinkedIn", clearly lintian. They report bugs they find to Debian ([22:36]).
- [23:21] A nightly hardware test farm at their Swiss headquarters uses LAVA (a board-test framework from Linaro). It started for kernel testing and now also tests their containers ([24:09]); it is not open to the public.
- [26:30] They serve their packages as a signed apt feed made with aptly (a repository tool that supports snapshots) on GitLab; users add the public key to check authenticity. He says Debian's own tool (he thinks "dak") has no snapshots and that reprepro probably does, but he is not sure ([34:19]).
- [33:06] For security fixes they rebuild all containers and packages on every Debian point release and tell customers, who are asked to rebuild theirs; a CVE monitoring proof of concept exists. For the Yocto OS they ship a new release every three months ([31:18]), and he says vendors with forked code do a poor job on security fixes ([31:50]).

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Use aptly-style snapshots for our own .deb feed, signed with our key | Adapt | Our own .deb packages and kits; snapshot pinning | The talk shows a small team doing it with aptly; the link to our pinned snapshot builds is our note |
| Run Salsa-CI-style pipelines (build, lintian, arm64) for our packages | Adapt | CI on GitHub Actions, .deb packaging | The talk shows arm64 package builds in CI; whether we lack them today is our note |
| Study repackaging vendor GPU/firmware blobs as .deb | Watch | Raspberry Pi 5 and Jetson support, non-free firmware | Same problem we will meet on arm64 boards (our note) |
| Nightly tests on real boards with LAVA | Watch | Hardware lab, no automated board tests yet | Shows a mature setup; heavy for us now (our note) |
| Rebuild our own packages and images on every Debian point release and tell users | Adapt | Update path, CVE scan gate | Mirrors their security process; fits our Trivy gate (our note) |

## Debian packages, tools and commands named
- aptly (package feed with snapshots), reprepro (mentioned as a similar tool, UNCERTAIN), dak (Debian's own archive tool, UNCERTAIN spelling)
- sbuild, git-buildpackage (gbp), lintian, Salsa CI
- apt install, apt update
- Weston, Wayland, gstreamer, OpenCV, TensorFlow, Chromium, libdrm
- Docker, Podman, Incus (container runtimes)
- LAVA (board test tool from Linaro), Yocto, OpenEmbedded
- Debian Release Team signing keys for the archive

## One line from the talk
"O Debian é muito estável, seguro e familiar." [16:17] (Debian is very stable, secure and familiar.)
