# Map of the OS and daemon layer: how native OneMind apps are structured today

Research only, read-only pass, 2026-12-07. Serves the founder call "one combined architecture structure, a BASE for plugins, our ENHANCED version on top". Scope of this slice: `os/` layers and units, `internal/`, `cmd/onemindd`, how an app reaches the OS, the desktop layer, and how Debian packages are wrapped. Gateway, dashboard and Market are other slices; they appear here only where they touch the OS.

## 1. The answer first

**There is one structure in the design documents and about five in the code.** The design is clear and good: five layers per app, engines behind thin adapters, API plus CLI plus MCP for every app (`docs/design/ONEMIND-APPS.md:35-82`). The code follows it only for the gateway side (routers, CLI groups, built-in descriptors). Below the gateway, every OS-facing feature is built by hand in its own way.

Evidence:
- **One real shared pattern at the top.** Add a router, a CLI group, a descriptor and you are on every client. `docs/leap/core/PLUMBING.md:11-22` lists it, one registration line per kind. The surface registry (`core/onemind_core/surfaces/registry.py:1-30`) then joins built-in descriptors and Market receipts into one list for all clients.
- **Two descriptor formats for built-ins**, not one: `core/onemind_core/<id>/onemind.app.yaml` (14 apps, `builtins.py:42`) and `core/onemind_core/builtin_apps/<id>/manifest.yaml` (43 apps, `builtin_apps/__init__.py:13`), plus a third list of which ids count as system apps (`systemlist.py:29`, 12 ids). Market apps use a fourth, `sdk/schema/onemind.app.schema.json`.
- **No common engine adapter.** `deploy/engines.yaml` is a licence and swap register (30 entries, checked by `scripts/check-engines.py`), not code. Each engine is wrapped by its own Go or Python module. Go alone has 16 separate run-a-program types for "run a program" (list in section 4).
- **The OS-facing seam has 6 different doors** (section 3). The cleanest one, the host action socket, covers only 11 fixed action kinds (`internal/host/host.go:33-47`).
- **The founder-level "F5 app kit template" does not exist yet.** The design marks it "No (it extends #638)" (`ONEMIND-APPS.md:75`). `onemind app new` today scaffolds Market apps only (`cmd/onemind/cli/app_source.go:17`).

So the BASE is not yet a base. What exists is a good gateway-side recipe plus a set of private OS helpers. The base should be extracted from the best parts of both (section 6).

## 2. Building blocks that exist

| Name | What it does | File paths | Used by |
|---|---|---|---|
| Node agent `onemindd` | Heartbeat to NATS, local API on 127.0.0.1:7480, hosts optional services | `cmd/onemindd/main.go:139-196`, `internal/agent/` | Nodes, Fabric, Updates |
| Optional-service slot | One Go struct (`Name, Enabled, Run, Mount, Handler`); a crash is logged, agent lives on | `internal/service/service.go:23-37`, list at `cmd/onemindd/registry.go:31-34` | Backups (`backup.Service()`), leaf supervisor; only 2 users |
| Subcommand-as-process | `onemindd <name>` = own process, own unit, own privileges | `cmd/onemindd/registry.go:13-27` (10 modes + hidden shell helper) | Update, Host, Storage, Rescue, Mesh, Relay, Images, Data snapshot, Recover owner |
| Host action service | Root process on `/run/onemind/host.sock`; runs only approved action ids; journal on /data; peer-credential check | `internal/host/server.go:19-60`, `os/.../onemind-host.socket`, `onemind-host.service` | Gateway only (restart, shutdown, OS install, rollback, timezone, rename, keyboard, eject, update policy, service restart, factory reset) |
| Host read APIs | Same socket, read-only routes: network, firewall, time, keys, keyboard, services, journal, storage, SMB, SSH, Flatpak | `internal/host/server.go:188-345` | Settings, Network, Files sharing, Desktop apps |
| Services registry | One YAML entry per shipped unit: plain name, risk, restartable, depends_on; a test fails when a unit has no entry | `os/rootfs/layers/onemind/usr/lib/onemind/services.yaml:1-9`, `internal/svcregistry/registry.go:1-12`, schema `sdk/schema/onemind.services.schema.json` | Settings > Services, CLI `onemind services` |
| Restart guard | Never-restart prefixes enforced in Go and again in Python | `internal/svcregistry/actions.go:30-43`, `core/onemind_core/hostservices.py:33-36` | Services card |
| Storage service | Own Unix socket `/run/onemind/storage.sock`, plan then apply | `cmd/onemindd/storage.go`, `internal/storage/ops/`, `core/onemind_core/storage.py:69` | Storage, Files |
| Rescue console | Separate HTTPS process on :7443 with the owner terminal inside it | `cmd/onemindd/rescue.go:27-52`, `internal/rescue/` | Terminal, recovery, Updates |
| Setup helper | Socket-activated Python helper so the setup page holds no rights | `onemind-setup-helper.socket`, `onemind_setup_helper.py` | First-boot wizard |
| Sandboxed one-shot sockets | `Accept=yes` socket plus template unit, fixed verbs only | `onemind-media.socket`, `onemind-media-run`; `onemind-firewall-read.socket` | Photos (thumbnails, EXIF), Firewall view |
| Engine wrappers (Go) | Run one Debian or pinned binary through a `Runner` | `internal/backup/restic.go:98-125`, `internal/smb/manager.go:34-48`, `internal/flatpak/flatpak.go:77-127`, `internal/netset/netset.go:178-190`, `internal/mtr/exec.go:16` | Backups, File sharing, Desktop apps, Network, Connection check |
| Hardened transient units | Risky tools run via `systemd-run -p ProtectSystem=strict ...` instead of in the long-lived root process | `internal/flatpak/flatpak.go:105-135`, `internal/mtr/exec.go:16` | Desktop apps, mtr |
| Host grants broker | Owner-approved device, GPU, host-network, realtime grants for container apps (E2) | `core/onemind_core/hostgrants/broker.py:1-35`, `kinds.py:1-30` | Market apps, Home Assistant-type apps |
| Host extensions | Signed sysext/confext installer (E3), OneMind-only | `internal/hostext/hostext.go:1-20` | Not yet wired to an app |
| Built-in app descriptor | Name, icon, route, panels, `cli_group`, roles, MCP tools, NATS subjects, moments | `sdk/schema/onemind.builtin-app.schema.json`, `core/onemind_core/builtin_apps/*/manifest.yaml` | All native apps in the dashboard, phone, CLI |
| Gateway-side descriptor | Settings pages, backup units, request-only MCP actions, route prefix for the switch-off gate | `core/onemind_core/builtins.py:1-30`, `.../<id>/onemind.app.yaml` | Files, Backups, Settings, Photos, Updates, Notifications and 8 more |
| System-apps list | Signed list of ids that are system apps; 7 can never be switched off | `os/rootfs/layers/onemind/usr/lib/onemind/system-apps.json`, `systemlist.py:32` | Whole OS |
| Surface registry | Joins tools, cards, map layers, topics, Settings pages for every client; refuses what it cannot prove | `core/onemind_core/surfaces/registry.py:1-30`, `routers/surfaces.py` | Dashboard, phone, MCP |
| Engine register | SPDX, pin, adapter name, swap plan per engine | `deploy/engines.yaml`, `scripts/check-engines.py:1-30` | Licence and swap policy |
| Desktop session | greetd, labwc, waybar, mako, fuzzel, foot, Thunar, Chromium; one launcher script | `os/rootfs/layers/desktop-pc/usr/lib/onemind/onemind-desktop:36-63`, `etc/xdg/onemind-labwc/autostart`, `etc/xdg/waybar/onemind.conf` | Dashboard in kiosk, Files, Terminal, Browser |
| Screen-launch handshake | Root writes a request file, a user-session path unit starts the app | `internal/flatpak` Launch, `onemind-desktop-launch.path/.service`, `onemind-desktop:36-45` | Desktop apps on the box screen |
| Plugin toolchain | Pack, sign, validate, scaffold for Market and plugin apps | `internal/plugin/{artifact,scaffold,validate,verify}`, `core/onemind_core/plugins/` | Market apps, plugin tools |

Counts for scale: about 80 systemd units under `os/` (`onemind-*.service/.socket/.timer/.path`), 43 files in `usr/lib/onemind` (shell, Python, YAML), 136 router modules, 77 CLI groups in `cmd/onemind/cli/root.go`, about 50 dashboard screens.

## 3. How a native app reaches the OS today (six doors)

1. **Gateway to the host socket** (`/run/onemind/host.sock`, 16 references). Argv never leaves the gateway; the host knows 11 fixed kinds (`internal/host/host.go:47`, mirrored in `core/onemind_core/hostlink.py:48`). The owner approval comes first, the host decides nothing (`onemind-host.service` header). Read routes share the same socket. This is the model door.
2. **Gateway to a feature socket**: storage (`storage.sock`), media (`media.sock`), PIM (`radicale.sock`), firewall read (`firewall-read.sock`), Headscale (`headscale.sock`). Each has its own client class in Python (`StorageClient`, `_UnixConnection`, others) and its own protocol.
3. **Command run by the agent or host**: `exec.CommandContext` in about 30 Go files, each with its own `Runner` or a bare function (`internal/host/timezone.go:329`, `internal/ownerssh/ownerssh.go:88`).
4. **D-Bus through the CLI**, not a library: `busctl --system call` into NetworkManager with checkpoint and rollback (`internal/netset/netset.go:541-574`); `systemd-run` talks to PID 1 for reboot and transient units. Debian-native, but string-built and untyped.
5. **File or marker handshake**: kiosk switch file watched by `onemind-kiosk.path`, nats accounts watched by `onemind-nats-accounts.path`, ssh owner key by `onemind-ssh-owner-key.path`, screen launch request file. Simple and robust, but each has its own file format.
6. **Direct privilege inside a Python helper** run by systemd: setup helper, firstboot, screen, display, UPS, TURN, k3s state (`os/.../usr/lib/onemind/*.py`). Each has its own AppArmor profile or unit sandbox (`etc/apparmor.d/onemind-*`).

Privilege split worth keeping: gateway runs as user `onemind` with one capability (`onemind-gateway.service`), host runs as root with only `CAP_DAC_READ_SEARCH` and a syscall filter (`onemind-host.service`), and anything needing chown or namespaces is pushed into a transient unit (`internal/flatpak/flatpak.go:90-135`).

## 4. Patterns that repeat versus one-offs

**Repeats (the seed of the base):**
- **Plan, approve, apply, journal.** Gateway ledger action, owner approval, host journals before acting, a poller closes the action (`hostlink.py:1-30`). Used for restart, OS install, rename, timezone, eject, firewall allow, network change (`internal/host/firewall_allow.go`, `netset.go`).
- **Read-only twin of every write.** Each host feature has `GET` that only reads (network, firewall, time, keys, keyboard, services). Routes switch off when the field is nil (`server.go:188-278`).
- **Unit-level sandbox as default.** `ProtectSystem=strict`, empty capability sets, syscall filters, AppArmor in enforce mode on every OneMind unit.
- **Registry-as-signed-file.** services.yaml, system-apps.json, catalog: read-only image, root-owned, schema-checked, a bad file means "known nothing", never "known everything" (`svcregistry/registry.go:1-12`, `systemlist.py:1-25`).
- **Test-replaceable runner and root prefix.** `detect.Collector.Root` and each `Runner` let tests run on a Mac (`cmd/onemindd/README.md`).
- **One line per feature in a list** (`registry.go:13-34`, router `ORDER`, CLI `groups`).

**One-offs:**
- 16 distinct run-a-program types (named `Runner`, some as function types): `detect.go:31`, `mesh/tailscale.go:18`, `host/rename.go:35`, `say/say.go:124`, `datasnap.go:137`, `mtr.go:61`, `rescue.go:42`, `flatpak.go:77`, `storage.go:29`, `netmount/host.go:34`, `ops/runner.go:19`, `ownerssh.go:77`, `smb/manager.go:34`, `svcregistry/registry.go:203`, `backup/restic.go:98`, `netset.go:178`. Signatures differ (stdin yes or no, env yes or no, timeout 5 s, 20 s, 30 s, 20 min).
- Two ways to add a daemon part: `subcommands` (own process) and `optionalServices` (in agent). Only 2 services use the second way; Backups lives in both (`backup.go` plus `backup.Service()`).
- Mixed languages for helpers: Go in `onemindd`, Python in `usr/lib/onemind/*.py`, POSIX shell in `onemind-media-run`, `onemind-print-policy.py`.
- Terminal bypasses the gateway entirely (owner shell lives in the rescue console, `cmd/onemindd/rescue.go:27-52`), unlike every other app.

## 5. What an app author must touch today to add one feature end to end

Example: "Files: show the per-file copy count", or a new Debian-engine feature such as "a printer app". Every row is a hand edit; none is generated.

1. Engine: add the package to `os/rootfs/packages/debian-common.txt` (or a board file such as `os/boards/x86_64-efi/packages-debian.txt`), a unit under `os/rootfs/layers/onemind/usr/lib/systemd/system/`, an AppArmor profile under `etc/apparmor.d/`, a sysusers/tmpfiles entry, and the entry in `services.yaml` (a test fails if missing).
2. Daemon part: a Go package under `internal/<feature>` with its own `Runner`, then a line in `cmd/onemindd/registry.go`, and, if it needs root, a new route and a new field on `host.Server` (`server.go:50+`) plus a new `Kind` in `host.go:33-47`.
3. Gateway: a client class in `core/onemind_core/host<feature>.py`, a router, an action type in `hostlink.py:48`, a ledger and approval card, settings via `@config_section`, events, redaction rules.
4. Descriptor: `<id>/onemind.app.yaml` or `builtin_apps/<id>/manifest.yaml` (which one is unclear), the system-apps list, the surface declarations.
5. Clients: CLI file `cmd/onemind/cli/<group>.go` and a `root.go` line; `make -C sdk gen` and commit the OpenAPI spec; a dashboard screen under `dashboard/src/screens/<id>` and `apps/registry.ts`; mobile and desktop screens separately.
6. Registers by hand: `deploy/engines.yaml` (swap plan), docs page referenced by services.yaml, `changes/<branch>.md`.

Rough count: 15 to 25 files in 6 languages or formats (Go, Python, YAML, systemd, AppArmor, TypeScript) and 5 registration points. The founder-grade target in the design is one command, `onemind app new --builtin`, that makes all of it (`ONEMIND-APPS.md:75`).

## 6. Extension points that exist or are planned

| Point | State | Where |
|---|---|---|
| E1 Market app controller | Built, signed install by digest | `core/onemind_core/appstore/`, `plugins/` |
| E2 Capability broker (host grants) | Built for four kinds, owner-approved only | `hostgrants/kinds.py:1-30` |
| E3 sysext/confext host extensions | Code exists, OneMind-only, not offered to third parties (BD-15) | `internal/hostext/hostext.go:1-20`, `docs/leap/dev/PLUGIN-SDK.md:31` |
| E4, E8, E10 driver packs, profiles, boot overlays | Not built, OneMind-only | `PLUGIN-SDK.md:60` |
| E5 widget slot | Typed templates; sandboxed iframe specified | `PLUGIN-SDK.md:84`, `surfaces/registry.py` |
| E6 manifest `extensions` | Built for cards, tools, settings pages, map layers (emits only) | `surfaces/registry.py:17-24` |
| E7 bus subjects | Built; built-ins list `nats_subjects` | `builtin-app.schema.json` |
| E9 trust root | Two signatures (publisher plus OneMind) | `internal/plugin/artifact/sign.go` |
| `onemind app new --builtin` (F5) | Planned, not built | `ONEMIND-APPS.md:75` |
| Sync F1, screen schema F2 | Planned | `ONEMIND-APPS.md:62-76` |
| Phone Hands, One door SDK, Model manager | Planned lanes | memory and `docs/leap` |

Real gap: none of E1-E10 covers a third-party **host-side engine adapter** (a Debian package plus its unit, helper and approval card). Third parties can ship a container (E1) or a signed sysext (E3, OneMind-only), nothing in between.

## 7. The eight biggest inconsistencies between apps

1. **Two to four descriptor formats** for "an app": `onemind.app.yaml`, `builtin_apps/*/manifest.yaml`, `system-apps.json`, the Market manifest. The same app id (Files, Backups) appears in two of them with different fields (`builtins.py:42` vs `builtin_apps/backups/manifest.yaml`).
2. **Engine register is optional and incomplete.** `engines.yaml` lists restic, RAUC, k3s, NATS, Headscale, but not Samba, chrony, CUPS, avahi, unbound, Flatpak, labwc, foot or Thunar, all shipped (`packages/debian-common.txt:8,28,34,55,105`; `onemind-desktop:61-62`). There is no per-engine code contract either.
3. **Debian-native-first is applied unevenly.** Debian 13 ships restic 0.18.0 and RAUC, but the image uses a pinned upstream restic 0.19.1 binary at a custom path with a sha256 check (`os/rootfs/Containerfile:343-344`, `deploy/pins.env:67`) and RAUC built from source with Debian's package forbidden (`Containerfile:310-316`). Samba, chrony, Flatpak, CUPS, foot and labwc come from Debian. The PR-level "say why" is not recorded in one place.
4. **Different doors to the OS** (six, section 3). Same intent ("owner approved, then do it") has a journal on the host socket but only a marker file or a bare socket elsewhere.
5. **Gateway-to-host clients are copy-pasted.** `hostlink.py`, `hostservices.py`, `hostnet.py`, `hostfw.py`, `hostkeyboard.py`, `hostmtr.py`, `smbshares.py`, `sshaccess.py`, `storage.py` each carry their own timeouts, unavailable handling and validation. Even the docs disagree about where the gateway runs: "a systemd unit, not a k3s pod" (`hostlink.py:11`) versus "runs in a container" (`hostservices.py:5`).
6. **Terminal is not a gateway app.** It lives in the rescue console process on :7443 with its own TLS, its own audit chain and its own passkey check (`rescue.go:27-52`), so it does not get the same approvals, CLI group or surface path as Files or Backups. Only a descriptor stub exists (`builtin_apps/terminal/manifest.yaml`).
7. **Daemon placement is arbitrary.** Backups is both a subcommand and an optional service; Update has two modes plus a jobs listener; storage, host, rescue and images are subcommands; only 2 optional services exist. A new author cannot tell which slot to pick (`PLUMBING.md:158-172` gives the rule, but the split is not enforced).
8. **Language and runtime of helpers vary per app.** Go (`onemindd`), Python venv with `-I` (`onemind-desktop`, setup, kiosk, UPS, TURN), POSIX shell (media, print), and DAV in a container engine. Each picks its own sandbox (AppArmor profile, unit flags, `systemd-run` flags), so the hardening set is repeated, not shared (compare `onemind-host.service` with `flatpak.go:90-135`).

## 8. What this means for the base (for the designers)

- Keep the **host action contract** (plan, approve, journal, read-only twin) as the one OS door and widen it to "engine adapters", instead of adding a socket per feature.
- Collapse the **descriptor formats** to one that covers built-in, Market and plugin apps, with an `engine:` block pointing at `engines.yaml`.
- Make the **Runner** one shared type with timeout, stdin, env, output cap and a `systemd-run` hardened mode, so every engine wrapper looks the same.
- Generate **everything in section 5** from the descriptor (`app new --builtin`), including the services.yaml entry, AppArmor skeleton, CLI group and gateway client.
- Decide where third parties may put a **host-side engine** (a signed sysext plus a declared adapter), since E1 and E3 do not cover it. This touches BD-15 and Z-22, so it is a founder question, not decided here.

Debian package names for the engines named above exist in Debian 13 (checked with the package index tool): restic 0.18.0-1, chrony 4.6.1-3, samba 4.22.11, flatpak 1.16.6, thunar 4.20.2, foot 1.21.0, labwc 0.8.3. UNVERIFIED: whether Debian's restic 0.18.0 satisfies the features the backup chain needs (the image pins 0.19.1).
