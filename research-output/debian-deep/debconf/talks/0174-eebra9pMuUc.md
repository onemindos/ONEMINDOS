<!-- SPDX-License-Identifier: Apache-2.0 -->
# Linux Containers with AppArmor Policy Namespaces

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=eebra9pMuUc |
| Event and speaker | DebConf24 (from the archive link); speaker introduces himself as a research engineer working on embedded Linux and containers at an automotive-related company (name and company heard unclearly, UNCERTAIN) |
| Length | 15 |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a clear, short intro to one AppArmor feature; we already ship AppArmor profiles and k3s handles container profiles for us |

## The answer first
The talk explains one idea: AppArmor rules loaded "for a container" can also hit the same program on the host, unless you put the container's rules in a separate AppArmor policy namespace.
For OneMind this is background. Our own services already have AppArmor profiles, and k3s (through containerd) gives each app container its own profile.
The most useful thing to do: add a health check that proves host profiles and container profiles are both loaded and enforcing, and keep host rules and app rules from colliding.

## What the talk says
- [00:27] The speaker says he is a research engineer working on embedded Linux kernels, systems and containers; the use case he describes later is the car industry. Plan: containers and AppArmor overview, a real problem, policy namespaces, pros and cons, a demo.

- [01:32] A Linux container shares the host kernel but runs its processes isolated, often with its own libraries or even its own root file system.

- [02:02] AppArmor is a Linux security module (a kernel add-on that checks every action against rules). Its rules ("policies" or "profiles") are tied to a program's file path.

- [02:41] Car makers now want many functions (entertainment, Android and others) on one computer. Virtual machines and containers are the two options; he focuses on containers.

- [03:25] Containers bring quick integration, resource limits through cgroups (kernel limits on CPU and memory per group of processes), light weight and isolation.

- [03:43] Host security still matters: an unknown hole in a container could give its processes power over the host, and the host's own processes need hardening too.

- [05:02] The problem: you want ping to work on the host but be blocked in a container. If you load a blocking rule, without namespaces it applies to every process with that path, so the host's ping breaks too.

- [06:23] The fix: AppArmor policy namespaces. Each namespace holds its own set of rules, and one namespace cannot affect another.

- [07:08] With namespace 1 for the host and namespace 2 for the container, the host's ping works and the container's ping is refused.

- [07:53] Pros: more security and flexibility, rule sets stay independent and do not conflict. Con: several namespaces are harder to manage and admins need training.

- [09:02] Demo: a container (he says it is Fedora-based; the version number is UNCERTAIN). At [10:52] ping from inside the container to the host works with no policy loaded.

- [11:06] He loads a ping policy into the container's namespace; ping in the container now gets "permission denied". Using strace (a tool that shows a program's system calls) he shows the socket call refused by AppArmor.

- [12:12] Ping on the host still works. After he removes the policy from the container namespace, ping in the container works again.

- [13:25] Question: does SELinux have the same? He answers no, as far as he knows: security-module namespacing is still being worked on, and he says core kernel maintainers have resisted it for SELinux and Smack.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep AppArmor profiles for our own host services (daemon, gateway, setup helper) | Take (we already do this) | Rootfs, systemd units | The repo already ships profiles under /etc/apparmor.d for our services; the talk confirms host hardening matters even with containers |
| Rely on the stock containerd/k3s per-container AppArmor profile for Market apps, not hand-made namespaces | Adapt | k3s, Market | (our note) k3s already applies a default profile to each container; policy namespaces add management cost the talk itself warns about |
| Add a boot health check with aa-status that host profiles are in enforce mode and containers run confined | Take | Health checks, T1-T5 QEMU tests | (our note) Our master plan already lists apparmor-utils for this; the talk shows how easy it is to load a rule that silently hits the wrong side |
| Never write an app-specific block rule by program path on the host | Adapt | Kits, offline packs | The talk's core lesson: path-based rules hit every process with that path, host included |
| Watch LSM namespacing in newer kernels (AppArmor, SELinux, Smack) | Watch | Kernel, real-time variant | The talk says this is still unsettled upstream |
| Policy namespaces for kits that run outside k3s (for example a stacked LXC-style container) | Watch | Kits | Only needed if we ever run full system containers on the box |

## Debian packages, tools and commands named
- AppArmor — path-based Linux security module — the talk does not discuss Debian packaging (our note: Debian enables it by default).

- ping — network test tool, used as the demo target — not discussed as a package.

- strace — shows the system calls a program makes — used in the demo; Debian status not stated.

- SELinux, Smack — other Linux security modules — mentioned in Q&A only.

- cgroups — kernel resource limits — a kernel feature, not a package.

## Open questions and things to verify
- Which container runtime was used in the demo, and how the namespace was created and attached (for example LXC's stacking support) is not shown in words. UNCERTAIN.

- The demo container's base distribution version was heard as "Fedora 14", which is very likely a speech-to-text error. UNCERTAIN.

- Speaker's name and company were not clearly captured. UNCERTAIN.

- (our note) Check whether k3s on Debian 13 applies its default AppArmor profile to every pod in our setup, and whether any Market app runs privileged (which would skip it).

- (our note) Kernel work on LSM stacking and namespaces may have moved since 2024; recheck before any design depends on it.

## One line from the talk
"one namespace cannot affect another"
