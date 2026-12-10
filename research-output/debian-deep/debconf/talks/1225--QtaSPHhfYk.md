<!-- SPDX-License-Identifier: Apache-2.0 -->
# Your systemd tool box: dissecting and debugging boot and services

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=-QtaSPHhfYk |
| Event and speaker | DebConf15 (from the archive link in the transcript header). Two presenters who ask the audience to help triage systemd bugs; the main one logs in as "Martin", the other is addressed as "Mike". Full names and team membership are not stated in the talk |
| Length | 38 minutes |
| Area | sys |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 4 — a practical kit of commands for "the box does not boot" and "the box boots slowly", ready to put into our boot tests and bug loop |

## The answer first

This is a live demo of the tools systemd (the program that starts everything on a Debian system) gives you to find out why a boot fails, hangs or is slow.
For OneMind it is a ready checklist for the bug loop: read the log of the failed boot, list what is still waiting, and measure which service took the time.
The single most useful step: make the boot battery save three things on every run — the warnings from the log, the list of failed services, and the boot-time breakdown — so a failed run explains itself.

## What the talk says

- [00:25] systemd ships tools to debug boot and shutdown problems and to speed up boot. The talk shows them on a test machine with deliberately broken set-ups.
- [02:55] The journal is systemd's log. It collects everything in one searchable store: normal log messages, kernel messages, and whatever each background service prints.
- [04:15] `journalctl -u <service>` shows one service only. `-p warning` shows only warnings and worse, with errors in red. Messages can also be filtered by user, since each logged-in user has their own small systemd instance.
- [06:40] `-b` limits the view to the current boot, `-b -1` shows the previous boot, and `--list-boots` lists the boots it knows. Earlier boots are only there if the journal is kept on disk. Debian did not do that by default then, because it also installed rsyslog; creating the journal folder under `/var/log` turns it on. Filters can be combined.
- [08:25] The journal limits itself: by default about 10% of the disk (or memory), and it starts dropping old entries when less than 15% of the disk is free. No log rotation to set up.
- [09:25] For more detail, boot with the `debug` option, or raise the log level on a running system; then systemd logs every command it runs.
- [11:00] Demo: a new service that hooks into early boot and never finishes. The screen shows nothing. systemd waits 90 seconds by default before reporting that a service failed to start.
- [12:25] First steps: remove `quiet` from the boot options, and add `systemd.debug-shell`. That opens an administrator shell on the ninth text screen very early and keeps it to the very end. [15:05] Warning: it asks for no password, so never leave it on by default.
- [14:00] In that shell, `systemctl list-jobs` shows what is running and what is waiting; here one service is running and everything else waits on it. `systemctl cat <service>` shows what that service actually runs.
- [16:00] Second demo: a wrong entry in `/etc/fstab` (the list of disks to mount). Older init systems ignored a missing disk; systemd treats every listed disk as required, waits, then drops to "emergency mode", a repair shell. A common cause is a re-created swap area with a new ID.
- [18:35] Marking a disk `nofail` lets boot continue without it. Fine for extra data disks, a bad idea for `/usr` or `/var`. Remote login is not started in emergency mode, and the presenters say that is hard to provide in a general way because Debian cannot know which network set-up a machine uses; starting it by hand may need `--ignore-dependencies`. [22:15] After fixing fstab in the repair shell, run `systemctl daemon-reload` so systemd reads it again.
- [23:50] Slow boot: `systemd-analyze` gives time spent in the kernel and after it (and in the boot loader on UEFI machines). `critical-chain` shows the chain of services that decided the total. `blame` lists services by start time, slowest first. `plot` draws a chart as an SVG picture, at no cost, from data already recorded.
- [27:35] A deeper chart with processor and disk use per process comes from systemd-bootchart, started by a special boot option. It needs a kernel setting Debian's kernel did not have, so the demo used another kernel. Nobody knew a way to chart shutdown.
- [31:10] A serial console (`console=ttyS0` on the kernel line) sends all boot output to another machine. Good for remote machines, virtual machines and shutdown problems, where the journal stops before the end.
- [33:10] The same timing data can be read as text from the journal ("Starting" and "Started" lines). `-o verbose` shows every stored field and microsecond times.
- [34:55] When a start timeout runs out, boot normally carries on without that service, which does not help if the service is essential. You cannot cancel one waiting service from the keyboard; from the debug shell you can stop it. `systemctl list-dependencies` (with `--reverse`, and switches for ordering) shows what a service needs and what waits for it. "Requires" and "order" are separate things.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep the journal across reboots with a size limit | Take (we already do this) | Base image layer (journal folder on the data partition, 500 MB budget) | The repo creates the journal folder at boot so `journalctl -b -1` works after a crash reboot. Nothing to change. |
| Save `journalctl -b -p warning`, `systemctl --failed`, `systemctl list-jobs` and `systemd-analyze blame` / `critical-chain` as files from every battery run | Take | QEMU boot battery (T1–T5), CI artifacts | A failed or slow run then shows its cause without a re-run. (our note) Add a boot-time budget check later, per board. |
| Put the same commands in the `live-bug` diagnostics bundle | Take | Go daemon / `onemind` CLI diagnostics, bug loop | Read-only commands, fit the "AI is read-only on live devices" rule. |
| Use `systemd.debug-shell` only in lab images and test runs; make sure it can never be switched on in a shipped image | Adapt | Lab ring, GRUB config, Secure Boot | It is a password-free root shell. (our note) Our signed boot chain should not allow editing the kernel line on a production box; verify that. |
| Review every mount: `nofail` plus a short device wait only on optional disks, never on system or state partitions | Take (partly done) | fstab in image layers, data and recovery layout | The repo already uses `nofail` in several fstab pieces. One wrong line means emergency mode on a box with no keyboard. |
| Decide what a headless box does in emergency mode | Adapt | Recovery kit, rescue system, kiosk | The talk says remote login does not start there. (our note) Our answer should be RAUC rollback or the rescue system, not a shell nobody can reach. |
| Keep the serial console in lab boots to capture shutdown and early-boot output | Take (we already do this) | Board definitions, QEMU battery | Board files already set `console=ttyS0`. |
| systemd-bootchart | Not for us | — | Needs special kernel support and a separate start mode; `systemd-analyze plot` is enough. (our note) It is no longer part of systemd itself. |

## Debian packages, tools and commands named

- systemd — the init system; in Debian
- journalctl (`-u`, `-p`, `-b`, `-b -1`, `--list-boots`, `-f`, `-o verbose`) — reads the journal; part of systemd
- systemctl (`list-jobs`, `cat`, `--failed`, `daemon-reload`, `--ignore-dependencies`, `list-dependencies --reverse`) — controls and inspects services; part of systemd
- systemd-analyze (`blame`, `critical-chain`, `plot`) — boot-time measurement; part of systemd
- systemd-bootchart — detailed boot chart; shipped with systemd at the time; needs a kernel option heard as "schedstat" (UNCERTAIN) not set in Debian's kernel then
- bootchart — the older stand-alone boot chart package; mentioned for comparison
- rsyslog — the classic log service; installed by default in Debian at the time
- Kernel options: `quiet`, `debug`, `systemd.debug-shell`, `systemd.log_level=debug`, `console=ttyS0`, `init=`
- `/etc/fstab` with `nofail` — the mount list and the "optional" mark
- systemd-nspawn, LXC, KVM — container and virtual machine tools; mentioned in passing (that part of the transcript is garbled)
- LXDE, LXDM — the light desktop and login screen on the demo machine
- sysvinit, upstart — older init systems, for comparison

## Open questions and things to verify

- The talk is from 2015. (our note) Defaults may have changed in Debian 13: whether rsyslog is still installed, journal size limits, and whether the debug shell still prints over itself. Check before quoting numbers.
- Does our shipped GRUB configuration block editing the kernel line, so `systemd.debug-shell` cannot be added by someone at the keyboard? (our note)
- What exactly happens on our box when a state partition fails to mount: emergency mode, rollback, or rescue? Worth one lab test. (our note)
- UNCERTAIN: the command used to raise the log level on a running system was not clearly heard (most likely a `systemd-analyze` sub-command).
- UNCERTAIN: the key combination said to restart a stuck boot (heard as Ctrl-Alt-Del, possibly with another key).
- UNCERTAIN: the switches for showing ordering in `list-dependencies` were not clearly heard (likely `--after` and `--before`).
- The planned demos of a boot deadlock and a shutdown hang were skipped because the projector could not show the text.

## One line from the talk

"you should think about it as a kind of a log database"
