<!-- SPDX-License-Identifier: Apache-2.0 -->
# Lab walk: what a read-only token can and cannot reach

Findings from 2026-12-13, for the founder's least-privilege decision on the walk token. Method: the real gateway
(`create_app` in a test, this branch) and the route table in `core/onemind_core/identity/scopes.py`
(`required_scopes`, plus each router's `register_route_scope`), checked against the 328 GET routes in
`sdk/openapi/onemind-v1.json`. Rerun: `core/tests/test_lab_walk_token.py`.

## The scopes that exist

The gateway's scopes are `BASE_SCOPES` in `core/onemind_core/scope_rules.py`. Those that only read, and that a
person's API token can hold, are the walk token's scopes (`WALK_SCOPES` in `lab_walk.py`):

`actions:read`, `alerts:read`, `apps:read`, `assets:read`, `audit:read`, `automation:read`, `backups:read`, `builtin-records:read`, `data:read`, `docs:read`, `events:read`, `fabric:read`, `instance:read`, `logs:read`, `monitoring:read`, `nodes:read`, `notifications:read`, `tokens:read`, `updates:read`, `users:read`, `weather:read`, `work:read`.

There is no read-only bundle that covers the walk: the only bundle, `reader` (`BUNDLES` in
`core/onemind_core/identity/scopes.py`), has 8 of these.

## Coverage of the 328 GET routes

| what the route needs | routes | can the walk token reach it? |
|---|---|---|
| a read scope | 148 | yes |
| `*` only (route not in the scope table: `required_scopes` falls back to the owner's all-scope) | 57 | no |
| no scope (self-service, the handler checks the person) | 52 | yes |
| `files:use` | 18 | no |
| `system:admin` | 14 | no |
| `actions:approve` | 13 | no |
| `users:admin` | 9 | no |
| `photos:use` | 7 | no |
| `builtin-records:write` | 3 | no |
| `content:admin` | 3 | no |
| `physical:admin` | 1 | no |
| `integrations:write` | 1 | no |
| `tokens:self` | 1 | no |
| `files:share` | 1 | no |

So the read-only token reaches about 200 of 328 GET routes (148 by scope, 52 self-service); **128 are out of
reach** and the walk records them as `denied` warnings, not failures. `system:admin`, `content:admin`,
`physical:admin` and `integrations:write` are not in `BASE_SCOPES` at all: only the owner's `*` holds them, no
token can be minted with them (see the comment at `core/onemind_core/routers/system.py:66`). Routes that need a write or
admin scope only to be read (`files:use`, `photos:use`, `actions:approve`, `users:admin`, ...) cannot be
reached without giving the token that write power. Per the decision, the walk does **not** fall back to a full
owner token.

## GET routes the read-only token misses, by file

### `*` only (57)

- `core/onemind_core/routers/appstore.py`: `/v1/sources`, `/v1/sources/{source_id}`
- `core/onemind_core/routers/appsync.py`: `/v1/sync/reminders/changes`
- `core/onemind_core/routers/automation.py`: `/v1/approval-policies`, `/v1/automation/rules`, `/v1/automation/rules/{rule_id}`, `/v1/automation/runs`, `/v1/automation/schedules`, `/v1/automation/state`, `/v1/windows`
- `core/onemind_core/routers/backups.py`: `/v1/backups/destinations`, `/v1/backups/kit`, `/v1/backups/runs`, `/v1/backups/runs/{run_id}`, `/v1/backups/snapshots`, `/v1/backups/snapshots/{snapshot_id}`, `/v1/backups/snapshots/{snapshot_id}/file`, `/v1/backups/snapshots/{snapshot_id}/tree`, `/v1/backups/status`, `/v1/backups/verifications`, `/v1/restores`, `/v1/restores/{restore_id}`
- `core/onemind_core/routers/box.py`: `/v1/box/bundle/preview`, `/v1/box/exports/{export_id}/file`
- `core/onemind_core/routers/config.py`: `/v1/config/export`
- `core/onemind_core/routers/domains.py`: `/v1/domains`
- `core/onemind_core/routers/files.py`: `/v1/files/quotas`
- `core/onemind_core/routers/instance.py`: `/healthz`, `/v1/instance/dev-layer`, `/v1/instance/name`
- `core/onemind_core/routers/kiosk.py`: `/v1/instance/kiosk/screen`
- `core/onemind_core/routers/mcp.py`: `/v1/mcp/calls`, `/v1/mcp/overview`
- `core/onemind_core/routers/migrate.py`: `/v1/migrate/plans`, `/v1/migrate/plans/{plan_id}`, `/v1/migrate/plans/{plan_id}/helper`
- `core/onemind_core/routers/net.py`: `/v1/fabric`, `/v1/fabric/join-requests/{request_id}`, `/v1/fabric/join-tickets`, `/v1/mesh`, `/v1/tls`, `/v1/tls/ca.crt`, `/v1/tls/onemind.mobileconfig`
- `core/onemind_core/routers/network.py`: `/v1/network`, `/v1/network/firewall`
- `core/onemind_core/routers/onboarding.py`: `/v1/onboarding/settings`, `/v1/onboarding/state`
- `core/onemind_core/routers/protocol.py`: `/v1/protocol`
- `core/onemind_core/routers/secrets.py`: `/v1/secrets/public-key`
- `core/onemind_core/routers/share_links.py`: `/v1/share/{token}`, `/v1/share/{token}/items/{index}`
- `core/onemind_core/routers/shares.py`: `/v1/shares/smb`
- `core/onemind_core/routers/stop.py`: `/v1/stop`
- `core/onemind_core/routers/storage.py`: `/v1/storage`, `/v1/storage/devices`, `/v1/storage/operations/{action_id}`
- `core/onemind_core/routers/wopi.py`: `/v1/files/wopi/editor`

### `files:use` (18)

- `core/onemind_core/routers/downloads.py`: `/v1/files/downloads`
- `core/onemind_core/routers/files.py`: `/v1/files/details`, `/v1/files/download`, `/v1/files/grants`, `/v1/files/list`, `/v1/files/preview`, `/v1/files/requests`, `/v1/files/requests/{request_id}`, `/v1/files/roots`, `/v1/files/stat`, `/v1/files/thumbnail`, `/v1/files/trash`, `/v1/files/uploads/{upload_id}`, `/v1/files/versions`
- `core/onemind_core/routers/nearby.py`: `/v1/nearby-share`
- `core/onemind_core/routers/sync.py`: `/v1/sync/changes`, `/v1/sync/locks`, `/v1/sync/versions`

### `system:admin` (14)

- `core/onemind_core/routers/clock.py`: `/v1/system/time`
- `core/onemind_core/routers/desktop_apps.py`: `/v1/desktop-apps`, `/v1/desktop-apps/search`
- `core/onemind_core/routers/hostkeys.py`: `/v1/system/hardware-keys`
- `core/onemind_core/routers/journal.py`: `/v1/system/journal`
- `core/onemind_core/routers/keyboard.py`: `/v1/system/keyboard`
- `core/onemind_core/routers/services.py`: `/v1/system/services`, `/v1/system/services/{unit}/logs`
- `core/onemind_core/routers/ssh.py`: `/v1/ssh`, `/v1/ssh/keys`
- `core/onemind_core/routers/storage_care.py`: `/v1/storage/housekeeping`
- `core/onemind_core/routers/system.py`: `/v1/system/controls`, `/v1/system/diagnostics`
- `core/onemind_core/routers/tak.py`: `/v1/tak/bridge`

### `actions:approve` (13)

- `core/onemind_core/routers/ai.py`: `/v1/ai`
- `core/onemind_core/routers/apps.py`: `/v1/apps/{app_id}/credentials`
- `core/onemind_core/routers/appstore.py`: `/v1/custom-apps`, `/v1/custom-apps/{app_id}`
- `core/onemind_core/routers/builtin_apps.py`: `/v1/builtin-apps/{app_id}/record-requests/{action_id}`
- `core/onemind_core/routers/connectors.py`: `/v1/connectors/github/offline-backup`, `/v1/connectors/{provider}`
- `core/onemind_core/routers/host_grants.py`: `/v1/host-grants`
- `core/onemind_core/routers/identity.py`: `/v1/verification-requirements`
- `core/onemind_core/routers/mail.py`: `/v1/mail/requests/{action_id}`
- `core/onemind_core/routers/messages_chat.py`: `/v1/messages/chat/requests/{action_id}`
- `core/onemind_core/routers/recorder.py`: `/v1/recorder/requests/{action_id}`
- `core/onemind_core/routers/vault.py`: `/v1/vault/credentials`

### `users:admin` (9)

- `core/onemind_core/routers/agents.py`: `/v1/agents`, `/v1/agents/discovered`, `/v1/agents/lobby`, `/v1/agents/teams`, `/v1/agents/{name}`, `/v1/agents/{name}/inputs`, `/v1/agents/{name}/nats-key`, `/v1/agents/{name}/runs`
- `core/onemind_core/routers/family.py`: `/v1/family/editor`

### `photos:use` (7)

- `core/onemind_core/routers/photos.py`: `/v1/photos/assets/{asset_id}/content`, `/v1/photos/assets/{asset_id}/details`, `/v1/photos/assets/{asset_id}/thumbnail`, `/v1/photos/library`, `/v1/photos/pins`, `/v1/photos/sources/{source_id}/coverage`, `/v1/photos/sources/{source_id}/receipts`

### `builtin-records:write` (3)

- `core/onemind_core/routers/move_in.py`: `/v1/move/jobs`, `/v1/move/jobs/{job_id}`, `/v1/move/kinds`

### `content:admin` (3)

- `core/onemind_core/routers/content.py`: `/v1/content`, `/v1/content/updates`, `/v1/content/wikipedia`

### `physical:admin` (1)

- `core/onemind_core/routers/physical.py`: `/v1/physical/lockout`

### `integrations:write` (1)

- `core/onemind_core/routers/integration_devices.py`: `/v1/integration-devices/{device_id}/commands`

### `tokens:self` (1)

- `core/onemind_core/routers/permissions.py`: `/v1/approval-denies`

### `files:share` (1)

- `core/onemind_core/routers/share_links.py`: `/v1/files/shares`

## Gap: write routes a read-only token still reaches (45)

Routes registered with scope `None` (`/v1/auth/.*`, `PATCH /v1/me` in `identity/scopes.py`, and routers that
register their own self-service routes) let the handler check *who* is calling, never the token's scopes. So a
token holding only read scopes still gets past the scope check on these write routes (refused without a
credential, not refused with the walk token). With an empty body, `PUT /v1/me/map-scenes`,
`POST /v1/notifications/read-all`, `POST /v1/auth/screen/lock`, `PATCH /v1/me` and `POST /v1/auth/app-session`
answered 2xx, and the rest reached validation (422/404/409/428). The walk is still safe: its client guard and
the robot browser send GET only. `core/tests/test_lab_walk_token.py::test_no_write_route_opens_for_a_read_only_token`
is a strict xfail that turns green when the gateway closes this (for example: a write method on a self-service
route needs at least one non-read scope on an API token).

- `core/onemind_core/routers/bridges.py`: `POST /v1/bridges/{bridge_id}/events (422)`
- `core/onemind_core/routers/calls.py`: `POST /v1/calls (422)`
- `core/onemind_core/routers/continuity.py`: `PUT /v1/me/continuity (422)`, `DELETE /v1/me/continuity (422)`
- `core/onemind_core/routers/datagrants.py`: `POST /v1/data/classes/{data_class}/records (422)`
- `core/onemind_core/routers/events.py`: `PUT /v1/me/dashboard-card (422)`
- `core/onemind_core/routers/find.py`: `PUT /v1/find/device (422)`, `POST /v1/find/devices/{device_id}/ring (422)`
- `core/onemind_core/routers/home.py`: `PUT /v1/me/home (428)`
- `core/onemind_core/routers/identity.py`: `POST /v1/auth/setup/finish (422)`, `POST /v1/auth/logout (409)`, `POST /v1/auth/screen/lock (200)`, `DELETE /v1/auth/sessions/{session_id} (404)`, `POST /v1/auth/passkeys/register (422)`, `POST /v1/auth/step-up/options (422)`, `DELETE /v1/auth/authenticator-allowlist/{aaguid} (404)`, `POST /v1/auth/approver-keys (422)`, `DELETE /v1/auth/approver-keys/{key_id} (404)`, `POST /v1/auth/password (422)`, `POST /v1/auth/totp/confirm (422)`, `POST /v1/auth/totp/recovery-codes (422)`, `POST /v1/auth/totp/disable (422)`, `PATCH /v1/me (200)`, `POST /v1/auth/rescue/options (200)`, `POST /v1/auth/rescue/kit (422)`, `POST /v1/auth/rescue/password (422)`, `POST /v1/auth/rescue/verify (422)`
- `core/onemind_core/routers/legacy.py`: `POST /v1/legacy/speak (422)`
- `core/onemind_core/routers/map_twin.py`: `PUT /v1/me/map-scenes (200)`
- `core/onemind_core/routers/moments.py`: `POST /v1/me/moments/{moment_id}/dismiss (404)`
- `core/onemind_core/routers/net.py`: `POST /v1/auth/app-session (204)`
- `core/onemind_core/routers/notifications.py`: `POST /v1/alerts/{alert_id}/ack (404)`, `POST /v1/notifications/read-all (200)`, `POST /v1/notifications/{notification_id}/read (404)`
- `core/onemind_core/routers/phone_nodes.py`: `PUT /v1/me/phone-node (422)`, `POST /v1/me/phone-node/requests/{request_id} (422)`, `POST /v1/phone-nodes/{phone_id}/sensor-requests (422)`
- `core/onemind_core/routers/plugin_tools.py`: `POST /v1/plugins/{plugin_id}/tools/{tool_name} (404)`
- `core/onemind_core/routers/recovery.py`: `POST /v1/auth/recovery/contacts (422)`, `PUT /v1/auth/recovery/settings (422)`, `POST /v1/recovery/requests/{request_id}/vouch (422)`, `POST /v1/auth/legacy/contacts (422)`, `POST /v1/legacy/claims (422)`
- `core/onemind_core/routers/spaces.py`: `PUT /v1/me/spaces (422)`
- `core/onemind_core/routers/tips.py`: `POST /v1/tips/{tip_id}/state (422)`
