# OneMind Core gateway (v0)

The **gateway** is the front door of a OneMind hub. Every screen of the dashboard, every node
heartbeat and every AI agent talks to the box through it. It implements
[`sdk/contracts/poc-v0.md`](../sdk/contracts/poc-v0.md) **section 3** exactly, plus the wave-2
interfaces of **§11** (scan gate, app agent principals, the MCP endpoint, catalog fields), and is the v0
subset of workstream **B9** (D-B9.5 ledger, D-B9.6 approvals, D-B9.7 audit, D-B9.8 routes) in
[brief 30](../research-output/30-NEXT-ULTRACODE-BUILD-BRIEF.md). Language and framework follow
**BD-02** (Python + FastAPI for the Core); the datastore follows **BD-04** (PostgreSQL target).

## Why it exists (plain English)

OneMind's rule is **"AI never actuates without human approval"** (CLAUDE.md, D-B9.6). The gateway
is where that rule is enforced in code, not in a prompt:

1. Anyone who wants to change something (install an app, remove one) does not *do* it. They file
   an **action**: a written request with exact parameters, an expiry time and an idempotency key.
2. The action waits in **`awaiting_approval`**. Only a **person whose role is owner** may approve
   or deny it. An AI agent may file requests, but if it tries to approve one it gets
   `403 permission_denied`, and that attempt is itself written to the audit log.
3. Only after approval does the **executor** run (for real: `kubectl apply -k`). The executor is
   the only part of the gateway that touches the outside world.
4. Every decision lands in a **hash-chained audit log**: each line carries the hash of the line
   before it, so editing, deleting or reordering any past line is detectable (`make audit-verify`).

**Terms**
- **Principal:** who is calling (a person or an agent), with a role (owner, adult, guest, agent).
- **Bearer token:** a secret string sent as `Authorization: Bearer <token>` that identifies the principal.
- **Idempotency key:** a client-chosen ID. Sending the same request twice (say, after a network
  blip) returns the same action instead of creating a second one.
- **Ledger:** the database table of actions and their state history.
- **Compare-and-swap:** "change the state from A to B *only if* it is still A". Two owners clicking
  approve at the same moment cannot both trigger an install.
- **Hash chain:** `hash = sha256(prev_hash + canonical_json(line))`. Same idea as git commits.
- **NATS:** the message bus. Nodes publish heartbeats to `onemind.node.<id>.status`; the gateway
  listens and builds the node list. The gateway also publishes each audit line to `onemind.audit`.

## What is in here

| File | Job |
|---|---|
| `onemind_core/app.py` | Builds the gateway; `ROUTERS` is every `routers/` module in its `ORDER`, found by `routers.discover()` ([how to add a feature](../docs/leap/core/PLUMBING.md)) |
| `onemind_core/routers/` | One module per route group: `instance`, `nodes`, `apps`, `mcp`, `actions`, `static` (dashboard files with SPA fallback, last) |
| `onemind_core/context.py` | `Gateway`, the shared services every router gets, and the bearer-token dependency |
| `onemind_core/store.py`, `sections.py`, `events.py` | Per-feature tables and upgrade steps; per-feature settings sections; `publish_event` |
| `onemind_core/auth.py` | Token file → principals; agents can never be owners |
| `onemind_core/actions.py` | Request / approve / deny, expiry, preconditions, dispatch |
| `onemind_core/ledger.py` | `ActionRepository` interface + SQLAlchemy implementation (SQLite or PostgreSQL) |
| `onemind_core/executors.py` | `noop` and `kubernetes` executors and their outcome rules |
| `onemind_core/audit.py` | Hash-chained JSONL log, `verify()`, `onemind-audit-verify` CLI |
| `onemind_core/nodes.py`, `bus.py` | Heartbeat registry (online/stale/offline) and the NATS connection |
| `onemind_core/catalog.py` | App catalog from `ONEMIND_APPS_DIR/*/onemind.app.yaml`, incl. `links`, `tier`, `scan`, `spec.agent` |
| `onemind_core/scan.py` | Reads `apps/<id>/scan.json` (§11.1) and decides whether an install may run (§10.3) |
| `onemind_core/photos/` | Phone photo backup, box side: resumable digest-verified uploads, per-person libraries, receipts with backup levels (`/v1/photos/...`, on by default; `ONEMIND_PHOTOS_ENABLED=0` turns it off; the owner's switch is `GET/PUT /v1/settings/photos`; [PHOTOS.md](../docs/leap/core/PHOTOS.md)) |
| `onemind_core/hostlink.py` | The gateway's link to the host executor (`onemindd host serve` on `/run/onemind/host.sock`): sends an owner-approved restart, shutdown, factory reset or OS install by action id, then closes the ledger action from the host's journal. No socket: the action ends `failed`, never `succeeded`. `ONEMIND_HOSTLINK_SOCKET`, `_POLL_S`, `_TIMEOUT_S`, `_GIVE_UP_S` ([HOST-ACTIONS.md](../docs/leap/core/HOST-ACTIONS.md)) |
| `onemind_core/mcp/` | `POST /mcp`: MCP Streamable HTTP for agent principals (§11.3, §12.19): `server.py`, `tools.py` (catalogue), `untrusted.py`, `limits.py` |
| `onemind_core/auditread.py`, `routers/audit.py` | §12.16 `GET /v1/audit/events[/{seq}]`, `/v1/audit/verify` |
| `onemind_core/eventstream.py`, `routers/events.py` | §12.8 `GET /v1/events` (SSE, audit-derived ids, resume, `node.status`) |
| `onemind_core/apimodels.py`, `openapi.py` | Documented response bodies and stable `operationId`s; `python -m onemind_core.openapi` exports `sdk/openapi/onemind-v1.json` |
| `onemind_core/models.py` | OpenAPI response models for `GET /v1/apps` |
| `onemind_core/appstore/`, `routers/appstore.py` | App store depth (§12.22): logs, settings and `app.configure`, dependencies, host ports, Compose import, community sources, exposure tiers |

### Action states
```
requested → awaiting_approval ─┬→ accepted → dispatched ─┬→ succeeded
                               │                         ├→ failed
                               │                         └→ outcome_unknown
                               ├→ expired     (expires_at passed; approving then → 409 expired)
                               └→ cancelled   (owner denied)
```
- Executor exit 0 → `succeeded`; non-zero exit or missing kubectl → `failed`;
  timeout or crash → `outcome_unknown` (we cannot know what was applied). **Nothing is ever
  re-dispatched automatically**; a person decides.
- Preconditions are checked twice: when the request is filed and again at approval
  (e.g. two install requests for the same app: approving the second returns
  `409 stale_precondition` and leaves it in `awaiting_approval`, for the owner to deny or let expire).
  At approval the app is claimed (`installing`/`removing`) by a compare-and-swap in the same
  transaction as `accepted`, so two different actions for one app cannot both reach the executor.

### Node status
`last_seen` is when the *gateway* received the heartbeat (its own clock, so a node with a wrong
clock cannot look fresh). `online` ≤ 30 s, `stale` ≤ 120 s, `offline` after. Heartbeats whose
`node_id` does not match the subject, that are not JSON, lack the schema tag or exceed 64 KiB are
dropped. Fields the contract forbids (MAC, serial, IP, user names) are stripped if a node sends them.

### Kubernetes executor (exact commands)
```
install: (kustomization tree checked: no URLs, git refs, helm, plugins or paths outside the app)
         kubectl kustomize --load-restrictor=LoadRestrictionsRootOnly <apps_dir>/<id>/manifests
         (every rendered object checked against sdk/policy/app-objects.yaml; any violation:
          action failed, approve -> 409 policy_refused, nothing below runs)
         kubectl apply -f -   (Namespace app-<id>: onemind.io/app=<id>, pod-security enforce=restricted
                               or a reviewed baseline, audit/warn=restricted)
         kubectl apply -n app-<id> -f -   (RoleBinding onemind-gateway, only with ONEMIND_SANDBOX_GATEWAY_SA)
         kubectl apply -n app-<id> -f -   (NetworkPolicy onemind-default-deny + onemind-allow)
         kubectl apply --server-side --field-manager=onemind-gateway --force-conflicts -n app-<id> -f -
                       (only with spec.agent: the agent Secret, see below; server-side so the token
                        is not copied into a last-applied-configuration annotation)
         kubectl apply -n app-<id> -f -   (exactly the rendered bytes that were checked)
remove:  kubectl delete secret <spec.agent.secret> -n app-<id> --ignore-not-found=true   (only with spec.agent)
         kubectl delete namespace app-<id> --ignore-not-found=true
```
The install sandbox's rules and rule ids: `sdk/policy/app-objects.yaml`; design:
`docs/leap/core/SANDBOX.md`; what is enforced: `docs/leap/core/SECURITY.md` §7a.
The `noop` executor changes nothing and returns the same plan as `{"would": "..."}` steps in the
action's `result`, so a demo shows what a real box would do.

### No install without a fresh passing scan (§10.3, §11.1)
The app CI gate writes `apps/<id>/scan.json` (`{"scanned_at", "result": "pass"|"fail", ...}`).
`POST /v1/actions/{id}/approve` for `app.install` answers **409 `stale_precondition`** when that
file is missing, unreadable, says `fail`, or is more than 7 days old (a timestamp more than
5 minutes in the future counts as invalid). The action stays in `awaiting_approval`, so the owner
can approve again once a new scan lands, or deny it. Requesting is still allowed; removing is
never gated. **Dev only:** `ONEMIND_ALLOW_UNSCANNED=1` turns the check off, and only with the
`noop` executor: the gateway logs a warning and records `"scan_check": false` in the
`gateway.started` audit line. With `ONEMIND_EXECUTOR=kubernetes` the gateway refuses to start.

### Agent principals for apps (§11.2)
An app whose manifest says `spec.agent: {principal: true, secret: <name>}` (the Hermes agent,
§7) gets its own identity, so the AI inside it can ask for things through the same approval path
as everyone else:
1. At approval of `app.install`, before the executor runs, the gateway creates the principal
   `{id: "agent:<app-id>", kind: agent, role: agent}` with a fresh random 256-bit token. The
   database (`agent_tokens` table) stores **only the sha256 of the token**; tokens from
   `ONEMIND_TOKENS_FILE` keep working next to it.
2. The kubernetes executor writes Secret `<name>` in `app-<id>` with `ONEMIND_GATEWAY_URL` and
   `ONEMIND_AGENT_TOKEN` (plus `ONEMIND_GATEWAY_CA`, the box CA as PEM, when HTTPS is on) **before** applying the manifests, so the pods start with it. The token
   travels on kubectl's stdin only: it is never in the action's `result`, the audit log or a log
   line (kubectl output is scrubbed too).
3. If the install fails or its outcome is unknown, the principal is revoked at once (a new install
   issues a new token). `app.remove` revokes it **first**, then deletes the Secret, the manifests
   and the namespace, so a removed app's credential is dead even if a delete step fails.

`ONEMIND_GATEWAY_URL` is `ONEMIND_AGENT_URL` when set (the deploy sets `https://hub.onemind.internal:8443`, a
name in the gateway certificate), else `ONEMIND_PUBLIC_URL` when set, else `http://<ONEMIND_HOST>:<ONEMIND_PORT>`,
with a wildcard host (`0.0.0.0`) replaced by the machine's hostname (k3s's CoreDNS resolves node
hostnames for pods). Set `ONEMIND_PUBLIC_URL` when pods reach the gateway another way.

The audit log names the requester and approver of every action by principal id: `action.requested`
carries `requested_by`, and `action.approved`, `action.dispatched` and the outcome line carry both
`requested_by` (e.g. `agent:hermes-agent`) and `approved_by` (e.g. `owner`).

### MCP endpoint (§11.3)
**MCP** (Model Context Protocol) is the standard way an AI agent discovers and calls tools.
`POST /mcp` speaks MCP **Streamable HTTP, revision 2025-06-18**: each request is one JSON-RPC 2.0
message, answered with one JSON body (no SSE stream, no session id; `GET`/`DELETE /mcp` → 405).
- **Who:** principals with `kind: agent` only. A person gets 403 `permission_denied` (audited),
  a missing or unknown token 401. A browser `Origin` that is not the gateway's host gets 403.
- **Methods:** `initialize`, `ping`, `tools/list`, `tools/call`, `resources/list`, `resources/templates/list`,
  `resources/read`; notifications get 202.
- **Read tools** (each = a `/v1` route): `get_instance`, `list_nodes`, `get_node`, `list_apps`, `get_app`, and,
  for the calling agent's own requests and records only, `list_actions`, `get_action`, `search_audit`.
  Resources: `onemind://catalog[/{app_id}]`, `onemind://nodes[/{node_id}]`, `onemind://actions/{id}`, `onemind://audit/recent`.
- **Third-party text** (app names and descriptions, hostnames, agents' reasons) is stripped of control and bidi
  characters, listed in `_meta["onemind/untrusted"]` and wrapped as `<untrusted source=…>` in the text content.
- **Limits per agent** (`ONEMIND_MCP_*`): 120 messages/min (HTTP 429), 60 reads/min, 10 requests/hour, 10 pending.
- **The one write tool:** `request_action {type, app_id, reason?}`, which files an action exactly like `POST /v1/actions`
  with a generated idempotency key and a 24 h expiry and returns `{action_id, state}`. A refusal
  (unknown app, app busy) is a tool result with `isError: true` and the §3 error body. `reason`
  is written to the audit log (the §3 action shape has no field for it).
- **There is no approve or deny tool.** An agent requests; a person approves on the dashboard.

Point an MCP client at it, e.g. Hermes's `mcp_servers.onemind` entry, with
`url: <ONEMIND_GATEWAY_URL>/mcp` and header `Authorization: Bearer <ONEMIND_AGENT_TOKEN>`.
The test suite drives it with the official MCP Python SDK client (`tests/test_mcp.py`).

### App store depth (§12.22)
umbrelOS-level app management, with the rule kept: every change is a request an owner approves.
- **Logs:** `GET /v1/apps/{id}/logs?component=&tail=&since=` returns at most 2000 lines and 1 MiB
  of plain text, with known credential shapes replaced by `[redacted]`. People with role owner or
  adult only; every read is audited `app.logs.read`. Redaction is a safety net, not a promise,
  which is why agents cannot read logs yet.
- **Settings:** `spec.settings` is a short typed list (a JSON Schema subset per field). The
  dashboard shows it as a form (`GET /v1/apps/{id}/settings`); saving files `app.configure
  {app_id, settings}`. Values are checked when the request is filed and again at approval, then
  written to ConfigMap `onemind-settings` and the workloads restart. Settings are never secrets: a
  field named like a password or token is refused.
- **Dependencies:** `spec.dependencies` with `alternatives`. Installing without a provider, or
  removing the last provider an installed app needs ("remove these first: …"), is refused with
  `409 stale_precondition`.
- **Host ports:** `spec.hostPorts` declarations are conflict-checked against OneMind's own ports
  (`sdk/policy/host-ports.yaml`) and other apps, in CI and at request and approval. The install
  sandbox still refuses `hostPort` itself.
- **Event streams (hub JetStream):** `spec.streams` declares up to 4 bounded streams (`streams.py`). Subjects are
  relative and the hub puts them under `onemind.plugin.<id>.` (subject tree, sdk/schema/onemind.subjects.json); `maxBytes` (1 MiB to 1 GiB) and `maxAgeSeconds`
  (60 s to 30 days) are required, storage is file, oldest events go at the limit. The install plan lists the exact
  limits (hashed). Install is refused (`invalid_stream`, `jetstream_unavailable`, `jetstream_degraded`) for a bad
  declaration or a store that is off or low on disk. Settings: `ONEMIND_FABRIC_JETSTREAM_MAX_BYTES` (0 = off) and
  `ONEMIND_FABRIC_JETSTREAM_PATH`. **Left:** creating the streams on the hub after approval, removal on app remove,
  a status route and a `jetstream.degraded` event, and the same JetStream block in `deploy/install.sh`.
- **Hub JetStream budget and core streams (#601, `jetstream.py`):** the cap is 10 % of the data disk (256 MiB to
  64 GiB, written by onemind-firstboot into nats.conf and gateway.env); no cap means no JetStream, and the hub NATS
  refuses to start a `jetstream` block without `max_file_store` and `max_memory_store: 0`. The gateway creates the
  core streams named by the subject tree (`ONEMIND_AUDIT`, `_EVENTS`, `_INTEL`, `_JOBS`, `_JOBRESULTS`,
  `_REQUESTS`) and the KV buckets `asset-state` and `layer-meta`, file storage only, inside half of the cap, again
  after every NATS reconnect; NATS down never stops it serving. The state is on `app.state.jetstream` for the
  Engine feed (#619).
- **Compose import:** `POST /v1/deploy/compose/plan` (owner) turns a Compose file into a private app
  folder, pins its images, and refuses, with the sandbox's rule ids, anything the sandbox would refuse
  (privileged, host network, bind mounts, root user, …). It records a revision and installs nothing; the
  owner approves the `app.install` it names. (The old convert-only `POST /v1/deploy/compose` is folded into it.)
- **Community sources:** `source.add|move|remove` pin a Git repository to one commit. git runs
  with hooks, symlinks, submodules and LFS off and only https; nothing in the checkout runs. Apps
  from a source are `community` at most and need an **on-box** scan record (their own `scan.json`
  is ignored); without an image scanner on the box (CORE-DEPLOY-2) they cannot be installed yet.
- **Exposure:** `exposure.private|mesh|public`, owner-requested only. `mesh` adds the
  `<app>.apps.onemind.internal` name; `public` is refused as parked until the relay exists. The
  app proxy honours it when built with `exposure=app.state.appstore.tier`.

## Run it

Needs [uv](https://docs.astral.sh/uv/) (it downloads Python 3.13 itself).

```sh
make -C core test               # 211 tests, SQLite, no NATS (1 NATS test skipped)
make -C core test-integration   # all 212 tests on PostgreSQL 17 + real NATS 2.10 (needs Docker)
# Without Docker: point ONEMIND_TEST_DB_URL=postgresql://user@127.0.0.1:<port>/<db> at any
# throwaway PostgreSQL and run `cd core && uv run pytest -q` (every test starts from empty tables).
make -C core run                # gateway on http://127.0.0.1:8080, noop executor, DEV tokens
curl -s localhost:8080/healthz
TOKEN=...   # the owner token from examples/tokens.example.yaml (dev only)
curl -s -H "Authorization: Bearer $TOKEN" localhost:8080/v1/apps
make -C core audit-verify       # verify ./data/audit.jsonl
make -C core image              # docker image for this machine
make -C core image-multiarch    # amd64 + arm64 via buildx
```
`make run` uses `apps/` and `dashboard/dist/` from the repo when those streams have landed them,
else the test fixtures in `core/tests/fixtures/`. Apps without a fresh `scan.json` cannot be
installed; for a local click-through only, use `ONEMIND_ALLOW_UNSCANNED=1 make -C core run`.

Container (build context is the repo root, so `sdk/schema` gets copied in when it exists):
```sh
# Loopback only: the example tokens are public, so never publish them on a LAN-facing port.
docker run --rm -p 127.0.0.1:8080:8080 \
  -v "$PWD/core/examples/tokens.example.yaml:/cfg/tokens.yaml:ro" -e ONEMIND_TOKENS_FILE=/cfg/tokens.yaml \
  -v "$PWD/apps:/opt/onemind/apps:ro" onemind-core:dev
```
Runs as uid 10001 (non-root), data in `/var/lib/onemind`, kubectl v1.37.2 (sha256-pinned) included.

### Environment
| Var | Default | Meaning |
|---|---|---|
| `ONEMIND_TOKENS_FILE` | none (everything 401) | YAML token → principal map, see `examples/tokens.example.yaml` |
| `ONEMIND_DB_URL` | `sqlite:///./data/onemind.db` | or `postgresql://user:pw@host/db` (psycopg 3) |
| `ONEMIND_APPS_DIR` | `./apps` | Market folder |
| `ONEMIND_DASHBOARD_DIST` | none | built dashboard served at `/` |
| `ONEMIND_EXECUTOR` | `noop` | `noop` or `kubernetes` |
| `ONEMIND_NATS_URL` | `nats://127.0.0.1:4222` | empty string disables NATS |
| `ONEMIND_AUDIT_PATH` | `./data/audit.jsonl` | audit log |
| `ONEMIND_NODE_ID` | sha256 of `/etc/machine-id`, else `/var/lib/dbus/machine-id`, else `"hostname:"+hostname`, first 12 hex | hub id in `/v1/instance`; same chain as `onemindd`. In a container, mount the host's `/etc/machine-id` read-only or set this, or the id will not match the hub's `onemindd` |
| `ONEMIND_PUBLIC_URL` | derived (see "Agent principals") | gateway URL written into app agent Secrets, unless `ONEMIND_AGENT_URL` is set; also the browser/LAN URL |
| `ONEMIND_DOMAINS_ENABLED`, `ONEMIND_DOMAINS_CERT_DIR` | `0`, unset | owner-managed domains and the absolute path of the operator-provisioned certificate directory |
| `ONEMIND_AGENT_URL` | unset (falls back to `ONEMIND_PUBLIC_URL`) | gateway URL for app pods (agent Secret); must be a name in the HTTPS certificate, e.g. `https://hub.onemind.internal:8443` |
| `ONEMIND_ALLOW_UNSCANNED` | `0` | `1` skips the §10.3 scan check; dev only, refused with `kubernetes` |
| `ONEMIND_APP_SCHEMA` | `sdk/schema/onemind.app.schema.json` if present | manifest JSON Schema |
| `ONEMIND_APPSTORE_SOURCES_DIR` | `<folder of ONEMIND_AUDIT_PATH>/sources` | pinned checkouts of community sources |
| `ONEMIND_APPSTORE_GIT`, `ONEMIND_APPSTORE_FETCH_TIMEOUT_S`, `ONEMIND_APPSTORE_MAX_SOURCE_MB` | `git`, `120`, `64` | community source fetch: git binary, timeout, checkout size limit |
| `ONEMIND_PHOTOS_ENABLED`, `ONEMIND_PHOTOS_DIR`, `ONEMIND_PHOTOS_*` | `1` (on), `<ONEMIND_DATA_DIR>/photos` | Photos backup routes and library folder; the rest in [PHOTOS.md §6](../docs/leap/core/PHOTOS.md#6-settings-config_sectionphotos) |
| `ONEMIND_SANDBOX_RULES` | `sdk/policy/app-objects.yaml` (repo or image) | install sandbox rule file; the `kubernetes` executor refuses to start without it (and without `ONEMIND_APP_SCHEMA`) |
| `ONEMIND_SANDBOX_GATEWAY_SA` | unset | `<namespace>/<serviceaccount>` the executor binds to `onemind-app-deployer` in each `app-<id>` (`deploy/install.sh` sets it) |
| `ONEMIND_LIMITS_*` | `MAX_BODY_BYTES=262144`, `READ_RATE=20`/`READ_BURST=180`, `CHANGE_RATE=20`/`CHANGE_BURST=180`, `REQUEST_RATE=2`/`REQUEST_BURST=10`, `STOP_RATE=2`/`STOP_BURST=10`, `MAX_PENDING=10`, `AUTH_FAILURES_PER_MIN=10`, `AUTH_BACKOFF_S=900`, `ENABLED=1` | contract §12.1 limits (`core/onemind_core/guard.py`) |
| `ONEMIND_DATA_DIR`, `ONEMIND_HOST`, `ONEMIND_PORT`, `ONEMIND_INSTANCE_NAME`, `ONEMIND_KUBECTL`, `ONEMIND_EXECUTOR_TIMEOUT_S` | `./data`, `0.0.0.0`, `8080`, `OneMind`, `kubectl`, `300` | |
| `ONEMIND_TRIAL_FILE` | unset | Path of the flag file `onemind-firstboot` writes on a box that first booted from a trial image (Lane L3). The file exists = `GET /v1/os/about` answers `trial`; unset or missing = a real box |

### Serving an approved app name

Enable `ONEMIND_DOMAINS_ENABLED=1` and `ONEMIND_NET_TLS=1` in the gateway environment. In Network → Your own domains, add the ownership TXT record at your DNS provider, check it on the hub, and approve the full app hostname. Set the installed app's exposure to Public through the existing approval flow.

Obtain a certificate for the exact hostname from a trusted certificate authority and complete the authority's domain validation. Set `ONEMIND_DOMAINS_CERT_DIR` to an absolute directory readable by the gateway. Copy the full chain as `<hostname>.crt` and the matching private key as `<hostname>.key` using regular files. Keep the key at `0600` or `0640` with gateway read access. Restart the gateway after adding the environment settings. Replace renewed files atomically. The gateway reads them again on the next connection.

Point the hostname's DNS address records at the intended HTTPS ingress and configure its route to the gateway HTTPS listener. Preserve the original TLS handshake and HTTP Host name on the way to the gateway. The Network screen reports local HTTPS configuration. Verify DNS resolution, certificate trust, and application access from outside the network separately. The app still requires a valid OneMind session. A client with an existing household session can use `POST /v1/auth/app-session` on the approved HTTPS name to establish a cookie limited to that host.

## v0 shortcuts (from the contract; must be removed before a box ships)
- **Static bearer tokens** from a YAML file (Kanidm + OIDC/passkeys replace this: BD-03, D-B9.1/2).
  The example tokens are public placeholders: **never use them on a reachable box.** Prefer
  `sha256:<hex>` keys so the file holds no secret.
- **SQLite by default** behind the repository interface; PostgreSQL works (tested) and is the target (BD-04).
- **Nodes publish straight to the hub's NATS**, no leaf nodes, no NATS auth/TLS yet.
- Audit is a local JSONL file + best-effort NATS publish, not yet a JetStream stream (D-B9.7).
- Dispatch runs synchronously inside the approve request (no transactional outbox yet, D-B9.5).

## v0 deviations (flagged for the contract owner)
- §3 has no error code for a malformed body or a wrong method. The gateway uses only §3 codes:
  a body that fails validation gets HTTP 422 `{"error": "conflict"}` with the bad fields named in
  `message`; a wrong method gets HTTP 405 `{"error": "not_found"}`. A dedicated code
  (e.g. `invalid_request`) needs a poc-v0.md amendment PR that the dashboard adopts too.
- `401` responses carry `WWW-Authenticate: Bearer`.

## Known gaps
- No `expected_version` on `POST /v1/actions` (D-B9.5 asks for it; contract v0 does not).
- No policy engine (D-B9.4), approvals push to phone (D-B9.6) or offline sync.
- MCP supports tools and read-only resources (including resource templates), but no prompts:
  static or app-issued bearer tokens, no authorization-server façade (RFC 9728 metadata,
  RFC 8707 audience binding; D-B9.2). `/mcp` returns JSON only, not SSE; the separate
  `/v1/events` SSE stream delivers action, audit and node-status events, not yet alert,
  notification or app events. MCP v0 uses revision 2025-06-18 (also accepts 2025-03-26).
- An app agent token does not expire; it lives until the app is removed or reinstalled.
- With scan enforcement enabled (the default), `tier: blocked` independently refuses install
  approval with `409 stale_precondition`, even with a passing scan. Only the explicit dev-only
  unscanned noop mode bypasses this gate; it cannot run real installs.
- The kubernetes executor is tested with a fake runner and a missing binary, not against a live k3s yet.
- 401s are audited at most once a minute (`auth.rejected`, with a `suppressed_since_last` count),
  so an unauthenticated poller cannot flood the log. Refused action requests, approvals and
  denials are audited as `action.rejected` (403s as `authz.denied`).
