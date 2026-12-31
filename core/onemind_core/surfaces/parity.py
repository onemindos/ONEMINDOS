# SPDX-License-Identifier: Apache-2.0
"""Route parity (#605): every route the gateway serves has a tool or a named reason it has none.

Three lists, and CI (tests/test_surfaces.py) fails on any route that is in none of them:
- a tool: the `route` of a ToolSurface in surfaces/core.py (the MCP catalogue is generated from it);
- HUMAN_ONLY: routes no agent tool may stand for, each with its reason (REASONS);
- AWAITING_TOOL: read routes that are to get a generated read tool (the area issues; #632 landed the first). It is a
  ratchet: a new route never goes here, and an entry leaves it when its tool lands.

A route is one "METHOD /path" with the path as FastAPI declares it. HEAD follows GET and OPTIONS is the
CORS preflight, so neither is listed. An entry for a route the gateway no longer serves also fails, so
the lists never hold dead lines.
"""

from __future__ import annotations

from collections.abc import Iterable

from fastapi import FastAPI
from starlette.routing import Route, WebSocketRoute

OVERSIGHT = "oversight"
CREDENTIAL = "credential"
PERSON = "person"
SITE_MAP = "site-map"
BYTES = "bytes"
DOOR = "door"
WRITE = "write"
FLEET = "fleet"
APPSTATE = "app-state"
CONSOLE = "console"
LIBRARY = "library"
MAP_DATA = "map-data"
GRAPH = "graph"
SETUP = "setup"
DELETED_ITEMS = "deleted-items"

REASONS: dict[str, str] = {
    OVERSIGHT: "Approving, denying, approval policies, the motion lockout, confirming what a found radio is and "
               "the controls over agents are a person's alone; no agent tool exists for them.",
    CREDENTIAL: "Sign-in, sessions, tokens, passkeys, keys, secrets, join tickets and device trust never pass "
                "through an agent.",
    PERSON: "The signed-in person's own record (profile, Home, inbox, windows); an agent has no such record.",
    SITE_MAP: "Shared site map configuration and surveyed anchors have no agent tool.",
    BYTES: "File bytes, uploads, event streams, consoles, Prometheus text or the restic repository protocol, "
           "not a JSON tool result.",
    DOOR: "A door of its own (the MCP endpoint, installed-app tool calls, sign-in page, health probe, OpenAPI "
          "document, surface registry, sync feed and file transfer, the Send to menu, dashboard files, the data commons, the agent browser, an outsider's "
          "share link); a tool over it adds nothing.",
    WRITE: "Changes the box directly. An agent never writes: it files a request (request_action or a "
           "request_<type> tool) that a person approves.",
    APPSTATE: "Where each app runs and how it differs from what the owner approved (Market 3.0 task 12). An agent reads apps through list_apps and get_app, which apply each app's aiPolicy; this view does not, so it is the owner's console.",
    FLEET: "Fleet OS versions and staged rollouts (#156): a rollout starts only as an owner-approved action "
           "(os.rollout.start), which an agent follows through get_action; this is the owner's update console.",
    CONSOLE: "The owner's system console: host service logs (which can hold secrets until a redacted read tool "
             "exists), the message-bus monitor (#619), bridge status (#610), the UPS battery (#244), the keyboard layout (P-11), the TPM and security keys (I27) and the connection check (I26, which sends probe packets from the box). Agents read the world through the "
             "data commons doors and request changes as actions.",
    MAP_DATA: "The map catalogue's trust settings and the owner's import folder are the owner's alone; a change is "
              "filed as an owner-approved action (map.catalogue.set, map.pack.import).",
    LIBRARY: "The owner's offline library (#127): the Kiwix catalogue, sizes and update check are the owner's alone "
             "(403 to everyone else, 409 until Kiwix is installed). A change is filed as an app.configure request "
             "the owner approves; an agent has no tool for it.",
    SETUP: "The first-run starter kit (L4) is a fixed offer of Market app ids and Space layouts for the person setting "
           "the box up; installing still goes through an app.install request an owner approves, and an agent reads the "
           "same apps through list_apps, so a tool over it adds nothing.",
    DELETED_ITEMS: "What a person deleted is theirs alone to see and to delete for good. No agent tool shows deleted "
                   "items, and nothing an agent can ask an owner for deletes one for good.",
    GRAPH: "The relation graph (I6) is drawn over built-in records the signed-in person may open. The AI app policy "
           "keeps built-in records out of an agent's view, so a tool over it would only ever return 404.",
}

# Per-app tools are expanded from each active record manifest at runtime.
RECORD_TOOLS = {
    "GET /v1/builtin-apps/{app_id}/records": "list_<app>_records",
    "GET /v1/builtin-apps/{app_id}/record-counts": "list_<app>_records",
    "GET /v1/builtin-apps/{app_id}/records/{record_id}": "get_<app>_records",
    "POST /v1/builtin-apps/{app_id}/record-requests": "request_<app>_records",
}

SKIP_METHODS = frozenset({"HEAD", "OPTIONS"})


def route_keys(app: FastAPI) -> set[str]:
    """Every "METHOD /path" the app serves (websockets as "WS /path")."""
    keys: set[str] = set()
    for r in app.routes:
        if isinstance(r, WebSocketRoute):  # FastAPI's APIWebSocketRoute too
            keys.add(f"WS {r.path}")
        elif isinstance(r, Route):  # FastAPI's APIRoute too
            keys.update(f"{m} {r.path}" for m in (r.methods or {"GET"}) - SKIP_METHODS)
    return keys


def problems(keys: Iterable[str], tool_routes: dict[str, str]) -> list[str]:
    """Why the lists and the served routes disagree; empty when every route is accounted for.

    tool_routes maps "METHOD /path" to the tool (or tools) that project it."""
    keys = set(keys)
    tool_routes = {**tool_routes, **RECORD_TOOLS}
    out: list[str] = []
    for key in sorted(keys):
        listed = [n for n, hit in (("a tool", key in tool_routes), ("HUMAN_ONLY", key in HUMAN_ONLY),
                                   ("AWAITING_TOOL", key in AWAITING_TOOL)) if hit]
        if not listed:
            out.append(f"{key} has no tool and no human-only entry: declare a ToolSurface in surfaces/core.py "
                       "or add it to HUMAN_ONLY in surfaces/parity.py with its reason")
        elif len(listed) > 1:
            out.append(f"{key} is in {' and '.join(listed)}; it belongs in one")
    for key in sorted((HUMAN_ONLY.keys() | AWAITING_TOOL) - keys):
        out.append(f"{key} is listed in surfaces/parity.py but the gateway does not serve it: delete the line")
    for key, tool in sorted(tool_routes.items()):
        if key not in keys:
            out.append(f"tool {tool} projects {key}, which the gateway does not serve")
    for key, reason in sorted(HUMAN_ONLY.items()):
        if reason not in REASONS:
            out.append(f"{key} has reason {reason!r}, which is not in REASONS")
    return out


HUMAN_ONLY: dict[str, str] = {
    "GET /v1/app-state": APPSTATE,
    "GET /v1/graph": GRAPH,
    "GET /v1/map/packs/{pack_id}/archive": BYTES,
    "GET /v1/map/regions": MAP_DATA,
    "GET /v1/map/imports": MAP_DATA,
    "GET /v1/map/packs/{pack_id}/tak": BYTES,
    "POST /v1/fabric/phone-pairings/claim": CREDENTIAL,
    "POST /v1/fabric/phone-pairings/display": OVERSIGHT,
    # #889 keeps Find locations, consent and sound requests inside the signed-in owner’s devices.
    "GET /v1/find": PERSON,
    "PUT /v1/find/device": CREDENTIAL,
    "POST /v1/find/devices/{device_id}/ring": OVERSIGHT,
    "GET /v1/builtin-apps": DOOR,
    "GET /v1/app-registry": DOOR,  # the surface registry for every app (Market 2.0); agents read list_apps and get_app
    "GET /v1/mail/accounts": PERSON,
    "GET /v1/mail/requests/{action_id}": OVERSIGHT,
    "POST /v1/mail/requests": PERSON,
    "POST /v1/mail/sync": PERSON,
    "GET /v1/move/kinds": PERSON,
    "GET /v1/move/jobs": PERSON,
    "POST /v1/move/jobs": PERSON,
    "GET /v1/move/jobs/{job_id}": PERSON,
    "PUT /v1/move/jobs/{job_id}/found": PERSON,
    "POST /v1/move/jobs/{job_id}/items": PERSON,
    "POST /v1/move/jobs/{job_id}/files": PERSON,
    "GET /v1/messages/chat": PERSON,
    "POST /v1/messages/chat": WRITE,
    "GET /v1/messages/chat/requests/{action_id}": OVERSIGHT,
    "POST /v1/calls": PERSON,  # Invitation and media consent are bound to the participant's live session.
    "POST /v1/nearby-share": PERSON,  # A signed-in recipient chooses whether a copy enters Files.
    "GET /v1/recorder": PERSON,
    "POST /v1/recorder": WRITE,
    "GET /v1/recorder/requests/{action_id}": OVERSIGHT,
    "GET /v1/glance": PERSON,  # The signed-in person's own small-surface summary; agents are refused.
    "POST /v1/voice/command": PERSON,  # A person's own microphone; an agent has no voice to transcribe.
    "GET /v1/me/moments": PERSON,
    "GET /v1/me/moments/settings": PERSON,
    "PUT /v1/me/moments/settings": PERSON,
    "POST /v1/me/moments/{moment_id}/dismiss": PERSON,
    "GET /v1/legacy/briefing": PERSON,
    "POST /v1/legacy/turns": PERSON,
    "GET /v1/builtin-apps/{app_id}/records/{record_id}/history": PERSON,
    "GET /v1/builtin-apps/{app_id}/record-requests/{action_id}": OVERSIGHT,
    "POST /v1/builtin-apps/{app_id}/records": WRITE,
    "PUT /v1/builtin-apps/{app_id}/records/{record_id}": WRITE,
    "DELETE /v1/builtin-apps/{app_id}/records/{record_id}": WRITE,
    "POST /v1/builtin-apps/{app_id}/records/{record_id}/restore": WRITE,  # an agent asks through request_<app>_records
    "POST /v1/builtin-apps/{app_id}/record-changes": WRITE,
    "GET /v1/builtin-apps/{app_id}/deleted-records": DELETED_ITEMS,
    "DELETE /v1/builtin-apps/{app_id}/deleted-records/{record_id}": DELETED_ITEMS,
    # Notes attachments (#1426) follow the record rules: a person reads their own note's files, and adding one is a direct write.
    "GET /v1/builtin-apps/notes/records/{record_id}/attachments": PERSON,
    "GET /v1/builtin-apps/notes/records/{record_id}/attachments/{attachment_id}": PERSON,
    "POST /v1/builtin-apps/notes/records/{record_id}/attachments": WRITE,
    "POST /v1/work/projects": WRITE,
    "POST /v1/work/capture": WRITE,
    # ---- offline content manager (NMD-02 #127): owner-only reads, and changes that wait for the owner's approval
    "GET /v1/content": LIBRARY,
    "GET /v1/content/wikipedia": LIBRARY,
    "GET /v1/content/updates": LIBRARY,
    "POST /v1/content/plan": LIBRARY,
    "POST /v1/content/changes": LIBRARY,
    "PUT /v1/content/auto-update": LIBRARY,
    "POST /v1/work/quick-add": WRITE,
    "PATCH /v1/work/projects/{project_id}/tasks/{task_id}": WRITE,
    "DELETE /v1/work/projects/{project_id}/tasks/{task_id}": WRITE,
    "POST /v1/work/parse": WRITE,
    "PATCH /v1/work/projects/{project_id}": WRITE,
    "DELETE /v1/work/projects/{project_id}": WRITE,
    "PUT /v1/work/projects/{project_id}/members/{person_id}": WRITE,
    "DELETE /v1/work/projects/{project_id}/members/{person_id}": WRITE,
    "GET /v1/work/projects": PERSON,
    "GET /v1/work/projects/{project_id}": PERSON,
    "GET /v1/work/projects/{project_id}/members": PERSON,
    "GET /v1/work/projects/{project_id}/tasks/{task_id}/activity": PERSON,
    "GET /v1/work/projects/{project_id}/tasks/{task_id}/comments": PERSON,
    "POST /v1/work/projects/{project_id}/tasks/{task_id}/comments": WRITE,
    "DELETE /v1/work/projects/{project_id}/tasks/{task_id}/comments/{comment_id}": WRITE,
    "GET /v1/work/projects/{project_id}/sections": PERSON,
    "POST /v1/work/projects/{project_id}/sections": WRITE,
    "PATCH /v1/work/projects/{project_id}/sections/{section_id}": WRITE,
    "DELETE /v1/work/projects/{project_id}/sections/{section_id}": WRITE,
    # ---- oversight: deciding requests and controlling agents
    "POST /v1/actions/{action_id}/approve": OVERSIGHT,
    "POST /v1/actions/{action_id}/approve-options": OVERSIGHT,
    "POST /v1/actions/{action_id}/deny": OVERSIGHT,
    "GET /v1/stop": OVERSIGHT,
    "POST /v1/stop": OVERSIGHT,
    "DELETE /v1/stop/{stop_id}": OVERSIGHT,
    "GET /v1/agents/kill-switch": OVERSIGHT,
    "GET /v1/agents/discovered": OVERSIGHT,
    "GET /v1/agents/{name}/runs": OVERSIGHT,
    "PUT /v1/agents/kill-switch": OVERSIGHT,
    # OneMCP (mcp/manage.py): which tools agents see, the per-tool switches and the call log are the owner's controls
    # over agents; an agent never reads or changes its own grants.
    "GET /v1/mcp/overview": OVERSIGHT,
    "GET /v1/mcp/calls": OVERSIGHT,
    "POST /v1/mcp/tools/{tool}/disable": OVERSIGHT,
    "POST /v1/mcp/tools/{tool}/enable": OVERSIGHT,
    "PUT /v1/agents/{name}/budget": OVERSIGHT,
    "GET /v1/agents/{name}/inputs": OVERSIGHT,
    "PUT /v1/agents/{name}/inputs": OVERSIGHT,
    "POST /v1/agents/{name}/cancel": OVERSIGHT,
    "POST /v1/agents/{name}/resume": OVERSIGHT,
    "GET /v1/agents/teams": OVERSIGHT,  # MH-17: teams, ceilings and member budgets are the owner's
    "PUT /v1/agents/teams/{team}": OVERSIGHT,
    "DELETE /v1/agents/teams/{team}": OVERSIGHT,
    "PUT /v1/agents/teams/{team}/members/{member}/budget": OVERSIGHT,
    "DELETE /v1/agents/teams/{team}/members/{member}": OVERSIGHT,
    # an agent never gets a tool that issues, reads or revokes its own NATS key
    "GET /v1/agents/{name}/nats-key": CREDENTIAL,
    "PUT /v1/agents/{name}/nats-key": CREDENTIAL,
    "DELETE /v1/agents/{name}/nats-key": CREDENTIAL,
    "GET /v1/agents/lobby": CREDENTIAL,  # MH-6: unknown keys waiting to be registered
    "POST /v1/agents/lobby/approve": CREDENTIAL,
    "GET /v1/approval-policies": OVERSIGHT,
    "POST /v1/approval-policies": OVERSIGHT,
    "POST /v1/approval-policies/{policy_id}/confirm": OVERSIGHT,
    "PATCH /v1/approval-policies/{policy_id}": OVERSIGHT,
    "POST /v1/approval-policies/{policy_id}/revoke": OVERSIGHT,
    "POST /v1/approval-policies/revoke-all": OVERSIGHT,
    "POST /v1/approval-policies/{policy_id}/keep": OVERSIGHT,
    "DELETE /v1/approval-policies/{policy_id}": OVERSIGHT,
    "GET /v1/approval-denies": OVERSIGHT,
    "GET /v1/permission-modes": OVERSIGHT,
    "GET /v1/permission-modes/{principal}": OVERSIGHT,
    "PUT /v1/permission-modes": OVERSIGHT,
    "PUT /v1/permission-modes/{principal}": OVERSIGHT,
    "POST /v1/approval-denies": OVERSIGHT,
    "DELETE /v1/approval-denies/{deny_id}": OVERSIGHT,
    # FD-08 is an owner-only report for assessing the box before deciding on maintenance.
    "GET /v1/care/checkup": OVERSIGHT,
    "POST /v1/domains/hosts/{hostname}/approve": OVERSIGHT,
    "POST /v1/files/requests/{request_id}/approve": OVERSIGHT,
    "POST /v1/files/requests/{request_id}/deny": OVERSIGHT,
    # #690: the USB devices and GPUs an owner may grant a machine, and why one is refused; the owner
    # decides a grant from it (an agent only files machine.attach_device, which the owner approves)
    "GET /v1/machines/{name}/devices": OVERSIGHT,
    # host grants (#186 E2): the owner alone decides what reaches the host; an agent may file the request
    # over REST (it stays pending until the owner approves), but no agent tool stands for it
    "GET /v1/host-grants": OVERSIGHT,
    "POST /v1/host-grants/requests": OVERSIGHT,
    "POST /v1/host-grants/{grant_id}/revoke": OVERSIGHT,
    "PUT /v1/physical/lockout": OVERSIGHT,
    "POST /v1/radios/{radio_id}/confirm": OVERSIGHT,
    # ---- credential: sign-in, tokens, keys, secrets, pairing
    "GET /v1/apps/{app_id}/credentials": CREDENTIAL,
    "GET /v1/apps/{app_id}/secrets": CREDENTIAL,
    "POST /v1/apps/{app_id}/secrets": CREDENTIAL,
    # Settings > AI (#33, #34): the provider key and the built-in AI's own rule are the owner's alone.
    "GET /v1/ai": CREDENTIAL,
    "POST /v1/ai/settings": CREDENTIAL,
    "POST /v1/ai/test": CREDENTIAL,
    "PUT /v1/ai/rules": OVERSIGHT,
    "GET /v1/vault/credentials": CREDENTIAL,
    "POST /v1/vault/credentials": CREDENTIAL,
    "POST /v1/vault/imports": CREDENTIAL,
    # Recovery contacts (25d, D-028): a person's way back into their own account; no agent tool, ever.
    "GET /v1/auth/recovery/contacts": CREDENTIAL,
    "POST /v1/auth/recovery/contacts": CREDENTIAL,
    "DELETE /v1/auth/recovery/contacts/{contact_id}": CREDENTIAL,
    "GET /v1/auth/recovery/settings": CREDENTIAL,
    "PUT /v1/auth/recovery/settings": CREDENTIAL,
    "GET /v1/auth/recovery/invitations": CREDENTIAL,
    "POST /v1/recovery/invites/{invite_id}/accept": CREDENTIAL,
    "GET /v1/recovery/contact": CREDENTIAL,
    "GET /v1/recovery/contact/notices": CREDENTIAL,
    "POST /v1/recovery/contact/resign": CREDENTIAL,
    # Contact-assisted and remote recovery (25e): a locked-out person's way back; never an agent tool.
    "POST /v1/auth/recovery": CREDENTIAL,
    "GET /v1/auth/recovery": CREDENTIAL,
    "GET /v1/auth/recovery/requests/{request_id}": CREDENTIAL,
    "POST /v1/auth/recovery/requests/{request_id}/code": CREDENTIAL,
    "POST /v1/auth/recovery/requests/{request_id}/cancel": CREDENTIAL,
    "POST /v1/auth/recovery/requests/{request_id}/complete/options": CREDENTIAL,
    "POST /v1/auth/recovery/requests/{request_id}/complete": CREDENTIAL,
    "GET /v1/recovery/requests": CREDENTIAL,
    "POST /v1/recovery/requests/{request_id}/vouch": CREDENTIAL,
    "POST /v1/recovery/requests/{request_id}/cancel": CREDENTIAL,
    # Legacy contacts and claims (25f): access to a person's data after death; never an agent tool.
    "GET /v1/auth/legacy/contacts": CREDENTIAL,
    "POST /v1/auth/legacy/contacts": CREDENTIAL,
    "GET /v1/auth/legacy/contacts/{contact_id}/invite": CREDENTIAL,
    "DELETE /v1/auth/legacy/contacts/{contact_id}": CREDENTIAL,
    "GET /v1/auth/legacy/invitations": CREDENTIAL,
    "GET /v1/auth/legacy/claims": CREDENTIAL,
    "GET /v1/auth/legacy/claims/{claim_id}/certificate": CREDENTIAL,
    "POST /v1/auth/legacy/claims/{claim_id}/cancel": CREDENTIAL,
    "POST /v1/auth/legacy/claims/{claim_id}/confirm": CREDENTIAL,
    "POST /v1/legacy/invites/{invite_id}/accept": CREDENTIAL,
    "GET /v1/legacy/contact": CREDENTIAL,
    "GET /v1/legacy/contact/notices": CREDENTIAL,
    "POST /v1/legacy/contact/resign": CREDENTIAL,
    "GET /v1/legacy/claims": CREDENTIAL,
    "POST /v1/legacy/claims": CREDENTIAL,
    "POST /v1/legacy/claims/{claim_id}/confirm": CREDENTIAL,
    "GET /v1/legacy/export": CREDENTIAL,
    "GET /v1/legacy/export/download": CREDENTIAL,
    "DELETE /v1/auth/app-session": CREDENTIAL,
    "POST /v1/auth/app-session": CREDENTIAL,
    "POST /v1/auth/enrol": CREDENTIAL,
    "POST /v1/auth/email/options": CREDENTIAL,
    "POST /v1/auth/email/verify": CREDENTIAL,
    "GET /v1/auth/forward": CREDENTIAL,
    "POST /v1/auth/login": CREDENTIAL,
    "POST /v1/auth/login/options": CREDENTIAL,
    "POST /v1/auth/logout": CREDENTIAL,
    "POST /v1/auth/session/lock": CREDENTIAL,  # a signed-in page locks its own browser session
    "GET /v1/auth/methods": CREDENTIAL,
    "GET /v1/auth/passkeys": CREDENTIAL,
    "POST /v1/auth/passkeys/register": CREDENTIAL,
    "POST /v1/auth/passkeys/register/options": CREDENTIAL,
    # D-028 verification levels: a person's own step-up, the owner's table and trusted key models
    "POST /v1/auth/step-up/options": CREDENTIAL,
    "POST /v1/auth/step-up": CREDENTIAL,
    "GET /v1/auth/authenticator-allowlist": CREDENTIAL,
    "DELETE /v1/auth/authenticator-allowlist/{aaguid}": CREDENTIAL,
    "GET /v1/verification-requirements": OVERSIGHT,
    "DELETE /v1/auth/passkeys/{credential_id}": CREDENTIAL,
    "POST /v1/auth/password": CREDENTIAL,
    "POST /v1/auth/recovery/options": CREDENTIAL,
    "POST /v1/auth/recovery/reset": CREDENTIAL,
    "GET /v1/auth/recovery/remote": CREDENTIAL,
    "POST /v1/auth/recovery/remote": CREDENTIAL,
    "DELETE /v1/auth/recovery/remote": CREDENTIAL,
    "POST /v1/auth/refresh": CREDENTIAL,
    "POST /v1/auth/rescue/kit": CREDENTIAL,
    "POST /v1/auth/rescue/options": CREDENTIAL,
    "POST /v1/auth/rescue/password": CREDENTIAL,  # D-046: the password stands in for a passkey until a factor exists
    "POST /v1/auth/rescue/verify": CREDENTIAL,
    "POST /v1/auth/recovery/kit": CREDENTIAL,
    "GET /v1/auth/recovery/kit/owners": CREDENTIAL,
    "POST /v1/auth/recovery/kit/password": CREDENTIAL,
    "POST /v1/auth/recovery/kit/authenticator/clear": CREDENTIAL,
    "POST /v1/auth/recovery/kit/passkeys/remove": CREDENTIAL,
    "POST /v1/auth/recovery/kit/sign-in-code": CREDENTIAL,
    "POST /v1/auth/recovery/kit/redeem": CREDENTIAL,
    "GET /v1/auth/sessions": CREDENTIAL,
    "DELETE /v1/auth/sessions/{session_id}": CREDENTIAL,
    "POST /v1/auth/setup": CREDENTIAL,
    "GET /v1/auth/setup/status": CREDENTIAL,
    "GET /v1/instance/kiosk/screen": CREDENTIAL,
    # WO-75: OneMind's own page on the box's own screen; an agent has neither a session nor a hand there.
    "GET /v1/instance/screen": PERSON,
    "POST /v1/instance/screen/open": PERSON,
    "POST /v1/system/screen-keys": WRITE,  # WO-71: a key pressed at the box itself; 404 to every other caller
    # #1769 box-screen lock: the screen itself locks, and only a person typing a password at the box unlocks it.
    "POST /v1/auth/screen/lock": CREDENTIAL,
    "POST /v1/auth/screen/unlock": CREDENTIAL,
    "POST /v1/auth/screen/handoff/unlock": CREDENTIAL,
    "POST /v1/auth/screen/handoff/open": CREDENTIAL,
    "POST /v1/auth/screen/handoff/redeem": CREDENTIAL,
    "POST /v1/auth/screen/handoff/factor": CREDENTIAL,
    "GET /v1/auth/screen/handoff/state": CREDENTIAL,
    "POST /v1/auth/screen/handoff/restart": CREDENTIAL,
    "POST /v1/auth/screen/handoff/idle": CREDENTIAL,
    "POST /v1/auth/screen/handoff/idle-active": CREDENTIAL,
    "GET /v1/auth/screen/handoff/fallback-lock": CREDENTIAL,
    "POST /v1/auth/screen/handoff/fallback-lock": CREDENTIAL,
    "POST /v1/auth/screen/handoff/cleanup": CREDENTIAL,
    "GET /v1/auth/screen/people": CREDENTIAL,  # WO-72: the names on the box's own sign-in screen, for that screen only
    "POST /v1/auth/setup/options": CREDENTIAL,
    "POST /v1/auth/setup/kit": CREDENTIAL,
    "POST /v1/auth/setup/finish": CREDENTIAL,
    "POST /v1/auth/totp/confirm": CREDENTIAL,
    "POST /v1/auth/totp/disable": CREDENTIAL,
    "POST /v1/auth/totp/recovery-codes": CREDENTIAL,  # #1735
    "POST /v1/auth/totp/setup": CREDENTIAL,
    "GET /v1/backups/kit": CREDENTIAL,
    "POST /v1/backups/kit": CREDENTIAL,
    "POST /v1/backups/kit/attach": CREDENTIAL,
    "POST /v1/backups/kit/confirm": CREDENTIAL,
    "POST /v1/backups/kit/request": CREDENTIAL,
    "POST /v1/backups/kit/{action_id}/claim": CREDENTIAL,
    "POST /v1/fabric/join-requests": CREDENTIAL,
    "GET /v1/fabric/join-requests/{request_id}": CREDENTIAL,
    "GET /v1/fabric/join-tickets": CREDENTIAL,
    "POST /v1/fabric/join-tickets": CREDENTIAL,
    "DELETE /v1/fabric/join-tickets/{ticket_id}": CREDENTIAL,
    "GET /v1/files/app-passwords": CREDENTIAL,
    "POST /v1/files/app-passwords": CREDENTIAL,
    "POST /v1/files/app-passwords/{password_id}/revoke": CREDENTIAL,
    "GET /v1/files/wopi/editor": CREDENTIAL,
    "POST /v1/files/wopi/tokens": CREDENTIAL,
    "GET /v1/plugin-trust/keys": CREDENTIAL,
    "POST /v1/plugin-trust/keys/requests": CREDENTIAL,
    "POST /v1/plugin-trust/keys/{key_id}/revoke": CREDENTIAL,
    "GET /v1/push/registrations": CREDENTIAL,
    "POST /v1/push/registrations": CREDENTIAL,
    "DELETE /v1/push/registrations/{device_id}": CREDENTIAL,
    "GET /v1/push/vapid-public-key": CREDENTIAL,
    "GET /v1/secrets/public-key": CREDENTIAL,
    "POST /v1/shares/smb/password": CREDENTIAL,
    # P-06: the owner's SSH keys and switch. Reading names who may log in; every change is the owner's alone (an agent may
    # not even request one: ssh.* types have an empty requesters set).
    "GET /v1/ssh": CREDENTIAL,
    "GET /v1/ssh/keys": CREDENTIAL,
    "POST /v1/ssh/keys": CREDENTIAL,
    "DELETE /v1/ssh/keys/{key_id}": CREDENTIAL,
    "PUT /v1/ssh": CREDENTIAL,
    # D-032: the TAK Server link. Its client certificate and the switch that sends positions off the box are the
    # owner's alone (tak.* types have an empty requesters set); the status is the owner's console. Agents read the
    # markers it brings in as `tak` assets through the data commons doors (/v1/events), like any map data.
    "GET /v1/tak/bridge": CONSOLE,
    "PUT /v1/tak/bridge": CREDENTIAL,
    "DELETE /v1/tak/bridge": CREDENTIAL,
    "POST /v1/tak/bridge/certificate": CREDENTIAL,
    "POST /v1/tak/bridge/enroll": CREDENTIAL,
    "GET /v1/tak/markers": CONSOLE,
    "POST /v1/storage/recovery-key": CREDENTIAL,
    "GET /v1/tls/ca.crt": CREDENTIAL,
    "GET /v1/tls/onemind.mobileconfig": CREDENTIAL,
    "GET /v1/tokens": CREDENTIAL,
    # share links (#237): each link secret is a bearer credential handed to someone outside the household
    "GET /v1/files/shares": CREDENTIAL,
    "POST /v1/files/shares": CREDENTIAL,
    "DELETE /v1/files/shares/{share_id}": CREDENTIAL,
    "POST /v1/tokens": CREDENTIAL,
    "DELETE /v1/tokens/{token_id}": CREDENTIAL,
    "POST /v1/tokens/{token_id}/rotate": CREDENTIAL,
    # ---- person: the signed-in person's own record
    # #693: the signed-in person's own quarantined browser downloads (an owner sees everyone's).
    "GET /v1/files/downloads": PERSON,
    "GET /v1/files/downloads/{download_id}": PERSON,
    "GET /v1/files/versions": PERSON,
    "GET /v1/files/details": PERSON,                     # a photo's camera and GPS, or a video's codecs, read in the media sandbox
    "GET /v1/photos/assets/{asset_id}/details": PERSON,  # the same, for the person's own photo (shares strip the location)
    "GET /v1/photos/pins": PERSON,                       # where the person's own photos were taken
    "GET /v1/me": PERSON,
    "PATCH /v1/me": PERSON,
    "GET /v1/me/dashboard-card": PERSON,
    "PUT /v1/me/dashboard-card": PERSON,
    "GET /v1/me/dashboard-card/events": BYTES,
    "GET /v1/me/home": PERSON,
    "GET /v1/appearance": PERSON,
    "PUT /v1/me/home": PERSON,
    "GET /v1/me/home/pages": PERSON,
    "PUT /v1/me/home/pages": PERSON,
    "GET /v1/me/spaces": PERSON,
    "PUT /v1/me/spaces": PERSON,
    "GET /v1/me/map-scenes": PERSON,
    "PUT /v1/me/map-scenes": PERSON,
    "GET /v1/me/continuity": PERSON,
    "PUT /v1/me/continuity": PERSON,
    "DELETE /v1/me/continuity": PERSON,
    "GET /v1/notifications": PERSON,
    "GET /v1/notifications/summary": PERSON,
    "GET /v1/notifications/preferences": PERSON,
    "PUT /v1/notifications/preferences": PERSON,
    "POST /v1/notifications/read-all": PERSON,
    "GET /v1/notifications/{notification_id}": PERSON,
    "POST /v1/notifications/{notification_id}/read": PERSON,
    # NOTIFY-E2E: a labelled test to the caller's own inbox, channels and phones; only a person has them (_person()).
    "POST /v1/notifications/test": PERSON,
    "GET /v1/starter-kit": SETUP,
    "GET /v1/windows": PERSON,
    "PUT /v1/windows/{window_id}": PERSON,
    # tips (#669): how-to text for a person at a screen, filtered by role, with that person's seen state;
    # routers/tips.py answers 403 to any caller that is not a person
    "GET /v1/tips": PERSON,
    "GET /v1/tips/collections": PERSON,
    "GET /v1/tips/whats-new": PERSON,
    "GET /v1/tips/{tip_id}": PERSON,
    "POST /v1/tips/{tip_id}/state": PERSON,
    # OneMind Sync for app records (D-033, docs/design/SYNC.md): a person's own devices; an agent is refused and
    # gets each app's REST read tools and request-only tools instead
    "GET /v1/sync/reminders/changes": PERSON,
    "POST /v1/sync/reminders/push": PERSON,
    # ---- shared map configuration
    "GET /v1/sites": SITE_MAP,
    "GET /v1/assets/{id}/position": SITE_MAP,  # a surveyed position; agents read assets through the asset feed
    "GET /v1/map/twin": SITE_MAP,
    "GET /v1/instance/mode": PERSON,
    "GET /v1/instance/address": PERSON,  # where a person's browser finds the apps; an agent reaches apps through its tools
    # ---- bytes: files, uploads, streams and repository protocols
    "GET /v1/backups/snapshots/{snapshot_id}/file": BYTES,
    "GET /v1/events": BYTES,
    "GET /v1/files/download": BYTES,
    "GET /v1/files/preview": BYTES,
    "GET /v1/files/recent": DOOR,
    "GET /v1/files/thumbnail": BYTES,
    "GET /v1/share/{token}/items/{index}": BYTES,
    "POST /v1/files/uploads": BYTES,
    "DELETE /v1/files/uploads/{upload_id}": BYTES,
    "GET /v1/files/uploads/{upload_id}": BYTES,
    "PATCH /v1/files/uploads/{upload_id}": BYTES,
    # WOPI (#675): the office engine's file protocol, reached only with a person's om_wopi_ token
    "GET /v1/files/wopi/files/{file_id}": BYTES,
    "POST /v1/files/wopi/files/{file_id}": BYTES,
    "GET /v1/files/wopi/files/{file_id}/contents": BYTES,
    "POST /v1/files/wopi/files/{file_id}/contents": BYTES,
    "POST /v1/machines/{name}/console": BYTES,
    "POST /v1/machines/{name}/upload": BYTES,
    "GET /v1/config/export": OVERSIGHT,  # owner-only export for private Git
    "POST /v1/config/diff": OVERSIGHT,
    "POST /v1/config/apply": OVERSIGHT,
    "GET /v1/box/bundle/preview": OVERSIGHT,  # recovery bundles are the owner's alone (BOX-EXPORT-IMPORT §8.3)
    "POST /v1/box/exports": OVERSIGHT,
    "GET /v1/box/exports/{export_id}/file": OVERSIGHT,
    "POST /v1/box/imports/inspect": OVERSIGHT,
    "POST /v1/box/imports": OVERSIGHT,
    "GET /v1/metrics": BYTES,
    "POST /v1/migrate/repo/{plan_id}": BYTES,
    "POST /v1/migrate/repo/{plan_id}/": BYTES,
    "GET /v1/migrate/repo/{plan_id}/config": BYTES,
    "POST /v1/migrate/repo/{plan_id}/config": BYTES,
    "GET /v1/migrate/repo/{plan_id}/{typ}/": BYTES,
    "DELETE /v1/migrate/repo/{plan_id}/{typ}/{name}": BYTES,
    "GET /v1/migrate/repo/{plan_id}/{typ}/{name}": BYTES,
    "POST /v1/migrate/repo/{plan_id}/{typ}/{name}": BYTES,
    "GET /v1/photos/assets/{asset_id}/content": BYTES,
    "GET /v1/photos/assets/{asset_id}/thumbnail": BYTES,
    "POST /v1/photos/uploads": BYTES,
    "PATCH /v1/photos/uploads/{upload_id}": BYTES,
    "PUT /v1/sync/chunks/{chunk_hash}": BYTES,
    # ---- door: routes that are doors of their own
    "GET /healthz": DOOR,
    "GET /v1/instance/dev-layer": DOOR,  # open probe like /healthz: whether lab dev code runs, for the DEV banner
    "DELETE /mcp": DOOR,
    "GET /mcp": DOOR,
    "POST /mcp": DOOR,
    "GET /openapi.json": DOOR,
    "GET /signin": DOOR,
    "POST /v1/plugins/{plugin_id}/tools/{tool_name}": DOOR,
    "GET /v1/protocol": DOOR,
    "GET /v1/share/{token}": DOOR,
    "GET /v1/share/targets": DOOR,
    "GET /v1/share/types": DOOR,
    "GET /v1/surfaces": DOOR,
    "GET /v1/sync/changes": DOOR,
    "POST /v1/sync/chunks/missing": DOOR,
    "POST /v1/sync/commit": DOOR,
    "POST /v1/sync/delete": DOOR,
    "GET /v1/sync/versions": DOOR,
    "GET /{full_path:path}": DOOR,
    # ---- write: direct changes; agents file requests instead
    "POST /v1/alerts/{alert_id}/ack": WRITE,
    "POST /v1/alerts/{alert_id}/fix": WRITE,
    "POST /v1/alerts/{alert_id}/resolve": WRITE,
    "PUT /v1/apps/{app_id}/access": WRITE,
    "POST /v1/automation/pause": WRITE,
    "POST /v1/automation/resume": WRITE,
    "POST /v1/automation/rules": WRITE,
    "DELETE /v1/automation/rules/{rule_id}": WRITE,
    "PATCH /v1/automation/rules/{rule_id}": WRITE,
    "POST /v1/automation/rules/{rule_id}/disable": WRITE,
    "POST /v1/automation/rules/{rule_id}/dry-run": WRITE,
    "POST /v1/automation/rules/{rule_id}/enable": WRITE,
    "POST /v1/backups/content": WRITE,
    "POST /v1/backups/destinations": WRITE,
    "DELETE /v1/backups/destinations/{dest_id}": WRITE,
    "POST /v1/backups/runs": WRITE,
    "POST /v1/backups/verify": WRITE,
    "POST /v1/browsers/{app_id}/profile/reset": WRITE,
    "POST /v1/browsers/{app_id}/session": WRITE,
    "POST /v1/browsers/{app_id}/session/close": WRITE,
    "GET /v1/connectors/{provider}": OVERSIGHT,
    "POST /v1/connectors/{provider}/start": OVERSIGHT,
    "POST /v1/connectors/{provider}/sync": OVERSIGHT,
    # The scheduled GitHub Issues archive (#1432) is the same owner-only connector console (actions:approve).
    "GET /v1/connectors/github/offline-backup": OVERSIGHT,
    "PUT /v1/connectors/github/offline-backup": OVERSIGHT,
    "GET /v1/custom-apps": OVERSIGHT,  # repository URLs and deploy history are the owner's; an agent requests app.install
    "GET /v1/custom-apps/{app_id}": OVERSIGHT,
    "GET /v1/apps/{app_id}/risk": OVERSIGHT,  # the approver's risk card (Market 3.0 task 4); an agent only asks, never approves
    "GET /v1/kits": OVERSIGHT,  # Market 3.0 task 13: kits list member apps with their risk level
    "GET /v1/kits/{kit_id}": OVERSIGHT,
    "POST /v1/kits/{kit_id}/install": WRITE,  # files kit.install; an agent files the same with request_action (type kit.install)
    "POST /v1/custom-apps/plan": OVERSIGHT,  # fetches a repository: an owner act, an agent only requests the install
    "POST /v1/custom-apps/{app_id}/rollback": OVERSIGHT,
    "POST /v1/deploy/compose/plan": OVERSIGHT,  # Market 2.0: pins images and records a revision; an owner act
    "POST /v1/deploy/helm/plan": OVERSIGHT,  # renders a chart in a Job and records a revision; an owner act
    "POST /v1/deploy/image/plan": OVERSIGHT,  # one-step image install: pins the image and records a revision; an owner act
    "POST /v1/market/updates/propose": OVERSIGHT,  # files app.update requests now; the box does it on a timer anyway
    "POST /v1/studio/plan": OVERSIGHT,  # preparing and scanning an install candidate is an owner action
    "POST /v1/domains": WRITE,
    "DELETE /v1/domains/hosts/{hostname}": WRITE,
    "DELETE /v1/domains/{domain}": WRITE,
    "POST /v1/domains/{domain}/check": WRITE,
    "POST /v1/domains/{domain}/hosts": WRITE,
    "GET /v1/family/editor": OVERSIGHT,
    "PUT /v1/family/apps/{app_id}": WRITE,
    "PUT /v1/family/profiles/{user_id}": WRITE,
    "POST /v1/files/grants": WRITE,
    "DELETE /v1/files/grants/{grant_id}": WRITE,
    "POST /v1/files/ops": WRITE,
    "POST /v1/os/rollouts/{rollout_id}/cancel": WRITE,
    "PUT /v1/files/quotas/{person_id}": WRITE,
    "POST /v1/files/requests/{request_id}/cancel": WRITE,
    "POST /v1/files/trash/empty": WRITE,
    "POST /v1/files/downloads/{download_id}/release": WRITE,
    "DELETE /v1/files/downloads/{download_id}": WRITE,
    "PUT /v1/instance/kiosk": WRITE,
    "GET /v1/system/display": CONSOLE,
    "GET /v1/system/sound": CONSOLE,  # WO-91: the output of the box's own screen, owner only
    "PUT /v1/system/display": WRITE,  # I17: the owner's screen settings
    "PUT /v1/instance/mode": WRITE,
    "PUT /v1/instance/name": WRITE,
    "POST /v1/system/time/zone": WRITE,  # P-04: files a time zone change; only an owner approves it
    "POST /v1/machines/disable": WRITE,
    "POST /v1/machines/enable": WRITE,
    "POST /v1/migrate/plans": WRITE,
    "POST /v1/migrate/plans/{plan_id}/copy": WRITE,
    "POST /v1/migrate/plans/{plan_id}/cutover": WRITE,
    "POST /v1/migrate/plans/{plan_id}/import": WRITE,
    "POST /v1/migrate/plans/{plan_id}/revert": WRITE,
    "POST /v1/notifications/channels": WRITE,
    "DELETE /v1/notifications/channels/{channel_id}": WRITE,
    "PATCH /v1/notifications/channels/{channel_id}": WRITE,
    "POST /v1/notifications/channels/{channel_id}/test": WRITE,
    "PUT /v1/notifications/sources/{source_id}": WRITE,
    "POST /v1/onboarding/restore/apps": WRITE,
    "POST /v1/onboarding/restore/candidates": WRITE,
    "POST /v1/onboarding/restore/copy": WRITE,
    "POST /v1/backups/copies": WRITE,
    "PUT /v1/onboarding/settings": WRITE,
    "POST /v1/photos/sources": WRITE,
    "PUT /v1/settings/photos": WRITE,
    "GET /v1/settings/photos": CONSOLE,  # the owner's Photos switch; an agent files app.enable/app.disable instead
    "POST /v1/photos/sources/{source_id}/check": WRITE,
    "POST /v1/plugins/{plugin_id}/settings": WRITE,
    "POST /v1/restores": WRITE,
    "POST /v1/share": WRITE,
    "POST /v1/shares/smb/{share_id}/stop": WRITE,
    "POST /v1/sites": WRITE,
    "PUT /v1/assets/{id}/position": WRITE,
    "PUT /v1/map/twin/places/{key}": WRITE,
    "DELETE /v1/map/twin/places/{key}": WRITE,
    "POST /v1/storage/actions": WRITE,
    "GET /v1/storage/network": CONSOLE,  # which NAS the owner uses: the owner's alone
    "GET /v1/storage/network/requests/{action_id}": OVERSIGHT,  # the exact target, for the owner who approves it
    "POST /v1/storage/network": WRITE,
    "POST /v1/storage/network/{location_id}/disconnect": WRITE,
    "POST /v1/storage/plans": WRITE,
    "POST /v1/storage/removable/{name}/eject": WRITE,
    "POST /v1/system/actions": WRITE,
    "PUT /v1/os/settings": WRITE,
    "PUT /v1/update-policy": WRITE,
    "POST /v1/update-policy/resume": WRITE,
    # App pipeline step 4: the switch makes a standing approval for two box automations (approval policies are a
    # person's alone); its view lists that rule, so it stays with the switch.
    "GET /v1/update-policy/auto-update": OVERSIGHT,
    "PUT /v1/update-policy/auto-update": OVERSIGHT,
    "POST /v1/users": WRITE,
    "POST /v1/users/invites": WRITE,
    "POST /v1/users/{user_id}/invite": WRITE,
    "POST /v1/users/invites/{action_id}/claim": CREDENTIAL,
    "PATCH /v1/users/{user_id}": WRITE,
    "POST /v1/users/{user_id}/disable": WRITE,
    # ---- fleet: OS versions and staged rollouts
    "GET /v1/os/fleet": FLEET,
    "GET /v1/os/rollouts": FLEET,
    "GET /v1/os/rollouts/{rollout_id}": FLEET,
    # ---- classified 2026-11-23 (hand-off gate): routes that landed without an entry
    "GET /v1/auth/approver-keys": CREDENTIAL,
    "POST /v1/auth/approver-keys": CREDENTIAL,
    "POST /v1/auth/approver-keys/attestation-challenge": CREDENTIAL,
    "DELETE /v1/auth/approver-keys/{key_id}": CREDENTIAL,
    "GET /v1/me/devices": PERSON,
    "DELETE /v1/me/devices/{device_id}": PERSON,
    "GET /v1/sync/locks": DOOR,
    "POST /v1/sync/locks": DOOR,
    "POST /v1/sync/locks/{lock_id}/refresh": DOOR,
    "DELETE /v1/sync/locks/{lock_id}": DOOR,
    "POST /v1/bridges/{bridge_id}/events": DOOR,
    "GET /v1/bridges": CONSOLE,
    "GET /v1/bridges/{bridge_id}": CONSOLE,
    "GET /v1/bridges/{bridge_id}/latest": CONSOLE,
    "GET /v1/integrations": CONSOLE,
    "GET /v1/integrations/devices": CONSOLE,
    "GET /v1/integration-devices": CONSOLE,
    "GET /v1/integration-devices/cot": CONSOLE,
    "PUT /v1/integration-devices/{device_id}": WRITE,
    "POST /v1/integration-devices/{device_id}/telemetry": WRITE,
    "DELETE /v1/integration-devices/{device_id}": WRITE,
    "GET /v1/integration-devices/{device_id}/commands": DOOR,
    "POST /v1/integration-devices/{device_id}/commands/claim": DOOR,
    "POST /v1/integration-devices/{device_id}/commands/{action_id}/ack": DOOR,
    "GET /v1/engine": CONSOLE,
    "GET /v1/system/services/{unit}/logs": CONSOLE,
    "GET /v1/system/keyboard": CONSOLE,
    # desktop apps (#1097): owner-only list and Flathub search; launching starts a program on the box
    "GET /v1/desktop-apps": CONSOLE,
    "GET /v1/desktop-apps/search": CONSOLE,
    "POST /v1/desktop-apps/{app_id}/launch": WRITE,
    "GET /v1/system/journal": CONSOLE,
    "GET /v1/system/ups": CONSOLE,
    "GET /v1/system/position": CONSOLE,  # I2: the box's own GNSS position, read only
    "GET /v1/storage/housekeeping": CONSOLE,
    "GET /v1/system/time": CONSOLE,  # P-04: the hub's zone and clock sync state, owner only
    "GET /v1/system/hardware-keys": CONSOLE,  # I27: the TPM's PCR 7, security keys and NVMe sanitize support; owner only, read only
    "POST /v1/network/check": CONSOLE,  # I26: ten probes from the box to a target; owner only, audited, changes nothing
    "GET /v1/network/wifi": CONSOLE,  # Nearby networks are visible only to owners.
    "GET /v1/network/firewall": CONSOLE,  # P-09: the live host firewall explained, owner only, read only
    "GET /v1/fabric/events": CONSOLE,  # N3 (#620): the NATS system account's sign-ins and refusals, audit:read
    "POST /v1/bridges/{bridge_id}/resume": WRITE,
    "POST /v1/system/keyboard": WRITE,
    "POST /v1/system/services/{unit}/restart": WRITE,
    "PUT /v1/mesh/settings": WRITE,
    # Desktop app updates from the owner's box: signed release bytes for the app's own updater, not a tool result.
    "GET /v1/desktop/update/{channel}/{platform}": DOOR,
    "GET /v1/desktop/update/files/{channel}/{name}": BYTES,
    # People's phones and laptops (NETWORKING §5.5): adding one hands out a mesh key, removing one is device
    # trust. An agent never requests, lists, collects or revokes them; it reads the mesh through get_mesh.
    "GET /v1/mesh/devices": CREDENTIAL,
    "POST /v1/mesh/devices": CREDENTIAL,
    "DELETE /v1/mesh/devices/{device_id}": CREDENTIAL,
    "POST /v1/mesh/devices/key": CREDENTIAL,
    "DELETE /v1/mesh/devices/key/{action_id}": CREDENTIAL,
    "POST /v1/mesh/device-keys": CREDENTIAL,  # G10: a one-time mesh key for the owner's own device
    "GET /v1/mesh/reach": CREDENTIAL,
    # Dictation (mic audio in, words out), the box's voice, the phone's terminal report and phone nodes are the owner's
    # own devices and voice: no agent tool for any of them (an agent never listens through a microphone or speaks for a person).
    "GET /v1/dictation": PERSON,
    "GET /v1/dictation/history": PERSON,
    "PUT /v1/dictation/model": WRITE,
    "POST /v1/dictation/transcribe": PERSON,
    "POST /v1/legacy/speak": PERSON,
    "POST /v1/ssh/sessions": CREDENTIAL,  # the phone's own terminal session report; an owner's audit line
    "GET /v1/phone-nodes": FLEET,
    "POST /v1/phone-nodes/{phone_id}/sensor-requests": FLEET,
    "GET /v1/me/phone-node/requests": PERSON,
    "POST /v1/me/phone-node/requests/{request_id}": PERSON,
    "PUT /v1/me/phone-node": PERSON,
    "POST /v1/mesh/reach": WRITE,
    "POST /v1/mesh/reach/test": CONSOLE,  # the live reach test probes the router and the box from inside, owner only
    # P-09 part 2: an owner allow rule (LAN or mesh only) reverts unless confirmed; owner writes, never an agent tool
    "POST /v1/network/firewall/allow": WRITE,
    "POST /v1/network/firewall/allow/{rule_id}/confirm": WRITE,
    "DELETE /v1/network/firewall/allow/{rule_id}": WRITE,
    "POST /v1/network/wifi/join": WRITE,
    "POST /v1/network/wifi/keep": WRITE,
    "PUT /v1/network/{iface}": WRITE,
    "POST /v1/network/{iface}/confirm": WRITE,
    # ---- data commons (#615): the commons is itself the grant-checked door; grants are the owner's oversight
    "GET /v1/data/classes": DOOR,
    "GET /v1/data/classes/{data_class}": DOOR,
    "GET /v1/data/classes/{data_class}/records": DOOR,
    "POST /v1/data/classes/{data_class}/records": DOOR,
    "GET /v1/data/classes/{data_class}/stream": DOOR,
    "GET /v1/data/grants": OVERSIGHT,
    "DELETE /v1/data/grants/{grant_id}": OVERSIGHT,
    # ---- agent browser (#694): its own door with a per-site and per-step owner approval; removing a site is oversight
    "GET /v1/agent-browser/sites": DOOR,
    "POST /v1/agent-browser/sites": DOOR,
    "DELETE /v1/agent-browser/sites/{site_id}": OVERSIGHT,
    "GET /v1/agent-browser": DOOR,
    "GET /v1/agent-browser/sessions": DOOR,
    "POST /v1/agent-browser/sessions": DOOR,
    "DELETE /v1/agent-browser/sessions/{session_id}": DOOR,
    "POST /v1/agent-browser/sessions/{session_id}/visit": DOOR,
}

# Routes that are to get a generated tool (#632 and the area issues). A ratchet: it may only shrink, and
# tests/test_surfaces.py holds the frozen snapshot it must stay inside.
AWAITING_TOOL: frozenset[str] = frozenset({
    "GET /v1/agents",
    "GET /v1/agents/{name}",
    "GET /v1/apps/{app_id}",
    "GET /v1/apps/{app_id}/access",
    "GET /v1/apps/{app_id}/dependencies",
    "GET /v1/apps/{app_id}/exposure",
    "GET /v1/apps/{app_id}/host-ports",
    "GET /v1/apps/{app_id}/metrics",
    "GET /v1/apps/{app_id}/owner-override",
    "GET /v1/apps/{app_id}/placement",
    "GET /v1/apps/{app_id}/plan",
    "GET /v1/apps/{app_id}/settings",
    "GET /v1/audit/events/{seq}",
    "GET /v1/audit/verify",
    "GET /v1/automation/rules",
    "GET /v1/automation/rules/{rule_id}",
    "GET /v1/automation/runs",
    "GET /v1/automation/schedules",
    "GET /v1/automation/state",
    "GET /v1/backups/content",
    "GET /v1/backups/destinations",
    "GET /v1/backups/runs/{run_id}",
    "GET /v1/backups/snapshots/{snapshot_id}",
    "GET /v1/backups/snapshots/{snapshot_id}/tree",
    "GET /v1/backups/verifications",
    "GET /v1/domains",
    "GET /v1/fabric",
    "GET /v1/family/apps/{app_id}",
    "GET /v1/family/profiles/{user_id}",
    "GET /v1/files/grants",
    "GET /v1/files/list",
    "GET /v1/files/quotas",
    "GET /v1/files/requests",
    "GET /v1/files/requests/{request_id}",
    "GET /v1/files/roots",
    "GET /v1/files/trash",
    "GET /v1/instance/kiosk",
    "GET /v1/instance/name",
    "GET /v1/machines/capabilities",
    "GET /v1/machines/{name}/snapshots",
    "GET /v1/migrate/plans",
    "GET /v1/migrate/plans/{plan_id}",
    "GET /v1/migrate/plans/{plan_id}/helper",
    "GET /v1/monitoring/summary",
    "GET /v1/network",
    "GET /v1/nodes/{node_id}/metrics",
    "GET /v1/nodes/{node_id}/wake",
    "GET /v1/notifications/channels",
    "POST /v1/notifications/send",
    "GET /v1/notifications/sources",
    "GET /v1/onboarding/settings",
    "GET /v1/onboarding/state",
    "GET /v1/os/about",
    "GET /v1/photos/library",
    "GET /v1/photos/sources/{source_id}/coverage",
    "GET /v1/photos/sources/{source_id}/receipts",
    "GET /v1/physical/lockout",
    "POST /v1/plans",
    "GET /v1/plugins",
    "GET /v1/plugins/{plugin_id}",
    "GET /v1/plugins/{plugin_id}/settings",
    "GET /v1/plugins/{plugin_id}/tools",
    "GET /v1/radios",
    "GET /v1/restores",
    "GET /v1/restores/{restore_id}",
    "GET /v1/search",
    "GET /v1/series",
    "GET /v1/shares/smb",
    "GET /v1/sources",
    "GET /v1/sources/{source_id}",
    "GET /v1/storage/devices",
    "GET /v1/storage/operations/{action_id}",
    "GET /v1/subjects",
    "GET /v1/subjects/check",
    "GET /v1/system-apps",
    "GET /v1/system/controls",
    "GET /v1/system/diagnostics",
    "GET /v1/system/services",
    "GET /v1/tls",
    "GET /v1/update-policy/dry-run",
    "GET /v1/usage",
    "GET /v1/users",
})

# The read areas #632 names, each with the routes that read it. tests/test_mcp_read_tools.py fails when an area
# has no tool, or when one of its routes is neither a tool nor listed above with its reason.
READ_AREAS: dict[str, tuple[str, ...]] = {
    "backups": ("GET /v1/backups/status", "GET /v1/backups/runs", "GET /v1/backups/runs/{run_id}",
                "GET /v1/backups/snapshots", "GET /v1/backups/snapshots/{snapshot_id}",
                "GET /v1/backups/snapshots/{snapshot_id}/tree", "GET /v1/backups/verifications",
                "GET /v1/backups/destinations", "GET /v1/backups/content", "GET /v1/backups/apps/{app_id}"),
    "os_updates": ("GET /v1/os/updates", "GET /v1/os/updates/history", "GET /v1/os/about"),
    "files_metadata": ("GET /v1/files/stat", "GET /v1/files/list", "GET /v1/files/roots"),
    "machines": ("GET /v1/machines", "GET /v1/machines/{name}", "GET /v1/machines/{name}/snapshots",
                 "GET /v1/machines/capabilities"),
    "storage": ("GET /v1/storage", "GET /v1/storage/devices", "GET /v1/storage/operations/{action_id}"),
    "alerts": ("GET /v1/alerts", "GET /v1/alerts/{alert_id}"),
    "settings": ("GET /v1/update-policy", "GET /v1/update-policy/dry-run", "GET /v1/onboarding/settings"),
    "logs": ("GET /v1/apps/{app_id}/logs", "GET /v1/system/diagnostics"),
}
