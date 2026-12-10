<!-- SPDX-License-Identifier: Apache-2.0 -->
# AppArmor Crash Course

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=Uq1d60TLebE |
| Event and speaker | DebConf15 (from the archive link in the transcript header). Christian Boltz, who works on AppArmor upstream (mostly the tools) and maintains the openSUSE package. A second speaker, Ulrike, covers the Debian part for the Debian AppArmor packaging team. |
| Length | 39 min |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 4 — a clear, practical recipe for writing and maintaining AppArmor profiles, which we already ship for our own services |

## The answer first

AppArmor is a kernel feature that lets each program do only what a written list (a "profile") allows.
The talk shows the whole working method: let the tool watch a program, answer its questions, run in a learning mode for a while, then switch to blocking.
OneMind already ships AppArmor profiles for its own services, so this talk is mainly a checklist for doing it well.
The single most useful step: add a boot-test check that lists every program listening on the network and fails if one has no profile.

## What the talk says

- [00:28] AppArmor allows a program to do what it is supposed to do and blocks the rest. The hard part is telling it what "supposed to" means. The kernel does the watching.
- [01:53] Live demo with a tiny shell script. The tool `aa-genprof` (profile generator) is started, the script is run in a second terminal, and the tool reads the log and asks one question per action it saw. The answers become the profile.
- [03:15] "Abstractions" are ready-made bundles of rules for common needs (console output, bash, name lookups). Picking one is better than allowing a single device path that changes from machine to machine.
- [04:38] The demo script has a symlink bug (a symlink is a file that points at another file). An attacker points the script's temp file at an important file. With the profile loaded the write is refused, so the bug cannot be used.
- [06:37] What AppArmor controls: file access, network use, kernel "capabilities" (special root powers split into pieces) and resource limits. What it does not replace: normal file permissions, separate user accounts, and careful web application setup.
- [07:53] It is one piece of security, not all of it. A strict profile means a broken program can only damage its own files.
- [08:34] Tour of the tools. Some show status, some switch a profile between "complain" mode (learning: allow everything, log what would be blocked) and "enforce" mode (block and log), some create, update, merge and tidy profiles.
- [11:21] Rule of thumb: every program that listens on the internet should have a profile. Second demo builds one for an FTP server, including the capabilities it needs to drop from root to a normal user.
- [15:50] Working method: two terminals; start and stop the service first to get a small log; build the first profile; use the program; update again; then leave it in complain mode for a while, because complex programs do not show everything in ten minutes.
- [16:59] File permission letters (read, write, append for logs, link, lock, memory-map for libraries) and the ways one program may start another: keep the same profile (inherit), use a private sub-profile (child), switch to the other program's own profile, or run with no protection at all. The last one is to be avoided, with one named use: lifting limits after a successful SSH login. [20:32] The tools ask whether to clean the environment variables when starting another program. The answer should almost always be yes.
- [21:07] Other rule types exist (links, resource limits, capabilities, network). The speaker says network rules needed a patch that Debian did not carry at the time, and that the other newer rule types were also missing from Debian then.
- [21:42] Reading the audit log: blocked actions are logged as denied, complain-mode hits as allowed, and audited ones as audit. The log's raw timestamp can be turned into a readable date with `date -d @number`.
- [22:17] Apache module: "hats" are sub-profiles a program can switch between, typically one per hosted website. A rule that blocks the web server from reading script files it owns stops uploaded-malware attacks, but also breaks self-updating web apps.
- [25:20] Creative uses: as an inventory (which site calls which helper), as a debugging aid (which files does this program touch), and `ps -Z` to see which profile a process runs under. Also a read-only root backup: an SSH key forced to one wrapper script that only accepts an rsync sender command, confined by a profile that allows reading but not writing.
- [28:51] Debian part: many profiles are maintained upstream and shared between distributions. Ubuntu turns AppArmor on by default and ships profiles inside each package; Debian at the time did that for only some packages (Tor, CUPS, libvirt, BIND, MySQL are named), with more in an extras package. Maintainers are asked to send new profiles upstream, and to move an existing profile from the extras package into their own package using the debhelper add-on for AppArmor (after writing to the Debian AppArmor team list). The steps are on the Debian wiki AppArmor page.
- [36:07] Questions: updating a packaged profile with `aa-logprof` rewrites the shipped file. To keep changes that the distribution will not touch, edit the "local" include file for that profile by hand; tool support for writing there was planned, not done. Path differences between distributions are handled with "tunables" (variables).

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Add a boot-battery check that runs `aa-unconfined` (or `aa-status`) and fails when a network-listening process has no enforcing profile | Take | QEMU boot batteries, security gate | The talk's main rule. We already ship profiles for our own services (gateway, host daemon, setup helper); this proves nothing slipped through, including Debian services we did not write. |
| Use the complain-first method for every new service or kit: build with `aa-genprof`, soak in complain mode in the lab, refresh with `aa-logprof`, then enforce | Adapt | Lab ring, kit build process | Stops failures on the live ring caused by a single missing rule. On our read-only root the soak must happen in the lab; the finished profile is baked into the image. |
| Ship profiles for our own .deb packages with `dh_apparmor` | Take | Our .deb packaging | The Debian-native way to install and reload a profile with the package (Debian native first). |
| Prefer shared abstractions and tunables over hand-written paths; run `aa-cleanprof` before committing a profile | Take | Profile sources in the image tree | The talk prefers abstractions over single paths and uses tunables for path differences. (our note) That also helps across x86, Pi and Jetson. |
| Keep owner changes in the `local/` include files on writable storage, never by editing shipped profiles | Adapt | Read-only root, config stack | Same idea as the talk's answer on upgrades; fits A/B updates because the shipped profile is replaced with the slot. |
| Copy the forced-command, read-only backup pattern for pulling data off a box | Adapt | restic backups, whole-box restore | A backup reader that can read everything and write nothing limits damage if the backup key leaks. (our note) restic over SSH would need its own wrapper; the talk shows rsync only. |
| Add `ps -Z` output and AppArmor denials to the diagnostics bundle | Take | live-bug diagnostics | The talk uses `ps -Z` and the audit log to see which profile blocked what. (our note) Putting both in the bundle is our idea. |
| Apache hats (one sub-profile per website) | Not for us | — | We do not run shared web hosting. k3s workloads are confined per container instead. |

## Debian packages, tools and commands named

- apparmor — the confinement system itself — in Debian (the talk says you install and enable it)
- aa-genprof — create a new profile by watching a program — part of the AppArmor tools
- aa-logprof — update an existing profile from the log — part of the AppArmor tools
- aa-status — list loaded profiles and which processes use them
- aa-unconfined — list network-facing processes and whether they are confined
- aa-notify — desktop notices or log summaries of denials
- aa-complain / aa-enforce / aa-disable / aa-audit — switch a profile's mode
- aa-autodep — make a very basic starter profile
- aa-easyprof — template-based profiles; the speaker thinks Ubuntu uses it
- aa-mergeprof — merge two versions of a profile
- aa-cleanprof — tidy a profile and drop rules already covered by an abstraction
- aa-decode — turn encoded file names in the log into readable ones
- aa-exec — start a program under a chosen profile
- apparmor.d(5) manual page — the profile syntax reference
- mod_apparmor — Apache module for hats
- apparmor-profiles-extra — extra profiles package — in Debian
- dh_apparmor — debhelper add-on that installs a profile from a package — in Debian
- rsync, sshd, ps -Z, date -d @timestamp, capabilities(7) — named in examples
- vsftpd, amavis, PHP Suhosin extension — examples only (names heard through speech-to-text)

## Open questions and things to verify

- (our note) The talk is from 2015. Debian has since turned AppArmor on by default and network rules work on current Debian kernels; confirm both on our Debian 13 image rather than trusting the talk's 2015 statement that Debian lacked them.
- (our note) k3s and containerd apply their own default AppArmor profile to containers. Check that Market apps run under it and that our host profiles do not clash with it.
- The plan for a shared cross-distribution profile repository in Git is only announced; the talk does not say where it ended up.
- The talk says tool support for writing to the `local/` files was planned but not done. Verify what the current tools do.
- UNCERTAIN: the name of the audience member who listed Debian packages with profiles; the exact Apache directive name for the default hat; the tool heard as "trace" (probably strace).

## One line from the talk

"Everything that is listening on the internet should have a profile."
