<!-- SPDX-License-Identifier: Apache-2.0 -->
# My expedition of Podman with Debian

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=RQx7fyOsYkg |
| Event and speaker | DebConf22 (named in the archive link of the transcript header); speaker introduced as Akshat (surname not stated in the talk) |
| Length | 29 min |
| Area | cont |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — clear background on how containers work and why rootless, daemonless Podman is safer; we run k3s, so only parts apply |

## The answer first
A beginner talk that explains the Linux pieces behind containers, then argues Podman beats Docker because it has no always-on root daemon and can run without root. For OneMind it is background and a hint for how we build and copy kit images. It does not change our design.

## What the talk says
- [02:30] A container is plain Linux: control groups (limit memory and CPU), namespaces (what a process can see), layered file systems, seccomp and SELinux.
- [06:00] Images are stacked layers merged by overlayfs; a change copies the file up, a delete just hides it.
- [07:40] The Open Container Initiative (OCI) sets shared standards, so images work in Docker, Podman or others. "Docker file" and "Docker image" are not Docker-only ideas.
- [09:40] Two runtime levels: high level (containerd, CRI-O for Kubernetes) and low level (runc, the reference one, plus crun, Kata, gVisor).
- [11:20] Skopeo (heard as "Scorpio", UNCERTAIN spelling; a tool to copy images between registries without pulling to the host) and conmon (small monitor per container) are named as building blocks.
- [14:00] Podman has no daemon, uses a fork-and-run model, and works with systemd. It has the same commands as Docker, so an alias usually works. Buildah builds images; Podman runs them.
- [20:00] Rootless containers mean a break-out does not give root on the host. Rootless support is built in and ties into systemd.
- [23:30] Rootless storage lives in the user's home folder, not /var/lib.
- [24:50] Podman keeps the real user's login ID for audit; with Docker, actions show up as the daemon. Docker socket access is described as worse than sudo with no password.
- [26:10] Podman is packaged in Debian. In Q&A the speaker did not know about Docker's own rootless mode.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Use Podman, Buildah and Skopeo (all in Debian) to build and mirror kit images in CI | Adapt | Market kits, offline packs, build pipeline | (our note) Talk says Skopeo copies images between registries without pulling to the host and Buildah builds images; Debian packaging of them and use for signed offline packs is our own idea |
| Do not put a Docker daemon on the box; k3s already brings containerd | Take | k3s, image size | (our note) The talk argues against a root daemon; k3s bundling containerd is our own knowledge |
| Run box services as rootless where possible, audited by login ID | Watch | Capability gateway, Go daemon | (our note) Talk says Podman logs the real user's login ID; the link to our approval trail is ours |

## Debian packages, tools and commands named
- podman, buildah, skopeo, conmon
- runc, crun, containerd, cri-o, kata, gvisor
- overlayfs, cgroups, namespaces, seccomp, SELinux
- systemd integration; lsns; buildah unshare
- Docker (as comparison); container networking interface said to come from CoreOS (the name CNI is not spoken; UNCERTAIN)

## One line from the talk
"More powerful and more dangerous than a sudo."
