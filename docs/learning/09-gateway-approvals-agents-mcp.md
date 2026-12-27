<!-- SPDX-License-Identifier: Apache-2.0 -->
# Lesson 09: The Gateway: Approvals, Agents and MCP

**For:** Zeus (learning track) · **Date:** 2026-11-12
**Status:** founder-requested learning entry. It explains the gateway on `main` (PR [#9](https://github.com/onemindos/ONEMINDOS/pull/9) v0, PR [#24](https://github.com/onemindos/ONEMINDOS/pull/24) wave 2, PR [#38](https://github.com/onemindos/ONEMINDOS/pull/38) plumbing) and adds no decision. Every "try it" step below was run against `main` on 2026-11-12.
**Sources (all on `main`):** [`core/README.md`](../../core/README.md), [`core/onemind_core/actions.py`](../../core/onemind_core/actions.py), [`ledger.py`](../../core/onemind_core/ledger.py), [`audit.py`](../../core/onemind_core/audit.py), [`auth.py`](../../core/onemind_core/auth.py), [`mcp/`](../../core/onemind_core/mcp/), [`docs/leap/core/PLUMBING.md`](../leap/core/PLUMBING.md), contract [`sdk/contracts/poc-v0.md`](../../sdk/contracts/poc-v0.md) §3, §11.2, §11.3.
**Builds on:** [07](07-image-ab-updates-health-gate.md) (the box it runs on).
**Feeds:** the locked rule "AI never actuates without human approval"; brief 30 B9 (D-B9.5 ledger, D-B9.6 approvals, D-B9.7 audit); BD-02 (Python + FastAPI), BD-04 (PostgreSQL target).

---

## 1. The idea in one paragraph
The **gateway** is the front door of a OneMind hub: the dashboard, the phone app, every node and every AI agent talk to the box through it. Its main job is to enforce one rule **in code, not in a prompt**: *AI never actuates without human approval.* Nobody, person or agent, changes anything directly. They file an **action**, a written request with exact parameters and an expiry. Only a **person with the owner role** can approve it. Only then does the **executor** touch the outside world. Every step lands in an **audit log** that is chained by hashes, so nobody can quietly edit history.

## 2. Vocabulary
- **Principal:** who is calling, with a kind (`person` or `agent`) and a role (`owner`, `adult`, `guest`, `agent`).
- **Bearer token:** a secret string sent as `Authorization: Bearer <token>` that identifies the principal. v0 reads them from a YAML file.
- **Action:** a request such as `app.install` for `ntfy`, stored in the **ledger** (a database table).
- **Idempotency key:** an ID the client picks. Sending the same request twice returns the same action, not a second one.
- **Compare-and-swap (CAS):** "change state A to B only if it is still A". Two owners clicking Approve at once cannot both start an install.
- **Executor:** the only code that changes the world: `kubectl apply -k` (real) or `noop` (demo, reports what it *would* do).
- **Hash chain:** each audit line stores `sha256(previous hash + this line)`. Same idea as git commits.
- **MCP (Model Context Protocol):** the standard way an AI agent discovers and calls tools.

## 3. The life of an action
```mermaid
stateDiagram-v2
  [*] --> awaiting_approval: POST /v1/actions (owner or agent)
  awaiting_approval --> accepted: owner approves
  awaiting_approval --> cancelled: owner denies
  awaiting_approval --> expired: expires_at passed
  accepted --> dispatched: executor starts
  dispatched --> succeeded: exit 0
  dispatched --> failed: non-zero exit
  dispatched --> outcome_unknown: timeout or crash
```
Rules worth remembering:
- **An agent can request but never approve.** It gets `403 permission_denied`, and the attempt itself is audited.
- **Preconditions are checked twice:** when the request is filed and again at approval. If two install requests exist for the same app, approving the second returns `409 stale_precondition`.
- **`outcome_unknown` is never retried automatically.** If the executor timed out, we cannot know what was applied, so a person decides.
- **No install without a fresh passing scan.** Approving `app.install` returns `409 stale_precondition` if the app's `scan.json` is missing, failed, or older than 7 days (lesson 10).

## 4. Who talks to the gateway
```mermaid
flowchart LR
  P["Owner on the dashboard<br/>or phone"] -->|"REST /v1 (bearer)"| GW
  A["AI agent<br/>(e.g. Hermes app)"] -->|"POST /mcp (agent token)"| GW
  N["Nodes (onemindd)"] -->|"NATS heartbeats<br/>onemind.node.id.status"| GW
  GW["Gateway<br/>actions, ledger, audit"] -->|"after owner approval"| EX["Executor<br/>kubectl apply -k"]
  GW -->|"every decision"| AU["audit.jsonl<br/>+ NATS onemind.audit"]
  EX --> K["k3s: namespace app-id"]
```

## 5. Agents as principals
An app can be an AI agent. If its manifest says `spec.agent: {principal: true, secret: <name>}` (the Hermes app does), then at install approval the gateway:
1. creates the principal `agent:<app-id>` with a fresh random 256-bit token, and stores **only its sha256**;
2. writes a Kubernetes Secret with `ONEMIND_GATEWAY_URL` and `ONEMIND_AGENT_TOKEN` into the app's namespace **before** the app's pods start, passing the token on kubectl's stdin so it never appears in a log, the audit line or the action result;
3. revokes the principal at once if the install fails, and **first** on `app.remove`, so a removed app's credential is dead even if a later delete step fails.

The agent then talks to the box through the same approval path as everyone else. Its requests show `requested_by: agent:hermes-agent`, and the approval shows `approved_by: owner`.

## 6. MCP: tools for agents
`POST /mcp` speaks MCP Streamable HTTP (revision 2025-06-18), one JSON-RPC message per request. Only `kind: agent` principals may call it; a person gets 403.

| Tool | Does |
|---|---|
| `list_nodes` | same as `GET /v1/nodes` |
| `list_apps` | same as `GET /v1/apps` |
| `request_action` | files an action like `POST /v1/actions`, with a 24 h expiry |

**There is no approve tool.** That is the whole design: an agent can do everything up to the point of asking.

## 7. How the code is organised (plumbing)
PR #38 split the gateway so feature teams do not collide: one file per route group in [`core/onemind_core/routers/`](../../core/onemind_core/routers/), registered with one line in `ROUTERS` in [`app.py`](../../core/onemind_core/app.py). Each feature owns its tables, its `ONEMIND_<FEATURE>_*` settings and its events (`publish_event` writes the audit log, publishes on NATS `onemind.event.<domain>.<name>` and calls in-process listeners). Read [`PLUMBING.md`](../leap/core/PLUMBING.md) §1 "The map" before adding anything.

## 8. What is on `main`, and what is not yet
- **On `main` and tested:** actions, approvals, the ledger (SQLite by default, PostgreSQL tested), the hash-chained audit log, the scan check, agent principals, `/mcp` with three tools, node heartbeats over NATS.
- **v0 shortcuts** (from [`core/README.md`](../../core/README.md)): static bearer tokens from a file (passkeys replace them, lesson 13); NATS without auth or TLS (the mesh and leaf work in lesson 11 replace this); the audit log is a local file, not yet a JetStream stream; dispatch runs inside the approve request.
- **Not built yet:** a policy engine, standing approvals, approval push to a phone, MCP's authorization-server metadata, and expiry for app agent tokens. The kubernetes executor is tested with a fake runner, not yet against a live k3s.

## 9. Try it (about 10 minutes; needs `uv`)
Start a gateway on your Mac with the `noop` executor, so nothing is really installed:
```sh
cd core
ONEMIND_NATS_URL= make run          # http://127.0.0.1:8080, dev tokens from examples/tokens.example.yaml
```
In a second terminal (the tokens are the public placeholders in [`tokens.example.yaml`](../../core/examples/tokens.example.yaml); never use them on a reachable box):
```sh
OWNER=dev-owner-token-change-me; AGENT=dev-agent-token-change-me
EXP=$(python3 -c 'import datetime as d;print((d.datetime.now(d.UTC)+d.timedelta(hours=1)).isoformat())')

# 1. The agent asks to install ntfy
curl -s -X POST localhost:8080/v1/actions -H "Authorization: Bearer $AGENT" -H 'Content-Type: application/json' \
  -d "{\"type\":\"app.install\",\"params\":{\"app_id\":\"ntfy\"},\"idempotency_key\":\"try-1\",\"expires_at\":\"$EXP\"}"
# -> "state":"awaiting_approval"; copy the "id"
ID=<paste the id>

# 2. The agent tries to approve its own request
curl -s -X POST localhost:8080/v1/actions/$ID/approve -H "Authorization: Bearer $AGENT"
# -> {"error":"permission_denied","message":"agent/agent may not approve actions"}

# 3. The owner approves
curl -s -X POST localhost:8080/v1/actions/$ID/approve -H "Authorization: Bearer $OWNER"
# -> "state":"succeeded", result "noop executor: app.install ntfy recorded, nothing changed"

# 4. The agent's tools, and a person trying to use them
curl -s -X POST localhost:8080/mcp -H "Authorization: Bearer $AGENT" -H 'Content-Type: application/json' \
  -H 'Accept: application/json, text/event-stream' -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
curl -s -X POST localhost:8080/mcp -H "Authorization: Bearer $OWNER" -H 'Content-Type: application/json' \
  -H 'Accept: application/json, text/event-stream' -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
# -> list_nodes, list_apps, request_action; then 403 "agents only"
```
If step 3 answers `409 stale_precondition`, ntfy's `scan.json` is more than 7 days old: that is the scan gate working. For a local demo only, restart with `ONEMIND_ALLOW_UNSCANNED=1`.

**Break the audit log on purpose.** Stop the gateway, then:
```sh
make audit-verify                                   # OK: N lines verified
cp data/audit.jsonl /tmp/t.jsonl && sed -i.bak 's/"approved_by":"owner"/"approved_by":"mallory"/' /tmp/t.jsonl
ONEMIND_AUDIT_PATH=/tmp/t.jsonl make audit-verify   # BROKEN: ... hash mismatch (line was altered)
```
**Run the tests** for this lesson: `uv run pytest -q tests/test_actions.py tests/test_mcp.py tests/test_agent_principals.py tests/test_audit_auth_exec.py`.

## 10. Why it is built this way
- **The rule lives in the server.** A prompt can be talked around; a 403 cannot. The dashboard has no special powers either: every button is an API call an agent could make under the same rules.
- **Approve is a separate, human step.** This is what lets OneMind give agents real tools without giving them the keys.
- **Missing means stop.** Before a request can be approved by one of the owner's rules, the gateway checks a list of safety facts: are the agents stopped, is automation paused, is the motion lockout on, does the owner have a passkey. If the part that should answer is missing, breaks, or answers nothing, the gateway takes the strict answer (stopped, paused, locked, no passkey). Think of a lift: when the door sensor is unplugged, the lift stays put. A missing part can make you approve something by hand that a rule would have covered; it can never approve something for you. The code is in [`permissions/engine.py`](../../core/onemind_core/permissions/engine.py).
- **What you press is not refused because the page was reading.** Changes (a new machine, a saved setting, a deleted file) have an allowance of their own, as large as the one for reading: 20 a second, 180 at once per person. A page can read as much as it likes without touching it. Before, "Add a machine" could be refused right after a page had loaded, and the press was simply lost, because the dashboard never repeats a change by itself. The HTTP method alone decides: POST, PUT, PATCH and DELETE are changes, everything else is reading. Requests for the owner's approval keep their smaller allowance.
- **A stop never waits in the queue.** The gateway limits how fast each person may ask, so one runaway page cannot swamp the box. Opening the desktop asks for dozens of things at once, and pressing "Stop all AI agents" right after used to be refused because the page had spent the person's whole allowance. Now the calls that stop or lock something have an allowance of their own: 2 a second, 10 at once. Think of the emergency exit of a busy shop: it is not part of the line at the till. It is still a limit, and it only decides pace. Who you are, what you may do and the audit record are checked as before. The fixed list is `STOP_ROUTES` in [`guard.py`](../../core/onemind_core/guard.py).
- **The hub does not shut itself out.** After more than 10 wrong sign-ins in a minute from one address, the gateway pauses that address for 15 minutes. The morning briefing is put together by the hub asking itself questions, and those questions used to forget that the person was standing at the box's own screen. A password alone is good enough only at home, so the hub refused its own questions, counted each refusal as a wrong sign-in, and paused the box's own screen. Now the hub's questions keep the place the person's real request proved, no more and no less. And a valid sign-in that is only in the wrong place is still refused, but it is not counted as a guess: the doorman turns away a guest with a real key to another door, he does not write them down as a burglar. The same goes for a page left open behind the locked screen, which goes on asking. Wrong passwords, codes and tokens count as before. The code is `place_of` in [`identity/service.py`](../../core/onemind_core/identity/service.py) and the last lines of `GuardMiddleware` in [`guard.py`](../../core/onemind_core/guard.py).
- **A "never" beats every yes, on every path.** An owner can set a deny rule: this person or agent may never ask for this. The gateway checks it before it stores the request, so a refused request never reaches the approval list, and the refusal is written to the audit log. Every way of filing a request passes that same check, including the one that changes an app's secret settings, where a refused change also leaves no secret waiting on the box.
- **A repeat is matched by who sent it.** A request carries a key, so a phone that taps twice on a bad connection gets the same request back instead of a second one. The gateway hands a stored request back only to the requester who filed it, and a requester is a kind and an id together: the agent `hermes` and a person called `hermes` are two different requesters. Anyone else who sends the same key never gets that stored request: they get a conflict, or a request of their own.
- **Hash chain, not just a log file.** Someone on the box can still edit, delete or reorder lines, but `audit-verify` shows where the chain breaks. Cutting off the *newest* lines leaves a valid shorter chain, so that is caught only by comparing with a copy: today the NATS `onemind.audit` feed, later the checkpoints of contract §12.16.
- **The box's log says where, not what.** The gateway writes one line in the box's log for every request: the address it came from, the method, the path and the answer. It first cuts off everything after the `?`, because that is where typed words travel: a search, a street address, sometimes a one-time ticket. The same goes for live connections (WebSockets) and for the requests the gateway makes itself, such as a weather lookup that carries the home's coordinates. Think of a hotel porter who notes which door you went through, not what you said behind it. The path stays in the log, so a new route takes typed words in the query or the body, never in the path. One secret does live in a path, the one in a public share link, and it is replaced by `[redacted]`. The code is `log_config()` in [`serve.py`](../../core/onemind_core/serve.py).

## 11. Check yourself
1. Why does the gateway check preconditions again at approval time, not only at request time?
2. What stops an agent from minting itself an owner token through MCP?
3. Why is `outcome_unknown` never retried automatically?
4. In the hash chain, why does editing line 5 break verification at line 5 and not at the end?
