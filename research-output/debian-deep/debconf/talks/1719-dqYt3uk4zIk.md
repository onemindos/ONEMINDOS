<!-- SPDX-License-Identifier: Apache-2.0 -->
# piuparts workers unite!

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=dqYt3uk4zIk |
| Event and speaker | Not stated in the talk (the archive link in the transcript header points to DebConf9, 2009). Speakers are not clearly identified in the transcript. |
| Length | 54 minutes |
| Area | test |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — good ideas on testing .deb install, upgrade and purge, but 2009-era tools and no plan we can copy directly. |

## The answer first
This is an open discussion about piuparts, the tool that installs and purges a package in a clean sandbox and reports problems and leftover files. The main lessons are: report results in a short, Lintian-like form, test in a really booted virtual machine instead of a chroot, and file bugs with a shared tag so they can be tracked. We will ship our own .deb packages, so this is useful as a checklist.

## What the talk says
- [00:13] Biggest complaint: the output is too noisy. The author proposes three outputs: a short pass/fail summary like Lintian, a full log in a file, and an optional snapshot of the sandbox when a test fails.
- [02:41] The Debian archive tester wants labels on failures so that "no network in the test box" is not counted as a package bug.
- [05:54] The sandbox is built by a full debootstrap, then trimmed down to required packages. A listener asks why not use the bootstrap variant that installs only required packages; the author had not thought of it.
- [08:00] The author now advises skipping the trimming step (`--skip-minimize`) because it finds almost nothing and costs time, and wants to make that the default in the rewrite.
- [09:03] Packages with "A or B" dependencies are not tested in every combination, so some problems are missed. Full coverage would need far more hardware.
- [10:36] The author plans a rewrite from scratch, as the tool has no test suite of its own.
- [12:17] A goal of a clean archive was set for the Lenny release and not reached. The group wants to pick which failures deserve "serious" bugs for the next release, then file them in bulk. Leftover files after purge is called cosmetic; files in /usr/local is called ugly.
- [14:56] A chroot shares devices with the host, so a bad package can harm the machine. A VM is safer and lets services start, which exercises install and remove scripts that never run in a chroot.
- [16:56] A second speaker describes another tool (heard as "auto package test", autopkgtest) that runs real tests on the installed package inside a booted Xen guest (a virtual machine), reached over SSH. He says a fresh VM is ready in a couple of seconds.
- [28:13] Wiping and restarting a VM in a couple of seconds is about as fast as unpacking a prepared chroot tarball, so on the Debian test machine a VM is no slower than a chroot. Fast restore needs VM snapshots, which was not yet done for KVM.
- [16:11] A chroot cannot test packages that install a kernel or bootloader; a real VM can.
- [46:48] Slow or foreign CPU types could be tested by booting the whole system under QEMU, slowly but better than not at all.
- [50:21] Advice from a Debian bug-system expert: file automated bugs with one shared "user" and user-tags (for example "failed-installation"), so people can list and track them.

## What OneMind should do with it
| Action | Verdict | Part of our OS | Why |
|---|---|---|---|
| Run install and purge checks on our own .deb packages in CI | Adapt | Our .deb packages, CI | Catches leftover files and failed scripts before a box sees them (our note: today's tools are piuparts and autopkgtest, and an upgrade check is worth adding). |
| Boot arm64 images under QEMU for tests until we have real boards in the lab | Watch | Hardware lab, QEMU batteries | (our note) The talk only says foreign CPUs can be run slowly under QEMU. |
| Run package tests in a booted VM, not a chroot | Take | QEMU boot batteries T1-T5 | Services and systemd paths only run in a real boot. |
| Give test output a short summary plus a full log file | Adapt | CI reports | Founder-readable pass/fail beats a wall of text. |

## Debian packages, tools and commands named
- piuparts (including `--skip-minimize`), lintian, debootstrap
- autopkgtest (heard as "auto package test"), dh_auto_test (debhelper 7)
- pbuilder, python-apt, QEMU, KVM, Xen
- Debian bug system user-tags, Package Tracking System (PTS)

## One line from the talk
"The faster a test method is the more likely I'm to run it."
