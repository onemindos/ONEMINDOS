<!-- SPDX-License-Identifier: Apache-2.0 -->
# Debian in the modern pipeline

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=IHybK22gwJQ |
| Event and speaker | DebConf17 (from the archive link in the transcript header); two volunteer sysadmins, one named Freddy Pulido in the talk, a co-presenter introduced as Jorge Ernesto Guevara Cuenca (spelling UNCERTAIN), from a Colombian digital-rights group |
| Length | 91 min |
| Area | test |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a hands-on workshop (much of it waiting and room chatter) that shows a build, test, deploy pipeline for Debian images; we already have a stronger setup |

## The answer first
This is a classroom workshop. The presenters build a custom Debian image with Packer and a preseed file, test it with Serverspec, and deploy it to Proxmox with Ansible, all driven by GitLab CI. The shape (build, then test, then deploy only if tests pass) is what OneMind already does with QEMU boot batteries, so the talk is mostly confirmation.

## What the talk says
- [14:30] Their goal: infrastructure as code, with every step documented and automated. The old setup had no notes, and a web agency handed over WordPress sites nobody could reproduce.
- [18:00] They build their own Debian images because their group campaigns for privacy and cannot trust images from others. One dedicated server, no staging machine.
- [20:30] Packer builds the same Debian image for KVM and VirtualBox from a preseed file (the answers file for the Debian installer) and an ISO with a checksum. Builds run one after another on a laptop.
- [24:14] Ansible sets up the machine afterwards, using an inventory (list of servers), a playbook and roles. [75:12] They call the Proxmox API directly (a teaching choice) to make a template, clone a VM, add a disk and set cores and memory.
- [25:50] Serverspec (Ruby tests for servers) checks the result. [61:11] Tests check things like locale, mirrors, the sudo user, time zone, LVM disks, fail2ban, and that `apt-get update` works. [67:23] The point is that every new machine is proven to match the rules before use.
- [42:20] GitLab CI has three stages: build, test, deploy. Jobs in one stage run in parallel; a later stage runs only if the earlier one passed. A cache passes files between jobs. Runners (the agent that does the work) are picked by tag.
- [85:18] Problems found: a Packer bug needing a workaround, a Vagrant quirk (the box's bundled file was ignored), a Debian Vagrant package described as unmaintained, and preseed not setting the host name. [88:43] An audience member objected to installing Ansible from pip instead of Debian packages; the answer was that team members used different systems.
- [87:52] Lesson: slow image builds make each experiment costly; one artifact for laptop test and production is easier [89:41].
- [22:35] Packer takes a Debian ISO plus its checksum, so the base image is verified before the build.
- [79:45] The automation account (a "robot" user in the sudo group) first logs in with the build password, then switches to an SSH key; hardening the password and SSH comes after. [41:25] The presenters say the workshop setup is not production-ready.
- [28:56] A deploy gate only works if the pipeline file says so; GitLab does not know which test tool is used. [47:28] A later stage is skipped when an earlier stage fails.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep "test after build, deploy only if green"; add a check list for each image (users, time zone, disks, services) | Adapt | QEMU boot batteries T1-T5, CI | Same idea as Serverspec; ours should assert image facts too (our note: pytest or testinfra style checks fit our Python) |
| Preseed-style automated install answers | Watch | Signed installer image | We build installer images already; preseed is Debian's native answer file if we ever need it (our note) |
| Packer, Vagrant, Proxmox flow | Not for us (our note) | Image build | We build with mmdebstrap and test in QEMU; no need for another tool layer |

## Debian packages, tools and commands named
- packer, vagrant, virtualbox, ansible, serverspec (Ruby), proxmox, KVM/QEMU (qcow2 images)
- preseed (debian-installer automation), `apt-get update`
- gitlab, gitlab-runner, GitLab CI file (`.gitlab-ci.yml`)
- LVM, sudo, ntp, fail2ban, openssh-server

## One line from the talk
"There is no cloud, it's just someone else's computer."
