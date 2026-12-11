<!-- SPDX-License-Identifier: Apache-2.0 -->
# SELinux for dummies

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=9cJDvmGwVWM |
| Event and speaker | DebConf7 (2007) per the archive path in the transcript header; speaker not named at the start; the audience calls him Manoj |
| Length | 44 min |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — explains why mandatory access control is hard to adopt and what the pain points were; Debian 13 has moved on (AppArmor default) |

## The answer first
A 2007 status talk on SELinux in Debian Etch: installed but off by default, easy to turn on, hard to run in strict mode. The useful lessons are about adoption: label the disk at install time, and load policy before package files land. Little here changes what we build today.

## What the talk says
- [01:14] Etch shipped SELinux installed but not switched on. A wiki page lists the few steps to enable it, and a script can make a ready-made SELinux filesystem for a VM or chroot.
- [02:40] SELinux means a rule set (policy) saying which program (subject) may do what to which file or socket (object). Policy types: the NSA example policy, "targeted" (only internet-facing servers are confined), and the newer modular "reference policy".
- [05:40] The reference policy is split into a core plus optional modules, so you load only what your machine needs and use less kernel memory. Plan: one strict policy plus one extra "unconstrained" module that turns it into targeted.
- [11:30] Setup pain points: login, ssh and display managers must give each session its security label; cron jobs that back up shadow files, locate, a regenerated motd, a static /dev, and old fixed pseudo-terminals all clash with the policy. A filesystem that cannot write attributes atomically cannot be labelled, so cannot run it (heard as "RazorFS", probably ReiserFS, UNCERTAIN).
- [16:15] Turning it on means installing packages, relabelling every file (the slow part), and adding a GRUB entry. Targeted mode costs about 2 to 3 percent speed [18:20].
- [19:10] For strict mode, run with auditing, collect the denial messages, and generate a small local policy module with the audit2allow tool; review it before loading.
- [23:30] Wish list: ask an optional SELinux question early in the installer, label files while installing, update policy like packages, and make dpkg load a package's policy before unpacking it, so files get the right labels (a heated side debate on triggers) [26:00].
- [42:07] Package install scripts run inside their own dpkg and apt policy domains; if a package needs to do something unexpected, the policy is changed, and if it should not do it at all, that is a bug in the package.
- [35:15] One security expert in the room argues SELinux is too complex to be a real answer; the speaker replies that it should become invisible, like a motor you never think about.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Use AppArmor, Debian 13's default, for k3s apps and the gateway; do not adopt SELinux now (our note) | Watch | Security hardening | (our note) Native-first rule; SELinux means labelling a read-only image and writing policy for k3s |
| Whatever we confine, build it into the image at build time, never relabel on first boot | Adapt | Image build and first boot | The talk shows relabelling is the slow step; the first-boot rule is our note |
| Keep a "complain mode first, review denials, then enforce" routine | Take | Test batteries T1-T5 | The talk's audit-then-allow loop; applying it to AppArmor is our note |

## Debian packages, tools and commands named
- selinux-basics and selinux-policy (reference policy), audit (auditd), audit2allow
- dpkg, aptitude, debootstrap, GRUB, cron, postfix, sendmail, exim
- Xen and UML as test hosts

## One line from the talk
"Debian should never ship in a form that ordinary users have problems"
