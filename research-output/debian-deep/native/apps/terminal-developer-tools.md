# Terminal, Control Hub and developer tools: daily-use audit

Audit date 2026-12-07. Read-only audit of the repo; nothing edited. Not legal advice (licence notes are Debian's own copyright files, summarised).

## The answer first

**Daily-use ready: almost for "look at the box and fix things", no for "live in a terminal".** Score **6 / 10**.

- The **look and diagnose** side is solid and real: services with logs and restart-by-approval, a redacted whole-box journal with follow, live usage, a hash-chained Activity log, diagnostics bundle, CLI twins, `onemind selftest`.
- The **shell** side is the weak spot. The browser Terminal is a one-line command box with the terminal colour codes stripped (`internal/rescue/terminal.go:197`, `:242`). `vim`, `htop`, `tmux` and tab-completion cannot work in it. The phone Terminal has no SSH engine in the build, so it never connects (`mobile/src/ssh/engine.ts:1-6`, `mobile/src/screens/TerminalScreen.tsx:174`).
- Control Hub has no metrics history, no process list, no per-app shell, and the Kubernetes panel is read-only.

Term, once: **system software** is the programs that run the machine itself (services, logs, shell, networking), as opposed to apps you open. A **PTY** (pseudo-terminal) is the Debian/Linux mechanism that lets a program believe it has a real keyboard and screen; a real terminal needs one on the box and a terminal emulator (xterm-style) in the browser.

## What the app does today

Status: **Works** = real data end to end. **Partly** = works with limits. **Stub** = shown but cannot act. **Missing** = not there.

| Feature | Status | Trace (screen, API, effect) |
|---|---|---|
| Web Terminal (owner) | **Partly** | `dashboard/src/pages/Terminal.tsx:33-52` only links to the rescue console on port 7443. Console runs a real shell (`internal/rescue/terminal.go`, `shell.go`) behind owner token, passkey/password/kit proof, off-by-default switch, audited start/end, idle timeout (`:310`). But input is one line plus Enter, plus a Ctrl-C button; output has escape codes removed. No resize, no full-screen programs. Hidden screen (`screens/terminal/screen.ts`, `hidden: true`). |
| OneMind shell (`onemind` with no args) | **Works** | `cmd/onemind/cli/shell.go:40` opens a Bubble Tea prompt: box header, "needs you" count, slash commands, Tab completion (`:213`), history, plain sentences go to Legacy, `/approve` `/deny`. Real gateway calls via `liveShell`. |
| SSH keys and on/off | **Works** | `pages/SshKeys.tsx` to `GET/POST /v1/ssh`, `/v1/ssh/keys`; CLI `ssh.go:25-80`. Every change is an approval request, passkey for adding a key. |
| Phone terminal | **Stub** | `TerminalScreen.tsx` makes a key on the phone, enrols it via approval, but `setSshEngine` is called only in tests; the build has none ("DECISION FOR ZEUS" in `engine.ts`). |
| Control Hub overview | **Works** | `pages/ControlHub.tsx:88-166`: summary, alerts, storage, backups, A/B slots, machines, app health, live board + 30 s poll. Start/stop/restart file an approval (`:99`). |
| Control Hub Secrets and Logs tabs | **Works** | `ControlHub.tsx:39-43`, `ControlHubSecrets.tsx`, `ControlHubLogs.tsx`, per app. |
| Control Hub Metrics / Database / Login | **Missing** | Comment at `ControlHub.tsx:46`: "arrive in later slices". |
| System services | **Works** | `pages/SystemServices.tsx:40-60` from `GET /v1/system/services`; logs dialog (last 200 lines, `:77`); restart is a request (`:109`). CLI `services.go`, `services_actions.go`. |
| System journal viewer | **Works** | `pages/troubleshoot/LogViewer.tsx` from `GET /v1/system/journal` (`core/onemind_core/routers/journal.py`): unit, priority, boot (this, -1, -2), tail up to 2000, follow; redacted by the hub, owner only, audited. CLI `logs.go` same. No text search, no download. |
| Troubleshoot | **Works** | `pages/Troubleshoot.tsx`: fix-it requests, tips, report problem, diagnostics bundle download (`:80-84`), power controls and factory reset with passkey (`:94-121`). Some power controls say "Not available on this box yet" (`:113`). |
| Live usage | **Partly** | `pages/Usage.tsx`: CPU, memory, disk, temperature per machine and per app, 5 s refresh, honest stale marks. Only the latest value: no history, no graph, no process list, no network or disk speed. |
| Activity | **Works** | `pages/Activity.tsx`: hash-chained audit timeline + verify (owner); falls back to the action list for others and says so. |
| Self-test | **Works** | `cmd/onemind/cli/selftest.go`: 12 read-only probes plus the agent-tool walk, works / partly / broken. CLI only, no dashboard button. |
| App developer loop | **Partly** | `cmd/onemind/cli/app_dev.go` runs a local gateway + dashboard (`appmodule.Dev`); `app_test_command.go`, `app_source.go` exist. Local only; no "deploy my app to the box" button from the dev tools. |
| code-server (VS Code in browser) | **Stub** | `apps/code-server`: MIT, but `tier: blocked` by the CI gate (two critical Go CVEs in its image). Cannot be offered today. |
| `onemind` CLI breadth | **Works** | Hundreds of commands (the shell reports the count at `shell.go:368`); `--json`, completion, exit codes. |

## Compare with what people expect

Reference products: **Cockpit** (the web admin console for Debian/RHEL), **Proxmox VE** (node shell, logs, graphs), **Umbrel / Home Assistant OS** (terminal add-on, logs, hardware page). Features a daily user would miss here:

- A real browser terminal with colours, resize, copy/paste, tabs, and `vim`/`htop` (Cockpit Terminal, Proxmox xterm.js, HA Terminal add-on).
- Graphs over time: CPU, memory, disk, network for hours or days (Cockpit and Proxmox both).
- A process list with kill/priority, a disk-health page, a network page (Cockpit).
- Searchable, filterable logs with a time range and export (Cockpit Logs).
- A file view and editor on the box without SSH (HA File editor, Cockpit Navigator).
- Mobile: a working terminal app (Termius-style) and the same graphs.

## Gaps

Size: S under a day, M a few days, L a week or more. Package facts come from the shared Debian index (trixie). "In image" means already in our x86_64 package list.

| # | Gap | Why it matters daily | Size | Debian package or engine | Front-end work | Back-end work |
|---|---|---|---|---|---|---|
| 1 | Terminal is one line, no full-screen programs | Nothing works that needs a screen: editors, htop, tmux, less | M | `node-xterm` 5.3.0-4 (main, MIT/Expat) is the browser terminal part; real PTY already in `internal/rescue/pty_other.go` | Replace the `<pre>` + input in `terminal.go:196-242` with an xterm view; add resize | Add a resize message; keep the proof chain and audit as is (it stays in the rescue process, SEC-TERM-01) |
| 2 | Shell tools missing from image | No `tmux`, `btop`, `lsof`, `strace`, `tcpdump`, `vim-tiny`, `ripgrep` | S | `tmux` 3.5a-3 (ISC/BSD), `btop` 1.3.2 (Apache-2.0), `lsof` 4.99.4, `strace` 6.13, `tcpdump` 4.99.5, `vim-tiny` 9.1.1230, `ripgrep` 14.1.1. Already in image: `htop`, `ncdu`, `nano`, `less`, `jq`, `curl`, `mtr-tiny`, `smartmontools`, `nvme-cli`, `bash-completion` | none | Add to `os/rootfs/packages/debian-common.txt` (names only; sizes about 1 to 5 MB each, `strace` 3 MB, `btop` 1.6 MB) |
| 3 | No history graphs | Cannot see "was it slow at 3 am" | L | `prometheus-node-exporter` 1.9.0 is already in image (15 MB). Need a store: query index for a Prometheus server (UNVERIFIED: not checked) or keep our own ring buffer in the gateway | Sparkline/area charts in `Usage.tsx` and Control Hub "Metrics" tab | Gateway keeps N hours of samples from node heartbeats; `GET /v1/usage/history` (route not found in repo today) |
| 4 | No process list or kill | First thing anyone opens when a box is slow | M | `procps` (in image) supplies the data; `psmisc` for `killall` (UNVERIFIED: not queried) | Table with sort, "request stop" per row | New host-link read route; kill goes through the approval rule, never direct |
| 5 | Phone terminal cannot connect | Advertised screen that cannot do its one job | M | No Debian engine (it is a phone library). Open decision in `engine.ts`; alternative: phone opens the rescue web terminal in an in-app browser once gap 1 lands | Wire engine or in-app browser | none beyond the rescue console reachability over the mesh |
| 6 | Logs: no text search, time range, export | Finding "the error at 14:05" takes scrolling | S | `systemd` journalctl already supports `--since`, `--grep`; offline viewer `lnav` 0.12.4 (BSD/ISC mix, 12 MB) for the shell | Search box, date pickers, download in `LogViewer.tsx` | Add `since`, `until`, `grep` params to `routers/journal.py` and CLI `logs.go` |
| 7 | Disk, SMART, network pages | Disk dying and Wi-Fi issues are the common "box feels broken" cases | M | `smartmontools` 7.4 and `nvme-cli` 2.13 in image; `iproute2`, `ethtool` in image; `bmon`/`nload` optional | Control Hub "Hardware" tab | Read-only host-link routes running those tools, output parsed to JSON |
| 8 | Sudden-failure alerts out of the tools | Failed unit should tell you before you look | S | `systemd` `OnFailure=` units (in image) | Show in Alerts panel (exists) | Hook failed units into the alert feed |
| 9 | Control Hub: Kubernetes is read-only, Metrics/Database/Login tabs absent | Power users expect pods, events, restarts | L | k3s `kubectl` (already ours); no Debian add-on needed | New tabs in `ControlHub.tsx:39` | Read routes for pods/events; restarts via approvals |
| 10 | Self-test not in the dashboard | Founder cannot press one button to see "is everything alive" | S | none (our `selftest.go`) | "Run self-test" card in Troubleshoot | Expose `GET /v1/selftest` result (route exists per `selftest.go` header) |
| 11 | In-box editor / file view | Fixing a config file needs SSH today | M | `code-server` is blocked (CVEs). Debian options: `micro` 2.0.14 (14 MB), `nano` (in image) inside the web terminal; or Cockpit `cockpit-system` 337 (LGPL-2.1+) as a swappable admin console | none for terminal route | Decide route (see founder question 2) |
| 12 | `onemind app dev` has no "ship it to this box" step | Developers need one path from laptop to box | M | none (our CLI) | none | Add `onemind app deploy` wiring to the install flow (UNVERIFIED: not traced) |
| 13 | Session recording policy | Shell sessions record who/when, not keystrokes (by design, `terminal.go:20-30`) | S | none | Show this plainly in the Terminal page (already stated) | None. Keep. Do not add keystroke logging. |
| 14 | Terminal screen hidden from the sidebar | Founder cannot find it; reachable only from the Apps launcher | S | none | Make it visible for owners | none |

## Licences of the recommended pieces

From Debian copyright files (summary, not a legal opinion). All are `main` (free software).

| Package | Licence | Note |
|---|---|---|
| `node-xterm` 5.3.0-4 | Expat (MIT) | Fine to ship |
| `tmux` 3.5a-3 | ISC and BSD-2-clause | Fine |
| `btop` 1.3.2 | Apache-2.0 and Expat | Fine |
| `htop` 3.4.1-5 | GPL-2+ | Fine as a separate program; do not link it into our code |
| `lnav` 0.12.4 | Expat, BSD-3, ISC, BSL-1.0 | Fine |
| `cockpit` 337 | LGPL-2.1+ and MIT | Fine if used as a separate swappable service |
| `strace`, `tcpdump`, `lsof`, `ripgrep`, `vim-tiny` | not fetched | UNVERIFIED; read before adding |

Flags: no AGPL, non-free or codec issue in this list. `mosh` (GPL-3 with a library exception, UNVERIFIED) is an option for roaming shells but not recommended yet.

## The 5 most valuable fixes, as PR-sized Codex tasks

**1. Real terminal in the rescue console (xterm view)**
- Goal: the browser Terminal behaves like a real terminal.
- Files: `internal/rescue/terminal.go` (page script, add a resize endpoint), `internal/rescue/pty_other.go`, serve `node-xterm` assets from the image (`/usr/share/nodejs/xterm`, UNVERIFIED path; check after install) with the existing CSP nonce rule.
- Done when: `vim`, `htop`, arrow keys, Tab, Ctrl-C/D and window resize work; proofs, switch file, idle timeout and audit unchanged; still no route in the gateway/SDK/MCP.
- Test: extend `internal/rescue/terminal_test.go` (resize, proof still required, no keystroke logging) plus one QEMU first-boot check that opens a session.

**2. Add the daily shell tools to the image**
- Goal: a shell that feels complete.
- Files: `os/rootfs/packages/debian-common.txt` (add `tmux`, `btop`, `lsof`, `strace`, `tcpdump`, `vim-tiny`, `ripgrep`), then `deploy/check-pins.py` and the package-list test if one exists.
- Done when: image build lists them in `/usr/lib/onemind/packages.txt`; total size growth stated in the PR (about 15 MB by the index).
- Test: image battery T1-T5 package presence; PR notes licences from the table above.

**3. Logs search and time range (dashboard, CLI, gateway)**
- Goal: find an event by time and word.
- Files: `core/onemind_core/routers/journal.py`, `cmd/onemind/cli/logs.go`, `dashboard/src/pages/troubleshoot/LogViewer.tsx`, `make -C sdk gen` for the spec.
- Done when: `since`, `until`, `grep` work, still redacted, still bounded and rate-limited, still audited; download as text.
- Test: `make -C core test` (bounds and redaction on grep input), `go test ./cmd/onemind/cli -run Logs`, dashboard test with a fake journal stream.

**4. Usage history and process list**
- Goal: answer "what was slow and what is using memory now".
- Files: `core/` usage route, new `GET /v1/usage/history`, host-link process read, `dashboard/src/pages/Usage.tsx`, new Control Hub "Metrics" tab.
- Done when: last 24 h charts per machine from real heartbeats (empty state honest, no demo data); process table read-only; stop is an approval request.
- Test: core unit tests with synthetic heartbeats, dashboard test for empty and stale states.

**5. Self-test, Terminal and Hardware visibility**
- Goal: the founder can find and press the useful things.
- Files: `dashboard/src/screens/terminal/screen.ts` (show for owners), `Troubleshoot.tsx` (self-test card), new Hardware card using SMART and NVMe read routes.
- Done when: Terminal is in the System sidebar for owners; the card shows works / partly / broken like the CLI; disk health reads real data.
- Test: dashboard screen-registry test, a mocked-response component test, host-link route test with fake `smartctl` output.

## Open questions for the founder

1. Is the browser Terminal allowed to stay in the separate rescue console (safest, our rule SEC-TERM-01), or should the main dashboard embed it? Recommendation: keep it separate.
2. Do we want Cockpit (Debian's own web admin, LGPL) as an optional, swappable "expert console", or keep building our own panels? This is a "Debian native first" test case.
3. Phone terminal: pick an SSH library (risk: the only open one found does not check host keys) or use the in-app browser once fix 1 lands?
4. Do you want long-term metrics kept on the box (disk use, privacy) and for how many days?
5. Should the Control Hub ever restart things without approval (for low-risk services), or always ask?
