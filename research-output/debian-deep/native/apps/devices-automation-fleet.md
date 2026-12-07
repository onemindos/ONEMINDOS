# Devices, OneFleet, OneMCP and Automation: daily-use audit

Read from `main` of the research checkout, 2026-12-07. Code only read, nothing run on hardware. Licence notes are not legal advice.

## The answer

**Almost, for the box and agent side; no, for things and automation. Score 5 / 10.**

- **OneFleet, Nodes, Machines and OneMCP are real and work with live data.** You can see every machine, phone and device, update state, VMs, the MCP tools agents may use, and a log of their calls. All of it is wired screen to gateway to effect.
- **Devices, Automation and Cameras are thin.** Devices lists hardware and offers one button ("Ask it to stop"). Automation can only schedule or react to events, and only to restart or update an app. It cannot send a notification, command a device, or react to a webhook. Cameras is a link to Frigate, which the Market currently refuses to install.
- **The biggest daily-use hole: nothing ties devices to automations.** An event such as "door sensor opened" cannot trigger "notify my phone", because the action list has no notify and no device command (`automation/registry.py:30-74`).
- **Fastest road to 8 / 10:** a Debian MQTT broker and a bridge to join cheap sensors, a notify action backed by Debian's `apprise`, and device commands inside rules. Together about 2 to 3 weeks for one Codex agent.

Terms: **MCP** = a standard way for AI agents to call tools on a machine. **Fleet** = every machine and device that joined your OneMind. **MQTT** = the small message format most home sensors speak. **NVR** = network video recorder (stores camera footage).

## Works today

Verdict key: Real = real data end to end. Partly = works with limits. Hidden = built but not reachable by default. Missing = absent.

| Feature | Verdict | Trace (screen, SDK/API, effect) |
|---|---|---|
| One list of everything that joined (OneFleet) | Real | `pages/OneFleet.tsx:41` polls `GET /v1/fleet` every 15 s, backed by `core/onemind_core/fleet.py:283-295` (machines, VMs, people's devices, mesh, integration devices). Missing sources are named, never shown as "fine" (`OneFleet.tsx:106`). |
| Fleet actions (update, restart, VM start/stop/delete, take off mesh, remove device) | Real | Owner-only action list from the gateway (`fleet.py:143-178`). A "request" files into Approvals (`OneFleet.tsx:55-66`); a "direct" call runs now (`:67-69`). Delete needs the name typed (`:116-118`). |
| OneFleet on the command line | Real | `cmd/onemind/cli/onefleet.go:22-48` (`fleet list/show/do`). |
| Fleet screen is easy to find | Hidden | `screens/onefleet/screen.ts:13` `hidden: true`; only via the Apps launcher. Devices is hidden too (`screens/devices/screen.ts:7`); so is Cameras (`screens/cameras/screen.ts:12`). |
| Join a machine (ticket, QR, approve) | Real | `pages/AddMachine.tsx:50-52` builds a one-time ticket; the join lands in Approvals as `node.join`. Box certificate download at `:53-68`. CLI: `device_join.go:36-39`. |
| Nodes with heartbeat, metrics, Wake-on-LAN | Real | `pages/Nodes.tsx:78` (10 s heartbeat, stale at 30 s, offline at 2 min). Wake is a real approved action, `Nodes.tsx:41-44`. |
| My devices (people's phones and browsers, "lost this device") | Real | `core/onemind_core/devices/service.py:116-199` joins sessions, passkeys, approver keys and push; revoking is idempotent and step-up protected (`:164-199`). Mesh and NATS sources are reported absent (`:113`). |
| Integration devices list (position, battery, health, age) | Partly | `pages/devices/DevicesScreen.tsx:43-50`, `IntegrationsCard.tsx:25-41`. Read only except `requestCommand(d.id,'stop')` (`DevicesScreen.tsx:26`). No history, no rename, no "add a device" button, no CLI. |
| Device commands by pull (adapter claims, acks) | Real | `routers/integration_devices.py:8-25`: each command is a physical action approved every time with a passkey. |
| Virtual machines (KubeVirt) | Partly | `pages/Machines.tsx:253-261` start, stop, restart, force off, snapshot, copy, remove, all requests. Console via noVNC (`MachineConsole.tsx`, `screens/machines/novnc.d.ts`). No resize, no USB or disk attach, no scheduled snapshots seen here. |
| OneMCP: server address, every tool, per-tool switch, per-agent view, call log | Real | `pages/OneMCP.tsx:34,36,60-105`. Off is instant; on is approved (`:42-57`). Log keeps tool and outcome only (`:104`). |
| Connect an agent to the box | Real | `cmd/onemind/cli/mcp.go:29-86` (stdio bridge, `login`, `doctor`, `config claude-code|claude-desktop|hermes`). Server: `mcp/server.py:1-40`, redaction and caps `mcp/read_tools.py:1-30`. |
| Automation: schedule and event rules, dry run, kill switch, breaker, run history | Real | `pages/Automation.tsx:39-82`; engine `automation/engine.py` (tick `:557`, dry run `:622`, breaker, loop guard `:268`). Rules only request actions, never approve them. |
| Rule editor | Partly | `automation/RuleEditor.tsx:22-24` offers four actions, all app lifecycle (install, restart, update, remove). Conditions are free-text field names (`:25`). |
| Maintenance windows, standing approvals | Real | `pages/automation/Windows.tsx`; CLI `automation.go:182-230`. |
| Automation on the phone | Partly | `mobile/src/screens/AutomationScreen.tsx:1-5`: view, disable, pause; creating rules stays on the dashboard. |
| Phone as a node (battery, storage, position) | Real | `mobile/src/screens/PhoneNodeScreen.tsx:1-60`, only while the app is open. |
| Dashboards | Partly | `pages/Dashboards.tsx:54-102`: one subject card plus one chart of one metric of one machine. Not a dashboard builder. |
| Cameras | Stub | `apps/Cameras.tsx:34-66` only opens Frigate's own page after install. CLI `cameras.go:13-16` prints install status. |
| Cameras: Frigate and Home Assistant installable | Missing | `apps/frigate/README.md:12` and `apps/home-assistant/README.md:12` are tier `blocked` (critical CVEs, `frigate/README.md:86`); the gateway refuses to install blocked apps. `esphome` and `uptime-kuma` are blocked too. |
| Industrial adapters (Modbus, OPC-UA, BACnet, CAN) | Partly | `apps/modbus-adapter` etc. are read-only, community tier, publish to NATS. No screen shows their values as devices; no write path. |

## Compared with what people expect

| Product people use | What they do daily | Missing here |
|---|---|---|
| **Home Assistant** | Add a sensor or bulb in two taps, build "if door opens then notify", see a history graph | Device discovery; triggers from device state; notify and device-command actions; webhook trigger (`engine.py:246-249` says not built); history per device |
| **Frigate or UniFi Protect** (cameras) | Live wall, motion clips, "person at the door" alert | A camera wall inside OneMind; motion events into Automation; installable NVR (blocked) |
| **Tailscale admin console / Proxmox** (fleet) | Machine list with online state, rename, tags, expire a key, remote console, bulk update | Rename and tags, bulk update, per-machine alerts ("offline for 10 min"), a one-click remote shell |
| **Zapier or Node-RED** (automation) | Trigger, condition, any action, test run, run log | Many actions; webhook and manual triggers; "run now"; editing conditions with pick lists |

## Gaps

Size: S under a day, M a few days, L a week or more. Package checks come from the shared index (trixie); "ours" means already in our image.

| # | Gap | Why it matters daily | Size | Debian package or engine | Front-end work | Back-end work |
|---|---|---|---|---|---|---|
| 1 | No "notify me" action in rules | A rule that cannot tell you is not useful | M | `apprise` 1.9.3 (main, 3.38 MB, BSD-2-Clause) sends to many services; box already has an ntfy channel (`routers/notifications.py:412-445`) | Add "Notify" to `RuleEditor.tsx:22` | Add a `notify.send` type to `automation/registry.py`, low risk, rate limited |
| 2 | Rules cannot command devices | "Lights off at 23:00" is the first automation anyone writes | M | Engine is ours; device pull path exists (`routers/integration_devices.py:8-25`). Physical commands stay approved by a person every time | Device picker in the rule editor; show "needs approval" | Allow `device.command` from rules as a request only (not in `registry.py` today) |
| 3 | Webhook and manual triggers not built; no "run now" | Buttons, phone shortcuts, outside services | S to M | None; FastAPI route plus a secret URL | "Run now" button; show webhook URL once | Lift `engine.py:246-249`; per-rule secret, hashed |
| 4 | No simple way to add a sensor (MQTT, Zigbee, Z-Wave) | Most "devices" are cheap sensors | L | `mosquitto` 2.0.21 (main, EPL-2.0 or EDL-1.0, not in our image) broker; `mosquitto-clients` 2.0.21; `python3-paho-mqtt` 2.1.0; `python3-zigpy` 0.80.1 and `-znp`/`-deconz` radios (all main); `libopenzwave1.6t64` 1.6.1914. **Zigbee2MQTT is not in Debian 13**; ours is a Market app (`apps/zigbee2mqtt`, verified tier) | "Add a device" wizard on Devices | MQTT bridge to the device registry (`integration_devices/registry.py` shows the bridge shape) |
| 5 | Cameras: nothing built in | People buy a box for cameras | L | `motion` 4.7.0 (main, GPL-2+, 2.18 MB) records and detects motion from V4L and network cameras; `ffmpeg` 7.1.5 (main; check codec patents); `zoneminder` 1.36.35 (main, 38.77 MB, GPL-2+ with MIT and Apache parts) a full NVR. Frigate stays optional once its CVEs clear | Camera wall tile, event list | Motion event into the event bus so rules can use it |
| 6 | Home Assistant blocked | Many people already run it | M to L | Not in Debian 13 (no `home-assistant` found). Keep as a Market app; fix image CVEs or pin a patched build | Show why it is blocked, plainly | Rebuild with patched base image |
| 7 | Fleet has no alerts ("offline 10 min") | Silent failure is the worst failure | M | `prometheus-alertmanager` 0.28.1 (main, 46.93 MB) or reuse our own alert path (`/v1/alerts`); `prometheus-node-exporter` 1.9.0 for per-box metrics | Per-machine rule card in OneFleet | Node-offline event feeding rules |
| 8 | No rename, tags or notes on fleet members | Ten machines with default names are unusable | S | None | Edit name in OneFleet | PATCH route plus audit |
| 9 | Fleet and Devices are hidden screens | People will not find them | S | None | Dock tile or Home card; one "Everything that joined" page that merges Devices and OneFleet | None |
| 10 | Devices has no history, trail or "last 24 h" | "When did the door open?" | M | Existing series store (`/v1/series`) | Chart in the device row | Record device state changes as series |
| 11 | Device discovery on the LAN | New gear shows up by itself | M | `avahi-daemon` 0.8-16 and `avahi-utils` (main, license LGPL-2.1+ UNVERIFIED) browse mDNS; `wakeonlan`/`etherwake` already match our Wake feature | "Found on your network" list | mDNS browse job, owner approves each |
| 12 | Industrial adapters have no screen and are read-only | Needed for "industrial" story | M | `python3-pymodbus` 3.8.6 (BSD-3-Clause), `libmodbus5` 3.1.11, `ser2net` 4.6.4 for serial. OPC-UA: no Debian 13 package found (`open62541`, `python3-opcua` absent) | Value tiles per adapter | Map adapter NATS data into the device registry |
| 13 | Dashboards is one chart | A home or shop wants a wall of tiles | M | Grafana is a Market app (`apps/grafana`); keep it optional | Tile picker: any series, any device | Save a layout per person |
| 14 | UPS and power status | Doomsday story: know when mains drops | S | `nut` 2.8.1 (main metapackage) monitors UPS; today nothing shows it | One tile | Event `power.on_battery` into rules |
| 15 | Remote console beyond VMs | Fix a machine from the phone | M | `novnc` 1.6.0 (main) is the web VNC viewer we already use; `cockpit` 337 and `cockpit-machines` 332 are an alternative VM panel (main) | Console button on fleet rows | Short-lived approved session |
| 16 | MCP call log lacks "what was asked" and export | Review what an AI did | S | None; keep the redaction rule (`OneMCP.tsx:104`) | Export CSV, filter by outcome | Add outcome filter |
| 17 | Phone automation is view-only | Phone is the main device | S | None | Create "simple rule" from templates | Reuse rule API |
| 18 | CLI has no devices or integrations group | Scripts and Codex agents need it | S | None | None | Add `onemind devices list/stop` over `/v1/integrations/devices` (no CLI today: no `v1/integrations` in `cmd/`) |

Licences: Debian `main` means free software. All names above except where noted are `main`. Mosquitto's licence is EPL-2.0 or EDL-1.0 (EDL is BSD-like); `motion` is GPL-2+; `apprise` BSD-2-Clause; `pymodbus` BSD-3-Clause and MIT; `zoneminder` mostly Expat/MIT plus GPL-2+ and GPL-3+ files (read from Debian's copyright files). GPL tools run as separate programs, which is fine for our "bring many parts together" model, but do not link GPL code into the Apache-2.0 gateway. Watch codec patents for `ffmpeg` (H.264 and H.265 are patent-encumbered in some places).

## The five most valuable fixes (in order)

Each is a PR-sized task. Debian first: say why in the PR if we build something Debian already has.

### 1. Notify action for rules (gap 1)
- **Goal:** a rule can send "Door left open" to the owner's phone through the existing alert channels.
- **Files:** `core/onemind_core/automation/registry.py`, `automation/engine.py` (template check), `routers/notifications.py`, `dashboard/src/pages/automation/RuleEditor.tsx`, `cmd/onemind/cli/automation.go` help text.
- **Done when:** a schedule rule and an event rule each deliver one notification; the text can use `${event.resource.id}`; it is rate limited; Approvals is not needed for the owner's own alert.
- **Test:** unit test of the template and rate limit; dashboard test of the editor; `make -C core test`.
- **Debian:** `apprise` for non-ntfy targets, installed in the image only if the owner turns on that channel.

### 2. Device commands from rules, approval kept (gap 2)
- **Goal:** a rule can request `device.command` (for example "lamp off"); a person still approves physical actions every time.
- **Files:** `automation/registry.py`, `automation/engine.py`, `integration_devices/`, `RuleEditor.tsx`, `DevicesScreen.tsx`.
- **Done when:** dry run lists the command; the request appears in Approvals; the adapter's claim/ack path completes it.
- **Test:** engine test with a fake device; confirm a rule can never bypass approval (existing tests must not weaken).

### 3. Webhook, manual trigger and "Run now" (gap 3)
- **Goal:** a rule can fire from a secret URL or a button.
- **Files:** `automation/engine.py:246-249`, `store.py`, a route in `routers/`, `Automation.tsx`, `AutomationScreen.tsx`.
- **Done when:** the URL works once copied, a wrong secret is refused and audited, Run now logs a run.
- **Test:** route tests for good, bad and replayed calls; kill switch blocks them.

### 4. One "Everything that joined" screen with rename, tags and offline alerts (gaps 7, 8, 9, 10)
- **Goal:** merge Devices into OneFleet, put it in the dock, add rename and "offline for N minutes" notice.
- **Files:** `screens/onefleet/screen.ts`, `screens/devices/screen.ts`, `pages/OneFleet.tsx`, `pages/devices/*`, `core/onemind_core/fleet.py`.
- **Done when:** one list shows nodes, phones, integration devices; rename persists; an offline member raises an alert that rules can match.
- **Test:** `OneFleetMcp.test.tsx` extended; fleet service tests.

### 5. MQTT door for cheap sensors (gap 4, first slice)
- **Goal:** install `mosquitto` as a Market or image app, and a bridge that registers MQTT sensors as integration devices with state and battery.
- **Files:** `apps/mosquitto` (exists, verified tier), a new bridge in `core/onemind_core/integration_devices/`, "Add a device" wizard in `pages/devices/`.
- **Done when:** a real or simulated MQTT sensor appears in Devices with state and age, and its change becomes an event a rule can match.
- **Test:** lab ring with mosquitto and a simulated publisher; honest empty state when no broker (no demo data).

## Open questions for the founder

1. Should rules be allowed to notify without approval (low risk, only to the owner)? Suggested: yes, rate limited.
2. Cameras first choice: Debian's `motion` (small, in the image, GPL) or fix and ship Frigate (nicer, heavy, blocked by CVEs)? Suggested: `motion` first, Frigate optional.
3. Home Assistant: treat it as a Market app only, or build our own device layer so users do not need it? Suggested: our own thin layer plus Zigbee2MQTT; Home Assistant optional.
4. Merge Devices and OneFleet into one dock app, or keep both? Suggested: merge.
5. Do we want OPC-UA for industrial in year 1? Debian 13 has no package; it would be our own build or a Market app.
6. Robotics: keep device commands generic and parked. Agreed that robotics build work stays parked.

Not checked: live behaviour on hardware; Avahi's exact licence; whether `apprise` works fully offline for every target (some targets need the internet; label them in the UI). All UNVERIFIED.
