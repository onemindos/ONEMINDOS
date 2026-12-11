<!-- SPDX-License-Identifier: Apache-2.0 -->
# immunity: securing untrusted processes

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=F7P1emqTkUU |
| Event and speaker | DebConf9 (2009) per the archive link in the transcript header; speaker not named in the transcript |
| Length | 37 min |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — the core idea (run risky programs in a locked-down box using kernel namespaces) is right for us, but systemd and bubblewrap now do it natively |

## The answer first
The speaker built a small Python tool that runs the web browser, and its helper programs, under a separate user in a stripped-down view of the file system. The lesson for OneMind is the principle: shrink what a risky process can see and do. Today Debian has ready tools for this, so we would not use this 2009 tool.

## What the talk says
- [00:57] Problem: programs that read data from the internet (browser, PDF viewer, mail client) are the usual way into a desktop. Linux has sudo to gain rights but no easy "anti-sudo" to lose them.
- [02:54] Demo: the tool starts a second browser as a different "shadow" user, with an empty home folder, a small file system, few device files and its own temp folder.
- [06:24] Tricks used: all special privileges (capabilities) are dropped for good; the file system is remounted so setuid programs no longer work; most of the real system is shared read-only by bind mounts.
- [11:25] The shadow user means the browser cannot signal or kill the user's normal processes. Copy and paste works only because X11 security is left off, which also means a hacked browser could still log keystrokes.
- [13:10] It relies on kernel namespaces (separate views of mounts, network, processes), already enabled in Debian's kernel. Network limits can be added with iptables rules matching the shadow user.
- [16:26] Alternatives he rejects: a second computer, a terminal server, a chroot (weak, double the maintenance), and mandatory access control: RSBAC needs a separate kernel patch, is not in Debian and has almost no documentation [18:36]; SELinux had no usable policy for this case [19:06]. An audience member adds virtual machines.
- [09:29] It is not a chroot. Because it reuses the host's files read-only, keeping the host patched keeps the sandbox patched, and there is no second system to maintain.
- [19:27] To find what the browser really touches, he used the Linux audit daemon. Binary file capabilities did not work for Python scripts, so a sudo helper grants rights, then drops them.
- [23:07] Plans: a config file, optional shadow user, a network namespace (offline unless a proxy is added) and a process namespace. Live demos of both. Audience points out spoofed password dialogs, getting downloaded files back to the trusted side, and microphone access.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Sandbox every Market app and the AI model runner with the same ideas, using systemd unit options and k3s pod security settings instead of custom code | Adapt | k3s apps, capability gateway, llama.cpp runner | Drop privileges, read-only file system, own network and process view, no setuid: all native today (our note) |
| Use bubblewrap or Firejail-style wrapping for the kiosk browser (our note) | Adapt | Wayland desktop, kiosk mode | Same goal as this tool, maintained by others (our note) |
| Adopt the speaker's tool itself | Not for us | n/a | Research stage in 2009, Python plus sudo helper, superseded |

## Debian packages, tools and commands named
- iceweasel (Debian's rebranded Firefox at the time), flash plugin
- sudo, iptables (owner match), Linux containers project, kernel namespaces
- unshare and clone system calls, mount with bind and no-suid options
- auditd with auditctl, ausearch, aureport
- SELinux, RSBAC, POSIX capabilities, POSIX ACLs
- Xnest, KVM (mentioned by audience), chroot

## One line from the talk
"We don't have any anti sudo tools that just decreases any privileges."
