<!-- SPDX-License-Identifier: Apache-2.0 -->
# The box Terminal: where the shell lives and why

**What it is.** Apps > Terminal in the dashboard opens a command line on the box. It is worklist item #35. The shell
itself lives in the **rescue console** (`onemindd rescue`, port 7443), not in the gateway; the dashboard screen
(`dashboard/src/pages/Terminal.tsx`) opens the console's terminal page in a new tab.

## Why not in the gateway
The gateway is the box's front door for people, apps and AI agents alike: everything in its API (the OpenAPI document,
the SDKs, the MCP tools) is something an agent could one day be pointed at. A shell can do anything on the box, so the
founder's decision D-014 and its build SEC-TERM-01 keep it out of that door entirely: it exists only in the rescue
console's own process, and a test (`internal/rescue/terminal_test.go`, `TestNoTerminalInTheGatewaySurface`) fails if
the gateway's API or code ever mentions one. The one exception is a name: an owner signed in at the box's own screen can press a button there that opens the box's own terminal program on that same screen (`POST /v1/instance/screen/open`), and no keystroke or output passes the gateway. The rescue console also keeps working when Kubernetes or the gateway
is broken, which is exactly when a shell is most useful.

## What stands between a browser and the shell
Threat model: `docs/security/rescue-terminal.md`. In short:

1. **LAN only and the box owner token.** The console refuses the internet and the mesh, and every page needs the owner
   token (the browser asks for it: any user name, the token as the password). An agent's token gets 403.
2. **The switch.** Off by default. The owner turns it on at the box: `sudo onemindd rescue terminal enable`.
3. **A fresh proof that it is you, once per session.** Your passkey, checked by the gateway over loopback. While your
   account has no passkey, authenticator or phone approval key yet, your **account password** does it instead
   (founder decision D-046, "password bootstrap"); the moment you add one of those, the console asks for it and the
   password no longer opens a shell. At the box itself, the printed emergency kit also works.
4. **An audit line first.** No record, no shell. Start and end are recorded (who, how long, how many bytes), never
   what you type.
5. **Timeouts.** 10 quiet minutes, one hour at most, one session at a time.

## The shell you get
A root shell with **no capabilities** and a read-only system: good for looking (logs, `rauc status`, `systemctl`),
not for changing files outside `/var/lib/onemind` and `/tmp`. For everyday administration SSH as `admin` stays the
full shell. The page is line mode (type a line, Send, Ctrl-C), not a full-screen terminal.

## The onemind CLI
`onemind` is installed on the box. Sign it in once with
`onemind login --hub http://127.0.0.1:8080 --username <your user name>` (the gateway's local port on the box).
