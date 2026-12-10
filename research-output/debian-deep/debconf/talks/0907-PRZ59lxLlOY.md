<!-- SPDX-License-Identifier: Apache-2.0 -->
# AppArmor 3.0

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=PRZ59lxLlOY |
| Event and speaker | DebConf18 (per the archive link in the transcript header); Seth Arnold, who says he is on the Ubuntu security team at Canonical |
| Length | 30 min |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 4 — a clear, practical primer on the confinement tool we already ship, with patterns we can use for kits, AI tools and file inspection |

## The answer first

AppArmor is the Debian-native way to put a program in a box: you list what it may touch, and everything else is refused.
We already ship AppArmor and confine the gateway with it. This talk gives the mental model and three ready patterns: a tiny profile for a risky network tool, a "read everything, write nothing, no network" profile for opening untrusted files, and stacked profiles for containers.
The most useful thing to do: add a small "read-only, no network" profile and run every parser of untrusted input (kit unpacking, file previews, AI tool helpers) under it.

## What the talk says

- [00:15] Debian was testing AppArmor as on-by-default for buster. The speaker credits the Debian contributor leading that work (name garbled, UNCERTAIN: "intrigeri").
- [01:11] Two kinds of access control. Discretionary (the normal read/write/execute bits) is set by the file's owner and does not limit the owner's own programs, so a browser can read your keys. Mandatory access control (MAC) is set by the administrator and the program cannot change it.
- [02:38] AppArmor policy is attached to processes (running programs). `ps -Z` shows which profile each one runs under, and `aa-unconfined` gives a shorter list.
- [03:05] Linux has four main MAC systems: SELinux, AppArmor, Smack and Tomoyo. AppArmor began as research in the late 1990s, was sold commercially, then bought by Novell, which opened the whole thing, including the policy compiler.
- [04:42] All four plug into the kernel's LSM layer (Linux Security Modules, the shared hook-in point). AppArmor needs no relabelling of the disk, only profiles.
- [05:30] A process is either unconfined (fully trusted) or confined. A confined process works from an allow-list: every file, capability (a slice of root's power) and network type must be listed.
- [06:11] Example: a short profile for the network tool mtr, which runs with root rights. It gets raw networking, the right to drop privileges, its own binary and the terminal database. No writes, no modules, no signals.
- [07:51] Second example: a profile that may read everything but write nothing and has no network. The speaker uses it weekly to open suspicious archives and binaries sent to the security team.
- [08:37] Profiles are written from the process's point of view. File names are the names the process sees. A confined process stays confined unless a rule lets it switch profile when it starts another program.
- [10:57] `aa-exec` starts any command under a named profile. In the demo, a ping under the no-network profile is refused.
- [12:14] Choose what to confine from your threat model (who you do not trust): network-facing daemons, the scripts that start services, or users at login through PAM (the login plug-in system).
- [14:24] Policy is compiled into a state machine with a fixed worst-case cost per character of file name, so a strange file name cannot be used to stall the machine. Version 3.0 adds several caches of compiled policy so you can switch between kernels.
- [13:30] Example profile for untrusted users: they may run programs from the system directories and touch only files they own. AppArmor cannot say "only your home directory", because the kernel does not know what a home directory is, but it can require ownership.
- [15:55] What it can control: files, capabilities, ptrace (debugging another process), signals, mounts, resource limits and coarse networking (which address family and socket type). The networking rules had just gone into the mainline kernel and need newer user-space tools. D-Bus control was only partly upstream, and Unix-socket control was not upstream yet.
- [17:38] Why these matter: blocking ptrace stops a program using debugging to escape its box, and blocking signals stops programs disturbing each other (signal handlers are often badly written).
- [18:31] Possible future work, none promised: per-port network rules, signed-file (IMA) aware policy, shared memory, cgroups, overlay file systems, per-user policy, labelled networking.
- [21:00] Namespaces and stacking: a container tool (LXD, libvirt, snapd, Docker) can load its own profiles, and the guest can load its own inside.
- [26:02] In the demo an nginx profile inside an LXD container sits under the host's LXD profile. An action must be allowed by both, the guest does not know about the outer profile, and stacks can be as deep as you like.
- [28:12] Q&A: applying profiles to users through the PAM module is painful because it needs "change hat"; the speaker agrees to look at it.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep AppArmor on and in enforce mode for our own services | Take (we already do this) | Image, gateway | The repo installs `apparmor`, compiles OneMind profiles at image build and names a profile in the gateway unit. That matches the talk's advice to confine network-facing services. (our note) |
| Add a "read all, write nothing, no network" profile and run untrusted-input parsers under it with `aa-exec` | Take | Kit and offline-pack unpacking, file previews, AI tool helpers | It is a few lines and removes the two things an exploited parser wants: a way to write and a way to phone home. |
| Write profiles by threat model: network-facing daemons first | Take | Go daemon, NATS, Headscale, restic, llama.cpp server | The talk's order of work. Each of these listens on the network or reads outside data. (our note) |
| Give every setuid or root helper a tiny profile like the mtr example | Adapt | Host helpers, firewall helpers | A small allow-list turns a root exploit into a contained one. |
| Use stacking: host profile on k3s pods plus the app's own profile | Watch | k3s, Market apps | The talk shows it with LXD. Whether containerd under k3s gives us the same in Debian 13 needs a test. (our note) |
| Use resource limits in profiles | Not for us | Services | systemd unit limits already do this and are our native tool. (our note) |
| Confining human users through PAM | Not for us (for now) | Kiosk, family accounts | The speaker himself calls the PAM route painful. Kiosk lockdown through the compositor and systemd is simpler. (our note) |
| Per-port network rules in profiles | Watch | Firewall, gateway | Listed as wanted but unbuilt at the time. Until then nftables carries port rules. (the nftables part is our note) |

## Debian packages, tools and commands named

- apparmor — the confinement system (kernel part plus tools) — in Debian; the talk says a 2.13 release was already in Debian (UNCERTAIN on the exact number, heard as "213").
- `aa-unconfined` — a shorter, more readable view than `ps -Z` of which programs are confined — part of the AppArmor tools.
- `aa-exec` — runs a command under a chosen profile — part of the AppArmor tools.
- `ps -Z` — shows the security label of each process — standard tool.
- pam_apparmor (PAM AppArmor module) — applies profiles at login — named in Q&A; Debian status not stated.
- SELinux, Smack, Tomoyo — the other Linux MAC systems — named for comparison.
- LSM (Linux Security Modules) — kernel hook layer — kernel feature.
- LXD, libvirt, snapd, Docker — tools that load their own AppArmor profiles — named as users of namespaces and stacking.
- mtr — network path tool used as the example profile — Debian status not stated.
- IMA — kernel integrity measurement (signed files) — named as possible future policy input.
- chronyd, dhclient, cupsd, cups-browsed, PulseAudio, Firefox, nginx — programs shown as confined in the demos.

## Open questions and things to verify

- The talk is titled 3.0 but spends little time on it: mainly the multiple policy caches and upstreamed networking rules. Check what Debian 13 ships and which listed "future" items now exist (per-port rules, Unix sockets, D-Bus). (our note)
- Does AppArmor stacking work for k3s pods on our kernel, and do Market apps get a default profile? Needs a lab test. (our note)
- Our unit names an AppArmor profile; do we also have a CI check that no OneMind service runs unconfined (`aa-unconfined` in the boot battery)? Worth adding. (our note)
- The speaker's start years for AppArmor differ within the talk (1997 for the project, 2000 for his own work); treat dates as approximate.
- Kernel version numbers for the Unix-socket work were heard as "418" and "419" (likely 4.18 and 4.19, UNCERTAIN).
- Several distribution names were garbled ("SUS" is SUSE; "Pardis" is likely Pardus, UNCERTAIN).

## One line from the talk

"If you don't trust it, you confine it."
