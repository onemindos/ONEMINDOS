<!-- SPDX-License-Identifier: Apache-2.0 -->
# OneMind Sync (F1): the record-sync protocol every OneMind app uses offline

**For:** builders of OneMind apps (box module, app kit, screens) · **Date:** 2026-11-26, updated 2026-12-06 · **Status:** the box side is landed (D-033); the client kit and the screens are follow-ups (section 8).
**Builds on:** D-033 (OneMind Sync), D-037 (ids ready for sharing between hubs), D-029 (the gateway decides, NATS enforces and carries), D-027/D-028 (AI never actuates without a person), D-035 (every app complete and offline on web, Android and iOS). Design background: [ONEMIND-APPS.md](ONEMIND-APPS.md) §3, §3b. First built as spike PR #1299.
**Code:** box `core/onemind_core/sync/`, `core/onemind_core/routers/appsync.py`, first app `core/onemind_core/reminders/`; CLI `onemind reminders` (`cmd/onemind/cli/reminders.go`); tests `core/tests/test_sync_reminders.py`, `cmd/onemind/cli/reminders_test.go`.

## 1. What it is, in one paragraph

Each device keeps its own copy of a person's items (a local store, SQLite on the phone) and a queue of changes it has not sent yet (the **outbox**). When the box is reachable the device **pushes** the outbox and then **pulls** what changed since its **cursor** (a bookmark in the box's change log). Every change carries an **idempotency key**, so a change sent twice is applied once. When two devices changed the same item, the box **keeps both** (the second becomes a *conflict copy*) instead of letting one silently overwrite the other. Files keep their own sync (`/v1/sync/changes`, chunks, Syncthing, Samba); content several people type into at once (Notes, Docs) will carry CRDT updates over this same feed later.

## 2. Transport: plain HTTPS and JSON

- Two routes per app, nothing else: `GET /v1/sync/<app>/changes` and `POST /v1/sync/<app>/push`. `<app>` is a fixed path segment registered by the app (today only `reminders`), not a free parameter: the app's record type is typed in `/openapi.json` (so in `@onemind/sdk`), and the switch-off gate can match the app's prefix.
- No websocket, no NATS on the phone (D-029: phones do not join NATS in 1.0). A "something changed, pull now" nudge can later ride `/v1/events` the way `sync.root_changed` does for files; it would carry no data.
- Storage is the gateway's own ledger database (SQLite on a small box, PostgreSQL where configured), the same one every other feature uses. Debian ships both; nothing new is installed.
- Because the protocol is only these two JSON calls, the transport can change later (section 9) without touching any app.

## 3. Who may sync what

- **Auth is the normal gateway principal:** the person's bearer token or signed-in session, the same as every other route. No sync-specific credential.
- **Only a person syncs, and only their own items.** Each item belongs to the person who created it (`owner_id`); the feed is filtered by the caller, and an item id is scoped per person, so another person's id is never an oracle (pushing the same id just makes your own item). An agent gets 403 `permission_denied`, written to the audit log as `authz.denied`.
- **Route scope:** like the file-sync routes, no narrower scope covers sync yet, so a scoped token needs `*`. Consequence today: a child's narrow token cannot sync. A per-app scope (`reminders:read`, `reminders:write`) comes with the Reminders app (section 8).
- **A switched-off built-in answers 409** `stale_precondition` with `reason: app_disabled`, from `BuiltinGate` (`core/onemind_core/builtins.py`), before any sync code runs, because the app's descriptor owns `/v1/sync/<app>`. A caller the gateway cannot sign in gets 401, not 409. A client does not retry a 4xx (except 408 and 429) and keeps its outbox, so nothing is lost while the app is off.

## 4. The change log and the feed

The box keeps one append-only table for every app, `sync_changes`: `seq` (gateway-wide, increasing), `app`, `owner_id`, `item_id`, `version` (1, 2, 3... per item), `deleted`, `conflict_of`, `origin_hub`, `data`, `changed_at`. An item's current state is its newest row.

`GET /v1/sync/<app>/changes?cursor=<c>&limit=<n>` (limit 1 to 500, default 200) answers a **JSON array** of that person's changes after the cursor, oldest first:

```json
[{"cursor": "42", "item_id": "3f0c2a7e-5b1d-4c8e-9a2f-6d4b1e0c7a91", "version": 3, "deleted": false,
  "conflict_of": null, "origin_hub": "hub-node-id", "changed_at": "2026-11-11T22:00:00Z",
  "data": {"id": "3f0c2a7e-5b1d-4c8e-9a2f-6d4b1e0c7a91", "title": "Buy milk", "due_at": "2026-11-12T09:00:00Z",
           "done": false, "updated_at": "2026-11-11T22:00:00Z"}}]
```

- **The cursor is monotonic and opaque:** keep the `cursor` of the last change you applied and send it back. No cursor means "from the start". When more changes wait, the answer has `Link: <...?cursor=..>; rel="next"` (the gateway's one paging shape, contract §12.1); an empty array means you are up to date. A device that crashes after applying changes but before saving the cursor gets them again: applying a change twice is harmless.
- **410 `expired`, reason `cursor_expired`:** the cursor points past the end of the box's log, which happens when the box was restored from an older backup. The device drops its cursor and reads the feed again from the start; its outbox stays and is pushed as usual.
- **Tombstones:** a delete is a change with `deleted: true` and `data: null`. The device drops the item.
- **`origin_hub`** (D-037) names the hub the item was created on: this box's node id (the one `GET /v1/about` calls `hub_node_id`). It stays with the item for life, edits and tombstones included, so items can later be shared between hubs without a data migration.
- **Every cached item carries its age.** The device records when it last read the feed to its end; an item's age is "now minus that time", shown as "updated 3 min ago" and, offline, as the age of what you see. `changed_at` says when the item itself last changed. An item the box has never confirmed (made offline) has no age and shows as "waiting to sync".

## 5. Push: idempotency keys and the conflict rule

`POST /v1/sync/<app>/push` with `{"ops": [...]}` (1 to 100). Each operation:

| Field | Meaning |
|---|---|
| `key` | Idempotency key, 8 to 80 of `A-Za-z0-9_.:-`. Made once, when the person makes the change, and reused on every retry. |
| `item_id` | Made by the device as a lower-case UUID (D-037), so items can be created offline and never collide between hubs. A conflict copy's id (below) is accepted too, so a copy can be edited or deleted like any item. Both forms are valid NATS subject tokens (section 9). |
| `op` | `upsert` (with `data`, the app's record) or `delete` (no `data`). |
| `base_version` | The item version this device last saw; `null` for a new item. |

The box applies the operations in order, in one transaction (all or none), under one lock so cursors commit in order: a process lock, plus `pg_advisory_xact_lock` when the ledger is PostgreSQL, so a second gateway process on the same database waits its turn. Per operation:

1. **Seen key:** the key was applied before, so the box answers its first result again with `replayed: true` and changes nothing. The same key with a different operation is 409 `key_reused` and nothing in the push is applied; two operations with one key in a push are 422 `duplicate_key`.
2. **Base matches** (the item's current version, or `null` for an item that does not exist): applied; the version goes up by one; `status: applied`.
3. **Delete of an item that is gone or never existed:** applied, nothing written.
4. **Stale base, upsert:** **nothing is overwritten.** The data is stored as a new item, the **conflict copy**, with id `<the item's UUID>-conflict-<12 hex of sha256(key)>` (fixed by the key, so a retry names the same copy; a copy of a copy is named from the same UUID, so ids keep one shape), `version 1` and `conflict_of: <item_id>`. `status: conflict`; the result's `item_id` is the copy. Both copies reach every device through the feed; the person merges or deletes one.
5. **Stale base, delete:** dropped; the newer edit stays. `status: conflict`.

The answer is `{"results": [{"key", "status", "item_id", "version", "conflict_of", "replayed"}]}`. The route is on the OpenAPI lint's idempotency exemption list because every operation carries its own key (the same reasoning as `POST /v1/bridges/{bridge_id}/events`).

**Receipts are kept 30 days** (`RECEIPT_DAYS`). A device retries within minutes; a device left off for longer that sends an old change again gets it applied by rule 4 at worst (a conflict copy), never over a newer edit.

**Why "keep both":** last-writer-wins loses a person's work without telling them. A copy costs one extra row and one tap to tidy up. Field-level merging is a later refinement per app; CRDTs (Yjs, D-037) are for text several people edit.

## 6. AI and approvals

The sync routes are a person's own devices talking to the box; agents are refused and have no MCP tool over them (`surfaces/parity.py` lists them as `person`). An agent will reach Reminders through the app's REST API: read tools, plus request-only tools that a person approves (AI never actuates without human approval). An approved change is written by the gateway like any other change, so it appears in every device's feed.

## 7. Clients

- **The `onemind reminders` CLI** (`list`, `add`, `done`, `undone`, `remove`, all with `--json`) is the first client and the reference for how a device behaves: it reads the feed to its end, sends each change with its own key and the version it saw, makes UUIDs for new items, and says "Kept both" when the box made a conflict copy. It keeps no local store, so it has no outbox: a change it could not send is reported, not queued.
- **The client kit** (`clients/sync/` on the spike branch: storage interface, SQLite storage on expo-sqlite, outbox, backoff) lands with the first screen that uses it (section 8), so no client code ships without a caller.

## 8. Follow-ups (not built yet)

- **Compaction:** the log is never pruned and a first sync replays it all. Next: prune superseded rows after a retention window and answer 410 for a cursor older than the prune floor.
- **Restore epoch:** a box restored from backup that has taken new changes since can hand out sequence numbers a device already saw. Today only a cursor past the end is caught (410). Next: an epoch in the cursor (`<epoch>.<seq>`) that a restore changes.
- **The client kit and screens:** port `clients/sync/` from the spike, wire it into the dashboard and the phone (expo-sqlite comes with #1290), and the Reminders screens.
- **The Reminders app around the feed:** per-app scopes (section 3), the REST API and MCP read and request tools (D-035: API + CLI + MCP), the D-036 export and import (iCalendar VTODO), Reminders on the signed system apps list, and a pull nudge on `/v1/events`.

## 9. Later: the change log in JetStream

D-029 keeps NATS between machines; the change log can still be **kept in** JetStream on the hub without phones joining NATS:

- One stream, `ONEMIND_SYNC`, on subjects `onemind.sync.<app_id>.<owner_key>.<item_id>` (`owner_key`: an opaque hash of the person id, since a person id is not a subject token). `sync` would be a new kind in `sdk/schema/onemind.subjects.json` (a contract change; not registered yet).
- Each committed change is one message (the same JSON as a feed entry), published by the gateway with `Nats-Msg-Id = <app>:<seq>` so a re-publish after a crash is dropped by JetStream's duplicate window.
- `MaxMsgsPerSubject = 1` keeps only the newest state of each item, tombstones included: that is compaction for free, and the stream sequence becomes the cursor.
- The feed becomes an ordered consumer filtered to `onemind.sync.<app>.<owner_key>.>` that starts after the cursor; the gateway still checks the principal and serves the same HTTPS JSON. When the cursor's meaning changes, the gateway answers 410 once and devices resync from the start, so no app changes.
- Other OneMind machines (a second hub, a worker that indexes reminders) can then read the stream through their own NATS accounts, with the gateway deciding who may (D-029).
