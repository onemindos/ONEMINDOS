<!-- SPDX-License-Identifier: Apache-2.0 -->
# Map: the gateway, the contracts and how a native app plugs in today

**Slice:** `core/` (routers, actions and approvals, scopes, events, audit), `sdk/` (OpenAPI, clients, schemas), surface parity, MCP.
**Date:** 2026-12-07 · **Serves:** the founder call "ONE combined architecture structure; a BASE for plugins; our ENHANCED version on top" · **Read-only research, no code changed.**
**Terms:** *gateway* = the Python FastAPI service in `core/` that every client talks to. *Action* = a request to change something that waits for a person's approval. *Descriptor* = a small YAML file that says what an app plugs into. *Surface* = a way in (REST, dashboard, CLI, MCP, phone).

## 1. The answer first

**There is one spine and many hand-built bodies on it.** Everything shares one door (the gateway), one change-approval gate (actions), one audit log, one event hub and one OpenAPI document. But there is no single "app" type in the code. Each native app is assembled from five or six separate declarations, and about a third of the apps skip some of them.

Evidence:
- **One spine, strong.** Every route is one file in `core/onemind_core/routers/` with `register(app, gw)` and `ORDER`, found automatically (`routers/__init__.py:1-10`, `app.py:35-37`); about 135 modules, 665 operations, 846 schemas in `sdk/openapi/onemind-v1.json`. Every change that needs approval goes through `ActionService` (`actions.py:614`), registered 86 times in 54 files via `register_type` (`actions.py:711`).
- **Declared three different ways.** (a) `builtin_apps/<id>/manifest.yaml`, 43 of them (icon, route, panels, CLI group; schema `sdk/schema/onemind.builtin-app.schema.json`). (b) `<feature>/onemind.app.yaml`, only 14 (routes, tools, cards, search, backup units; schema `sdk/schema/onemind.builtin.schema.json`), read only for the 12 ids in the signed list `os/rootfs/layers/onemind/usr/lib/onemind/system-apps.json` (`builtins.py:5-7`). (c) a Market app manifest `onemind.app/v1` (`sdk/schema/onemind.app.schema.json`). Map, TAK, Legacy, Terminal, Calls, Messages have (a) only or an inert (b).
- **Two runtimes.** Built-in apps run inside the gateway process as Python modules. Market and plugin apps run as k3s containers and reach the gateway only through signed tool calls (`routers/plugin_tools.py:68`, `plugins/dispatch.py`). Today the plugin path has the better contract (declared tools, exact grants, signed artifact) and the built-in path has the better data access (direct database and file access).
- **The team already knows.** `routers/app_registry.py:3-6` says Market, Git, Compose, Helm and Flathub apps "each lived in their own list" so every client "had to know every list", and joins five kinds into `GET /v1/app-registry`. `docs/apps/README.md` §2 is a 14-row "app contract", but it is a human checklist with Reminders as the template, not a type a compiler or a test enforces (only descriptors are tested: `core/tests/test_builtin_conformance.py`).

**For the founder's goal:** the base should be the existing spine (gate, scopes, audit, events, OpenAPI, descriptor) made into ONE declaration file per app that generates the rest. Section 6 lists what exists to build on.

## 2. Building blocks that exist

| Block | What it does | Files | Used by |
|---|---|---|---|
| Router registry | One module per feature, auto-discovered, ordered | `routers/__init__.py`, `app.py:35`, `docs/leap/core/PLUMBING.md` §2 | all ~135 route modules |
| `Gateway` object (`gw`) | Hands a feature settings, clock, bus, audit, events, actions, db, principal dependency, start/stop hooks | `context.py:73` | every router |
| Principal and token | Who is calling: kind (person, agent, app, plugin, policy), role, optional scopes | `auth.py`, `identity/` | every route (`Depends(gw.principal)`, 166 uses) |
| Scopes and route table | `register_route_scope(method, regex, scopes)` maps a path to the scope it needs; role defaults and bundles | `identity/scopes.py:26,89`, `scope_rules.py` | 306 registrations in 114 files |
| Actions gate | Request, risk class, approve/deny, idempotency, claim/release, plan hash, physical and data-access flags, expiry | `actions.py` (`FeatureAction` at 527), `ledger.py`, `approvalcard.py` | Backups, Map packs, TAK, Mail, Vault, Machines, OS updates, Market, Agents, 40+ more |
| Permission decision | One ordered `decide()`: stop buttons, Locked, denies, scope, risk, floor, then mode and rules (Always ask, Remember, Auto, Headless, Bypass) | `permissions/decide.py:85`, `permissions/` | every filed action |
| Audit log | Hash-chained, keyed, signed checkpoints, rotated; `audit.append(event, principal, action_id, data)` | `audit.py:493` | 346 call sites |
| Event hub | `publish_event(domain, name, payload)`: audit line, NATS `onemind.event.<domain>.<name>`, in-process subscribers | `events.py`, `bus.py` | Files, Legacy, Calls, Map, 109 call sites |
| NATS subject tree | One registry of subjects, who may publish, envelope schemas | `sdk/schema/onemind.subjects.json`, `subjects.py`, `sdk/tools/subject-lint` | gateway, node daemon, plugins (`spec.streams`) |
| Notification catalogue | Which events become alerts and inbox items | `notify/catalogue.py`, `notify/topics.py` | any event type listed there |
| Built-in descriptor + gate | Routes owned, calls, cards, map layers, search, share, settings pages, backup units, MCP actions; one switch-off gate (409 `app_disabled`); NEVER_DISABLE floor | `builtins.py:183`, `systemlist.py:32`, `*/onemind.app.yaml` | 12 signed apps (Files, Approvals, Settings, Market, Updates, Backups, Notifications, Photos, Tips, Work, Dashboards, Search) |
| App registry (UI) | Icon, colour, route, panels, CLI group, roles, state `records/existing/unavailable` | `builtin_apps/__init__.py`, `routers/builtin_apps.py` | 43 apps (35 `existing`, 8 `records`) |
| Generic record store | Private JSON revisions per person, history, proposals as approved changes | `builtin_apps/records.py`, `routers/builtin_apps.py:283` (`builtin_record.change`) | Notes, Calendar, Contacts, Boards, Clock, Mail, Wellness, Legacy conversations |
| Surface registry | Joins core tools with switched-on descriptors; refuses undeclared tools, topics, cards | `surfaces/registry.py`, `routers/surfaces.py:176` | dashboard, phone, MCP |
| Database per feature | `FeatureSchema` + `SqlRepository`, per-feature upgrade steps | `store.py`, PLUMBING §3 | most features |
| Settings sections | `@config_section("<feature>")` env settings checked at start | `sections.py`, PLUMBING §4 | most features |
| MCP server | Read tools generated from `ToolSurface`; one `request_<type>` tool per action type a descriptor marks `mcp: true`; scopes per tool | `surfaces/core.py:80,180`, `mcp/` | 10 core + 32 area read tools |
| Surface parity | Test: every operation has a dashboard caller, every write a CLI command, phone scope a mobile caller; every route has a tool or a written reason | `sdk/tools/surface-parity`, `surfaces/parity.py:116,736` | all operations |
| SDKs | TS client (899 lines), Go client (~2.7k lines with tests), Python SDK; types generated, spec committed, generated code not committed | `sdk/ts/src/client.ts`, `sdk/go/`, `sdk/python/`, `sdk/Makefile` | dashboard, mobile, 45 CLI files |
| Plugin pipeline | Manifest with `extensions`, `plugin` principal, `permissions`, `jobs`, `streams`, `mapLayers`, settings; signed OCI; owner keys; revocations | `sdk/schema/onemind.app.schema.json`, `plugins/`, `sdk/contracts/plugin-*.md`, `docs/leap/dev/PLUGIN-SDK.md` | Market apps |
| Debian engines under apps | nats-server, restic, polkitd, dbus, flatpak, auditd are in trixie (checked with the package query tool); only `dbus` and `flatpak` are in our image directly | package index | see §7 |

## 3. Patterns that repeat versus one-offs

**Repeats (the base is already visible):**
1. Router file + `register` + `ORDER` (all). Rules in PLUMBING §2.
2. Errors as `ApiError(status, code, msg)` and `error_responses(...)` (`errors.py`), so OpenAPI stays truthful.
3. A write by a person, an agent or the CLI becomes an action: `request_feature(...)` (`actions.py:2049`, `routers/tak.py:179`, `legacy/aikey.py:155`), then `register_type(type, FeatureAction(risk, run, requesters, ...))` (`tak/bridge.py:556`, `backups/service.py:171`).
4. Risk classes `read | write | sensitive | destructive | actuate`, plus `physical` and `data_access` flags fixed at registration (`actions.py:711-727`).
5. Audit line per decision, event per fact, idempotency key per request.
6. Switch-off and backup units from the descriptor (`files/onemind.app.yaml:11-33`).
7. Read-by-agent tools generated from one list, never hand-written per app (`surfaces/core.py:1-12`).
8. Ratchet tests: parity exemptions only shrink (`sdk/tools/surface-parity/exemptions.txt`), MCP route parity lists (`surfaces/parity.py:1-12`).

**One-offs (each app invents its own):**
- Files has its own approval queue: `files_requests` table and `POST /v1/files/requests/{id}/approve` (`files/store.py:8`, `routers/files.py:515`), outside `/v1/actions/{id}/approve` (`routers/actions.py:257`).
- Legacy gates itself with `gw.actions._deny(...)`, a private method, 17 uses (`routers/legacy.py:170,260`).
- TAK defines a local `owner()` helper that writes its own `authz.denied` audit line (`routers/tak.py:174-177`); about 20 routers define their own `owner` helper (`routers/box.py:83`, `routers/backups.py:338`, `routers/ai.py:155`, `routers/appstore.py:469`).
- Map data and TAK markers are `HUMAN_ONLY` or `AWAITING_TOOL`; the TAK manifest lists only the generic `[list_apps, get_app]` (`builtin_apps/tak/manifest.yaml:12`).
- Recovery, Fabric and Domains each keep a request table or approve route (`recovery/requests.py:85`, `fabric.py:297`, `routers/domains.py:119`, `routers/agents.py:402`).
- Persistence: SQL rows (Files), JSON files with revisions (`builtin_apps/records.py`), directories (Files bytes), the planned Sync engine for Reminders (spike #1299, not merged).

## 4. What an app author touches today to add one feature end to end

For one new "thing a person can change", for example "Map: remove a pack":
1. **Logic** in `core/onemind_core/<app>/` (service class; tables with `FeatureSchema` if it keeps state).
2. **Router** `routers/<app>.py` with `register`, `ORDER`, `operation_id`, `tags`, response models, `error_responses` (add the path to `API_EXACT` in `routers/static.py` if it is a new top-level path).
3. **Scope** line `register_route_scope(...)` in the same router (fail closed otherwise: broad scope required).
4. **Action type** `gw.actions.register_type("map.pack.remove", FeatureAction(...))` with `params_model`, `check`, `run`, `risk_for`, `limits_for` for physical types; the route calls `request_feature`.
5. **Audit and events** by hand: `audit.append("map.pack.removed", ...)` and `gw.events.publish_event("map", ...)`; no catalogue forces a name. If it should alert, add the event to `notify/catalogue.py`.
6. **Descriptor** `onemind.app.yaml` (only if the app is on the signed list) with `routes.owns`, `calls`, `backup.units`, `actions` with `mcp: true`; and a `builtin_apps/<id>/manifest.yaml` for the launcher.
7. **MCP:** add a `ToolSurface` to `surfaces/core.py` for reads, or `mcp: true` in the descriptor for the request tool; otherwise add the route to `HUMAN_ONLY` or `AWAITING_TOOL` with a reason (`surfaces/parity.py`).
8. **SDK:** `make -C sdk gen` and commit `sdk/openapi/onemind-v1.json`; hand-write the TS method (`sdk/ts/src/client.ts`) and Go method (`sdk/go/`).
9. **CLI:** a Cobra group in `cmd/onemind/cli/<group>.go` and one line in `groups` in `root.go` (115 files use raw `net/http`, 45 use the Go SDK).
10. **Dashboard:** screen in `dashboard/src/apps/<id>/`, entry in `dashboard/src/apps/registry.ts`; **phone:** `mobile/src/` if in the phone scope.
11. **Parity:** the test fails unless step 9 and 10 exist or `exemptions.txt` names a group and an owner issue.
12. **Docs and housekeeping:** `changes/<branch>.md` fragment, DCO sign-off, sovereignty answers, D-036 export and import test, `docs/apps/<id>/SPEC.md`.

That is 12 touch points in 6 languages or formats (Python, YAML, JSON, TypeScript, Go, Markdown). Steps 1 to 5 are well-trodden; 6 to 10 are where apps drift.

## 5. Extension points that exist or are planned

| Point | State | Where |
|---|---|---|
| Add a route module | Exists, automatic | `routers/__init__.py` |
| Add an action type | Exists, in-process only (a Market app cannot register one; it uses `plugin.invoke`) | `actions.py:711`, `surfaces/registry.py:20-24` |
| Plugin tool (E6), effect read/write/destructive, request-only for writes | Exists | `POST /v1/plugins/{id}/tools/{tool}`, `plugins/tools.py` |
| Tiles, typed widgets, sandboxed iframe, settings panel, notification buttons (E5) | Partly built (cards, settings, map layers served); iframe sandbox unclear (UNVERIFIED: PLUGIN-SDK §3 table is stale, dated before the plugin PRs) | `sdk/schema/onemind.app.schema.json`, `docs/leap/dev/PLUGIN-SDK.md` §6 |
| Events and streams (E7), subjects under `onemind.plugin.<id>.` | Exists as `spec.streams`; direct per-plugin NATS user planned | `sdk/schema/onemind.subjects.json` |
| App principal, exact grants, jobs, secrets, settings | Exists | `plugins/principal.py`, `credentials.py`, `settings.py` |
| Trust root (E9): signed artifact, owner keys, revocation | Exists (PRs folded 2026-11-21, production keys not made) | `sdk/contracts/plugin-*.md` |
| Capability broker for hardware (E2), adapters (E3, E4) | Planned, phase 3 | PLUGIN-SDK §2 |
| One descriptor for built-ins and plugins | Not built; today two schemas with shared block names (`test_no_descriptor_block_reuses_an_app_spec_name_with_another_shape`, `test_builtin_conformance.py:318`) | `builtins.py`, `sdk/schema/` |
| Community apps storing through the gateway, Sync | Decided (D-033, D-039), spike not merged | `docs/apps/README.md`, #1299 |

## 6. The 8 biggest inconsistencies between apps

1. **Three declaration files, two schemas, one dead pair.** `builtin_apps/*/manifest.yaml` (43), `*/onemind.app.yaml` (14, honoured for 12), Market `onemind.app/v1`. `messages/` and `reminders/` have descriptors whose ids are not on the signed list, so the loader ignores them (`builtins.py:5-7`, `test_builtin_conformance.py:175`). TAK, Map, Legacy and Terminal cannot declare cards, backup units, search or share targets at all.
2. **Two approval queues.** Most writes use `/v1/actions`; Files runs its own `files_requests` with its own approve route and owner rules; Recovery, Fabric, Domains and the Agent lobby have more. A client must learn each (`routers/files.py:515` vs `routers/actions.py:257`).
3. **Three permission vocabularies.** Route scopes by regex (`identity/scopes.py:89`), role checks inside handlers (`is_owner` 139 mentions in `routers/`, about 20 private `owner` helpers), and per-item policy (`ai_policy.py`, data grants, family controls). Legacy calls a private `_deny` (17 uses). A new app picks one by copying a neighbour.
4. **Audit and event names are free text.** 346 `audit.append` and 109 `publish_event` sites; no catalogue of names (the notify catalogue only reads a subset; Legacy's context reads a hard-coded list, `legacy/context.py:14`). A rename silently breaks alerts and AI context.
5. **MCP covers about 42 reads and a handful of requests; the rest has a written excuse.** Roughly 560 operations are `HUMAN_ONLY` and about 90 `AWAITING_TOOL` (`surfaces/parity.py:116,736`). TAK, Map writes, Calls, Terminal have no app-specific tool; D-035 says every app is MCP native, so the rule is ahead of the code.
6. **Hand-written client layer is the real SDK.** Generated output is types only; methods are hand-written in TS (899 lines) and Go; 115 CLI files bypass the Go SDK; 188 success responses declare no JSON schema (many are file or stream bodies). Parity has to scan source text to find callers (`sdk/tools/surface-parity/__main__.py:1-45`).
7. **Surface parity is a ratchet with a long tail.** `exemptions.txt` still lists 91 dashboard, 57 CLI and 13 phone exemptions, in about 30 groups, each with a reason. New apps copy the pattern "exempt now, build later".
8. **Four ways to find "what apps exist".** `GET /v1/builtin-apps`, `GET /v1/app-registry`, `GET /v1/surfaces`, `GET /v1/apps` (Market). The registry's own header calls this a problem; the dashboard still has `dashboard/src/apps/registry.ts` besides.

Also noted: persistence is three styles (SQL feature tables, JSON revision files, directories) with Sync as a fourth, unmerged; settings come as env sections (`@config_section`), descriptor `settingsPages` or plugin `settings` schema.

## 7. Debian-native notes for the designers

- The gateway already uses `python3-fastapi`, `python3-pydantic`, `python3-sqlalchemy`, `python3-jsonschema` names that exist in trixie (versions 0.115, 2.10, 2.0, 4.19); whether the image ships them from apt or from the `uv` lock is UNVERIFIED here.
- App identity and metadata: **AppStream** (`appstream`, `appstream-compose`, `libappstream-dev` 1.0.5 in trixie) is Debian's native format for describing an app (name, icon, categories, screenshots, release notes, provides). The new base could emit AppStream metainfo from the one descriptor for free launcher, store and Flatpak interop, instead of inventing icon and category fields. Not in our image today.
- Privileged effects: `polkitd` 126 (policy for administrative actions) and `dbus` 1.16 are the Debian-native way to say "this program may restart that service". Our host actions use our own gate (`hostlink.py`, `docs/leap/core/HOST-ACTIONS.md`); say why in the PR if it stays custom (Debian-native-first rule).
- Desktop apps: `flatpak` 1.16 and `xdg-desktop-portal` 1.20 already give per-app permission prompts for camera, files, location; our `desktopapps.py` uses Flatpak. A shared app base should map our permission names onto portal permissions rather than parallel them.
- Event bus: `nats-server` 2.10 is in trixie (not in the image directly; we ship our own build UNVERIFIED). Audit: `auditd` 4.0 is the Debian audit daemon; our hash-chained log has no Debian equivalent, so custom is justified.
- Backups: `restic` 0.18 (trixie) is the engine; the descriptor `backup.units` is the declaration.

## 8. Conflicts and stale items to flag (not decided here)

- `docs/leap/dev/PLUGIN-SDK.md` §3 "What exists today" says "Plugin anything: nothing built"; the code has `plugins/`, `routers/plugin_*.py` and the schema blocks. The table is stale.
- `CLAUDE.md` says "plugin sockets E1-E10": those are the ten extension points in PLUGIN-SDK §2, not network sockets; `docs/leap/PLAN-90-DAYS-2026-11-12.md` uses E1-E11 for epics. Name clash for readers.
- D-035 and `docs/apps/README.md` §2 require API, CLI and MCP for every app in the same PR; parity tests enforce only dashboard and CLI, and MCP is allowed to lag via `AWAITING_TOOL`.
- `builtins.py` (module docstring) still calls `GET /v1/builtins` "provisional"; `core/tests/test_builtin_conformance.py:430` says that route is gone and `/v1/surfaces` serves its lists.
