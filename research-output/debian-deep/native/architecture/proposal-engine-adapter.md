# Proposal: one app structure built on engine adapters (Debian-native first)

**Status:** research proposal, 2026-12-07. Not a decision. It answers the founder's call of 2026-12-07: "ONE combined architecture structure ... a BASE for [plugins] and ... our ENHANCED version."
**Ties to:** D-003, D-007, D-017, D-026, D-027, D-028, D-029, D-032, D-035, D-036, D-039 (`docs/DECISIONS.md`); F5 app template (`docs/design/ONEMIND-APPS.md:75`); plugin sockets E1-E10 (`docs/leap/dev/PLUGIN-SDK.md`); the "Debian native first" rule (2026-12-06).
**Sources:** the four maps in this folder (`map-gateway-and-contracts.md`, `map-frontends.md`, `map-plugins-and-market.md`, `map-os-and-daemons.md`) and the files cited below. Debian 13 (trixie) versions come from the package index tool; anything not checked is marked UNVERIFIED.

**Answer first:** every OneMind app, ours or a plugin, becomes **one manifest plus one or more engine adapters**. An *engine* is the program that does the real work, and it is a Debian package wherever Debian has one (Samba, restic, chrony, gpsd, direwolf). An *adapter* is a small piece of OneMind code with the same six verbs for every engine: **install, health, config, actions, events, status** (plus **export** for D-036). The gateway turns those verbs into API routes, approval types, audit names, events, CLI commands and MCP tools *automatically*. The **base** is the manifest, the adapters and plain screens generated from them. The **enhanced** version is OneMind's richer hand-built screens and AI, layered on top by app id, in the same repo. Swapping an engine means writing one new adapter; no screen, CLI or stored data changes.

---

## 1. The architecture in one paragraph and one picture

Each app is a thin OneMind layer over an engine. Only the adapter knows the engine's commands, files and quirks. Everything above the adapter speaks one contract, `onemind.adapter/v1`. Host engines (Debian packages in the read-only image) get adapters that run inside `onemindd`, the Go node agent. Every change they make goes through the existing host socket, which journals before it acts (`internal/host/server.go`, `core/onemind_core/hostlink.py:1-30`). Container engines (Market and plugin apps on k3s) get the same adapter contract as a small sidecar. The gateway reads the adapter's declaration and registers everything with the spine that already exists: routes, the approval gate (`ActionService`, `actions.py:527,614,711`), the hash-chained audit log (`audit.py:493`), the event hub and the subject registry. From that it generates the OpenAPI operations, so the SDK, the CLI group, the MCP tools and the base screens all fall out of one declaration. Today that takes 12 hand edits in 6 formats (map-gateway §12).

```text
 Clients ─ dashboard (web/Tauri hub) · desktop tray · phone (Expo) · onemind CLI · MCP (AI)
   │   BASE screens: generated from the manifest (status card, settings form, actions list,
   │   events log, records list).  ENHANCED screens: hand-built overrides keyed by app id.
   ▼
 @onemind/sdk (generated from OpenAPI) ── one client for every app, ours or a plugin
   ▼
 Gateway (core/) ── /v1/apps/{id}/...  + the app's own typed routes
   │  app registry (one list)  ·  ActionService: engine.<app>.<action> = an approval type
   │  audit names + NATS subjects derived from the manifest  ·  scopes derived from roles
   ▼
 Adapter contract  onemind.adapter/v1:  install · health · config · actions · events · status · export
   │                                   │                                   │
   ▼ host adapter (Go, in onemindd)    ▼ container adapter (sidecar pod)   ▼ library adapter (in-gateway)
   │  writes via /run/onemind/host.sock│  writes via plugin tools + grants │  e.g. OneMind's own stores
   ▼                                   ▼                                   ▼
 Engine: Debian package + systemd unit │ Engine: OCI image on k3s          │ Engine: SQLite/Postgres tables
 (samba, restic, chrony, gpsd, ...)    │ (TAK Server, Uptime Kuma, ...)    │ (Notes, Reminders)
```

**Terms.** *Manifest*: the YAML file that says what an app is. *Adapter*: the code that drives one engine through the six verbs. *Host engine*: a program in the OS image, run by systemd. *Container engine*: a program in its own container on k3s, the small Kubernetes the box runs.

## 2. The unit of composition: what exactly an app or plugin is

**An app = one `onemind.app/v1` manifest + zero or more adapters + optional enhanced UI.** A built-in, a Market app, a custom app (D-026) and a plugin (D-039) all use this one shape. They differ only in their **profile** (`builtin`, `market`, `custom`, `plugin`) and their **trust tier**. The manifest extends the schema that already exists (`sdk/schema/onemind.app.schema.json`, with `spec.extensions` at `:329`). It replaces the three built-in formats: the 43 thin `builtin_apps/*/manifest.yaml`, the 14 `<id>/onemind.app.yaml` and the id list in `system-apps.json` (map-plugins §19). The signed list stays as the trust root. It lists *which* manifests are system apps; it does not carry their fields.

Manifest fields (new ones in **bold**; the rest exist already in one of today's formats):

| Field | What it says | Generates |
|---|---|---|
| `metadata.id`, `name`, `icon`, `color`, `profile` | One id across every layer: no more `onemap`/`map`, `oneradio`/`tak` (map-plugins §23) | registry row, launcher, dock, phone tab |
| **`spec.engines[]`** | Each engine: Debian package or OCI image, systemd unit, the adapter that drives it, licence, swap note | `deploy/engines.yaml` entry (checked, not hand-kept), service card |
| **`spec.actions[]`** | Named changes with a risk level, an input schema and a physical/digital flag | approval types `engine.<app>.<action>`, POST routes, request-only MCP tools, `onemind <app> <action>` |
| **`spec.events[]`** | Named events with a payload schema | NATS subject `onemind.app.<id>.<event>`, audit names, notify catalogue |
| **`spec.config`** | A JSON Schema for settings | settings page (base form), `onemind <app> config get/set`, backup of config |
| `spec.routes`, `search`, `share`, `backup.units`, `data` | As in today's full descriptor (`core/onemind_core/files/onemind.app.yaml`) | search provider, share target, backup units |
| **`spec.export`** | Formats and the round-trip test (D-036) | `onemind <app> export`, `GET /v1/apps/{id}/export` |
| `spec.roles`, `spec.grants` | Who can see it; what host access it needs (E2) | route scopes, pod security |
| `spec.ui.base` / **`spec.ui.enhanced`** | Which generated screens to show; the enhanced screen id that overrides them, if any | dashboard and phone routes |
| `spec.extensions` | What a plugin adds to *other* apps: map layers, cards, tools, automations (E5-E7) | slots on Map, Home, Commands |

**Example: Files**, which uses OneMind's own store plus Samba (D-017):

```yaml
apiVersion: onemind.app/v1
kind: App
metadata: {id: files, name: Files, icon: Folder, profile: builtin}
spec:
  engines:
    - id: files-store            # OneMind's own tables + the files root
      adapter: library:files
    - id: samba                  # Debian 13: samba 2:4.22.11
      source: {debian: samba}
      unit: smbd.service
      adapter: host:smb          # today internal/smb/manager.go
      licence: GPL-3.0-or-later  # runs unmodified as a Debian package (D-035 rule)
  config:
    schema: {properties: {sharing_enabled: {type: boolean}, workgroup: {type: string}}}
  actions:
    - {id: share.create,  risk: medium, input: {$ref: "#/defs/Share"}}
    - {id: share.remove,  risk: medium}
    - {id: trash.empty,   risk: high}
  events: [share.created, share.removed, quota.exceeded]
  search: {provider: files, types: [file, folder]}
  share:  {accepts: [file], verbs: [open, add]}
  backup: {units: [{kind: dir, name: ONEMIND_FILES_ROOT}, {kind: table, name: files_grants}]}
  export: {formats: [original-files], manifest: true}
  ui: {base: [status, settings, actions, events], enhanced: files-browser}
```

**Example: Radio** (the D-032 CoT bridge plus radio engines). It shows one app driving several engines:

```yaml
metadata: {id: radio, name: Radio, icon: Radio, profile: builtin}
spec:
  engines:
    - {id: cot-bridge, adapter: host:cot}                                # our own code, internal/cot
    - {id: gpsd,     source: {debian: gpsd},     unit: gpsd.service,     adapter: host:gpsd}   # gpsd 3.25
    - {id: direwolf, source: {debian: direwolf}, unit: direwolf.service, adapter: host:aprs}   # direwolf 1.7, APRS TNC
  actions: [{id: feed.connect, risk: medium}, {id: message.send, risk: medium, physical: false}]
  events: [contact.seen, message.received]
  extensions: {mapLayers: [{id: radio-contacts, source: {emits: contact.seen}}]}
  ui: {base: [status, settings, actions, events], enhanced: radio-console}
```

**The adapter contract** (one Go interface for host adapters, and the same JSON over a unix socket for sidecars):

| Verb | Returns or does | Rule |
|---|---|---|
| `install` | Plan only: which package, unit, image and grants are needed | Host engines are already in the image, so this just reports. Container engines go through E1 `app.install`. |
| `health` | `ok / degraded / down`, a plain reason, the last check time | Read-only; it feeds the service card (`services.yaml`) |
| `config` | Read the current values; write a *proposed* change | A write is an action, so it waits for approval |
| `actions` | Run one *approved* action id | The adapter refuses any id the gateway has not approved, the same rule the host socket already uses |
| `events` | A stream of declared events | Only the subjects declared in the manifest |
| `status` | Engine version, unit state, numbers to show | Read-only |
| `export` | Writes the D-036 folder plus `manifest.json` | It must round-trip in the app's tests |

All host adapters share one runner. It wraps every engine call in a transient `systemd-run` unit with strict flags, the pattern `internal/flatpak/flatpak.go:90-135` and `internal/mtr/exec.go:16` already use. That replaces the 16 separate run-a-program types (map-os §8, §10).

## 3. BASE versus ENHANCED

| | **Base** (open, everyone gets it, plugins build on it) | **Enhanced** (OneMind's own layer) |
|---|---|---|
| Contract | Manifest schema, adapter contract, generated API, SDK, CLI, MCP | The same; it adds nothing private |
| Screens | Generated: status card, settings form from `config` schema, actions list with the approval flow, events log, records list (the `BuiltinAppScreen` pattern, `dashboard/src/apps/BuiltinAppScreen.tsx:19-73`) | Hand-built screens under `spec.ui.enhanced`: Files browser, Map, Radio console, Legacy chat, in the Atlas design |
| AI | Read tools plus request-only tools for each action | Legacy skills that combine apps ("back up the photos I shared today"), better prompts, summaries |
| Engines | One adapter per app that works | Extra adapters (a second engine, hardware), tuned defaults |
| Phone | The generic phone renderer draws the base screens (#642) | Native screens where they are worth it (Map, Recorder, Scanner: `ONEMIND-APPS.md` §3) |

**How they stay one codebase.** The enhanced layer is not a fork. It is an *override registry* keyed by app id: the dashboard and phone look for an enhanced screen first and fall back to the base screens. Both live in this repo (D-035 "one repo"). If an enhanced screen breaks, deleting it leaves a working base app. That gives a test: CI renders every app **with enhanced screens switched off** and runs the base flows. This keeps the base honest, because OneMind's own apps prove it every day. Whether any enhanced part is ever a paid edition is D-001's open pro/open question; this proposal does not decide it (flag for Zeus). D-036 already forbids locking export behind anything.

## 4. The plugin model

**What a plugin can add** (each item maps to a manifest field, so a plugin has no special API):

| Adds | How | Socket |
|---|---|---|
| Screens | Base screens come free from its manifest. Custom UI is a sandboxed frame on its own origin (D-039), or typed widgets (`docs/design/PLUGIN-UI.md`) | E5 |
| API operations | Its sidecar's declared actions and reads, mounted under `/v1/apps/{id}/` and added to the OpenAPI the box serves | E1, E6 |
| AI tools | `actions` become request-only tools; reads become read tools (`routers/plugin_tools.py:68`) | E6 |
| Engine or device adapters | A container engine + adapter sidecar; host access only through E2 grants (phase 3) | E1, E2 |
| Map layers | `extensions.mapLayers` with `source.emits` | E6 |
| Automations | Triggers on declared events, targets on declared actions; policies stay owner-authored (D-027) | E6, E7 |

**Isolation and permissions.** A plugin's adapter never gets the host socket. It runs as a Pod Security `restricted` pod (`PLUGIN-SDK.md` non-goals), talks to the gateway only through signed tool calls, and every declared action becomes an approval type, so it lands in the same queue as ours. New plugins start on "Always ask" (D-028). Physical actions keep a person or a certified safety control (D-027); `effect: actuate` stays lab-only until LT-VM-18. The gateway decides and NATS enforces (D-029): a plugin can publish only its own `onemind.app.<id>.*` subjects.

**Signing and trust tiers** (reusing E9 and the existing app gate's 20 verified, 9 community and 50 blocked apps; map-plugins §16):

| Tier | Who | May use |
|---|---|---|
| System | OneMind, on the signed list | Host adapters, host socket kinds, sysext tool packs |
| Verified | Signed by the publisher and countersigned by OneMind | Container adapters, E2 grants once phase 3 lands |
| Community | Signed by the publisher only | Container adapters, `restricted` pods only, no host grants |
| Custom / local | The owner's own (D-026) | Like Community. Needs a scan pass newer than 7 days. **Gap:** no signing policy yet (`appstore/custom.py:18`) |

**Which package format for what, and surviving OS updates:**

| Format | Use it for | Why, and the update story |
|---|---|---|
| Debian package in the image | OneMind's own host engines | Debian-native first. A RAUC A/B update moves the engine and its adapter together, so they never get out of step |
| Container on k3s | **Every third-party engine and adapter**, plus heavy OneMind optional apps (TAK Server, TAKX: D-032) | Survives OS updates because it does not depend on the image. The adapter contract is versioned, and the gateway serves `adapter/v1` and the version after it side by side for one release |
| systemd-sysext tool pack | OneMind-only extra host tools (BD-15 keeps it OneMind-only) | Signed DDI already parsed in `internal/hostext/ddi.go`. A sysext declares the OS release it fits, so each pack is rebuilt per OS release (the exact matching rule is UNVERIFIED for our image: check the systemd-sysext docs). The `systemd-sysext` tool ships with systemd 257 in trixie (which binary package holds it is UNVERIFIED) |
| Flatpak | Desktop GUI programs on the labwc desktop only, never box services | Debian 13 has flatpak 1.16.6, and the image already drives it through `internal/flatpak` |

**Offline install.** A plugin ships as a bundle: the OCI image archive, the manifest, the signatures and the scan result. `onemind app install --from <file>` installs it from a USB stick or the Files app, and the box checks the digest and signatures without any network. The flag spelling is UNVERIFIED; E1 today installs from an OCI reference (`PLUGIN-SDK.md` §2). Revocation lists ride along in the same bundle and in OS updates.

## 5. Reusing what exists, and what must change

| Existing piece | Kept as | Change needed |
|---|---|---|
| Router discovery `register(app, gw)` + `ORDER` (`routers/__init__.py:1-10`) | The home of each app's rich typed routes | Add one generic `routers/apps_engine.py` that mounts the six verbs for every manifest |
| `ActionService` / `FeatureAction` | The single approval gate | Derive types from `spec.actions`. Move Files' own `files_requests` queue (`routers/files.py:515`) and Legacy's 17 private `_deny` calls (`routers/legacy.py:170`) onto it |
| Host socket, 11 kinds (`internal/host/host.go:33-47`) | The only write door to the OS | Add one generic kind, `engine-action {engine, action, args}`, dispatched to registered host adapters, with the same journal-first rule. The 11 old kinds stay |
| `services.yaml` (`os/rootfs/layers/onemind/usr/lib/onemind/services.yaml`) | The unit card | Check it against `spec.engines[].unit` in a test |
| `deploy/engines.yaml` | The licence and swap register | Generate or check it from manifests. Add the engines missing today: Samba, chrony, CUPS, avahi, unbound, Flatpak, labwc, foot, Thunar (map-os §9) |
| Market manifest + `spec.extensions` | The one manifest | Add `engines`, `actions`, `events`, `config`, `export`, `ui`; give the built-in profile the same schema |
| `GET /v1/app-registry` (`routers/app_registry.py:1-54`) | The one list | Retire `/v1/builtin-apps` and `/v1/surfaces` as client inputs (map-gateway §13) |
| SDK and surface parity (`sdk/tools/surface-parity`) | Generated client plus ratchet | The generated verbs give each app its CLI and MCP surfaces, so the 91/57/13 exemptions shrink by construction |
| E1-E10 | Unchanged numbering | E1 installs container adapters; E2 grants host access to Verified ones; E3 is the sysext tool pack; E5 renders base screens plus frames; E6 holds actions and tools; E7 holds events; E9 handles signing; E4, E8 and E10 stay OneMind-only |
| `onemind app new` (Market only today) | F5 template | Add `--builtin` and `--engine debian:<pkg>`, which writes the manifest, an adapter stub, tests and the export round-trip |

## 6. Migration without a rewrite

The rule: **wrap, don't rewrite.** Each existing `internal/<feature>` package becomes the adapter's body. Its code stays; only a thin six-verb face is added, and the manifest replaces the thin entry.

1. **Contract and schema** (one PR each): `onemind.adapter/v1` Go interface plus the shared `systemd-run` runner; manifest schema fields; the generic gateway router; the generic `engine-action` host kind. Test it on **chrony** (Debian 13: chrony 4.6.1). It is tiny, low-risk, and needs only health and status, plus one action (time source).
2. **Proof app: Backups (restic).** It is the best test of the idea because it is the messiest today. It sits in both `onemindd` slots (map-os §4) and is already in `engines.yaml` (`:314`). It also carries a live engine question: Debian has restic 0.18.0, while the image pins upstream 0.19.1 (`Containerfile:343-344`). With an adapter, trying Debian's restic means changing one line in the manifest and running the adapter's conformance tests. If Backups converts cleanly (base screens appear, the CLI and MCP are generated, the D-036 round-trip passes, and the enhanced Backups page still works), the shape is proven. Reminders stays the record-app proof under D-035 (#1299). The two proofs cover the two kinds of app: with an engine and without one.
3. **Host-engine apps:** Files + Samba (D-017), Devices, Network (NetworkManager over D-Bus, `netset.go:541-574`), then Printing (CUPS) and Discovery (avahi).
4. **Multi-engine apps:** Radio (CoT bridge + gpsd + direwolf), Calls (coturn 4.6.1 for TURN), Map (tiles: whether Debian has a vector tile server is UNVERIFIED; the existing gateway serving stays the engine until checked).
5. **Apps without a gateway home:** Terminal. Today it is the rescue console's own shell (`rescue.go:27-52`). It becomes a manifest whose adapter is `openssh-server` (Debian 13: 1:10.0p1) or the rescue console. Its approvals go through the one queue. Rescue keeps its separate sign-in (D-008).
6. **Container apps:** Market apps gain a manifest `engines` entry pointing at their image. They need no adapter sidecar until they want actions or events; their `spec.web` page keeps working.

Each step is one app per PR, under about 600 lines, with tests (`AGENT-QUEUE.md` §4). The old thin `manifest.yaml` is deleted in the same PR that adds the full manifest.

## 7. Risks, and what this proposal is worst at

- **Worst at the screens and the phone.** This proposal makes the *box* side uniform. It says little about rich offline UI, OneMind Sync (D-033) or the phone renderer. Generated base screens are plain by design. It must be paired with the screen-schema work (#641/#642) and Sync, or apps will look the same but still be built by hand on the phone.
- **Apps with no real engine** (Notes, Reminders, Legacy's memory) get a `library:` adapter that wraps our own tables. That is honest, but the six verbs fit them loosely. Records apps also need list, search and sync, which the adapter contract does not cover.
- **Lowest-common-denominator pull.** Six verbs cannot express everything an engine can do (Samba ACLs, restic snapshots browsing). The rich typed routes stay hand-written per app. The adapter covers the common lifecycle, not the whole feature.
- **Leaky adapters.** An engine's quirks (config file formats, restarts that drop clients) can leak into the action schema and make swaps less cheap than promised. Mitigation: a conformance test kit per adapter kind, as the integration door already has (map-plugins §13).
- **Plugins mostly cannot add host engines.** BD-15 and the phase-3 E2 grants keep third-party host adapters out. So "plugins can add engines" means *container* engines for now. That is safe, but a plugin cannot bring, say, a USB radio driver until E2 lands.
- **Another layer.** Every call gains one hop (gateway → adapter → engine). On the box this is cheap, but debugging gets one step longer. Shared logging and the audit chain must carry the adapter id.
- **Migration drift.** While apps convert, two shapes live side by side. The parity ratchet must count "not yet on the manifest" as an exemption so the move cannot stall unseen.
- **Debian lag.** Debian-native first sometimes means older versions (restic 0.18.0 against 0.19.1, nodejs 20). The adapter makes the choice cheap but does not make it. Each exception still needs a written reason in the PR, as the 2026-12-06 rule says.
- **No conflict with a locked decision was found.** Open points to flag for Zeus: whether enhanced parts may ever be paid (D-001), and whether Terminal joins the gateway approval path or stays rescue-only (D-008, D-014).
