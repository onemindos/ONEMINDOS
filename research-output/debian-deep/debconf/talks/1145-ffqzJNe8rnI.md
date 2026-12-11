<!-- SPDX-License-Identifier: Apache-2.0 -->
# Towards the formal verification of maintainer scripts

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=ffqzJNe8rnI |
| Event and speaker | DebConf16 (from the archive link in the transcript header); speaker introduced as "Ralph Kreinen" (UNCERTAIN spelling of a name misheard by the captions) |
| Length | 44 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a research project with no tools yet at the time; the lasting value is the list of properties a good install script should have, and the warning about scripts that delete files they do not own |

## The answer first
The talk is about proving, with mathematics, that the install and remove scripts inside .deb packages behave. At the time there were no tools. For OneMind the use is a checklist: our own .deb packages should have small, safe, repeatable maintainer scripts, and we should test them on a system that already has other things installed.

## What the talk says
- [01:31] Maintainer scripts are the small programs in a .deb that run before and after install and remove (preinst, postinst, prerm, postrm). Upgrades and failures make the order of calls complicated, and the policy describes this in detail.
- [04:10] "Formal verification" means a proof that, from any starting state meeting a stated condition, the script ends in a state meeting another condition. This is stronger than testing, which only checks the cases you thought of.
- [08:30] A real story: the speaker's own Emacs package once had a script that, on removal, deleted compiled files in a shared directory it did not own. This was a critical bug. A naive test on a clean system would not have caught it, but a test on a system with other Emacs packages already installed would.
- [17:46] With roughly 50,000 packages, nobody can read all the scripts by eye, so automatic checking over the whole archive is needed.
- [19:35] The speaker admits a perfect checker is impossible in theory and in practice, but says that should not stop useful partial tools.
- [22:27] Most scripts are simple POSIX shell, with few loops and no recursion, and dpkg's lock means no parallel runs [25:31].
- [26:00] Plan: rewrite scripts into a small special language, then feed them to proof tools. The scripts are treated only as changes to the file tree, ignoring services and processes.
- [27:00] Properties of interest: no error from a reasonable start state; install then remove (or purge) returns the system to how it was, for any starting state; two scripts give the same result in either order; and repeatability (the policy says scripts must be safe to re-run after a half failure; the speaker says he does not yet know what that rule exactly means [33:50]).
- [37:49] Tools named for the proof step: the Why3 platform and SMT solvers (programs that check logical statements).
- [39:26] The project is funded for four years plus a possible fifth by a French national research agency, with three academic sites. At [41:47] he confirms there is no prototype yet.
- [40:40] He asks whether maintainer scripts could be removed or reduced, noting that another Debian developer wants to get rid of them as far as possible. He also calls Debian Policy priceless for this kind of analysis [37:05].

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep maintainer scripts in our own .deb packages tiny; put logic in the daemon or systemd units, and use debhelper-generated snippets (our note) | Adapt | Our own .deb packages | Fewer script lines means fewer ways to delete the wrong thing; the talk itself only asks whether scripts can be reduced |
| Add a test that installs, removes and purges each of our packages on a system that already has other packages and files, and compares the result | Adapt | QEMU boot batteries, CI | This is the exact test that finds the bug in the story |
| Run lintian and shellcheck on our packages in CI (our note, not named in the talk) | Take | CI on GitHub Actions | Cheap, available today, catches obvious script mistakes |
| Formal proof of scripts | Not for us | none | A research project, no tool to use |

## Debian packages, tools and commands named
- Maintainer scripts: preinst, postinst, prerm, postrm (and the abort-install call on failure)
- Debian Policy, chapter 6 (maintainer scripts), and the repeatability rule in section 6.1
- dpkg (and its lock), purge versus remove
- emacs and the Debian emacsen-common install helper (UNCERTAIN exact name)
- why3 and SMT solvers (named for the proof step)
- Project name given as "Kuli" (UNCERTAIN, likely spelled differently); earlier projects named "Edos" and "Mancoosi" (UNCERTAIN spelling)

## One line from the talk
"What you get by formal proof is something which is much more than testing."
