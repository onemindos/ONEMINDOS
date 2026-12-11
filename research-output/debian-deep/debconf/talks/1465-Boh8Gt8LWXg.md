<!-- SPDX-License-Identifier: Apache-2.0 -->
# Making your package work with systemd

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=Boh8Gt8LWXg |
| Event and speaker | Michael Stapelberg (says his name at the start); the archive link files it under DebConf13 (2013) |
| Length | 44 min |
| Area | sys |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a clear 2013 primer on unit files; the basics still hold, but the packaging tools it shows are now replaced |

## The answer first
This is a beginner workshop on how a Debian package ships a systemd "service file" instead of an old init script.
For OneMind the lasting value is the checklist of good unit-file habits: simple type, restart on failure, tmpfiles for runtime folders, socket and D-Bus activation, mask vs disable.
We already write hardened unit files, so the one useful action is to ship them inside our own .deb packages the Debian way (debhelper installs and enables them) rather than copying them in by hand.
The specific helper it presents (dh-systemd as a separate add-on) has since been folded into debhelper itself.

## What the talk says
- [00:00] The speaker frames it as a workshop: about half slides, then questions and hands-on help. At [01:25] he rules out arguments about whether Debian should switch to systemd; the talk is only about how to do it.
- [01:42] A service file (a small text file describing how to run a background program) replaces an init script. It must have the same base name as the old init script, so systemd uses the new file and ignores the old script.
- [02:52] `systemctl` is the tool people use by hand, like the old `service` command. Packages use separate helper commands in their install scripts, because those scripts must also work on machines without systemd.
- [03:24] "Targets" replace run levels (numbered boot modes). The key ones are basic.target, multi-user.target and graphical.target; see the systemd.special man page.
- [05:14] He walks through a small example file (vnstat): a [Unit] section for humans, a [Service] section with ExecStart (the command to run, full path, no shell), ExecReload, User, and an [Install] section with WantedBy=multi-user.target, which decides when it starts.
- [06:40] If there is no stop command, systemd stops the program itself: polite signal first, then a forced kill after a timeout. Reload only runs ExecReload, and only if the service supports it.
- [08:39] Restart means stop (or kill) then start. At [10:25] he adds that custom actions like old init scripts had are not possible; ship a small extra script instead.
- [11:25] tmpfiles (a systemd feature that creates folders and files at boot from a config line) is the preferred way to make folders under /run with the right owner and mode, instead of scattered mkdir commands.
- [13:07] Prefer the service file that upstream (the original authors) ships; fix it upstream if it is wrong, and send your own file upstream if they have none.
- [15:00] Files placed as debian/<package>.service and .tmpfile get installed (at the time by dh_installinit, for historic reasons). He says policy at the time still required shipping an init script as well [15:41].
- [17:25] Adding a build dependency on dh-systemd and `dh --with systemd` enables and starts the service automatically.
- [17:50] The generated install scripts call deb-systemd-helper and deb-systemd-invoke, small Debian helpers that avoid a hard dependency on systemd and try to respect policy-rc.d (a hook that blocks services from starting, for example while building an image).
- [20:20] To test, install systemd and boot with init=/bin/systemd (at the time it was not yet the default). Check start on boot, reload, stop, start, restart.
- [21:40] A more advanced example (Debian Code Search): wrapped command lines, standard output to /dev/null, errors to the journal (systemd's log store), and Restart=on-failure with RestartSec=1 so a crash is restarted after one second.
- [23:15] D-Bus services (programs started on demand over the desktop message bus) can be started by systemd with Type=dbus and BusName, so they are tracked like everything else.
- [24:03] debhelper overrides: `--no-enable` ships a service off by default but still cleans up on purge; `--restart-after-upgrade` replaces the files first and restarts once, instead of stop, replace, start.
- [31:13] Live demo: `systemctl status` shows state, main process and file path (units belong under lib/systemd/system; lintian warns otherwise).
- [33:39] Service types: simple (stays in foreground, preferred), forking, oneshot, dbus, notify, idle.
- [35:25] `mask` links a unit to /dev/null so it can never start, even on demand (stronger than `disable`, which only stops it starting at boot).
- [26:44] Caveat: if a package ships both an init script and a service file, the generated scripts still use invoke-rc.d to restart, which cannot do try-restart; this may need hand tweaking.
- [39:08] Questions cover template units (name@.service with %I for one copy per config file, like getty), socket activation (systemd holds the network port and starts the program on first connection; Accept=no is the efficient form), and ordering with After=/Before=, which ideally socket activation makes unnecessary.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Ship our unit files inside our own .deb packages and let debhelper (dh_installsystemd in modern debhelper, our note) install and enable them | Adapt | Our .deb packages, image build | Debian native first; enable/purge cleanup and policy-rc.d handling come for free instead of hand-copied units |
| Use tmpfiles.d, or RuntimeDirectory=/StateDirectory=, for every folder our services need | Take (partly done) | Go daemon, gateway, read-only root | We already use StateDirectory= in onemindd.service; on a read-only root, declared folders are the only safe way to get writable paths |
| Keep Type=simple (or notify) plus Restart= with a delay for every long-running service | Take (we already do this) | onemindd, gateway, NATS units | Our units already use Type=simple and Restart=always; keep it as a review rule |
| Use `systemctl mask` for features a box role must never run (for example desktop pieces on a headless leaf) | Adapt | Roles (hub/worker/leaf), kiosk | Mask is stronger than disable and also blocks on-demand starts |
| Use policy-rc.d (or the image tool's equivalent) so services never start inside the image build | Take (already done) | Image build | The talk says Debian's helpers try to respect it; our rootfs build already sets one (our note) |
| Consider socket activation for rarely used local APIs | Watch | Local API, recovery web UI | Saves memory on small boards; only worth it where the program supports it |
| dh-systemd as a separate add-on package and `--with systemd` | Not for us | — | Outdated; merged into debhelper years ago (our note) |

## Debian packages, tools and commands named
- systemd — the service manager and init system — in Debian (not default at the time of the talk)
- systemctl — command to start, stop, enable, mask and inspect services — part of systemd
- dh-systemd — debhelper add-on that enables and starts services — talk says it is available in wheezy-backports
- debhelper (dh, dh_installinit) — Debian's standard packaging helper — in Debian
- deb-systemd-helper and deb-systemd-invoke — helpers used in package install scripts — shipped with the systemd packaging work (the talk describes them; exact package not named)
- update-rc.d, invoke-rc.d, policy-rc.d — old sysvinit service tools and the start-blocking hook — in Debian
- tmpfiles (systemd-tmpfiles) — creates runtime folders from config — part of systemd
- lintian — package checker; talk says it warns about wrong service file paths — in Debian
- cdbs — older packaging helper; talk says a patch added dh-systemd support
- vnstat, thinkfan, approx, bacula, getty, rndc (BIND) — example programs used in demos
- Debian Code Search — service the speaker maintains, used as an example

## Open questions and things to verify
- Much of this is from 2013 (systemd version 44 in wheezy, 204 being packaged). Today systemd is Debian's default init, dh-systemd is merged into debhelper (dh_installsystemd), and service files live under /usr/lib/systemd/system (our note). Verify current paths before copying any example.
- The speaker was unsure about a "try-reload" action and about the leading minus in ExecStart; both are documented in systemd man pages today (our note).
- Our image build already installs a policy-rc.d that blocks service starts (exit 101, our note); keep it in place for every build stage.
- The repo has unit files under deploy/systemd and os/, but no debian/ packaging folders were found in a quick look; confirm how our .debs ship and enable units (our note).
- "approx.socket" was heard as "aprox"; assumed to be the approx package cache. UNCERTAIN.
- The talk mentions an IRC channel and wiki page for help; those may have moved since.

## One line from the talk
"If you really, really don't want this thing to be started, mask it."
