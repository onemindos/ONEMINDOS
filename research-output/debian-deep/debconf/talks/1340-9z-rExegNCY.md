<!-- SPDX-License-Identifier: Apache-2.0 -->
# Docker + Debian = (heart)

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=9z-rExegNCY |
| Event and speaker | DebConf14 (named in the archive link of the transcript header); speaker not stated in the talk (he says he is a Debian maintainer of Docker and works on government transparency data) |
| Length | 44 min |
| Area | cont |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — practical habits for running containers (read-only, volumes, systemd units, rebuild for security); Docker itself is not our stack and the talk is from 2014 |

## The answer first
An early, candid talk on how one Debian maintainer runs Docker: one process per container, read-only containers, data on the host, start from systemd units, rebuild images often for security fixes. OneMind uses k3s, not Docker, but the same habits apply. The security warnings and image-trust points are still sound.

## What the talk says
- [00:43] Docker wraps one process using kernel namespaces (separate views of the system) and cgroups (resource tracking). It is not a virtual machine, and it sits above LXC and below tools like Ansible.
- [02:29] His habit: containers are read-only; anything that changes (for example database files) is a volume mounted from the host and snapshotted and backed up from there. Setup is done with Ansible-style tools, not inside the container.
- [05:33] Isolation is rough, not perfect. Membership of the docker group equals root on the host, because you can mount the host disk inside a container [33:42]. Running as a non-root user inside helps; SELinux helps as one layer only [35:28].
- [06:14] Why use it: the same process runs the same way on a laptop and a server; mix stable and unstable software on one host; far lighter than a full VM [07:19].
- [12:30] He starts every container from a systemd (or upstart) unit file so a hard power-off is harmless: on boot, everything comes back. Containers should be "ephemeral and read-only" [20:35] and replaced atomically, never edited.
- [15:40] Images are built from a plain recipe (Dockerfile): base image, tag, run apt-get, set default command. Security updates mean rebuilding often from the updated base and restarting containers [19:47]. Layers are copy-on-write, so they are cheap [24:01]; old layers linger unreferenced [26:30].
- [27:40] Debian state: Docker is installable from the Debian package; the Debian base image is made with debootstrap plus a few documented tweaks; do not build Debian packages inside an image pulled from the internet, build the base yourself, and a pbuilder-like tool on Docker is wanted [28:25]. Layer IDs were not content-based, so signing images was not yet possible [30:14].
- [25:10] Storage backends: he says never use devicemapper, and AUFS was the most stable he had found while waiting for Btrfs, though AUFS was deprecated and some systems no longer ship it [25:45]. An audience member notes AUFS had a layer limit (42, said to be 127 by then) [36:36].
- [38:06] Q and A on Debian policy: an audience member asks if containers make policy (co-installable packages, alternatives) less important; the reply is that parts matter less inside containers, but having config in /etc and files in known places still helps when something breaks [40:25].
- [03:43] Version churn: Debian had Docker 1.0, which upstream called stable but got no security or patch releases; he planned to upload newer versions [31:05], and backporting to stable would mean committing to maintain Go there [30:04]. Run Docker's own API with care: he calls it an implementation detail, not a stable public interface [23:03].

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep app containers read-only and put their data on named host paths that restic backs up | Take | k3s apps, restic backups, Market kits | Same rule he uses; makes rollback and backup simple (our note: k3s supports read-only root filesystem and volumes) |
| Treat every container as replaceable and rebuild for security fixes on a schedule; gate with Trivy | Adapt | Market kits, CVE scan gate | Matches his "rebuild often" advice, using our pinned snapshots |
| Never give an app or user access to a container socket or runtime group; treat it as root | Take | capability gateway, k3s permissions | His warning that the docker group is root; our gateway must stay the only door |
| Sign and pin images by content digest, only run signed ones | Take | signed kits, TUF metadata | He wished for content IDs and signed images; today digests and signatures exist (our note) |

## Debian packages, tools and commands named
- docker.io (Debian Docker package), docker run, docker pull, docker stop, Dockerfile (FROM, RUN, CMD, ENTRYPOINT)
- systemd unit files, upstart, Ansible, Vagrant, Fabric, LXC, supervisord
- debootstrap, pbuilder, sbuild, apt-get, dak (Debian archive software; heard as "DAC", with a build tool heard as "debil", probably debile, UNCERTAIN)
- AUFS, devicemapper, Btrfs, SELinux, SkyDNS (heard as "SkyDoc", UNCERTAIN)

## One line from the talk
"Containers should be always read only ephemeral."
