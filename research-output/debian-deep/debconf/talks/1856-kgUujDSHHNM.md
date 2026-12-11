<!-- SPDX-License-Identifier: Apache-2.0 -->
# The secure Debian Desktop

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=kgUujDSHHNM |
| Event and speaker | DebConf7, 2007 (from the archive link in the transcript header); speaker not stated in the talk |
| Length | 52 min |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — A brainstorm from 2007 about confining desktop apps. The problem is real for our kiosk, but the tools discussed are dated and nothing was decided. |

## The answer first
The speaker asks how to stop an untrusted program (a PDF reader, a browser, a media player) from touching your private files such as a GPG key. The group compares four confinement systems. The room leans to SELinux, while the two organisers say they are leaning to Systrace; nothing is decided. For OneMind it is background only: the idea of "confine the app, not the user" fits our kiosk and app model.

## What the talk says
- [00:50] The problem: programs you do not fully trust (proprietary readers, browsers, media players) run with all your user rights. They can read, send or delete your files and keys.
- [04:20] Other systems have personal firewalls and sandboxes. On Debian the free options are few; ClamAV is the known virus scanner.
- [05:40] The simplest sandbox is a virtual machine (QEMU). Separate user accounts or vservers also help, but are awkward for normal users.
- [07:30] SELinux: labels the whole filesystem and enforces roles. Powerful, but very complex. Its modular "reference policy" covers system services, not web browsers (about 15:55).
- [08:30] AppArmor: rules based on file paths, so no relabelling; simpler. A limit: the same program cannot run under two different rule sets at once.
- [09:40] Systrace: a "firewall for system calls", common on BSD systems, once packaged for Debian but then dropped. RSBAC: a framework of access-decision modules, with no ready policy.
- [17:30] A nice idea: let a user start one program in a stricter mode (for example, no network for the PDF reader). Policy changes in SELinux need root, so this is hard.
- [29:35] An X server access-control framework (called "XACD" in the transcript, UNCERTAIN: probably XACE) can split windows and clipboard between apps; it grows out of the SELinux work. From about 33:00: much desktop traffic now goes through D-Bus and GConf, which these frameworks do not cover.
- [38:40] The room leaned to SELinux as the long-run direction, but agreed it is too hard for normal users (about 39:56).
- [22:47] Plan put forward by the organiser: start with a small rule set that breaks little, then tighten.
- [45:47] One speaker argues against relying on popup questions to users, since people stop reading them; another says popups are useful when you deliberately supervise one untrusted program (about 47:30). Not a settled view.
- [13:11] The organisers say their own top-down analysis "boils down to" Systrace for now; they call the project "Anuris" (spelling UNCERTAIN, about 50:20).
- [24:20] A listener asks for central management like Windows group policy. Answer: CFEngine, FAI and Puppet push configuration, but do not restrict what a program may do (about 28:20).

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Confine desktop and kiosk apps with AppArmor, which Debian 13 enables by default | Adapt | Wayland desktop, kiosk mode | Path-based rules are simple, and Debian ships profiles (our note) |
| Start with a small, loose profile, then tighten | Take | App rules in the Market | The talk's staged plan avoids broken apps |
| Keep human approval prompts rare and clearly scoped, because users tire of popups | Adapt | Capability gateway | The talk's popup-fatigue point is one speaker's view; our human-approval rule stays (our note) |
| Systrace, RSBAC, XACE | Not for us | None | Dated or unpackaged |

## Debian packages, tools and commands named
- selinux, selinux reference policy, apparmor, systrace, rsbac
- clamav, qemu, v-servers (linux-vserver is our reading)
- cfengine, puppet, fai (central configuration tools)
- iptables (userspace queue target), d-bus, gconf, Iceweasel, Adobe Reader

## One line from the talk
"Think about that. I think that's a serious problem."
