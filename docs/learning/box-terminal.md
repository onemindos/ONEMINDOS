<!-- SPDX-License-Identifier: Apache-2.0 -->
# The box Terminal: how a shell reaches your browser

**What it is.** Apps > Terminal in the dashboard opens a real command line on the box, as the `admin` account (the
same account SSH uses, which can run `sudo`). It is worklist item #35; the code is `core/onemind_core/terminal.py`,
`core/onemind_core/routers/terminal.py`, `internal/boxterm`, `dashboard/src/pages/Terminal.tsx`.

## The path of one keystroke

1. **Browser.** xterm.js (an MIT-licensed terminal drawn in the page) turns your key into bytes and sends them over a
   WebSocket (a two-way connection that stays open) to the gateway.
2. **Gateway.** It checks the WebSocket's ticket, then copies the bytes into a Unix socket,
   `/run/onemind/terminal.sock`. The gateway runs as an unprivileged user in a sandbox, so it never starts a shell
   itself.
3. **systemd.** `onemind-terminal.socket` is *socket activated*: for each connection systemd starts one
   `onemind-terminal@.service`, with the connection as its input and output. That is a standard systemd feature, so
   nothing of ours has to run as root all the time.
4. **The box.** `onemindd terminal` opens a *pty* (a pseudo-terminal: the kernel's stand-in for a keyboard and screen)
   and runs Debian's own `/bin/login -f admin` on it. That is exactly how `agetty --autologin` logs a console in, so
   the session gets PAM, a logind session and an entry in `last`, like the tty2 console and SSH.

The screen output travels the same way back. Window size changes go along as small "resize" messages, and the
kernel tells the shell (SIGWINCH) so programs like `htop` redraw.

## Why so many checks before it opens

A shell as `admin` can do anything on the box, so it is treated like the most sensitive approval:

- **Owner only, a person only.** Agents, apps, the automation engine, adults, children and guests are refused.
- **A browser sign-in, not a token.** An API token (a script, the CLI with a token) never gets a shell.
- **A fresh step-up every time** (D-028 L1): your password and authenticator code, or your passkey, within the last
  few minutes. The dashboard asks for it in place.
- **A one-minute ticket that works once**, which a page from another site cannot use.
- **An audit line at the start and at the end** (who, how long, how many bytes, why it ended), never what you typed:
  a password typed into the shell must not sit in an append-only log. No audit line, no shell.
- **Timeouts:** 15 quiet minutes, 8 hours at most, four sessions at once.

## Why the shell is not sandboxed

Most OneMind services run with many systemd sandbox lines. A shell cannot: it inherits its parent's view of the
system, so a read-only `/data` or a missing `sudo` would make it useless. `getty@.service` and `ssh.service` are not
sandboxed either. The protection is in front of the door (the checks above), not around the room.

## The onemind CLI inside the shell

The `onemind` command is installed on the box. Sign it in once with
`onemind login --hub http://127.0.0.1:8080 --username <your user name>` (the gateway's local port on the box). It
saves the box as a context, so later commands need no `--hub`.

## Joined machines

The Terminal opens a shell on the box. A virtual machine's screen is under Machines (Open console). A joined Linux
machine is reachable with `ssh` from this shell over the mesh.
