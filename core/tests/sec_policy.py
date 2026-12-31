# SPDX-License-Identifier: Apache-2.0
"""THE authorization policy table: every gateway route x every principal kind -> expected status.
Part of board item CORE-SEC-11 (security suite).

test_route_authz.py (the matrix half) enumerates the live app's routes (app.routes) and runs one request per cell.
A route with no row here fails the suite, so a new endpoint cannot ship without someone writing
down who may call it. A row whose route is not on this tree yet carries `pending` (the stream that
adds it); its cells skip until the route exists and then run with the statuses below.

Each cell is one of:
- an int: the exact HTTP status;
- a frozenset of ints: any of these (used only for kinds that do not exist yet, where the contract
  fixes the outcome class but not the code);
- DECIDE: the contract leaves it to the stream that creates the kind. The cell fails as soon as
  the kind exists, so that stream writes the status down here.

Sources: contract §3 (who may call each v0 route), §11.2-§11.3 (agent principals, /mcp), §12.1
(principal kinds), §12.6 (roles, scopes, tokens, sharing). Column meanings: sec_world.DESCRIBE.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import sec_world as w
from onemind_core.natsconf import new_user_key
from onemind_core.spaces import default_spaces
from sec_world import IDENTITY_STREAM, KINDS

DECIDE = "decide"
DENIED = frozenset({401, 403})
NOT_2XX = frozenset({401, 403, 404, 405})


@dataclass(frozen=True)
class Row:
    expect: dict[str, int | frozenset[int] | str]
    probe: Callable
    why: str
    pending: str | None = None
    # Known defects, kind -> reason. Those cells are strict xfail: they fail loudly once fixed,
    # so the marker is removed in the fixing PR.
    gaps: dict[str, str] | None = None
    # The scheme a 401 offers in WWW-Authenticate (the restic data plane takes Basic, everything else Bearer).
    challenge: str = "bearer"


def cells(default, **over) -> dict:
    """Every column set to `default`, then the overrides (python names: app_agent -> app-agent)."""
    out = {k: default for k in KINDS}
    for k, v in over.items():
        k = k.replace("_", "-")
        assert k in out, f"unknown principal kind {k}"
        out[k] = v
    if "teen" not in over:
        out["teen"] = out["child"]  # FAM-01: a teen holds the same API scopes as a child; rows override with teen=
    return out


GONE = dict(none=401, expired=401, revoked=401, revoked_agent=401)  # no valid credential: 401 first
OPEN = cells(200)
# §3 "any principal". A household child has only instance:read, apps:read, notifications:read and
# alerts:read (§12.6 role defaults), so the reads it lacks are 403.
ANY_PRINCIPAL = cells(200, **GONE, plugin=DECIDE, automation=DECIDE, node=DECIDE)
CHILD_CANNOT = cells(200, **GONE, child=403, plugin=DECIDE, automation=DECIDE, node=DECIDE)
# §3: owner or agent may request; §12.1: a node requests only node.join, never app actions.
REQUEST = cells(403, **GONE, owner=201, agent=201, app_agent=201, plugin=DECIDE, automation=DECIDE, node=DENIED)
# §3 and §12.1: only a person with role owner approves or denies. Everybody else, always.
OWNER_ONLY = cells(403, **GONE, owner=200, plugin=DENIED, automation=DENIED, node=DENIED)
# §11.3: kind agent only, anything else 403.
AGENTS_ONLY = cells(403, **GONE, agent=200, app_agent=200, plugin=DENIED, automation=DENIED, node=DENIED)
# GET/DELETE /mcp: no server stream and no sessions (405) once authenticated.
MCP_OTHER = cells(405, **GONE, child=403, plugin=NOT_2XX, automation=NOT_2XX, node=NOT_2XX)

POLICY: dict[tuple[str, str], Row] = {
    # ---- open (§3: only /healthz and /openapi.json; the dashboard shell is static) ------------------
    ("GET", "/healthz"): Row(OPEN, w.p_static("/healthz"), "§3 open health check"),
    ("GET", "/v1/instance/name"): Row(OPEN, w.p_static("/v1/instance/name"), "the box name alone, so the sign-in page can show it"),
    ("GET", "/v1/instance/dev-layer"): Row(OPEN, w.p_static("/v1/instance/dev-layer"), "whether lab dev code runs (fixed part names only), so every screen incl. sign-in shows the DEV banner"),
    ("GET", "/v1/protocol"): Row(OPEN, w.p_static("/v1/protocol"), "protocol generations served (#697), so an app too old to sign in can say Update needed"),
    ("GET", "/openapi.json"): Row(OPEN, w.p_static("/openapi.json"), "§3 OpenAPI is published"),
    ("HEAD", "/openapi.json"): Row(OPEN, w.p_static("/openapi.json"), "§3 OpenAPI is published"),
    ("GET", "/{full_path:path}"): Row(OPEN, w.p_static("/"), "§3 static dashboard with SPA fallback"),
    # ---- reads (§3) ---------------------------------------------------------------------------------
    ("GET", "/v1/instance/address"): Row(ANY_PRINCIPAL, w.p_static("/v1/instance/address"),
                                         "the box's own .local name and nothing else, for every role: instance:read, like /v1/instance"),
    ("GET", "/v1/instance"): Row(ANY_PRINCIPAL, w.p_static("/v1/instance"), "§3; §12.6 instance:read for all"),
    ("GET", "/v1/nodes"): Row(CHILD_CANNOT, w.p_static("/v1/nodes"), "§3; §12.6 child has no nodes:read"),
    ("GET", "/v1/nodes/{node_id}"): Row(CHILD_CANNOT, w.p_node, "§3; §12.6 child has no nodes:read"),
    ("GET", "/v1/nodes/{node_id}/wake"): Row(CHILD_CANNOT, lambda world: w.Req(f"/v1/nodes/{world.heartbeat()}/wake"),
                                             "#251 wake availability only; nodes:read, no actuation"),
    ("GET", "/v1/apps"): Row(ANY_PRINCIPAL, w.p_static("/v1/apps"), "§3; §12.6 apps:read (shared apps for a child)"),
    ("GET", "/v1/app-state"): Row(ANY_PRINCIPAL, w.p_static("/v1/app-state"),
                                  "Market 3.0: which app runs where, apps:read like the Market list; no handler role check"),
    ("GET", "/v1/actions"): Row(CHILD_CANNOT, w.p_static("/v1/actions"), "§3; §12.6 child has no actions:read"),
    ("GET", "/v1/actions/{action_id}"): Row(CHILD_CANNOT, w.p_action, "§3; §12.6 child has no actions:read"),
    # ---- the approval path (§3, §11.2: AI requests, a person approves) -------------------------------
    ("POST", "/v1/actions"): Row(REQUEST, w.p_request, "§3 owner or agent requests"),
    ("POST", "/v1/actions/{action_id}/approve"): Row(OWNER_ONLY, w.p_approve, "§3 owner only; agents 403"),
    ("POST", "/v1/actions/{action_id}/deny"): Row(OWNER_ONLY, w.p_deny, "§3 owner only"),
    # ---- MCP (§11.3) ----------------------------------------------------------------------------------
    ("POST", "/mcp"): Row(AGENTS_ONLY, w.p_mcp_ping, "§11.3 kind agent only"),
    ("GET", "/mcp"): Row(MCP_OTHER, w.p_static("/mcp"), "§11.3 no server-initiated stream"),
    ("DELETE", "/mcp"): Row(MCP_OTHER, w.p_static("/mcp"), "§11.3 no sessions to end"),
}

# ---- household identity: feat/identity (PR #41) --------------------------------------------------------
# Static-file principals keep v0 behaviour (§12.6 lists them read-only, source: file) and hold no
# session, so the routes that change sign-in credentials refuse them; the child and expired columns
# are household accounts. Objects of other people answer 404 (no existence oracle).
ID = IDENTITY_STREAM
SIGNED_IN = ANY_PRINCIPAL
ACCOUNT_ADMIN = cells(403, **GONE, owner=200, plugin=DENIED, automation=DENIED, node=DENIED)
NO_AUDIT = ("finding in feat/identity (PR #41): this 403 writes no authz.denied audit record "
            "(contract §3: every decision is audited)")
STATIC_TOKENS = ("owner", "adult", "guest", "agent", "app-agent")
UNAUDITED = {k: NO_AUDIT for k in STATIC_TOKENS}
PENDING_DENY = dict(plugin=DENIED, automation=DENIED, node=DENIED)


def own_credentials(child: int) -> dict:
    """Routes that change the caller's own sign-in credentials: a session only (§12.6, H-16)."""
    return cells(403, **GONE, child=child, **PENDING_DENY)


def others_objects(owner: int, child: int = 404) -> dict:
    """Another person's session or token: the owner acts, the rest cannot even see it."""
    return cells(404, **GONE, owner=owner, child=child, **PENDING_DENY)


POLICY |= {
    ("POST", "/v1/auth/setup"): Row(cells(401), w.p_setup, "D-034: screen-equipped setup requires the on-box code", ID),
    ("GET", "/v1/auth/setup/status"): Row(OPEN, w.p_static("/v1/auth/setup/status"), "D-034 public first-run state", ID),
    ("POST", "/v1/auth/setup/options"): Row(cells(200, child=409, expired=409), w.p_static("/v1/auth/setup/options"),
                                             "D-034 public LAN proof; 409 once there is an owner", ID),
    ("POST", "/v1/auth/setup/kit"): Row(own_credentials(409), w.p_static("/v1/auth/setup/kit"),
                                         "D-034 pending owner only", ID),
    ("POST", "/v1/auth/setup/finish"): Row(own_credentials(409), lambda world: w.Req("/v1/auth/setup/finish", json={
        "saved": True, "method": "download", "recovery_code": "probe"}), "D-034 pending owner confirms the kit", ID),
    ("POST", "/v1/auth/recovery/options"): Row(OPEN, w.p_recovery_options,
                                                "D-034 public LAN proof; no account data is returned", ID),
    ("POST", "/v1/auth/recovery/reset"): Row(cells(401), lambda world: w.Req("/v1/auth/recovery/reset", json={
        "challenge_id": "missing", "box_code": "123456", "recovery_code": "probe", "new_password": "new local password"}),
        "D-034 both the screen and recovery kit code are required", ID),
    ("GET", "/v1/auth/recovery/remote"): Row(own_credentials(403), w.p_static("/v1/auth/recovery/remote"),
                                             "D-034 a signed-in owner may read their remote recovery status", ID),
    ("POST", "/v1/auth/recovery/remote"): Row(own_credentials(403), lambda world: w.Req("/v1/auth/recovery/remote", json={
        "recovery_code": "probe"}), "D-034 remote recovery needs an owner session with L1 and a kit code", ID),
    ("DELETE", "/v1/auth/recovery/remote"): Row(own_credentials(403), w.p_static("/v1/auth/recovery/remote"),
                                                "D-034 a signed-in owner may cancel their remote recovery", ID),
    ("POST", "/v1/auth/email/options"): Row(own_credentials(409), w.p_static("/v1/auth/email/options"),
                                            "D-034 verify an address from its account's own session", ID),
    ("POST", "/v1/auth/email/verify"): Row(own_credentials(401), lambda world: w.Req("/v1/auth/email/verify", json={
        "challenge_id": "missing", "code": "123456"}), "D-034 bind address confirmation to the same session", ID),
    ("POST", "/v1/auth/login/options"): Row(OPEN, w.p_static("/v1/auth/login/options"), "§12.6 anyone", ID),
    ("POST", "/v1/auth/login"): Row(OPEN, w.p_login, "§12.6 anyone, by password", ID),
    ("POST", "/v1/auth/enrol"): Row(cells(201), w.p_enrol, "§12.6 anyone holding an enrolment code", ID),
    ("POST", "/v1/auth/refresh"): Row(OPEN, w.p_refresh, "§12.6 anyone holding a refresh token", ID),
    ("POST", "/v1/auth/logout"): Row(cells(409, **GONE, child=204, plugin=NOT_2XX | {409}, automation=NOT_2XX | {409},
                                           node=NOT_2XX | {409}), w.p_static("/v1/auth/logout"),
                                     "§12.6 the session; a token is not a session (409 not_a_session)", ID),
    ("POST", "/v1/auth/session/lock"): Row(cells(409, **GONE, plugin=NOT_2XX | {409}, automation=NOT_2XX | {409},
                                                 node=NOT_2XX | {409}), w.p_static("/v1/auth/session/lock"),
                                           "§12.6 a browser session locks itself; a bearer is not one (409)", ID),
    ("GET", "/v1/auth/sessions"): Row(SIGNED_IN, w.p_static("/v1/auth/sessions"), "§12.6 own; owner all", ID),
    # Worklist 60: the box screen's lock. The probes come from the LAN, not the box: locking takes an owner there
    # (the screen's own idle timer locks over loopback with no credential), and unlocking is refused away from the box
    # whoever asks (the password in the body is the only credential, and only at the box).
    ("POST", "/v1/auth/screen/lock"): Row(cells(403, **GONE, owner=200, plugin=DENIED, automation=DENIED, node=DENIED),
                                          w.p_static("/v1/auth/screen/lock"), "worklist 60: an owner, or the box itself", ID),
    ("POST", "/v1/auth/screen/unlock"): Row(cells(403), lambda world: w.Req("/v1/auth/screen/unlock", json={"password": "probe"}),
                                            "worklist 60: at the box only, by password", ID),
    ("POST", "/v1/auth/screen/handoff/unlock"): Row(cells(401),
        lambda world: w.Req("/v1/auth/screen/handoff/unlock", json={"username": "probe", "password": "probe"}),
        "WO-73: only the native screen peer may request a grant", ID),
    ("POST", "/v1/auth/screen/handoff/open"): Row(cells(401), w.p_static("/v1/auth/screen/handoff/open"),
        "WO-73: only the native screen peer may confirm its unlock", ID),
    ("POST", "/v1/auth/screen/handoff/redeem"): Row(cells(401), w.p_static("/v1/auth/screen/handoff/redeem"),
        "WO-73: only the local screen browser may present a one-time grant", ID),
    ("POST", "/v1/auth/screen/handoff/factor"): Row(cells(401), w.p_static("/v1/auth/screen/handoff/factor"),
        "WO-73: only the screen's originating browser with its pending factor cookie", ID),
    ("POST", "/v1/auth/screen/handoff/idle"): Row(cells(404),
        lambda world: w.Req("/v1/auth/screen/handoff/idle", json={"minutes": 5}),
        "WO-73: verified current desktop screen cookie with CSRF", ID),
    ("POST", "/v1/auth/screen/handoff/idle-active"): Row(cells(404),
        lambda world: w.Req("/v1/auth/screen/handoff/idle-active", json={"profile": "a" * 32, "seconds": 300}),
        "WO-73: acknowledgement from a program owned by the local screen account", ID),
    ("GET", "/v1/auth/screen/handoff/fallback-lock"): Row(cells(404),
        w.p_static("/v1/auth/screen/handoff/fallback-lock"), "WO-73: assess a failed handoff for this local screen only", ID),
    ("POST", "/v1/auth/screen/handoff/fallback-lock"): Row(cells(404),
        w.p_static("/v1/auth/screen/handoff/fallback-lock"), "WO-73: same-origin local box screen only", ID),
    ("POST", "/v1/auth/screen/handoff/restart"): Row(cells(404),
        lambda world: w.Req("/v1/auth/screen/handoff/restart", json={"nonce": "a" * 32}),
        "WO-84: native-only restart of the exact pending closed seat", ID),
    ("GET", "/v1/auth/screen/handoff/state"): Row(cells(404), w.p_static("/v1/auth/screen/handoff/state"),
        "WO-73: a local call from the native screen only", ID),
    ("POST", "/v1/auth/screen/handoff/cleanup"): Row(cells(401), w.p_static("/v1/auth/screen/handoff/cleanup"),
        "WO-73: only the native keeper may confirm previous desktop cleanup", ID),
    # WO-72: the names on the box's sign-in screen reach only programs of that screen's own account (screenpeer.py).
    ("GET", "/v1/auth/screen/people"): Row(cells(404), w.p_static("/v1/auth/screen/people"),
                                           "WO-72: the box's own sign-in screen only; 404 to every caller elsewhere", ID),
    ("DELETE", "/v1/auth/sessions/{session_id}"): Row(others_objects(owner=204), w.p_session_delete, "§12.6 own; owner all", ID),
    ("POST", "/v1/auth/passkeys/register/options"): Row(own_credentials(200), w.p_static("/v1/auth/passkeys/register/options"),
                                                        "§12.6 a signed-in person", ID, UNAUDITED),
    ("POST", "/v1/auth/passkeys/register"): Row(own_credentials(422), w.p_passkey_register,
                                                "§12.6 a signed-in person (the probe's credential is not a real WebAuthn one)", ID, UNAUDITED),
    ("GET", "/v1/auth/passkeys"): Row(own_credentials(200), w.p_static("/v1/auth/passkeys"), "§12.6 own passkeys", ID, UNAUDITED),
    ("DELETE", "/v1/auth/passkeys/{credential_id}"): Row(own_credentials(404), w.p_static("/v1/auth/passkeys/no-such-credential"),
                                                         "§12.6 own passkeys", ID, UNAUDITED),
    # #702 phone approver keys: registering needs an owner session with a fresh passkey (a child is refused
    # and audited; static tokens hold no session); listing and revoking are the caller's own keys.
    ("POST", "/v1/auth/approver-keys"): Row(cells(403, **GONE, **PENDING_DENY), w.p_approver_key,
                                            "#702 an owner session with a fresh passkey", ID, UNAUDITED),
    # #1697: the one-time attestation nonce for a new approver key, for an owner session only (as registering).
    ("POST", "/v1/auth/approver-keys/attestation-challenge"): Row(cells(403, **GONE, **PENDING_DENY),
                                                                  w.p_static("/v1/auth/approver-keys/attestation-challenge"),
                                                                  "#1697 an owner session", ID, UNAUDITED),
    ("GET", "/v1/auth/approver-keys"): Row(own_credentials(200), w.p_static("/v1/auth/approver-keys"),
                                           "#702 own approver keys", ID, UNAUDITED),
    ("DELETE", "/v1/auth/approver-keys/{key_id}"): Row(own_credentials(404), w.p_static("/v1/auth/approver-keys/apk_none"),
                                                       "#702 own approver keys", ID, UNAUDITED),
    # D-028 verification levels: a person's own step-up (a session; the probe has no passkey, so 409 and 401),
    # and the owner's verification table and trusted key models.
    ("POST", "/v1/auth/step-up/options"): Row(own_credentials(409), lambda w_: w.Req("/v1/auth/step-up/options", json={"op": "users.update"}),
                                              "D-028 a signed-in person's own step-up", ID, UNAUDITED),
    ("POST", "/v1/auth/step-up"): Row(own_credentials(401), lambda w_: w.Req("/v1/auth/step-up", json={"credential": {"id": "x"}}),
                                      "D-028 a signed-in person's own step-up (the probe's assertion is not real)", ID, UNAUDITED),
    ("GET", "/v1/verification-requirements"): Row(ACCOUNT_ADMIN, w.p_static("/v1/verification-requirements"),
                                                  "D-028 the owner's verification table", ID),
    ("GET", "/v1/auth/authenticator-allowlist"): Row(ACCOUNT_ADMIN, w.p_static("/v1/auth/authenticator-allowlist"),
                                                     "D-028 the owner's trusted key models", ID),
    ("DELETE", "/v1/auth/authenticator-allowlist/{aaguid}"): Row(cells(403, **GONE, owner=404, **PENDING_DENY),
                                                                 w.p_static("/v1/auth/authenticator-allowlist/a1b2c3d4000040008000000000000000"),
                                                                 "D-028 owner; taking trust away needs no step-up", ID),
    ("GET", "/v1/auth/methods"): Row(own_credentials(200), w.p_static("/v1/auth/methods"), "§12.6 own sign-in methods", ID, UNAUDITED),
    ("POST", "/v1/auth/password"): Row(own_credentials(204), w.p_password, "§12.6 own credentials", ID, UNAUDITED),
    ("POST", "/v1/auth/totp/setup"): Row(own_credentials(200), w.p_totp_setup, "§12.6 own credentials", ID, UNAUDITED),
    ("POST", "/v1/auth/totp/confirm"): Row(own_credentials(409), w.p_totp_confirm, "§12.6 own credentials (no setup started: 409)", ID, UNAUDITED),
    ("POST", "/v1/auth/totp/disable"): Row(own_credentials(204), w.p_totp_disable, "§12.6 own credentials", ID, UNAUDITED),
    ("POST", "/v1/auth/totp/recovery-codes"): Row(own_credentials(409), w.p_totp_recovery_codes, "§12.6 own credentials (#1735; no authenticator yet: 409)", ID, UNAUDITED),
    ("GET", "/v1/me"): Row(SIGNED_IN, w.p_static("/v1/me"), "§12.6 any principal", ID),
    ("GET", "/v1/users"): Row(ACCOUNT_ADMIN, w.p_static("/v1/users"), "§12.6 users:read is owner only", ID),
    ("POST", "/v1/users"): Row(cells(403, **GONE, **PENDING_DENY), w.p_user_create,
                              "D-034 direct invitations require a verified owner session", ID),
    ("POST", "/v1/users/invites"): Row(cells(403, **GONE, **PENDING_DENY), lambda world: w.Req("/v1/users/invites", json={
        "display_name": "Family", "role": "adult"}), "D-034 owner session files family invitation for approval", ID),
    ("POST", "/v1/users/{user_id}/invite"): Row(cells(403, **GONE, **PENDING_DENY), w.p_reinvite,
                                                 "D-034 owner session files family credential replacement for approval", ID),
    ("POST", "/v1/users/invites/{action_id}/claim"): Row(cells(403, **GONE, **PENDING_DENY),
                                                        w.p_static("/v1/users/invites/act_missing/claim"),
                                                        "D-034 only the approving owner session can collect a family invitation", ID),
    ("PATCH", "/v1/users/{user_id}"): Row(cells(403, **GONE, owner=401, **PENDING_DENY), w.p_user_patch,
                                            "D-034 owner step-up; this probe uses a static token", ID),
    ("POST", "/v1/users/{user_id}/disable"): Row(ACCOUNT_ADMIN, w.p_user_disable, "§12.6 owner", ID),
    ("GET", "/v1/tokens"): Row(cells(200, **GONE, child=403, **PENDING_DENY), w.p_static("/v1/tokens"),
                               "§12.6 owner all, others own; a child's role defaults hold no tokens scope", ID),
    ("POST", "/v1/tokens"): Row(cells(403, **GONE, **PENDING_DENY), w.p_token_create,
                                "§12.6 tokens:self for a household person; static-file principals hold no API tokens", ID,
                                {"owner": NO_AUDIT, "adult": NO_AUDIT}),
    ("POST", "/v1/tokens/{token_id}/rotate"): Row(others_objects(owner=403, child=403), w.p_token_rotate,
                                                  "§12.6 only the holder rotates", ID),
    ("DELETE", "/v1/tokens/{token_id}"): Row(others_objects(owner=204, child=403), w.p_token_delete,
                                             "§12.6 the owner revokes any token", ID),
    ("GET", "/v1/apps/{app_id}/access"): Row(ANY_PRINCIPAL, w.p_static(f"/v1/apps/{w.TARGET_APP}/access"),
                                             "§12.6 owner; a person sees own entry", ID),
    ("PUT", "/v1/apps/{app_id}/access"): Row(ACCOUNT_ADMIN, w.p_access_put, "§12.6 owner, direct and audited", ID),
    ("POST", "/v1/actions/{action_id}/approve-options"): Row(OWNER_ONLY, w.p_approve_options, "§12.4 owner", ID),
    # D-014 rescue console step-up: the owner is refused only on the merits (no passkey on the box: 409; a bad
    # assertion: 401), every other principal 403. They open nothing, so there is no 200 for anyone.
    ("POST", "/v1/auth/rescue/options"): Row({**OWNER_ONLY, "owner": 409}, w.p_rescue_options,
                                              "D-014 owner; 409 until a passkey is registered", ID),
    ("POST", "/v1/auth/rescue/verify"): Row({**OWNER_ONLY, "owner": 401}, w.p_rescue_verify,
                                             "D-014 owner; the probe's assertion does not verify", ID),
    ("POST", "/v1/auth/rescue/kit"): Row({**OWNER_ONLY, "owner": 403}, w.p_rescue_kit,
                                          "D-028 3.13: accepted from the box itself only; the matrix probe is a network source, "
                                          "so even the owner is refused before the key is looked at", ID),
    ("POST", "/v1/auth/rescue/password"): Row({**OWNER_ONLY, "owner": 403}, w.p_rescue_password,
                                               "D-046 password stand-in for the rescue terminal: accepted from the rescue "
                                               "console on the box only; the matrix probe is a network source", ID),
    # Design 25c: owner recovery with the kit at the box. Only the box's own console (loopback plus the console key)
    # gets past the gate, so every bearer token, the owner's included, gets 403; the console is tested in
    # test_recovery_kit_console.py. The redeem route takes a one-time code made at the console: 401 without one.
    ("POST", "/v1/auth/recovery/kit"): Row(cells(403), w.p_missing("/v1/auth/recovery/kit", json={"groups": ["AAAA"] * 13, "check": "AAAA"}),
                                           "25c console only", ID),
    ("GET", "/v1/auth/recovery/kit/owners"): Row(cells(403), w.p_static("/v1/auth/recovery/kit/owners"), "25c console only", ID),
    ("POST", "/v1/auth/recovery/kit/password"): Row(cells(403), w.p_missing("/v1/auth/recovery/kit/password",
                                                    json={"user_id": "usr_x", "password": "a long password"}), "25c console only", ID),
    ("POST", "/v1/auth/recovery/kit/authenticator/clear"): Row(cells(403), w.p_missing(
        "/v1/auth/recovery/kit/authenticator/clear", json={"user_id": "usr_x"}), "25c console only", ID),
    ("POST", "/v1/auth/recovery/kit/passkeys/remove"): Row(cells(403), w.p_missing(
        "/v1/auth/recovery/kit/passkeys/remove", json={"user_id": "usr_x", "credential_id": "c"}), "25c console only", ID),
    ("POST", "/v1/auth/recovery/kit/sign-in-code"): Row(cells(403), w.p_missing(
        "/v1/auth/recovery/kit/sign-in-code", json={"user_id": "usr_x"}), "25c console only", ID),
    ("POST", "/v1/auth/recovery/kit/redeem"): Row(cells(401), w.p_missing("/v1/auth/recovery/kit/redeem",
                                                  json={"code": "AAAA-BBBB-CCCC"}), "25c a code made at the console", ID),
    ("GET", "/signin"): Row(OPEN, w.p_static("/signin"), "the sign-in page is public", ID),
    # 25d recovery contacts (D-028): an owner's signed-in session only (a static token holds no session), the
    # invitee's own list, the box-signed invite as the only credential to accept, and the contact principal alone
    # on its own routes (the matrix has no contact column: every kind here is refused).
    ("GET", "/v1/auth/recovery/contacts"): Row(cells(403, **GONE, **PENDING_DENY), w.p_static("/v1/auth/recovery/contacts"),
                                               "25d an owner session", ID),
    ("POST", "/v1/auth/recovery/contacts"): Row(cells(403, **GONE, **PENDING_DENY), w.p_missing(
        "/v1/auth/recovery/contacts", json={"kind": "outside", "display_name": "Probe"}), "25d an owner session plus the step-up", ID),
    ("DELETE", "/v1/auth/recovery/contacts/{contact_id}"): Row(cells(403, **GONE, **PENDING_DENY), w.p_static(
        "/v1/auth/recovery/contacts/rc_none"), "25d an owner session (L0)", ID),
    ("GET", "/v1/auth/recovery/settings"): Row(cells(403, **GONE, **PENDING_DENY), w.p_static("/v1/auth/recovery/settings"),
                                               "25d an owner session", ID),
    ("PUT", "/v1/auth/recovery/settings"): Row(cells(403, **GONE, **PENDING_DENY), w.p_missing(
        "/v1/auth/recovery/settings", json={"cooling_off_days": 14}), "25d an owner session", ID),
    ("GET", "/v1/auth/recovery/invitations"): Row(own_credentials(200), w.p_static("/v1/auth/recovery/invitations"),
                                                  "25d a household person's own invitations", ID),
    ("POST", "/v1/recovery/invites/{invite_id}/accept"): Row(cells(422), w.p_missing(
        "/v1/recovery/invites/rc_none/accept", json={}), "25d no principal: the signed invite is the credential", ID),
    ("GET", "/v1/recovery/contact"): Row(cells(403, **GONE, **PENDING_DENY), w.p_static("/v1/recovery/contact"),
                                         "25d the contact principal only", ID),
    ("GET", "/v1/recovery/contact/notices"): Row(cells(403, **GONE, **PENDING_DENY), w.p_static("/v1/recovery/contact/notices"),
                                                 "25d the contact principal only", ID),
    # 25e: the starter's routes take only the request token (none of these principals holds one: 401); the owner's
    # banner list needs an owner principal (the static owner token is one); the contact routes stay contact-only.
    ("POST", "/v1/auth/recovery"): Row(cells(422), w.p_missing("/v1/auth/recovery", json={}),
                                       "25e anyone at the sign-in page; the body is the credential", ID),
    ("GET", "/v1/auth/recovery"): Row(cells(403, **GONE, owner=200, **PENDING_DENY), w.p_static("/v1/auth/recovery"),
                                      "25e every owner sees running recoveries (no codes)", ID),
    ("GET", "/v1/auth/recovery/requests/{request_id}"): Row(cells(401), w.p_static("/v1/auth/recovery/requests/rr_none"),
                                                            "25e the request token only", ID),
    ("POST", "/v1/auth/recovery/requests/{request_id}/code"): Row(cells(401), w.p_missing(
        "/v1/auth/recovery/requests/rr_none/code", json={"code": "12345678"}), "25e the request token only", ID),
    ("POST", "/v1/auth/recovery/requests/{request_id}/cancel"): Row(cells(403, **GONE, owner=404, **PENDING_DENY), w.p_missing(
        "/v1/auth/recovery/requests/rr_none/cancel"), "25e the request token, or any owner (L0)", ID),
    ("POST", "/v1/auth/recovery/requests/{request_id}/complete/options"): Row(cells(401), w.p_missing(
        "/v1/auth/recovery/requests/rr_none/complete/options"), "25e the request token only", ID),
    ("POST", "/v1/auth/recovery/requests/{request_id}/complete"): Row(cells(401), w.p_missing(
        "/v1/auth/recovery/requests/rr_none/complete", json={"new_password": "x" * 12}), "25e the request token only", ID),
    ("GET", "/v1/recovery/requests"): Row(cells(403, **GONE, **PENDING_DENY), w.p_static("/v1/recovery/requests"),
                                          "25e the contact principal only", ID),
    ("POST", "/v1/recovery/requests/{request_id}/vouch"): Row(cells(403, **GONE, **PENDING_DENY), w.p_missing(
        "/v1/recovery/requests/rr_none/vouch", json={"picked": "00", "signature": "AA"}), "25e the contact principal only", ID),
    ("POST", "/v1/recovery/requests/{request_id}/cancel"): Row(cells(403, **GONE, **PENDING_DENY), w.p_missing(
        "/v1/recovery/requests/rr_none/cancel"), "25e the contact principal only", ID),
    # Lane E1: a signed-in person can use their scoped context and persist a private conversation.
    ("GET", "/v1/legacy/briefing"): Row(cells(403, **GONE, owner=200, adult=200, child=404, **PENDING_DENY),
                                        w.p_static("/v1/legacy/briefing"), "Legacy briefing is a person-only view", ID),
    ("POST", "/v1/legacy/turns"): Row(cells(403, **GONE, owner=503, adult=503, child=404, **PENDING_DENY),
                                      lambda world: w.Req("/v1/legacy/turns", json={"prompt": "What needs me?"},
                                                           headers={"Idempotency-Key": "legacy-policy"}),
                                      "Legacy chat is person-only and these fixtures have no configured model", ID),
    ("POST", "/v1/legacy/speak"): Row(cells(403, **GONE, owner=503, adult=503, child=404, **PENDING_DENY),
                                      lambda world: w.Req("/v1/legacy/speak", json={"text": "Hello"}),
                                      "P4 reading aloud is person-only and these fixtures have no voice engine", ID),
    # 25f legacy: owner-session routes as 25d; the household's claim views for owners and adults (static tokens too);
    # the invite accept with no principal; the legacy principal alone on /v1/legacy/... (no column for it: all refused).
    ("GET", "/v1/auth/legacy/contacts"): Row(cells(403, **GONE, **PENDING_DENY), w.p_static("/v1/auth/legacy/contacts"),
                                             "25f an owner session", ID),
    ("POST", "/v1/auth/legacy/contacts"): Row(cells(403, **GONE, **PENDING_DENY), w.p_missing(
        "/v1/auth/legacy/contacts", json={"kind": "outside", "display_name": "Probe"}), "25f an owner session files an approval", ID),
    ("GET", "/v1/auth/legacy/contacts/{contact_id}/invite"): Row(cells(403, **GONE, **PENDING_DENY), w.p_static(
        "/v1/auth/legacy/contacts/rc_none/invite"), "25f an owner session reads its own approved invite", ID),
    ("DELETE", "/v1/auth/legacy/contacts/{contact_id}"): Row(cells(403, **GONE, **PENDING_DENY), w.p_static(
        "/v1/auth/legacy/contacts/rc_none"), "25f an owner session (L0)", ID),
    ("GET", "/v1/auth/legacy/invitations"): Row(own_credentials(200), w.p_static("/v1/auth/legacy/invitations"),
                                                "25f a household person's own invitations", ID),
    ("GET", "/v1/auth/legacy/claims"): Row(cells(403, **GONE, owner=200, adult=200, **PENDING_DENY),
                                           w.p_static("/v1/auth/legacy/claims"), "25f every owner and adult is told", ID),
    ("GET", "/v1/auth/legacy/claims/{claim_id}/certificate"): Row(cells(403, **GONE, owner=404, adult=404, **PENDING_DENY),
                                                                  w.p_static("/v1/auth/legacy/claims/lcl_none/certificate"),
                                                                  "25f owners and adults read the evidence", ID),
    ("POST", "/v1/auth/legacy/claims/{claim_id}/cancel"): Row(cells(403, **GONE, **PENDING_DENY), w.p_missing(
        "/v1/auth/legacy/claims/lcl_none/cancel"), "25f any owner session (L0)", ID),
    ("POST", "/v1/auth/legacy/claims/{claim_id}/confirm"): Row(cells(403, **GONE, **PENDING_DENY), w.p_missing(
        "/v1/auth/legacy/claims/lcl_none/confirm"), "25f a signed-in household adult is the second person", ID),
    ("POST", "/v1/legacy/invites/{invite_id}/accept"): Row(cells(422), w.p_missing(
        "/v1/legacy/invites/rc_none/accept", json={}), "25f no principal: the signed invite is the credential", ID),
    ("GET", "/v1/legacy/contact"): Row(cells(403, **GONE, **PENDING_DENY), w.p_static("/v1/legacy/contact"),
                                       "25f the legacy principal only", ID),
    ("GET", "/v1/legacy/contact/notices"): Row(cells(403, **GONE, **PENDING_DENY), w.p_static("/v1/legacy/contact/notices"),
                                               "25f the legacy principal only", ID),
    ("POST", "/v1/legacy/contact/resign"): Row(cells(403, **GONE, **PENDING_DENY), w.p_missing("/v1/legacy/contact/resign"),
                                               "25f the legacy principal only", ID),
    ("GET", "/v1/legacy/claims"): Row(cells(403, **GONE, **PENDING_DENY), w.p_static("/v1/legacy/claims"),
                                      "25f the legacy principal only", ID),
    ("POST", "/v1/legacy/claims"): Row(cells(403, **GONE, **PENDING_DENY), w.p_missing("/v1/legacy/claims", json={
        "access_key": "x", "certificate_type": "image/png", "certificate": "AA=="}), "25f the legacy principal only", ID),
    ("POST", "/v1/legacy/claims/{claim_id}/confirm"): Row(cells(403, **GONE, **PENDING_DENY), w.p_missing(
        "/v1/legacy/claims/lcl_none/confirm"), "25f the legacy principal only", ID),
    ("GET", "/v1/legacy/export"): Row(cells(403, **GONE, **PENDING_DENY), w.p_static("/v1/legacy/export"),
                                      "25f the legacy principal with a granted claim only", ID),
    ("GET", "/v1/legacy/export/download"): Row(cells(403, **GONE, **PENDING_DENY), w.p_static("/v1/legacy/export/download"),
                                               "25f the legacy principal with a granted claim only", ID),
    ("POST", "/v1/recovery/contact/resign"): Row(cells(403, **GONE, **PENDING_DENY), w.p_missing("/v1/recovery/contact/resign"),
                                                 "25d the contact principal only", ID),
}

# ---- notifications, alerts and push: feat/notify-monitor (contract §12.14) ----------------------------
# People only for the inbox, channels, preferences and push devices, each their own (another
# person's object is 404); a child holds notifications:read and alerts:read but no :write. Agents
# read owner-addressed alerts and may file an alert's fix as a normal request, never approve it.
NOTIFY = "feat/notify-monitor (contract §12.14)"
AGENTS_DENIED = dict(agent=403, app_agent=403, **PENDING_DENY)
PEOPLE_READ = cells(200, **GONE, **AGENTS_DENIED)
PEOPLE_WRITE = cells(200, **GONE, child=403, **AGENTS_DENIED)


def own_object(owner: int) -> dict:
    """Another person's channel, device or notification: only its holder (the owner here) acts."""
    return cells(404, **GONE, owner=owner, child=403, **AGENTS_DENIED)


ALERT_READ = cells(200, **GONE, plugin=DECIDE, automation=DECIDE, node=DECIDE)
POLICY |= {
    ("GET", "/v1/alerts"): Row(ALERT_READ, w.p_static("/v1/alerts"), "§12.14 any principal, filtered by audience"),
    ("GET", "/v1/alerts/{alert_id}"): Row(
        cells(404, **GONE, owner=200, agent=200, app_agent=200, plugin=DECIDE, automation=DECIDE, node=DECIDE),
        w.p_alert("app.scan_blocked"), "§12.14 owners' alert: owners and agents read it, others 404 (audience)"),
    ("POST", "/v1/alerts/{alert_id}/ack"): Row(
        cells(403, **GONE, owner=200, adult=200, **PENDING_DENY), w.p_alert("app.unhealthy", "/ack"),
        "§12.14 owners and adults acknowledge; agents never"),
    ("POST", "/v1/alerts/{alert_id}/resolve"): Row(
        cells(403, **GONE, owner=200, **PENDING_DENY), w.p_alert("action.outcome_unknown", "/resolve"),
        "§12.14 owners resolve alerts with no automatic condition"),
    ("POST", "/v1/alerts/{alert_id}/fix"): Row(
        cells(403, **GONE, owner=202, agent=202, app_agent=202, **PENDING_DENY), w.p_alert("app.scan_blocked", "/fix"),
        "§12.14 owners and agents file the fix as a request (awaiting approval); approve=true is owner only"),
    ("GET", "/v1/notifications"): Row(PEOPLE_READ, w.p_static("/v1/notifications"), "§12.14 own inbox, people only"),
    ("GET", "/v1/notifications/summary"): Row(PEOPLE_READ, w.p_static("/v1/notifications/summary"),
                                              "§12.14 own unread summary (#682), people only"),
    ("GET", "/v1/notifications/{notification_id}"): Row(
        cells(404, **GONE, owner=200, **AGENTS_DENIED), w.p_notification(), "§12.14 own inbox; others 404"),
    ("POST", "/v1/notifications/{notification_id}/read"): Row(
        cells(404, **GONE, owner=200, **AGENTS_DENIED), w.p_notification("/read"),
        "§12.14 own inbox (a child marks its own notifications read: notifications:read is enough)"),
    ("POST", "/v1/notifications/read-all"): Row(PEOPLE_READ, w.p_static("/v1/notifications/read-all"),
                                                "§12.14 own inbox; notifications:read is enough to mark it read"),
    ("GET", "/v1/notifications/channels"): Row(PEOPLE_READ, w.p_static("/v1/notifications/channels"),
                                               "§12.14 own channels (owner: all, others' config hidden)"),
    ("POST", "/v1/notifications/channels"): Row(
        cells(201, **GONE, child=403, **AGENTS_DENIED), w.p_channel_create,
        "§12.14 people add their own channels; LAN destinations owner only (SSRF probe in test_injection_traversal)"),
    ("PATCH", "/v1/notifications/channels/{channel_id}"): Row(
        own_object(200), w.p_channel(body={"label": "renamed"}), "§12.14 own channels only"),
    ("DELETE", "/v1/notifications/channels/{channel_id}"): Row(own_object(204), w.p_channel(), "§12.14 own channels only"),
    ("POST", "/v1/notifications/channels/{channel_id}/test"): Row(
        own_object(200), w.p_channel("/test"), "§12.14 own channels only; rate-limited outbound request"),
    ("GET", "/v1/notifications/preferences"): Row(PEOPLE_READ, w.p_static("/v1/notifications/preferences"),
                                                  "§12.14 own preferences"),
    ("PUT", "/v1/notifications/preferences"): Row(PEOPLE_WRITE, w.p_preferences_put,
                                                  "§12.14 own preferences; a child holds no notifications:write"),
    # X3a moments: the person's own rail and choices; agents have no rail. A child reads and dismisses
    # (notifications:read is enough, as for its inbox) but holds no notifications:write to change settings.
    ("GET", "/v1/me/moments"): Row(PEOPLE_READ, w.p_static("/v1/me/moments"), "own moments rail"),
    ("GET", "/v1/me/moments/settings"): Row(PEOPLE_READ, w.p_static("/v1/me/moments/settings"), "own push budget"),
    ("PUT", "/v1/me/moments/settings"): Row(PEOPLE_WRITE, lambda _: w.Req("/v1/me/moments/settings",
                                                                      json={"push_limit": 3, "muted": []}),
                                            "own push budget; a child holds no notifications:write"),
    ("POST", "/v1/me/moments/{moment_id}/dismiss"): Row(
        cells(404, **GONE, **AGENTS_DENIED), w.p_missing("/v1/me/moments/mom_none/dismiss", json={"scope": "this"}),
        "own moments rail: a missing card is 404 for every person"),
    ("GET", "/v1/notifications/sources"): Row(PEOPLE_READ, w.p_static("/v1/notifications/sources"),
                                              "§12.14 #613 people read the notification sources (App notifications page)"),
    ("PUT", "/v1/notifications/sources/{source_id}"): Row(
        cells(403, **GONE, owner=200, **PENDING_DENY),
        lambda _: w.Req("/v1/notifications/sources/plugin:probe", json={"muted": True}),
        "§12.14 #613 only owners mute or unmute a source; an agent never lifts its own mute"),
    ("POST", "/v1/notifications/send"): Row(
        cells(403, **GONE, agent=202, **PENDING_DENY), w.p_send,
        "§12.14 agents only, under their own plugin.<id> topic (the probe uses the static agent's)"),
    ("GET", "/v1/push/vapid-public-key"): Row(cells(200, **GONE, plugin=DECIDE, automation=DECIDE, node=DECIDE),
                                              w.p_static("/v1/push/vapid-public-key"), "§12.14 a public key, any principal"),
    ("POST", "/v1/push/registrations"): Row(
        cells(201, **GONE, child=403, **AGENTS_DENIED), w.p_device_create, "§12.14 people register their own devices"),
    ("GET", "/v1/push/registrations"): Row(PEOPLE_READ, w.p_static("/v1/push/registrations"), "§12.14 own devices"),
    ("DELETE", "/v1/push/registrations/{device_id}"): Row(own_object(204), w.p_device_delete, "§12.14 own devices"),
}

# ---- monitoring: feat/notify-monitor (contract §12.15) ---------------------------------------------------
POLICY |= {
    ("GET", "/v1/apps/{app_id}"): Row(cells(200, **GONE, child=404, plugin=DECIDE, automation=DECIDE, node=DECIDE),
                                      w.p_static(f"/v1/apps/{w.TARGET_APP}"),
                                      "§12.15 any principal; an app not shared with a child is 404 (§12.6)"),
    ("GET", "/v1/apps/{app_id}/logs"): Row(
        cells(403, **GONE, owner=404, adult=404, **PENDING_DENY), w.p_static(f"/v1/apps/{w.TARGET_APP}/logs"),
        "§12.15 owners and adults only (the probe app is not installed: 404); agents need a logs grant"),
    ("GET", "/v1/apps/{app_id}/metrics"): Row(CHILD_CANNOT, w.p_static(f"/v1/apps/{w.TARGET_APP}/metrics"),
                                              "§12.15 any principal, sharing applies; a child has no monitoring:read"),
    ("GET", "/v1/nodes/{node_id}/metrics"): Row(CHILD_CANNOT, w.p_node_metrics, "§12.15; a child has no monitoring:read"),
    ("GET", "/v1/metrics"): Row(CHILD_CANNOT, w.p_static("/v1/metrics"),
                                "Prometheus text of node, app and alert numbers; a child has no monitoring:read"),
    ("GET", "/v1/map/packs"): Row(cells(200, **GONE, child=403, plugin=DECIDE, automation=DECIDE, node=DECIDE),
                                  w.p_static("/v1/map/packs"),
                                  "Map uses nodes:read; no pack volume is configured in the security fixture, so the list is empty"),
    ("GET", "/v1/map/regions"): Row(cells(200, **GONE, child=403, plugin=DECIDE, automation=DECIDE, node=DECIDE),
                                    w.p_static("/v1/map/regions"),
                                    "Map uses nodes:read; the security fixture has no catalogue, so the state is not_configured"),
    ("GET", "/v1/map/places"): Row(cells(200, **GONE, child=403, plugin=DECIDE, automation=DECIDE, node=DECIDE),
                                   w.p_static("/v1/map/places?q=Springfield"),
                                   "Map uses nodes:read: the offline place search (GeoNames index in the image), read only"),
    ("GET", "/v1/map/imports"): Row(cells(403, **GONE, owner=409, **PENDING_DENY), w.p_static("/v1/map/imports"),
                                    "Only an owner sees the files waiting to be imported; the fixture has no pack volume (409)"),
    ("GET", "/v1/map/packs/{pack_id}/archive"): Row(
        cells(404, **GONE, child=403, plugin=DECIDE, automation=DECIDE, node=DECIDE),
        w.p_static("/v1/map/packs/missing/archive"),
        "Map pack bytes use nodes:read; the security fixture has no installed pack"),
    ("GET", "/v1/work/tasks"): Row(cells(403, **GONE, owner=200, adult=200, child=200),
                                    w.p_static("/v1/work/tasks"), "Work lists only visible tasks"),
    ("GET", "/v1/work/projects/{project_id}/tasks/{task_id}"): Row(
        cells(403, **GONE, owner=404, adult=404, child=404),
        w.p_static("/v1/work/projects/missing/tasks/missing"), "Work hides missing and other users' tasks"),
    ("POST", "/v1/work/projects"): Row(cells(403, **GONE, owner=422, adult=422, child=422),
                                         w.p_static("/v1/work/projects"), "Work project creation is people-only"),
    ("POST", "/v1/work/capture"): Row(cells(403, **GONE, owner=422, adult=422, child=422),
                                        w.p_static("/v1/work/capture"), "Work capture is people-only"),
    ("POST", "/v1/work/quick-add"): Row(cells(403, **GONE, owner=422, adult=422, child=422),
                                          w.p_static("/v1/work/quick-add"), "Work quick-add is people-only"),
    ("PATCH", "/v1/work/projects/{project_id}/tasks/{task_id}"): Row(
        cells(403, **GONE, owner=422, adult=422, child=422),
        w.p_static("/v1/work/projects/missing/tasks/missing"), "Work revision edits are people-only"),
    ("DELETE", "/v1/work/projects/{project_id}/tasks/{task_id}"): Row(
        cells(403, **GONE, owner=422, adult=422, child=422),
        w.p_static("/v1/work/projects/missing/tasks/missing"), "Work revision deletion is people-only"),
    ("GET", "/v1/work/projects"): Row(cells(403, **GONE, owner=200, adult=200, child=200),
                                       w.p_static("/v1/work/projects"), "Work lists only the caller's projects"),
    ("GET", "/v1/work/projects/{project_id}"): Row(
        cells(403, **GONE, owner=404, adult=404, child=404),
        w.p_static("/v1/work/projects/missing"), "Work hides missing and other people's projects"),
    ("PATCH", "/v1/work/projects/{project_id}"): Row(
        cells(403, **GONE, owner=422, adult=422, child=422),
        w.p_static("/v1/work/projects/missing"), "Work project edits are people-only and creator-only"),
    ("DELETE", "/v1/work/projects/{project_id}"): Row(
        cells(403, **GONE, owner=404, adult=404, child=404),
        w.p_static("/v1/work/projects/missing"), "Work project deletion is people-only and creator-only"),
    ("GET", "/v1/work/projects/{project_id}/members"): Row(
        cells(403, **GONE, owner=404, adult=404, child=404),
        w.p_static("/v1/work/projects/missing/members"), "Work lists members of visible projects only"),
    ("PUT", "/v1/work/projects/{project_id}/members/{person_id}"): Row(
        cells(403, **GONE, owner=404, adult=404, child=403),
        w.p_static("/v1/work/projects/missing/members/missing"), "Work member adds are for adults; a child or teen is refused by role first"),
    ("DELETE", "/v1/work/projects/{project_id}/members/{person_id}"): Row(
        cells(403, **GONE, owner=404, adult=404, child=404),
        w.p_static("/v1/work/projects/missing/members/missing"), "Work member changes are people-only"),
    ("GET", "/v1/work/projects/{project_id}/tasks/{task_id}/activity"): Row(
        cells(403, **GONE, owner=404, adult=404, child=404),
        w.p_static("/v1/work/projects/missing/tasks/missing/activity"), "Work history follows task visibility"),
    ("POST", "/v1/work/parse"): Row(cells(403, **GONE, owner=422, adult=422, child=422),
                                     w.p_static("/v1/work/parse"), "Work parse preview is people-only"),
    ("GET", "/v1/work/projects/{project_id}/tasks/{task_id}/comments"): Row(
        cells(403, **GONE, owner=404, adult=404, child=404),
        w.p_static("/v1/work/projects/missing/tasks/missing/comments"), "Work comments follow task visibility"),
    ("POST", "/v1/work/projects/{project_id}/tasks/{task_id}/comments"): Row(
        cells(403, **GONE, owner=422, adult=422, child=422),
        w.p_static("/v1/work/projects/missing/tasks/missing/comments"), "Work comments are people-only"),
    ("DELETE", "/v1/work/projects/{project_id}/tasks/{task_id}/comments/{comment_id}"): Row(
        cells(403, **GONE, owner=404, adult=404, child=404),
        w.p_static("/v1/work/projects/missing/tasks/missing/comments/missing"), "Only a comment's author deletes it"),
    ("GET", "/v1/work/projects/{project_id}/sections"): Row(
        cells(403, **GONE, owner=404, adult=404, child=404),
        w.p_static("/v1/work/projects/missing/sections"), "Work lists sections of visible projects only"),
    ("POST", "/v1/work/projects/{project_id}/sections"): Row(
        cells(403, **GONE, owner=422, adult=422),
        w.p_static("/v1/work/projects/missing/sections"), "Work section changes are for adults; a child or teen is refused by role first (#1137)"),
    ("PATCH", "/v1/work/projects/{project_id}/sections/{section_id}"): Row(
        cells(403, **GONE, owner=422, adult=422),
        w.p_static("/v1/work/projects/missing/sections/missing"), "Work section changes are for adults; a child or teen is refused by role first (#1137)"),
    ("DELETE", "/v1/work/projects/{project_id}/sections/{section_id}"): Row(
        cells(403, **GONE, owner=404, adult=404),
        w.p_static("/v1/work/projects/missing/sections/missing"),
        "Work section changes are for adults; a child or teen is refused by role first (#1137)"),
    ("GET", "/v1/series"): Row(CHILD_CANNOT, w.p_static("/v1/series?node_id=node1&metric=cpu_pct"),
                               "Node metric history, with the same monitoring:read scope as live metrics"),
    ("GET", "/v1/monitoring/summary"): Row(CHILD_CANNOT, w.p_static("/v1/monitoring/summary"),
                                           "§12.15; a child has no monitoring:read"),
    # UMB-P11 (#429): the heartbeat numbers /v1/nodes shows plus per-app usage; sharing filters the apps.
    ("GET", "/v1/usage"): Row(CHILD_CANNOT, w.p_static("/v1/usage"),
                              "UMB-P11 live usage: read-only, monitoring:read like app metrics (a child has none); unshared apps are left out"),
    # #619 Engine feed: read-only NATS monitor numbers. The owner sees all; a node its own account, link and outbox
    # (nodes:report); adults, guests and agents a summary; plugins and automations nothing.
    ("GET", "/v1/engine"): Row(cells(200, **GONE, child=403, plugin=403, automation=403, node=200), w.p_static("/v1/engine"),
                               "#619 engine feed: monitoring:read (a child has none) or a node's nodes:report; scope cut in engine/feed.py"),
}

# ---- audit and events: feat/devsurface (contract §12.8, §12.16) -----------------------------------------
AUDIT_READ = cells(403, **GONE, owner=200, adult=200, agent=200, app_agent=200, **PENDING_DENY)
POLICY |= {
    ("GET", "/v1/audit/events"): Row(AUDIT_READ, w.p_static("/v1/audit/events"),
                                     "§12.16 owners and adults all; agents their own; guests and children never"),
    ("GET", "/v1/audit/events/{seq}"): Row(
        cells(403, **GONE, owner=200, adult=200, agent=404, app_agent=404, **PENDING_DENY), w.p_audit_record,
        "§12.16 the owner's record: an agent sees only its own (404)"),
    ("GET", "/v1/audit/verify"): Row(cells(403, **GONE, owner=200, adult=200, **PENDING_DENY), w.p_static("/v1/audit/verify"),
                                     "§12.16 full readers only: the head hash covers the whole chain"),
    ("GET", "/v1/events"): Row(CHILD_CANNOT, w.p_events, "§12.8 any principal, filtered per event; events:read not a child scope"),
    ("GET", "/v1/me/dashboard-card"): Row(
        cells(403, **GONE, owner=200, adult=200, guest=200, child=200), w.p_static("/v1/me/dashboard-card"),
        "#667 each person reads only their own saved card; no card yet"),
    ("PUT", "/v1/me/dashboard-card"): Row(
        cells(403, **GONE, owner=200, adult=200),
        lambda world: w.Req("/v1/me/dashboard-card", json={"source": {"kind": "subject", "subject": "onemind.event.backup.run.finished"}}),
        "#667 save checks the domain scope; guests and children have no backups:read"),
    ("GET", "/v1/me/dashboard-card/events"): Row(
        cells(403, **GONE, owner=404, adult=404, guest=404, child=404),
        w.p_static("/v1/me/dashboard-card/events"), "#667 the person's own stream requires a saved card"),

}

# ---- routes added after the first matrix (rows follow docs/leap/dev/API.md and main's own tests) --------
# One line per route: owner, adult, guest, child, agent (an app's agent token answers like the static agent).
# A kind that cannot exist yet (plugin, automation, node) is DENIED where the agent is refused and DECIDE
# where it is allowed, so the stream that creates it writes the status down here.
WHO = "owner, adult, guest, child, agent"


def grid(owner, adult, guest, child, agent) -> dict:
    tail = DENIED if agent == 403 else DECIDE
    return cells(403, **GONE, owner=owner, adult=adult, guest=guest, child=child, agent=agent, app_agent=agent,
                 plugin=tail, automation=tail, node=tail)


OWNER_ONLY_404 = grid(404, 403, 403, 403, 403)   # owner reaches the (missing) object, nobody else does
READ_ANY_404 = grid(404, 404, 404, 403, 404)     # §5.5 "any": a missing object is 404 for every reader
READ_ANY = grid(200, 200, 200, 403, 200)
HOUSEHOLD = grid(200, 200, 403, 403, 200)        # backups/migrate reads: owner, adult, agent; not guests or children
HOUSEHOLD_404 = grid(404, 404, 403, 403, 404)
OWNER_ADULT = grid(200, 200, 403, 403, 403)      # owner and adult only
ONLY_OWNER = grid(200, 403, 403, 403, 403)
# A backup, restore or migration is a request: allowed callers file an action, the owner approves it. The matrix
# gateway runs with BACKUPS switched off, so a caller that reaches the service is told 503 "unavailable"
# (backups_disabled); the role gate that runs before the switch still answers 403 (test_backups.py has the
# switched-on paths).
OFF = grid(503, 503, 503, 403, 503)
OFF_OWNER_ONLY = grid(503, 403, 403, 403, 403)
OFF_HOUSEHOLD = grid(503, 503, 403, 403, 503)
# The restic REST data plane takes only a plan's scoped Basic credential, never a bearer token.
BASIC_ONLY = cells(401)

_AUTOMATION = "docs/leap/dev/API.md §5.5; core/tests/test_automation.py"
_CONTENT = "NMD-02 #127; core/tests/test_content.py"
_BACKUPS = "docs/leap/dev/API.md §5.2 backups; core/tests/test_backups.py"
_FILES = "docs/leap/dev/API.md files; core/tests/test_files_*.py"
_WOPI = "issue #675; core/tests/test_files_wopi.py"
_WOPI_FILE = "/v1/files/wopi/files/wf_0123456789abcdef"
_PHOTOS = "docs/leap/core/PHOTOS.md section 2; core/tests/test_photos.py"
PHOTOS_404 = grid(404, 404, 403, 404, 403)  # every person with a Home owns a library (not guests); a missing object is 404 for them
_TIPS = "issue #669; core/tests/test_tips.py"
POLICY |= {
    # ---- automation, standing approvals and windows ------------------------------------------------------
    ("GET", "/v1/approval-policies"): Row(ONLY_OWNER, w.p_static("/v1/approval-policies"),
                                          f"{_AUTOMATION}: only the owner reads the rules (gateway permissions gap 3)"),
    ("POST", "/v1/approval-policies"): Row(grid(201, 403, 403, 403, 403), w.p_policy_create,
                                           f"{_AUTOMATION}: only the owner grants a standing approval"),
    ("DELETE", "/v1/approval-policies/{policy_id}"): Row(OWNER_ONLY_404, w.p_missing("/v1/approval-policies/{policy}"),
                                                         f"{_AUTOMATION}: only the owner revokes one"),
    ("POST", "/v1/approval-policies/{policy_id}/confirm"): Row(OWNER_ONLY_404, w.p_missing("/v1/approval-policies/{policy}/confirm"),
                                                              f"{_AUTOMATION}: only the owner confirms a paused one"),
    # Gateway permissions PR 8: deny rules. Adding one only tightens (the owner, or the person who owns that agent);
    # removing one loosens (owner only). Agents never see them.
    # Gateway permissions PR 10: modes. Anyone signed in sees the household default (an agent only its own mode
    # besides); only someone with a say changes one, and only the owner loosens.
    ("GET", "/v1/permission-modes"): Row(grid(200, 200, 200, 200, 200), w.p_static("/v1/permission-modes"),
                                         f"{_AUTOMATION}: the household default, plus the modes the caller may read"),
    ("GET", "/v1/permission-modes/{principal}"): Row(ONLY_OWNER, w.p_static("/v1/permission-modes/agent:probe"),
                                                     f"{_AUTOMATION}: the owner, the agent's owning person, or the agent itself"),
    ("PUT", "/v1/permission-modes"): Row(ONLY_OWNER, lambda _: w.Req("/v1/permission-modes", json={"mode": "ask"}),
                                         f"{_AUTOMATION}: only the owner sets the household default"),
    ("PUT", "/v1/permission-modes/{principal}"): Row(ONLY_OWNER, lambda _: w.Req("/v1/permission-modes/agent:probe", json={"mode": "locked"}),
                                                     f"{_AUTOMATION}: tightening by anyone with a say; loosening by the owner"),
    ("GET", "/v1/approval-denies"): Row(grid(200, 200, 403, 403, 403), w.p_static("/v1/approval-denies"),
                                        f"{_AUTOMATION}: the owner sees all, a person those on agents they own"),
    ("POST", "/v1/approval-denies"): Row(grid(201, 403, 403, 403, 403), w.p_deny_create,
                                         f"{_AUTOMATION}: the owner, or the person who owns that agent"),
    ("DELETE", "/v1/approval-denies/{deny_id}"): Row(OWNER_ONLY_404, w.p_missing("/v1/approval-denies/{policy}"),
                                                     f"{_AUTOMATION}: removing a deny loosens: owner only"),
    # Gateway permissions PR 9: edit (owner; widening needs a step-up), one-tap revoke (owner, or a person for rules
    # naming only agents they own), and keep a forever rule (owner).
    ("PATCH", "/v1/approval-policies/{policy_id}"): Row(OWNER_ONLY_404, w.p_missing("/v1/approval-policies/{policy}", json={"name": "x"}),
                                                        f"{_AUTOMATION}: only the owner edits a rule"),
    ("POST", "/v1/approval-policies/{policy_id}/revoke"): Row(grid(404, 404, 403, 403, 403), w.p_missing("/v1/approval-policies/{policy}/revoke"),
                                                              f"{_AUTOMATION}: revoking narrows; a person may revoke rules for their own agents"),
    ("POST", "/v1/approval-policies/revoke-all"): Row(grid(200, 200, 403, 403, 403),
                                                      lambda _: w.Req("/v1/approval-policies/revoke-all", json={"principal": "agent:hermes"}),
                                                      f"{_AUTOMATION}: revoking narrows"),
    ("POST", "/v1/approval-policies/{policy_id}/keep"): Row(OWNER_ONLY_404, w.p_missing("/v1/approval-policies/{policy}/keep"),
                                                            f"{_AUTOMATION}: only the owner keeps a forever rule"),
    ("GET", "/v1/automation/rules"): Row(OWNER_ADULT, w.p_static("/v1/automation/rules"),
                                         f"{_AUTOMATION}: the owner and adults; an agent could shape requests to fit a rule (endpoint audit 2026-12-06)"),
    ("POST", "/v1/automation/rules"): Row(grid(201, 403, 403, 403, 403), w.p_rule_create,
                                          f"{_AUTOMATION}: only the owner writes rules (an agent is refused)"),
    ("GET", "/v1/automation/rules/{rule_id}"): Row(grid(404, 404, 403, 403, 403), w.p_missing("/v1/automation/rules/{rule}"),
                                                   f"{_AUTOMATION}: the owner and adults (endpoint audit 2026-12-06)"),
    ("PATCH", "/v1/automation/rules/{rule_id}"): Row(OWNER_ONLY_404, w.p_missing("/v1/automation/rules/{rule}", json={"name": "x"}),
                                                     f"{_AUTOMATION}: owner only"),
    ("POST", "/v1/automation/rules/{rule_id}/enable"): Row(OWNER_ONLY_404, w.p_missing("/v1/automation/rules/{rule}/enable"),
                                                           f"{_AUTOMATION}: owner only; nothing turns a rule on for itself"),
    ("POST", "/v1/automation/rules/{rule_id}/disable"): Row(grid(404, 403, 403, 403, 404), w.p_missing("/v1/automation/rules/{rule}/disable"),
                                                            f"{_AUTOMATION}: owner or agent (turning a rule off is always safe)"),
    ("DELETE", "/v1/automation/rules/{rule_id}"): Row(OWNER_ONLY_404, w.p_missing("/v1/automation/rules/{rule}"),
                                                      f"{_AUTOMATION}: owner only"),
    ("POST", "/v1/automation/rules/{rule_id}/dry-run"): Row(grid(404, 403, 403, 403, 404), w.p_missing("/v1/automation/rules/{rule}/dry-run", json={}),
                                                            f"{_AUTOMATION}: owner or agent; no side effects"),
    ("GET", "/v1/automation/runs"): Row(grid(200, 200, 403, 403, 200), w.p_static("/v1/automation/runs"),
                                        f"{_AUTOMATION}: the owner and adults see every run; an agent only its own rules' runs (endpoint audit 2026-12-06)"),
    ("GET", "/v1/automation/schedules"): Row(OWNER_ADULT, w.p_static("/v1/automation/schedules"),
                                             f"{_AUTOMATION}: the owner and adults (endpoint audit 2026-12-06)"),
    ("GET", "/v1/automation/state"): Row(READ_ANY, w.p_static("/v1/automation/state"), f"{_AUTOMATION}: any reader"),
    ("POST", "/v1/automation/pause"): Row(ONLY_OWNER, w.p_missing("/v1/automation/pause", json={}),
                                          "§12.5: agents never change the kill switch"),
    ("POST", "/v1/automation/resume"): Row(ONLY_OWNER, w.p_missing("/v1/automation/resume", json={}),
                                           "§12.5: agents never change the kill switch"),
    # ---- AI agent principals (AIG-03 #167): the owner's budget, cancel and resume controls -------------------------
    ("GET", "/v1/agents"): Row(ONLY_OWNER, w.p_static("/v1/agents"), "AIG-03: only the owner lists agents"),
    ("GET", "/v1/agents/discovered"): Row(ONLY_OWNER, w.p_static("/v1/agents/discovered"),
                                           "#627: only an owner reads discovered agents and their grants"),
    ("GET", "/v1/agents/{name}"): Row(ONLY_OWNER, w.p_static("/v1/agents/hermes"), "AIG-03: only the owner reads an agent"),
    ("PUT", "/v1/agents/{name}/budget"): Row(ONLY_OWNER, w.p_missing("/v1/agents/hermes/budget", json={"budget_per_day": 50}),
                                             "AIG-03: an agent never raises its own budget"),
    ("POST", "/v1/agents/{name}/cancel"): Row(ONLY_OWNER, w.p_missing("/v1/agents/hermes/cancel", json={}),
                                              "AIG-03: only the owner cancels an agent"),
    ("POST", "/v1/agents/{name}/resume"): Row(ONLY_OWNER, w.p_missing("/v1/agents/hermes/resume", json={}),
                                              "AIG-03: an agent never resumes itself"),
    # #627: an agent's NATS user (account AGENTS) is the owner's to add or remove; an agent never keys itself
    ("GET", "/v1/agents/{name}/inputs"): Row(ONLY_OWNER, w.p_static("/v1/agents/agent:probe/inputs"),
                                             "PR 6: only the owner reads what an agent can read outside"),
    ("PUT", "/v1/agents/{name}/inputs"): Row(ONLY_OWNER, w.p_missing("/v1/agents/agent:probe/inputs",
                                                                     json={"external_inputs": ["web"]}),
                                             "PR 6: only the owner changes it (an agent never lowers its own taint)"),
    ("GET", "/v1/agents/{name}/nats-key"): Row(ONLY_OWNER, w.p_static("/v1/agents/agent:probe/nats-key"),
                                               "#627: only the owner reads an agent's NATS key"),
    ("PUT", "/v1/agents/{name}/nats-key"): Row(ONLY_OWNER, w.p_missing("/v1/agents/agent:probe/nats-key", json={
        "nkey": new_user_key()[1]}), "#627: an agent never registers its own NATS key"),
    ("DELETE", "/v1/agents/{name}/nats-key"): Row(ONLY_OWNER, w.p_missing("/v1/agents/agent:probe/nats-key"),
                                                  "#627: only the owner removes an agent's NATS key"),
    # MH-6: the lobby of unknown agent keys is the owner's; no key waits in the matrix world, so approval is 404
    ("GET", "/v1/agents/lobby"): Row(ONLY_OWNER, w.p_static("/v1/agents/lobby"), "MH-6: only the owner reads the lobby"),
    ("POST", "/v1/agents/lobby/approve"): Row(OWNER_ONLY_404, w.p_missing("/v1/agents/lobby/approve", json={
        "pairing_code": "0000-0000", "name": "agent:probe"}), "MH-6: an agent never approves itself or another"),
    ("GET", "/v1/windows"): Row(READ_ANY, w.p_static("/v1/windows"), f"{_AUTOMATION}: any reader"),
    ("PUT", "/v1/windows/{window_id}"): Row(ONLY_OWNER, w.p_window_put, f"{_AUTOMATION}: only the owner edits windows"),
    # ---- offline content manager (NMD-02 #127). The security world has no Kiwix app in its catalogue, so the
    # owner's catalogue reads and plans stop at 409 kiwix_missing (no network is touched); everyone else is 403.
    ("GET", "/v1/content"): Row(ONLY_OWNER, w.p_static("/v1/content"), f"{_CONTENT}: the library is the owner's"),
    ("GET", "/v1/content/wikipedia"): Row(grid(409, 403, 403, 403, 403), w.p_static("/v1/content/wikipedia?lang=en"),
                                          f"{_CONTENT}: owner only"),
    ("GET", "/v1/content/updates"): Row(grid(409, 403, 403, 403, 403), w.p_static("/v1/content/updates"),
                                        f"{_CONTENT}: owner only"),
    ("POST", "/v1/content/plan"): Row(grid(409, 403, 403, 403, 403), w.p_missing("/v1/content/plan", json={}),
                                      f"{_CONTENT}: owner only"),
    ("POST", "/v1/content/changes"): Row(grid(409, 403, 403, 403, 403),
                                         w.p_missing("/v1/content/changes", json={"download_bytes": 0, "idempotency_key": "k"}),
                                         f"{_CONTENT}: owner only; the change itself waits for owner approval"),
    ("PUT", "/v1/content/auto-update"): Row(ONLY_OWNER, w.p_missing("/v1/content/auto-update", json={"enabled": False}),
                                            f"{_CONTENT}: only the owner turns the auto-update check on or off"),
    # ---- update policy for apps (NMD-07, #132: core/onemind_core/routers/updatepolicy.py) -------------------
    ("GET", "/v1/update-policy"): Row(READ_ANY, w.p_static("/v1/update-policy"), "NMD-07: any reader sees the knobs"),
    ("PUT", "/v1/update-policy"): Row(ONLY_OWNER, w.p_missing("/v1/update-policy", json={}),
                                      "NMD-07: only the owner changes the update policy"),
    ("GET", "/v1/update-policy/dry-run"): Row(READ_ANY, w.p_static("/v1/update-policy/dry-run"),
                                              "NMD-07: any reader sees what would update; it files nothing"),
    ("POST", "/v1/update-policy/resume"): Row(ONLY_OWNER, w.p_missing("/v1/update-policy/resume", json={"app_id": "whoami"}),
                                              "NMD-07: only the owner lifts a back-off"),
    ("GET", "/v1/update-policy/auto-update"): Row(READ_ANY, w.p_static("/v1/update-policy/auto-update"),
                                                  "App pipeline step 4: any reader sees whether apps update by themselves"),
    ("PUT", "/v1/update-policy/auto-update"): Row(ONLY_OWNER, w.p_missing("/v1/update-policy/auto-update", json={"on": False},
                                                                          headers={"Idempotency-Key": "sec-autoupdate"}),
                                                  "App pipeline step 4: only the owner turns automatic app updates on "
                                                  "or off; agents never"),
    # ---- backups and restores (an agent may request, never approve; reads are household only) ---------------
    ("GET", "/v1/care/checkup"): Row(OWNER_ONLY, w.p_static("/v1/care/checkup"), "FD-08 owner-only box check-up"),
    ("GET", "/v1/status"): Row(HOUSEHOLD, w.p_static("/v1/status"),
                               "FD-01: needs-attention view; owner, adult, agent read; guest and child 403"),
    ("GET", "/v1/selftest"): Row(HOUSEHOLD, w.p_static("/v1/selftest"),
                                 "K4: walks the caller's own read tools; owner, adult, agent read; guest and child 403"),
    ("GET", "/v1/backups/status"): Row(HOUSEHOLD, w.p_static("/v1/backups/status"), f"{_BACKUPS}: owner, adult, agent read"),
    ("GET", "/v1/backups/apps/{app_id}"): Row(HOUSEHOLD, w.p_static(f"/v1/backups/apps/{w.TARGET_APP}"),
                                              f"{_BACKUPS}: one app's backup card (Market 3.0); owner, adult, agent read"),
    ("GET", "/v1/backups/destinations"): Row(grid(200, 200, 403, 403, 403), w.p_static("/v1/backups/destinations"),
                                             f"{_BACKUPS}: destination labels are for owner and adult"),
    ("POST", "/v1/backups/destinations"): Row(grid(422, 403, 403, 403, 403),
                                              w.p_missing("/v1/backups/destinations", json={"kind": "usb", "label": "x", "config": {}}),
                                              f"{_BACKUPS}: only the owner changes where backups go"),
    ("DELETE", "/v1/backups/destinations/{dest_id}"): Row(OWNER_ONLY_404, w.p_missing("/v1/backups/destinations/{dest}"),
                                                          f"{_BACKUPS}: only the owner changes where backups go"),
    ("POST", "/v1/backups/runs"): Row(OFF, w.p_missing("/v1/backups/runs", json={}), f"{_BACKUPS}: request; owner approves"),
    ("POST", "/v1/backups/copies"): Row(OFF_OWNER_ONLY, w.p_missing("/v1/backups/copies", json={
        "destination_id": "dst_0123456789abcdef", "recovery_key": "-".join(["AAAA"] * 13)}),
        "sovereign export: only an owner can request a copy"),
    ("GET", "/v1/backups/runs"): Row(HOUSEHOLD, w.p_static("/v1/backups/runs"), f"{_BACKUPS}: household read"),
    ("GET", "/v1/backups/runs/{run_id}"): Row(HOUSEHOLD_404, w.p_missing("/v1/backups/runs/{run}"), f"{_BACKUPS}: household read"),
    ("GET", "/v1/backups/snapshots"): Row(OFF_HOUSEHOLD, w.p_static("/v1/backups/snapshots"), f"{_BACKUPS}: household read"),
    ("GET", "/v1/backups/snapshots/{snapshot_id}"): Row(OFF_HOUSEHOLD, w.p_missing("/v1/backups/snapshots/{snap}"),
                                                        f"{_BACKUPS}: household read"),
    ("GET", "/v1/backups/snapshots/{snapshot_id}/tree"): Row(OFF_OWNER_ONLY, w.p_missing("/v1/backups/snapshots/{snap}/tree"),
                                                             f"{_BACKUPS}: browsing a snapshot's files is owner only"),
    ("GET", "/v1/backups/snapshots/{snapshot_id}/file"): Row(OFF_OWNER_ONLY, w.p_missing("/v1/backups/snapshots/{snap}/file?path=/a"),
                                                             f"{_BACKUPS}: reading a snapshot's files is owner only"),
    ("POST", "/v1/backups/verify"): Row(OFF, w.p_missing("/v1/backups/verify", json={}), f"{_BACKUPS}: request; owner approves"),
    ("GET", "/v1/backups/verifications"): Row(OFF_HOUSEHOLD, w.p_static("/v1/backups/verifications"), f"{_BACKUPS}: household read"),
    ("GET", "/v1/backups/content"): Row(OFF_HOUSEHOLD, w.p_static("/v1/backups/content"),
                                        f"{_BACKUPS}: household read of the content tier and its size (BAK-03)"),
    ("POST", "/v1/backups/content"): Row(OFF_OWNER_ONLY, w.p_missing("/v1/backups/content", json={"app_id": "whoami", "enabled": False}),
                                         f"{_BACKUPS}: only the owner switches the content tier (BAK-03)"),
    ("POST", "/v1/restores"): Row(OFF_OWNER_ONLY, w.p_missing("/v1/restores", json={"snapshot_id": "abcdef0123456789", "scope": {"app_id": "whoami"}}),
                                  f"{_BACKUPS}: only the owner asks for a restore"),
    ("GET", "/v1/restores"): Row(HOUSEHOLD, w.p_static("/v1/restores"), f"{_BACKUPS}: household read"),
    ("GET", "/v1/restores/{restore_id}"): Row(HOUSEHOLD_404, w.p_missing("/v1/restores/{restore}"), f"{_BACKUPS}: household read"),
    ("GET", "/v1/backups/kit"): Row(ONLY_OWNER, w.p_static("/v1/backups/kit"), f"{_BACKUPS}: the emergency kit is owner only"),
    # #1124: the kit is issued even with backups off (a kit without a destination), so the owner gets 201
    ("POST", "/v1/backups/kit"): Row(grid(201, 403, 403, 403, 403), w.p_static("/v1/backups/kit"), f"{_BACKUPS}: the emergency kit is owner only"),
    # The request files the same issuance (D-028: no destination needed, so 202 with backups off)
    ("POST", "/v1/backups/kit/request"): Row(grid(202, 403, 403, 403, 403), w.p_static("/v1/backups/kit/request"),
                                             f"{_BACKUPS}: only the owner files a kit request"),
    ("POST", "/v1/backups/kit/{action_id}/claim"): Row(OWNER_ONLY_404, w.p_static("/v1/backups/kit/act_missing/claim"),
                                                       f"{_BACKUPS}: only the approving owner session claims the key"),
    ("POST", "/v1/backups/kit/attach"): Row(OFF_OWNER_ONLY, w.p_missing("/v1/backups/kit/attach", json={"groups": ["AAAA"] * 13, "check": "AAAA"}),
                                            f"{_BACKUPS}: the emergency kit is owner only (25a: attach it to newer destinations)"),
    ("POST", "/v1/backups/kit/confirm"): Row(OWNER_ONLY_404, w.p_missing("/v1/backups/kit/confirm", json={"answers": {}}),
                                             f"{_BACKUPS}: the emergency kit is owner only"),
    # ---- first-run settings (contract 12.41) ----------------------------------------------------------------
    ("GET", "/v1/onboarding/state"): Row(ONLY_OWNER, w.p_static("/v1/onboarding/state"), "contract 12.41: owner only, read-only wizard state"),
    ("GET", "/v1/config/export"): Row(ONLY_OWNER, w.p_static("/v1/config/export"), "config-as-code: owner-only settings export"),
    ("POST", "/v1/config/diff"): Row(grid(422, 403, 403, 403, 403), w.p_missing("/v1/config/diff", json={
        "files": {"settings.yaml": "schema: unsupported"}}), "config-as-code: owner-only dry run validates the version"),
    ("POST", "/v1/config/apply"): Row(grid(422, 403, 403, 403, 403), w.p_missing("/v1/config/apply", json={
        "files": {"settings.yaml": "schema: unsupported"}, "revision": "a" * 64}), "config-as-code: owner-only filing"),
    # ---- recovery bundles (BOX-EXPORT-IMPORT §8, §9): the owner's alone, never an agent's ------------------
    ("GET", "/v1/box/bundle/preview"): Row(ONLY_OWNER, w.p_static("/v1/box/bundle/preview"),
                                           "box bundle: owner-only export preview"),
    ("POST", "/v1/box/exports"): Row(grid(422, 403, 403, 403, 403), w.p_missing("/v1/box/exports", json={
        "recovery_key": "not a key"}), "box bundle: owner-only export request; the owner approves"),
    ("GET", "/v1/box/exports/{export_id}/file"): Row(grid(404, 403, 403, 403, 403), w.p_static("/v1/box/exports/missing/file"),
                                                     "box bundle: only an owner downloads a sealed export"),
    ("POST", "/v1/box/imports/inspect"): Row(grid(422, 403, 403, 403, 403), w.p_missing("/v1/box/imports/inspect", json={
        "bundle": "not base64!"}), "box bundle: owner-only inspection, writes nothing"),
    ("POST", "/v1/box/imports"): Row(grid(422, 403, 403, 403, 403), w.p_missing("/v1/box/imports", json={
        "bundle": "not base64!"}), "box bundle: owner-only import request; the owner approves"),
    ("GET", "/v1/onboarding/settings"): Row(ONLY_OWNER, w.p_static("/v1/onboarding/settings"), "contract 12.41: owner only, audited"),
    ("PUT", "/v1/onboarding/settings"): Row(ONLY_OWNER, w.p_missing("/v1/onboarding/settings", json={
        "box_name": "home-hub", "time_zone": "UTC", "backup_choice": "later"}), "contract 12.41: owner only, audited"),
    ("POST", "/v1/onboarding/restore/candidates"): Row(OFF_OWNER_ONLY, w.p_missing("/v1/onboarding/restore/candidates", json={
        "destination_id": "dst_0123456789abcdef"}), "UMB-P08: first-run restore listing is owner only (503: backups off in the matrix)"),
    ("POST", "/v1/onboarding/restore/copy"): Row(OFF_OWNER_ONLY, w.p_missing("/v1/onboarding/restore/copy", json={
        "destination_id": "dst_0123456789abcdef", "box_id": "old-box", "root_fingerprint": "a" * 64,
        "recovery_key": "-".join(["AAAA"] * 13)}), "sovereign discovery: first-run owner only"),
    ("POST", "/v1/onboarding/restore/apps"): Row(OFF_OWNER_ONLY, w.p_missing("/v1/onboarding/restore/apps", json={
        "destination_id": "dst_0123456789abcdef", "box_id": "old-box", "recovery_key": "K" * 40, "run_id": "run_old",
        "app_id": "notes"}), "UMB-P08: restoring an app from another box's backup is owner only (503: backups off in the matrix)"),
    # ---- the person's own Home (UMB-P07, #144) --------------------------------------------------------------
    # Every person has one (child included); an agent has none. The write is probed without If-Match, so a
    # person who is let in gets 428: the route never reaches the store without a validator.
    ("GET", "/v1/me/home"): Row(grid(200, 200, 200, 200, 403), w.p_static("/v1/me/home"),
                                "desktop-ui.md 4.3: a person reads only their own Home; agents have none"),
    ("PUT", "/v1/me/home"): Row(grid(428, 428, 428, 428, 403), w.p_missing("/v1/me/home", json={}),
                                "desktop-ui.md 4.3: a person writes only their own Home; If-Match is required"),
    ("GET", "/v1/me/home/pages"): Row(grid(200, 200, 200, 200, 403), w.p_static("/v1/me/home/pages"),
                                      "a person reads only their own Home pages; agents have none"),
    ("PUT", "/v1/me/home/pages"): Row(grid(428, 428, 428, 428, 403), w.p_missing("/v1/me/home/pages", json={
        "pages": [{"id": "home", "name": "Home", "cards": []}]}),
        "a person writes only their own Home pages; If-Match is required"),
    ("GET", "/v1/appearance"): Row(grid(200, 200, 200, 200, 403), w.p_static("/v1/appearance"),
                                   "Theme from the box: a person reads their own look (Home appearance plus the box's accent and brand); agents have none"),
    ("GET", "/v1/me/spaces"): Row(grid(200, 200, 200, 200, 403), w.p_static("/v1/me/spaces"),
                                  "Spaces (B1): a person reads only their own Spaces; agents have none"),
    ("PUT", "/v1/me/spaces"): Row(grid(428, 428, 428, 428, 403),
                                  lambda world: w.Req("/v1/me/spaces", json=default_spaces().model_dump(mode="json")),
                                  "Spaces (B1): a person writes only their own Spaces; If-Match is required"),
    ("PATCH", "/v1/me"): Row(grid(403, 403, 403, 200, 403), w.p_missing("/v1/me", json={"display_name": "Probe"}),
                             "a person with a stored account (the household child here) sets only their own display name; the static token "
                             "probes have no account row to name (the signed-in 200 paths are in test_identity.py)", ID),
    # ---- My devices (#715): a person's own session only; the static-token probes and agents hold none --------
    ("GET", "/v1/mail/accounts"): Row(ONLY_OWNER, w.p_static("/v1/mail/accounts"), "F2: a Mail account belongs to its owner"),
    ("POST", "/v1/mail/sync"): Row(OWNER_ONLY_404, w.p_missing("/v1/mail/sync",
        json={"account_id": "00000000-0000-4000-8000-000000000001"}, headers={"Idempotency-Key": "test-mail-sync"}),
        "F2: only the account owner can import a mailbox"),
    ("POST", "/v1/mail/requests"): Row(grid(422, 403, 403, 403, 403), w.p_missing("/v1/mail/requests",
        json={}, headers={"Idempotency-Key": "test-mail-request"}), "F2: owner may file a valid Mail proposal"),
    ("GET", "/v1/mail/requests/{action_id}"): Row(OWNER_ONLY_404, w.p_static("/v1/mail/requests/no-such-draft"),
        "F2: only the owner can review their Mail proposal"),
    ("GET", "/v1/messages/chat"): Row(OWNER_ADULT, w.p_static("/v1/messages/chat"),
        "F3: each allowed household role reads its own chat membership"),
    ("POST", "/v1/messages/chat"): Row(own_credentials(403), w.p_missing("/v1/messages/chat",
        json={"action": "activate"}, headers={"Idempotency-Key": "00000000-0000-4000-8000-000000000001"}),
        "F3: direct chat changes require an interactive OneMind session", ID),
    ("GET", "/v1/messages/chat/requests/{action_id}"): Row(OWNER_ONLY_404, w.p_static("/v1/messages/chat/requests/no-such-draft"),
        "F3: only the owner can review their Messages proposal"),
    ("GET", "/v1/calls"): Row(own_credentials(403), w.p_static("/v1/calls"),
        "F4: only a signed-in participant sees their own call", ID),
    ("POST", "/v1/calls"): Row(own_credentials(403), w.p_missing("/v1/calls",
        json={"action": "dial", "to": "peer", "mode": "voice"}, headers={"Idempotency-Key": "00000000-0000-4000-8000-000000000001"}),
        "F4: signaling requires the participant's own session", ID),
    ("GET", "/v1/weather"): Row(OWNER_ADULT, w.p_static("/v1/weather"),
                                "F5: owner and adult may read the box forecast and allowed outdoor sensor"),
    ("GET", "/v1/recorder"): Row(OWNER_ADULT, w.p_static("/v1/recorder"),
        "F7: recorder status is visible to allowed household roles"),
    ("POST", "/v1/recorder"): Row(grid(404, 404, 403, 403, 403), w.p_missing("/v1/recorder",
        json={"filename": "recording-00000000-0000-4000-8000-000000000001.wav", "title": "Test recording"},
        headers={"Idempotency-Key": "test-recorder"}), "F7: only an allowed person can save their own recording"),
    ("GET", "/v1/recorder/requests/{action_id}"): Row(OWNER_ONLY_404, w.p_static("/v1/recorder/requests/no-such-draft"),
        "F7: only the owner may review their recording proposal"),
    ("GET", "/v1/calculator"): Row(grid(200, 200, 200, 403, 403),
        w.p_static("/v1/calculator?expression=1%2B1"), "F10: any household role may calculate, agent uses MCP"),
    ("GET", "/v1/native-library/{kind}"): Row(own_credentials(403), w.p_static("/v1/native-library/media"),
        "F11: installed private catalogues require a signed-in owner session", ID),
    ("GET", "/v1/me/devices"): Row(own_credentials(200), w.p_static("/v1/me/devices"),
                                   "#715 a signed-in person lists their own devices", ID),
    ("DELETE", "/v1/me/devices/{device_id}"): Row(own_credentials(200), w.p_static("/v1/me/devices/mdv_no_such_device"),
                                                  "#715 Lost this device: a person's own session; an id that is gone is a "
                                                  "no-op 200 (idempotent)", ID),
    ("GET", "/v1/find"): Row(own_credentials(403), w.p_static("/v1/find"), "#889: only an owner's own session", ID),
    ("PUT", "/v1/find/device"): Row(own_credentials(403), w.p_missing("/v1/find/device", json={},
        headers={"Idempotency-Key": "test-find-update"}), "#889: only this device's owner session can change consent", ID),
    ("POST", "/v1/find/devices/{device_id}/ring"): Row(own_credentials(403), w.p_missing(
        "/v1/find/devices/mdv_000000000000000000000000/ring", headers={"Idempotency-Key": "test-find-ring"}),
        "#889: owners can request a sound for their own device", ID),
    # ---- apps, plans, databases -----------------------------------------------------------------------------
    ("GET", "/v1/apps/{app_id}/credentials"): Row(OWNER_ONLY_404, w.p_static(f"/v1/apps/{w.TARGET_APP}/credentials"),
                                                  "contract 12.40: the generated login is owner only"),
    # ---- app secrets and the F-7 override (docs/leap/core/SECRETS.md) ---------------------------------------
    ("GET", "/v1/secrets/public-key"): Row(grid(200, 200, 200, 403, 200), w.p_static("/v1/secrets/public-key"),
                                           "the public half of the box's sealing key: any reader; a child has no scope for it (403)"),
    ("GET", "/v1/apps/{app_id}/secrets"): Row(grid(200, 200, 200, 404, 200), w.p_static(f"/v1/apps/{w.TARGET_APP}/secrets"),
                                              "key names and set flags, never a value; follows per-app sharing (404)"),
    ("POST", "/v1/apps/{app_id}/secrets"): Row(grid(409, 403, 403, 403, 403), w.p_missing(f"/v1/apps/{w.TARGET_APP}/secrets", json={}),
                                               "owner only (409: this fixture app declares no secrets); nobody else"),
    ("GET", "/v1/apps/{app_id}/owner-override"): Row(grid(200, 403, 403, 403, 403), w.p_static(f"/v1/apps/{w.TARGET_APP}/owner-override"),
                                                     "F-7 approval-card info: owner only"),
    ("GET", "/v1/apps/{app_id}/risk"): Row(grid(200, 200, 200, 404, 200), w.p_static(f"/v1/apps/{w.TARGET_APP}/risk"),
                                           "the app's risk level: any reader; a child sees only shared apps (404)"),
    ("GET", "/v1/apps/{app_id}/plan"): Row(grid(200, 200, 200, 404, 200), w.p_static(f"/v1/apps/{w.TARGET_APP}/plan"),
                                           "a preview of an install: any reader; a child sees only shared apps (404)"),
    ("GET", "/v1/apps/{app_id}/releases"): Row(grid(200, 200, 200, 404, 200), w.p_static(f"/v1/apps/{w.TARGET_APP}/releases"),
                                               "app rollback: the kept releases of an app; any reader, a child sees only shared apps (404)"),
    ("POST", "/v1/plans"): Row(grid(200, 403, 403, 403, 200), w.p_missing("/v1/plans", json={"type": "app.install", "params": {"app_id": w.TARGET_APP}}),
                               "an owner or agent may preview an action; a plan changes nothing"),
    # ---- app store depth (contract 12.22) ---------------------------------------------------------------------
    ("GET", "/v1/apps/{app_id}/settings"): Row(grid(200, 200, 200, 404, 200), w.p_static(f"/v1/apps/{w.TARGET_APP}/settings"),
                                               "12.22: any reader; values only for owner and adult"),
    ("GET", "/v1/apps/{app_id}/dependencies"): Row(grid(200, 200, 200, 404, 200), w.p_static(f"/v1/apps/{w.TARGET_APP}/dependencies"), "12.22: any reader"),
    ("GET", "/v1/apps/{app_id}/host-ports"): Row(grid(200, 200, 200, 404, 200), w.p_static(f"/v1/apps/{w.TARGET_APP}/host-ports"), "12.22: any reader"),
    ("GET", "/v1/apps/{app_id}/placement"): Row(CHILD_CANNOT, w.p_static(f"/v1/apps/{w.TARGET_APP}/placement"),
                                                "12.11 CORE-FABRIC-4: names the machines, so nodes:read like /v1/nodes"),
    ("GET", "/v1/apps/{app_id}/exposure"): Row(grid(200, 200, 200, 404, 200), w.p_static(f"/v1/apps/{w.TARGET_APP}/exposure"), "12.22: any reader"),
    ("GET", "/v1/system-apps"): Row(grid(200, 200, 200, 200, 200), w.p_static("/v1/system-apps"),
                                    "built-in apps list: any reader; a child or agent sees only the apps shared with them, as in /v1/apps"),
    ("GET", "/v1/settings/photos"): Row(grid(200, 200, 200, 404, 404), w.p_static("/v1/settings/photos"),
                                          "Photos visibility follows /v1/system-apps; only owners with approval scope see pending IDs"),
    ("PUT", "/v1/settings/photos"): Row(grid(202, 403, 403, 403, 403), w.p_missing("/v1/settings/photos", json={"enabled": False}),
                                          "only an owner may ask to switch Photos; it files app.disable/app.enable for approval"),
    # ---- share (Send to, #612; core/tests/test_share.py) -------------------------------------------------------
    ("GET", "/v1/share/types"): Row(grid(200, 200, 200, 200, 200), w.p_static("/v1/share/types"), "#612 share type registry: any reader"),
    ("GET", "/v1/share/targets"): Row(grid(200, 200, 200, 200, 200), w.p_static("/v1/share/targets?type=file"),
                                      "#612 Send to list: any reader; each sees only the apps shared with them"),
    ("POST", "/v1/share"): Row(grid(201, 201, 403, 403, 403), w.p_missing(
        "/v1/share", json={"to": "files", "verb": "open", "object": {"type": "file", "ref": "shared:probe.txt"}}),
        "#612: an owner or adult hands an object to an app; an agent only drafts (AI never actuates)"),
    ("GET", "/v1/nearby-share"): Row(own_credentials(403), w.p_static("/v1/nearby-share"),
        "F9: only a signed-in household owner or adult over LAN or mesh; matrix owner/adult are static tokens"),
    ("POST", "/v1/nearby-share"): Row(own_credentials(403), w.p_missing("/v1/nearby-share",
        headers={"Idempotency-Key": "nearby-probe"}, json={"action": "accept", "id": "a0000000-0000-4000-8000-000000000001"}),
        "F9: a signed-in participant on LAN or mesh offers or decides; the matrix has no eligible session"),
    ("GET", "/v1/surfaces"): Row(grid(200, 200, 200, 200, 200), w.p_static("/v1/surfaces"),
                                 "#605 surface registry: any reader; a child or agent sees only the apps shared with them"),
    ("GET", "/v1/sources"): Row(READ_ANY, w.p_static("/v1/sources"), "12.22: any reader"),
    ("GET", "/v1/sources/{source_id}"): Row(READ_ANY_404, w.p_static("/v1/sources/src_00000000000000000000000000"), "12.22: any reader; missing is 404"),
    ("GET", "/v1/custom-apps"): Row(ONLY_OWNER, w.p_static("/v1/custom-apps"), "PLG-GIT-01: repository URLs and deploy history are the owner's"),
    ("GET", "/v1/custom-apps/{app_id}"): Row(OWNER_ONLY_404, w.p_static("/v1/custom-apps/no-such-app"), "PLG-GIT-01: owner only; missing is 404"),
    ("POST", "/v1/custom-apps/plan"): Row(grid(422, 403, 403, 403, 403), w.p_missing("/v1/custom-apps/plan", json={"url": "http://x.invalid/r", "ref": "main"}),
                                          "PLG-GIT-01: planning fetches a repository, so owner only; the probe's http URL is refused (422) before any fetch"),
    ("POST", "/v1/custom-apps/{app_id}/rollback"): Row(OWNER_ONLY_404, w.p_missing("/v1/custom-apps/no-such-app/rollback", json={}),
                                                       "PLG-GIT-01: owner only; a missing custom app is 404"),
    ("POST", "/v1/deploy/compose/plan"): Row(grid(422, 403, 403, 403, 403), w.p_missing("/v1/deploy/compose/plan", json={"app_id": "imp", "compose": "x"}),
                                             "Market 2.0 task 7: a Compose plan pins images on the box, so owner only like /v1/custom-apps/plan; the probe's text is not Compose (422)"),
    ("POST", "/v1/deploy/helm/plan"): Row(grid(422, 403, 403, 403, 403), w.p_missing("/v1/deploy/helm/plan", json={"app_id": "imp", "chart": "x", "version": "1.2.3"}),
                                          "Market 2.0 task 7: a Helm plan renders a chart on the box, so owner only like /v1/custom-apps/plan; a bare chart name with no repo is refused (422) before any render"),
    ("POST", "/v1/deploy/image/plan"): Row(grid(422, 403, 403, 403, 403), w.p_missing("/v1/deploy/image/plan", json={"image": "https://x"}),
                                           "one-step image install (founder 2026-12-06): pins an image on the box, so owner only like /v1/deploy/compose/plan; a URL is not an image name (422)"),
    ("GET", "/v1/market/catalogue"): Row(ANY_PRINCIPAL, w.p_static("/v1/market/catalogue"),
                                         "Market catalogue read: apps:read like /v1/apps; each caller sees only the apps shared with them"),
    ("GET", "/v1/market/updates"): Row(ANY_PRINCIPAL, w.p_static("/v1/market/updates"),
                                       "Market update list: apps:read like /v1/apps; each caller sees only the apps shared with them"),
    ("POST", "/v1/market/updates/propose"): Row(ONLY_OWNER, w.p_static("/v1/market/updates/propose"),
                                                "files app.update requests an owner approves; actions:approve and owner only like /v1/custom-apps/plan; agents never"),
    ("GET", "/v1/app-registry"): Row(ANY_PRINCIPAL, w.p_static("/v1/app-registry"),
                                     "every app the caller may see in one shape: apps:read like /v1/apps, filtered by sharing"),
    ("GET", "/v1/kits"): Row(ANY_PRINCIPAL, w.p_static("/v1/kits"), "Market 3.0 task 13: kits are catalogue reads, apps:read like /v1/apps; members a caller cannot see are filtered"),
    ("GET", "/v1/kits/{kit_id}"): Row(cells(404, **GONE, plugin=DECIDE, automation=DECIDE, node=DECIDE), w.p_static("/v1/kits/no-such-kit"),
                                      "Market 3.0 task 13: apps:read like /v1/apps/{app_id}; a missing kit is 404 for every reader"),
    ("POST", "/v1/kits/{kit_id}/install"): Row(cells(403, **GONE, owner=404, agent=404, app_agent=404, plugin=DENIED,
                                                     automation=DENIED, node=DENIED),
                                               w.p_missing("/v1/kits/no-such-kit/install"),
                                               "kit.install: whoever may request app.install (owner or agent) files it and a missing kit "
                                               "is 404; people below owner, plugins, automations and nodes are refused before the kit is read"),
    # ---- files ----------------------------------------------------------------------------------------------
    ("GET", "/v1/files/roots"): Row(grid(200, 200, 200, 200, 200), w.p_static("/v1/files/roots"), f"{_FILES}: people list their spaces"),
    ("GET", "/v1/files/list"): Row(grid(200, 200, 200, 200, 403), w.p_static("/v1/files/list?root=shared&path=/"),
                                   f"{_FILES}: people browse; an agent needs a grant (none here)"),
    ("GET", "/v1/files/recent"): Row(grid(200, 200, 200, 200, 200), w.p_static("/v1/files/recent"),
                                     f"{_FILES}: recent metadata is limited to whole roots this caller may read"),
    ("GET", "/v1/files/stat"): Row(grid(200, 200, 200, 200, 403), w.p_static("/v1/files/stat?root=shared&path=/"),
                                   f"{_FILES}: people browse; an agent needs a grant"),
    ("GET", "/v1/search"): Row(grid(200, 200, 200, 200, 200), w.p_static("/v1/search?q=report"),
                               "#611 global search: any signed-in caller; each hit is filtered by the caller's own grants"),
    ("GET", "/v1/sync/changes"): Row(grid(200, 200, 200, 200, 403), w.p_static("/v1/sync/changes?root=shared"),
                                     f"{_FILES}: the change feed (#698) follows read access to the whole root"),
    ("POST", "/v1/sync/chunks/missing"): Row(grid(200, 200, 403, 403, 403), w.p_missing(
        "/v1/sync/chunks/missing", json={"root": "shared", "hashes": ["0" * 64]}),
        f"{_FILES}: chunk leases are owner-scoped for sessions and need root write access"),
    ("PUT", "/v1/sync/chunks/{chunk_hash}"): Row(grid(200, 200, 403, 403, 403), w.p_missing(
        "/v1/sync/chunks/2d711642b726b04401627ca9fbac32f5c8530fb1903cc4db02258717921a4881?root=shared", content=b"x"),
        f"{_FILES}: staging chunks is owner-scoped for sessions and needs root write access"),
    ("POST", "/v1/sync/commit"): Row(grid(404, 404, 403, 403, 403), w.p_missing("/v1/sync/commit", json={
        "root": "shared", "path": "/no-such-folder/probe", "size": 0,
        "sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855", "chunks": []}),
        f"{_FILES}: chunked commits are owner-scoped for sessions and need write access; the probe folder is missing"),
    ("POST", "/v1/sync/delete"): Row(grid(404, 404, 403, 403, 403), w.p_missing("/v1/sync/delete", json={
        "root": "shared", "path": "/no-such-folder/probe", "type": "dir", "base_revision": 1}),
        f"{_FILES}: a conditional delete needs exactly what a commit needs; the probe folder is missing"),
    ("POST", "/v1/sync/locks"): Row(grid(404, 404, 403, 403, 403), w.p_missing("/v1/sync/locks", json={"root": "shared", "path": "/no-such-file"}),
                                   f"{_FILES}: an advisory lock (#699) is a write intent; the probe's file is missing (404)"),
    ("GET", "/v1/sync/locks"): Row(grid(200, 200, 200, 200, 403), w.p_static("/v1/sync/locks?root=shared"),
                                  f"{_FILES}: locks (#699) follow read access to the path"),
    ("POST", "/v1/sync/locks/{lock_id}/refresh"): Row(grid(404, 404, 404, 404, 404), w.p_missing(
        "/v1/sync/locks/lck_00000000000000000000000000/refresh", json={}), f"{_FILES}: only the holder refreshes (none here)"),
    ("DELETE", "/v1/sync/locks/{lock_id}"): Row(grid(404, 404, 404, 404, 404), w.p_missing(
        "/v1/sync/locks/lck_00000000000000000000000000"), f"{_FILES}: the holder or an owner releases (none here)"),
    ("GET", "/v1/sync/versions"): Row(grid(404, 404, 404, 404, 403), w.p_static("/v1/sync/versions?root=shared&path=/a"),
                                      f"{_FILES}: versions (#699) follow read access; the probe's file is missing"),
    # OneMind Sync for app records (D-033, docs/design/SYNC.md): each person syncs only their own items; the "*" route
    # scope keeps a child's narrow token out (as on file sync) and the handler refuses every non-person.
    ("GET", "/v1/sync/reminders/changes"): Row(grid(200, 200, 200, 403, 403), w.p_static("/v1/sync/reminders/changes"),
                                               "docs/design/SYNC.md; core/tests/test_sync_reminders.py: your own items only"),
    ("POST", "/v1/sync/reminders/push"): Row(grid(200, 200, 200, 403, 403), w.p_missing("/v1/sync/reminders/push", json={
        "ops": [{"key": "probe-0001", "item_id": "00000000-0000-4000-8000-000000000001", "op": "upsert", "base_version": None,
                 "data": {"title": "probe"}}]}),
        "docs/design/SYNC.md; core/tests/test_sync_reminders.py: a person pushes their own items; an agent never writes them"),
    ("GET", "/v1/files/preview"): Row(grid(404, 404, 404, 404, 403), w.p_static("/v1/files/preview?root=shared&path=/a"),
                                      f"{_FILES}: people browse; an agent needs a grant"),
    ("GET", "/v1/files/thumbnail"): Row(grid(404, 404, 404, 404, 403), w.p_static("/v1/files/thumbnail?root=shared&path=/a"),
                                        f"{_FILES}: people browse; an agent needs a grant"),
    ("GET", "/v1/files/details"): Row(grid(404, 404, 404, 404, 403), w.p_static("/v1/files/details?root=shared&path=/a"),
                                      f"{_FILES}: people browse; a photo's camera and GPS are person data, so an agent never reads them"),
    ("GET", "/v1/files/download"): Row(grid(404, 404, 404, 404, 403), w.p_static("/v1/files/download?root=shared&path=/a"),
                                       f"{_FILES}: people browse; an agent needs a grant"),
    ("GET", "/v1/files/versions"): Row(grid(200, 200, 200, 200, 403), w.p_static("/v1/files/versions?root=shared&path=/a"),
                                       "BAK-04: a person can read local history within their Files access"),
    ("POST", "/v1/files/ops"): Row(grid(200, 200, 403, 403, 403), w.p_missing("/v1/files/ops", json={"op": "mkdir", "root": "shared", "path": "/probe"}),
                                   f"{_FILES}: owner and adult write; guests read only; an agent needs a grant"),
    ("GET", "/v1/files/trash"): Row(grid(200, 200, 403, 200, 403), w.p_static("/v1/files/trash"), f"{_FILES}: each person with a Home can read their trash"),
    ("GET", "/v1/files/quotas"): Row(ONLY_OWNER, w.p_static("/v1/files/quotas"), f"{_FILES}: owner only"),
    ("PUT", "/v1/files/quotas/{person_id}"): Row(ONLY_OWNER, w.p_missing("/v1/files/quotas/owner", json={"limit_bytes": 1}),
                                                 f"{_FILES}: owner only"),
    ("POST", "/v1/files/grants"): Row(grid(202, 403, 403, 403, 403), w.p_missing(
        "/v1/files/grants", json={"subject": {"kind": "app", "id": "whoami"}, "root": "shared", "path": "/", "access": "r"}),
        f"{_FILES}: only the owner asks to open files to an app or agent, and it waits for approval"),
    ("POST", "/v1/files/trash/empty"): Row(grid(202, 202, 403, 403, 403), w.p_missing("/v1/files/trash/empty", json={}),
                                           f"{_FILES}: signed-in owners file; the legacy adult token still needs owner approval"),
    ("GET", "/v1/files/requests"): Row(grid(200, 200, 200, 200, 200), w.p_static("/v1/files/requests"), f"{_FILES}: each sees their own"),
    ("GET", "/v1/files/requests/{request_id}"): Row(grid(404, 404, 404, 404, 404), w.p_missing("/v1/files/requests/{request}"), f"{_FILES}: each sees their own"),
    ("POST", "/v1/files/requests/{request_id}/approve"): Row(OWNER_ONLY_404, w.p_missing("/v1/files/requests/{request}/approve"),
                                                             f"{_FILES}: only the owner approves; agents never"),
    ("POST", "/v1/files/requests/{request_id}/deny"): Row(OWNER_ONLY_404, w.p_missing("/v1/files/requests/{request}/deny"),
                                                          f"{_FILES}: only the owner denies"),
    ("POST", "/v1/files/requests/{request_id}/cancel"): Row(grid(404, 404, 404, 404, 404), w.p_missing("/v1/files/requests/{request}/cancel"),
                                                            f"{_FILES}: a requester cancels their own"),
    ("GET", "/v1/files/grants"): Row(grid(200, 200, 200, 200, 200), w.p_static("/v1/files/grants"), f"{_FILES}: each sees their own"),
    ("DELETE", "/v1/files/grants/{grant_id}"): Row(grid(404, 404, 404, 404, 404), w.p_missing("/v1/files/grants/{grant}"), f"{_FILES}: revoking what you hold"),
    # #693 browser downloads in quarantine: people see their own (owners all); only an owner asks to release one.
    ("GET", "/v1/files/downloads"): Row(grid(200, 200, 200, 200, 403), w.p_static("/v1/files/downloads"),
                                        f"{_FILES}: each person their own held downloads, an owner all; agents refused"),
    ("GET", "/v1/files/downloads/{download_id}"): Row(grid(404, 404, 404, 404, 403), w.p_missing("/v1/files/downloads/{download}"),
                                                      f"{_FILES}: where one is now: its person or an owner; others see 404"),
    ("POST", "/v1/files/downloads/{download_id}/release"): Row(OWNER_ONLY_404, w.p_missing("/v1/files/downloads/{download}/release"),
                                                              f"{_FILES}: only an owner asks; an owner approves the action"),
    ("DELETE", "/v1/files/downloads/{download_id}"): Row(grid(404, 404, 404, 404, 403), w.p_missing("/v1/files/downloads/{download}"),
                                                         f"{_FILES}: the person who downloaded it or an owner; others see 404"),
    ("OPTIONS", "/v1/files/uploads"): Row(cells(204), w.p_static("/v1/files/uploads"), "tus capability discovery is open and read only"),
    ("POST", "/v1/files/uploads"): Row(grid(201, 201, 403, 403, 403), w.p_missing(
        "/v1/files/uploads", headers={**w.TUS, "Upload-Length": "1", "Upload-Metadata": w.UPLOAD_META}),
        f"{_FILES}: owner and adult upload; guests read only; an agent needs a grant"),
    ("HEAD", "/v1/files/uploads/{upload_id}"): Row(grid(404, 404, 404, 404, 404), w.p_missing("/v1/files/uploads/{upload}", headers=w.TUS), f"{_FILES}: your own upload"),
    ("GET", "/v1/files/uploads/{upload_id}"): Row(grid(404, 404, 404, 404, 404), w.p_missing("/v1/files/uploads/{upload}"), f"{_FILES}: your own upload"),
    ("PATCH", "/v1/files/uploads/{upload_id}"): Row(grid(404, 404, 404, 404, 404), w.p_missing(
        "/v1/files/uploads/{upload}", content=b"x",
        headers={**w.TUS, "Content-Type": "application/offset+octet-stream", "Upload-Offset": "0"}), f"{_FILES}: your own upload"),
    ("DELETE", "/v1/files/uploads/{upload_id}"): Row(grid(404, 404, 404, 404, 404), w.p_missing("/v1/files/uploads/{upload}", headers=w.TUS), f"{_FILES}: your own upload"),
    # ---- WOPI host (#675): minting still needs a signed-in owner session, so none of these callers can
    # mint a file token. WOPI operations use that file token (access_token) and return 401 without it.
    ("GET", "/v1/files/wopi/editor"): Row(grid(200, 403, 403, 403, 403), w.p_static("/v1/files/wopi/editor"),
                                            f"{_WOPI}: the owner discovers the configured editor"),
    ("POST", "/v1/files/wopi/tokens"): Row(grid(403, 403, 403, 403, 403), w.p_missing(
        "/v1/files/wopi/tokens", json={"root": "shared", "path": "/probe.docx"}), f"{_WOPI}: the owner's own signed-in editor only"),
    ("GET", "/v1/files/wopi/files/{file_id}"): Row(cells(401), w.p_static(_WOPI_FILE), f"{_WOPI}: CheckFileInfo takes the file token"),
    ("GET", "/v1/files/wopi/files/{file_id}/contents"): Row(cells(401), w.p_static(f"{_WOPI_FILE}/contents"), f"{_WOPI}: GetFile takes the file token"),
    ("POST", "/v1/files/wopi/files/{file_id}"): Row(cells(401), w.p_missing(_WOPI_FILE, headers={"X-WOPI-Override": "LOCK", "X-WOPI-Lock": "probe"}),
                                                    f"{_WOPI}: Lock and Unlock take the file token"),
    ("POST", "/v1/files/wopi/files/{file_id}/contents"): Row(cells(401), w.p_missing(
        f"{_WOPI_FILE}/contents", content=b"x", headers={"X-WOPI-Override": "PUT", "X-WOPI-Lock": "probe"}), f"{_WOPI}: PutFile takes the file token"),
    # ---- photos (a person's phone backup; PHOTOS.md section 2) -----------------------------------------------
    # The service's own gate (PhotosService.person) runs before any lookup: only a person with role owner, adult, teen or child has a
    # photo library (#1232), so guests and agents are 403 and the library owners reach the (missing) object: 404.
    ("POST", "/v1/photos/sources"): Row(grid(201, 201, 403, 201, 403), w.p_missing(
        "/v1/photos/sources", json={"client_id": "probe-phone", "name": "Probe", "platform": "other"}), f"{_PHOTOS}: anyone with their own library can register a phone"),
    ("POST", "/v1/photos/sources/{source_id}/check"): Row(PHOTOS_404, w.p_missing(
        "/v1/photos/sources/{source}/check", json={"items": []}), f"{_PHOTOS}: your own phone only"),
    ("GET", "/v1/photos/sources/{source_id}/coverage"): Row(PHOTOS_404, w.p_missing("/v1/photos/sources/{source}/coverage"), f"{_PHOTOS}: your own phone only"),
    ("GET", "/v1/photos/sources/{source_id}/receipts"): Row(PHOTOS_404, w.p_missing("/v1/photos/sources/{source}/receipts"), f"{_PHOTOS}: your own phone only"),
    ("GET", "/v1/photos/library"): Row(grid(200, 200, 403, 200, 403), w.p_static("/v1/photos/library"), f"{_PHOTOS}: your own photos only"),
    ("GET", "/v1/photos/assets/{asset_id}/content"): Row(PHOTOS_404, w.p_missing("/v1/photos/assets/{asset}/content"), f"{_PHOTOS}: your own photo only"),
    ("GET", "/v1/photos/assets/{asset_id}/thumbnail"): Row(PHOTOS_404, w.p_missing("/v1/photos/assets/{asset}/thumbnail"), f"{_PHOTOS}: your own photo only"),
    ("GET", "/v1/photos/assets/{asset_id}/details"): Row(PHOTOS_404, w.p_missing("/v1/photos/assets/{asset}/details"), f"{_PHOTOS}: your own photo only; an agent never reads its camera and GPS"),
    ("GET", "/v1/photos/pins"): Row(grid(200, 200, 403, 200, 403), w.p_static("/v1/photos/pins"), f"{_PHOTOS}: your own located photos only; an agent never reads them"),
    ("POST", "/v1/photos/uploads"): Row(PHOTOS_404, w.p_missing("/v1/photos/uploads", headers={
        "Upload-Length": "1", "Upload-Complete": "?0", "OneMind-Source-Id": w.MISSING["source"],
        "OneMind-Client-Key": "a" * 64, "OneMind-Content-Hash": "sha256:" + "b" * 64}), f"{_PHOTOS}: upload for your own phone only"),
    ("HEAD", "/v1/photos/uploads/{upload_id}"): Row(PHOTOS_404, w.p_missing("/v1/photos/uploads/{upload}"), f"{_PHOTOS}: your own upload"),
    ("PATCH", "/v1/photos/uploads/{upload_id}"): Row(PHOTOS_404, w.p_missing(
        "/v1/photos/uploads/{upload}", content=b"x",
        headers={"Content-Type": "application/partial-upload", "Upload-Offset": "0", "Upload-Complete": "?1"}), f"{_PHOTOS}: your own upload"),
    # ---- tips (#669: the image tips pack, shown by role; each person's own dismiss state) ---------------------
    # Every person reads the tips for their role (a child and a teen too); an agent has none. The matrix gateway has
    # no pack, so a tip id is missing (404) for every person.
    ("GET", "/v1/tips"): Row(grid(200, 200, 200, 200, 403), w.p_static("/v1/tips"), f"{_TIPS}: every person, filtered by role"),
    ("GET", "/v1/tips/collections"): Row(grid(200, 200, 200, 200, 403), w.p_static("/v1/tips/collections"), f"{_TIPS}: every person"),
    ("GET", "/v1/tips/whats-new"): Row(grid(200, 200, 200, 200, 403), w.p_static("/v1/tips/whats-new"), f"{_TIPS}: every person"),
    ("GET", "/v1/tips/{tip_id}"): Row(grid(404, 404, 404, 404, 403), w.p_static("/v1/tips/no-such-tip"), f"{_TIPS}: a tip for your role"),
    ("POST", "/v1/tips/{tip_id}/state"): Row(grid(404, 404, 404, 404, 403), w.p_missing(
        "/v1/tips/no-such-tip/state", json={"state": "dismissed"}), f"{_TIPS}: your own state for a tip you may see"),
    # ---- migration (another cluster's namespace comes in; the owner decides every step) -----------------------
    ("POST", "/v1/migrate/plans"): Row(grid(422, 403, 403, 403, 403), w.p_missing(
        "/v1/migrate/plans", json={"kubeconfig": w.KUBECONFIG, "namespace": "old"}), "only the owner reads another cluster"),
    ("GET", "/v1/migrate/plans"): Row(HOUSEHOLD, w.p_static("/v1/migrate/plans"), "household read"),
    ("GET", "/v1/migrate/plans/{plan_id}"): Row(HOUSEHOLD_404, w.p_missing("/v1/migrate/plans/{plan}"), "household read"),
    ("GET", "/v1/migrate/plans/{plan_id}/helper"): Row(grid(422, 422, 422, 403, 422), w.p_missing("/v1/migrate/plans/{plan}/helper"),
                                                       "the helper script needs its own query parameters before any role is checked"),
    ("POST", "/v1/migrate/plans/{plan_id}/import"): Row(OWNER_ONLY_404, w.p_missing("/v1/migrate/plans/{plan}/import", json={}),
                                                        "a request the owner approves; only the owner files it"),
    ("POST", "/v1/migrate/plans/{plan_id}/copy"): Row(OWNER_ONLY_404, w.p_missing("/v1/migrate/plans/{plan}/copy", json={"kubeconfig": w.KUBECONFIG}),
                                                      "a request the owner approves; only the owner files it"),
    ("POST", "/v1/migrate/plans/{plan_id}/cutover"): Row(OWNER_ONLY_404, w.p_missing("/v1/migrate/plans/{plan}/cutover", json={"kubeconfig": w.KUBECONFIG}),
                                                         "a request the owner approves; only the owner files it"),
    ("POST", "/v1/migrate/plans/{plan_id}/revert"): Row(OWNER_ONLY_404, w.p_missing("/v1/migrate/plans/{plan}/revert", json={"kubeconfig": w.KUBECONFIG}),
                                                        "a request the owner approves; only the owner files it"),
}
_REPO = "the restic data plane takes only a plan's scoped Basic credential, never a bearer token"
POLICY |= {
    (m, p): Row(BASIC_ONLY, w.p_missing(path, content=b"x" if m == "POST" and ("{name}" in p or p.endswith("/config")) else None),
                _REPO, challenge="basic")
    for (m, p, path) in [
        ("POST", "/v1/migrate/repo/{plan_id}", "/v1/migrate/repo/{plan}?create=true"),
        ("POST", "/v1/migrate/repo/{plan_id}/", "/v1/migrate/repo/{plan}/?create=true"),
        ("GET", "/v1/migrate/repo/{plan_id}/config", "/v1/migrate/repo/{plan}/config"),
        ("HEAD", "/v1/migrate/repo/{plan_id}/config", "/v1/migrate/repo/{plan}/config"),
        ("POST", "/v1/migrate/repo/{plan_id}/config", "/v1/migrate/repo/{plan}/config"),
        ("GET", "/v1/migrate/repo/{plan_id}/{typ}/", "/v1/migrate/repo/{plan}/data/"),
        ("GET", "/v1/migrate/repo/{plan_id}/{typ}/{name}", "/v1/migrate/repo/{plan}/data/ab"),
        ("HEAD", "/v1/migrate/repo/{plan_id}/{typ}/{name}", "/v1/migrate/repo/{plan}/data/ab"),
        ("POST", "/v1/migrate/repo/{plan_id}/{typ}/{name}", "/v1/migrate/repo/{plan}/data/ab"),
        ("DELETE", "/v1/migrate/repo/{plan_id}/{typ}/{name}", "/v1/migrate/repo/{plan}/data/ab"),
    ]
}


# ---- storage (STORAGE-ACT-1; docs/leap/core/STORAGE-ACTIONS.md) ---------------------------------------------
# The matrix gateway runs with storage switched off (ONEMIND_STORAGE_ENABLED unset), so a caller that is allowed
# in is told 409 "off on this box"; the role gate that runs first still answers 403. Approving a destructive
# storage action needs the owner's passkey: core/tests/test_storage_security.py.
_STORAGE = "docs/leap/core/STORAGE-ACTIONS.md; core/tests/test_storage_security.py"
_STORAGE_PLAN = {"type": "storage.mirror.create", "params": {"device": "/dev/vdc"}}
POLICY |= {
    ("GET", "/v1/storage"): Row(READ_ANY, w.p_static("/v1/storage"), f"{_STORAGE}: any reader; no disk identities"),
    ("GET", "/v1/storage/devices"): Row(grid(409, 403, 403, 403, 403), w.p_static("/v1/storage/devices"),
                                        f"{_STORAGE}: full disk serials are owner only"),
    ("POST", "/v1/storage/plans"): Row(grid(409, 403, 403, 403, 409), w.p_missing("/v1/storage/plans", json=_STORAGE_PLAN),
                                       f"{_STORAGE}: requesters preview a plan; nothing changes"),
    ("POST", "/v1/storage/actions"): Row(grid(409, 403, 403, 403, 409), w.p_missing("/v1/storage/actions", json=_STORAGE_PLAN),
                                         f"{_STORAGE}: requesters file; only an owner approves, with a passkey"),
    ("GET", "/v1/storage/operations/{action_id}"): Row(grid(404, 403, 403, 403, 404), w.p_missing("/v1/storage/operations/x"),
                                                       f"{_STORAGE}: requesters read the stored plan"),
    ("GET", "/v1/storage/network"): Row(ONLY_OWNER, w.p_static("/v1/storage/network"),
                                        "core/tests/test_storage_network.py: which NAS the box uses is owner only"),
    ("POST", "/v1/storage/network"): Row(grid(409, 403, 403, 403, 403), w.p_missing("/v1/storage/network",
        json={"protocol": "nfs", "host": "nas.example.test", "share": "/export/photos"}, headers={"Idempotency-Key": "test-network-location"}),
        "core/tests/test_storage_network.py: only an owner asks; 409 while storage is off"),
    ("GET", "/v1/storage/network/requests/{action_id}"): Row(OWNER_ONLY_404, w.p_static("/v1/storage/network/requests/no-such-request"),
        "core/tests/test_storage_network.py: only the owner who asked reads the exact target"),
    ("POST", "/v1/storage/network/{location_id}/disconnect"): Row(OWNER_ONLY_404, w.p_missing(
        "/v1/storage/network/net-00000000000000000000000000000000/disconnect", json={"generation": "sha256:" + "0" * 64}),
        "core/tests/test_storage_network.py: only an owner disconnects; the one probed does not exist"),
    ("POST", "/v1/storage/recovery-key"): Row(grid(404, 403, 403, 403, 403), w.p_missing("/v1/storage/recovery-key"),
                                              f"{_STORAGE}: owner only, and off until F-61/F-62"),
}

# ---- networking: feat/net-part2 (CORE-NET-12; contract §12.7 box CA, §12.11 fabric joins, §12.1 rate limits) ------
# Join tickets are an owner's: a ticket is what lets a machine ask to join the box (agents and guests never mint
# or list them; every refusal is audited, FabricService._deny). A joining node has no session: the one-time join
# code in the body (or in the poll's headers) is its only credential, so a bearer token is neither needed nor
# looked at, and a code the hub never issued is 401 for every caller. The box CA is public data.
_NET = "contract §12.11, core/onemind_core/routers/net.py"
_JOIN_CODE = f"{_NET}: no session, the one-time join code authenticates (rate limited per source, §12.1)"
POLICY |= {
    ("POST", "/v1/fabric/join-tickets"): Row(grid(201, 403, 403, 403, 403), w.p_missing("/v1/fabric/join-tickets", json={}),
                                             f"{_NET}: only the owner lets a machine join (an agent never mints a ticket)"),
    ("GET", "/v1/fabric/join-tickets"): Row(ONLY_OWNER, w.p_static("/v1/fabric/join-tickets"), f"{_NET}: owner only"),
    ("DELETE", "/v1/fabric/join-tickets/{ticket_id}"): Row(OWNER_ONLY_404, w.p_missing("/v1/fabric/join-tickets/tkt_0123456789abcdef"),
                                                           f"{_NET}: owner only; the gate runs before the lookup"),
    ("POST", "/v1/fabric/join-requests"): Row(cells(401), w.p_join_request, _JOIN_CODE, challenge="bearer"),
    ("GET", "/v1/fabric/join-requests/{request_id}"): Row(cells(404), w.p_missing("/v1/fabric/join-requests/jrq_0123456789abcdef"),
                                                          f"{_JOIN_CODE}; an unknown request id is 404 before any code is checked"),
    ("POST", "/v1/fabric/phone-pairings/claim"): Row(cells(401), w.p_missing("/v1/fabric/phone-pairings/claim",
        json={"join_code": "ABCD-EFGH-JKMN"}), f"{_NET}: the phone's one-time code is the only credential; an unknown code is "
        "401 for every caller and the claim grants no session", challenge="bearer"),
    ("POST", "/v1/fabric/phone-pairings/display"): Row(grid(403, 403, 403, 403, 403),
        w.p_static("/v1/fabric/phone-pairings/display"), f"{_NET}: only the owner on the box's own loopback console arms "
        "the pairing screen; the matrix client is not loopback, so every token is refused"),
    ("GET", "/v1/fabric"): Row(CHILD_CANNOT, w.p_static("/v1/fabric"),
                               f"{_NET}: the fabric summary (nodes, pending joins) like /v1/nodes: a child has no nodes:read (§12.6)"),
    ("GET", "/v1/fabric/policy"): Row(CHILD_CANNOT, w.p_static("/v1/fabric/policy"),
                                      "core/onemind_core/routers/fabricpolicy.py: D-029 N7, the stop and revoke snapshot every machine enforces; read-only, like /v1/fabric (nodes:read)"),
    ("GET", "/v1/mesh"): Row(CHILD_CANNOT, w.p_static("/v1/mesh"),
                             f"{_NET}: the mesh view (nodes, devices, app URLs); a child has no nodes:read; mesh addresses are owner only (?addresses)"),
    ("PUT", "/v1/mesh/settings"): Row(ONLY_OWNER, w.p_missing("/v1/mesh/settings", json={}),
                                      f"{_NET}: CORE-NET-8, only the owner turns the mesh on or off or picks its provider (refusals audited)"),
    # ---- people's phones and laptops (#1498: routers/net.py, mesh_devices.py). In this world the mesh is off, so a
    # caller allowed past the role gates gets 409 mesh_off and nothing is filed or removed. Agents and every
    # other non-person kind are refused before any lookup (MeshDevices: kind person only); a guest holds and removes their own
    # devices like an adult (PERSON_GROUPS), so a guest reaches 409/404; a child has no actions:request scope.
    ("GET", "/v1/mesh/devices"): Row(READ_ANY, w.p_static("/v1/mesh/devices"),
                                     f"{_NET}: scope fabric:read; an owner sees every device, anyone else only their own (an agent has none), never a key"),
    ("POST", "/v1/mesh/devices"): Row(grid(409, 409, 403, 403, 403), w.p_missing("/v1/mesh/devices", json={"method": "auth_key", "label": "Phone"}),
                                      f"{_NET}: an owner asks for anyone, an adult only for themselves; the owner approves; an agent never asks"),
    ("DELETE", "/v1/mesh/devices/{device_id}"): Row(grid(409, 409, 409, 403, 403), w.p_missing("/v1/mesh/devices/1"),
                                                    f"{_NET}: the owner, or the device's own person (an adult or guest for their own); an agent never removes a device"),
    ("POST", "/v1/mesh/devices/key"): Row(grid(404, 404, 404, 403, 403), w.p_missing("/v1/mesh/devices/key", json={"action_id": "act-1"}),
                                          f"{_NET}: only the person who asked collects the key (once); an agent never does; no key is waiting here"),
    ("DELETE", "/v1/mesh/devices/key/{action_id}"): Row(grid(404, 404, 404, 403, 403), w.p_missing("/v1/mesh/devices/key/act-1"),
                                                        f"{_NET}: the person who asked, or an owner, expires an unused key; an agent never does"),
    ("POST", "/v1/mesh/device-keys"): Row(cells(403, **GONE, **PENDING_DENY), w.p_missing("/v1/mesh/device-keys", json={
        "label": "Probe", "platform": "android", "owner_approval": True, "biometric_step_up": True}),
        f"{_NET}: G10, a mesh key for the owner's own device needs an owner session plus the step-up; static "
        "tokens, other roles and agents are refused before anything is minted (refusals audited)"),
    ("GET", "/v1/mesh/reach"): Row(CHILD_CANNOT, w.p_static("/v1/mesh/reach"),
                                   f"{_NET}: Reach from anywhere (reach.py): where the apps may dial away from home, to anyone "
                                   "with fabric:read; the router answer and the live test are owner only inside the body"),
    ("POST", "/v1/mesh/reach"): Row(ONLY_OWNER, w.p_missing("/v1/mesh/reach", json={"mode": "off"}),
                                    f"{_NET}: only the owner flips the switch; off applies at once, any other mode files "
                                    "mesh.reach.set for the owner's approval"),
    ("POST", "/v1/mesh/reach/test"): Row(ONLY_OWNER, w.p_missing("/v1/mesh/reach/test"),
                                         f"{_NET}: the live reach test probes the router and the box from inside, owner only"),
    ("GET", "/v1/desktop/update/{channel}/{platform}"): Row(cells(204, **GONE, plugin=DECIDE, automation=DECIDE, node=DECIDE), w.p_static("/v1/desktop/update/stable/darwin-aarch64"),
        "desktop app updates from the owner's box (routers/desktop_updates.py): any signed-in caller with instance:read "
        "(signed release bytes are not secret); the matrix box has none, so 204"),
    ("GET", "/v1/desktop/update/files/{channel}/{name}"): Row(cells(404, **GONE), w.p_missing("/v1/desktop/update/files/stable/none.tar.gz"),
        "a desktop update file by name from the box's folder only; the matrix box has none, so a signed-in caller gets 404"),
    ("GET", "/v1/tls"): Row(CHILD_CANNOT, w.p_static("/v1/tls"),
                            "contract §12.7: CA fingerprint and names to any signed-in caller; a child's role defaults do not cover it"),
    ("GET", "/v1/tls/ca.crt"): Row(cells(200), w.p_static("/v1/tls/ca.crt"),
                                   "contract §12.7: the box CA is public data; a phone or node needs it before it can sign in"),
    ("GET", "/v1/tls/onemind.mobileconfig"): Row(cells(200), w.p_static("/v1/tls/onemind.mobileconfig"),
                                                 "contract §12.7: the same public CA as ca.crt, wrapped as an Apple profile; carries no secret"),
    ("GET", "/v1/auth/forward"): Row(cells(404), w.p_static("/v1/auth/forward"),
                                     "NETWORKING §9.3: forward-auth for the app proxy, loopback only (the test client is not loopback: 404)"),
    ("POST", "/v1/auth/app-session"): Row(
        cells(403, **GONE, owner=204, adult=204, guest=204, child=204, **PENDING_DENY), w.p_static("/v1/auth/app-session"),
        "NETWORKING §9: a person's own sign-in becomes the app-host cookie; agents are not people (refusal audited)"),
    ("DELETE", "/v1/auth/app-session"): Row(cells(204), w.p_static("/v1/auth/app-session"),
                                            "NETWORKING §9: only clears the caller's own cookie; no data, so no credential"),
}

# ---- virtual machines (MACH-1, #281: core/onemind_core/routers/machines.py) ---------------------------------
_MACH = "core/onemind_core/routers/machines.py"
POLICY |= {
    ("GET", "/v1/machines/capabilities"): Row(CHILD_CANNOT, w.p_static("/v1/machines/capabilities"),
                                              f"{_MACH}: shows what /v1/nodes shows, so the same nodes:read gate (a child has none)"),
    # The owner reaches the preflight, which refuses with 409 (no eligible node, or no extension yet); everybody else is stopped at 403.
    ("POST", "/v1/machines/enable"): Row(cells(403, **GONE, owner=409, plugin=DENIED, automation=DENIED, node=DENIED),
                                         w.p_static("/v1/machines/enable"),
                                         f"{_MACH}: only the owner turns machines on; an agent can never approve its own power-up"),
    ("POST", "/v1/machines/disable"): Row(cells(403, **GONE, owner=409, plugin=DENIED, automation=DENIED, node=DENIED),
                                          w.p_static("/v1/machines/disable"),
                                          f"{_MACH}: only the owner turns machines off; in this world they are already off (409)"),
    # Part 3 (machine actions). The list shows the same nodes:read facts; a machine that does not exist is a 404.
    ("GET", "/v1/machines"): Row(CHILD_CANNOT, w.p_static("/v1/machines"), f"{_MACH}: the machines on this box; a child has no nodes:read"),
    ("GET", "/v1/machines/{name}"): Row(cells(404, **GONE, child=403, plugin=DECIDE, automation=DECIDE, node=DECIDE),
                                        w.p_static("/v1/machines/ghost"), f"{_MACH}: one machine; none exists in this world"),
    ("GET", "/v1/machines/{name}/snapshots"): Row(cells(404, **GONE, child=403, plugin=DECIDE, automation=DECIDE, node=DECIDE),
                                                  w.p_static("/v1/machines/ghost/snapshots"),
                                                  f"{_MACH}: a machine's snapshots; none exists in this world"),
    ("GET", "/v1/machines/{name}/devices"): Row(cells(404, **GONE, child=403, plugin=DECIDE, automation=DECIDE, node=DECIDE),
                                                w.p_static("/v1/machines/ghost/devices"),
                                                f"{_MACH}: the devices a machine could be given (#690); none exists in this world"),
    ("POST", "/v1/machines/{name}/console"): Row(cells(403, **GONE, owner=404, plugin=DENIED, automation=DENIED, node=DENIED),
                                                 w.p_static("/v1/machines/ghost/console"),
                                                 f"{_MACH}: only the owner gets a console ticket; an agent never gets a screen"),
    ("POST", "/v1/machines/{name}/upload"): Row(cells(403, **GONE, owner=404, plugin=DENIED, automation=DENIED, node=DENIED),
                                                w.p_static("/v1/machines/ghost/upload"),
                                                f"{_MACH}: only the owner can transfer media to an approved machine"),
}

# ---- system controls (UMB-P09, #146: core/onemind_core/routers/system.py) -----------------------------------
_SYS = "core/onemind_core/routers/system.py"
POLICY |= {
    ("GET", "/v1/system/controls"): Row(OWNER_ONLY, w.p_static("/v1/system/controls"),
                                        f"{_SYS}: restart, shutdown, reset and their pending requests; owner only"),
    ("GET", "/v1/system/diagnostics"): Row(OWNER_ONLY, w.p_static("/v1/system/diagnostics"),
                                           f"{_SYS}: the redacted diagnostic bundle; owner only, audited"),
    # The owner and agents pass authorization; a test box has no host socket (HostLinkExecutor says engine_unreachable), so the
    # request answers 409 host_unavailable instead of filing it. With a host, it is filed (202) and waits
    # for the owner's approval (tests/test_system_controls.py). Everyone else is refused first (403).
    ("POST", "/v1/system/actions"): Row(cells(403, **GONE, owner=409, agent=409, app_agent=409, plugin=DENIED,
                                              automation=DENIED, node=DENIED),
                                        lambda _w: w.Req("/v1/system/actions", json={"type": "system.restart"}),
                                        f"{_SYS}: owner or agent requests a restart; only an owner approves it"),
}

# ---- share links (FILES-02, #237: core/onemind_core/routers/shares.py) ------------------------------------
# Only an owner or adult publishes files outside the household (files:share); guests, children and agents are
# refused before any lookup. The /v1/share routes take no principal: the link secret in the path is the only
# credential, so a secret the box never issued is 404 for every caller, with or without a bearer token.
_SHARE = "core/onemind_core/files/shares.py"
POLICY |= {
    ("POST", "/v1/files/shares"): Row(grid(404, 404, 403, 403, 403), w.p_share_create,
                                      f"{_SHARE}: owner and adult share what they can read; agents never publish files"),
    ("GET", "/v1/files/shares"): Row(READ_ANY, w.p_static("/v1/files/shares"),
                                     f"{_SHARE}: each person their own links, an owner everyone's; others see none"),
    ("DELETE", "/v1/files/shares/{share_id}"): Row(READ_ANY_404, w.p_static(f"/v1/files/shares/{w.SHARE_ID}"),
                                                   f"{_SHARE}: the creator or an owner revokes; nobody else sees it"),
    ("GET", "/v1/share/{token}"): Row(cells(404), w.p_static(f"/v1/share/{w.SHARE_TOKEN}"),
                                      f"{_SHARE}: anonymous; the link secret is the credential"),
    ("GET", "/v1/share/{token}/items/{index}"): Row(cells(404), w.p_static(f"/v1/share/{w.SHARE_TOKEN}/items/0"),
                                                    f"{_SHARE}: anonymous; the link secret is the credential"),
}

# ---- fleet-staged OS updates (CORE-UPDATE-9, #156: core/onemind_core/routers/rollouts.py) ------------------
_ROLL = "core/onemind_core/routers/rollouts.py"
POLICY |= {
    # updates:read (contract §12.6): owner, adult and agents read versions and rollouts; guests and children do not.
    ("GET", "/v1/os/fleet"): Row(HOUSEHOLD, w.p_static("/v1/os/fleet"), f"{_ROLL}: every machine's OS version, updates:read"),
    ("GET", "/v1/os/rollouts"): Row(HOUSEHOLD, w.p_static("/v1/os/rollouts"), f"{_ROLL}: the rollouts, updates:read"),
    ("GET", "/v1/os/rollouts/{rollout_id}"): Row(HOUSEHOLD_404, w.p_static("/v1/os/rollouts/rol_ghost"),
                                                 f"{_ROLL}: one rollout; none exists in this world"),
    # Starting and resuming go through POST /v1/actions (owner approval); cancelling is the owner's alone.
    ("POST", "/v1/os/rollouts/{rollout_id}/cancel"): Row(OWNER_ONLY_404, w.p_static("/v1/os/rollouts/rol_ghost/cancel"),
                                                         f"{_ROLL}: only the owner cancels a rollout"),
}

# ---- OneFleet and OneMCP (founder app list 2026-12-06: routers/fleet.py, routers/mcp.py + mcp/manage.py) ------
POLICY |= {
    # The fleet joins what /v1/nodes and /v1/os/fleet show: owner, adult and agents; not guests or children.
    ("GET", "/v1/fleet"): Row(HOUSEHOLD, w.p_static("/v1/fleet"), "routers/fleet.py: every joined machine and device, "
                              "the household rule of /v1/os/fleet"),
    # The owner's controls over agents (§12.5): which tools they see, the switches and the call log.
    ("GET", "/v1/mcp/overview"): Row(ONLY_OWNER, w.p_static("/v1/mcp/overview"), "mcp/manage.py: only the owner reads "
                                     "which tools each agent sees"),
    ("GET", "/v1/mcp/calls"): Row(ONLY_OWNER, w.p_static("/v1/mcp/calls"), "mcp/manage.py: only the owner reads the MCP call log"),
    ("POST", "/v1/mcp/tools/{tool}/disable"): Row(OWNER_ONLY_404, w.p_missing("/v1/mcp/tools/no_such_tool/disable"),
                                                  "mcp/manage.py: only the owner switches a tool off; this one does not exist"),
    ("POST", "/v1/mcp/tools/{tool}/enable"): Row(OWNER_ONLY_404, w.p_missing("/v1/mcp/tools/no_such_tool/enable"),
                                                 "mcp/manage.py: only the owner asks to switch a tool on; this one does not exist"),
}

# ---- family controls (FAM-01, #204) -------------------------------------------------------
# The owner passes authorization and gets 404 for these deliberately missing targets.
# Other people and service identities are refused before target lookup.
POLICY |= {
    ("GET", "/v1/family/editor"): Row(OWNER_ONLY, w.p_static("/v1/family/editor"),
                                         "FAM-01: the family editor contains owner-only policy"),
    ("GET", "/v1/family/profiles/{user_id}"): Row(
        OWNER_ONLY_404, w.p_static("/v1/family/profiles/missing"), "FAM-01: private profiles are owner only"),
    ("PUT", "/v1/family/profiles/{user_id}"): Row(
        OWNER_ONLY_404, w.p_missing("/v1/family/profiles/missing", json={}), "FAM-01: owner manages profiles"),
    ("GET", "/v1/family/apps/{app_id}"): Row(
        OWNER_ONLY_404, w.p_static("/v1/family/apps/missing"), "FAM-01: classifications are owner only"),
    ("PUT", "/v1/family/apps/{app_id}"): Row(
        OWNER_ONLY_404, w.p_missing("/v1/family/apps/missing", json={}), "FAM-01: owner manages classifications"),
}

# ---- agent kill switch (CORE-SEC-6, #159: core/onemind_core/routers/agents.py) ---------------------------------
# The matrix world runs with the switch off; test_agent_kill_switch.py covers every kind with it on.
_STOP = "core/onemind_core/routers/agents.py"
POLICY |= {
    ("GET", "/v1/agents/kill-switch"): Row(ANY_PRINCIPAL, w.p_static("/v1/agents/kill-switch"),
                                           f"{_STOP}: any signed-in caller may see whether agents are stopped (instance:read)"),
    ("PUT", "/v1/agents/kill-switch"): Row(ONLY_OWNER, w.p_missing("/v1/agents/kill-switch", json={"on": False}),
                                           f"{_STOP}: only the owner stops or resumes agents; an agent can never turn it off"),
    ("GET", "/v1/stop"): Row(ONLY_OWNER, w.p_static("/v1/stop"), "C9: owner reads software Stop records"),
    ("POST", "/v1/stop"): Row(ONLY_OWNER, w.p_missing("/v1/stop", json={
        "scope": {"kind": "category", "id": "actions"}, "level": "pause", "duration": "15m"},
        headers={"Idempotency-Key": "matrix-stop"}), "C9: only the owner may apply a software Stop"),
    ("DELETE", "/v1/stop/{stop_id}"): Row(OWNER_ONLY_404, w.p_missing("/v1/stop/stop_missing", headers={"Idempotency-Key": "resume"}),
                                          "C9: only the owner may resume a Stop"),
}

# ---- SMB shares (FILES-SHARE-01, #235: core/onemind_core/routers/shares.py) ---------------------------------
_SHR = "core/onemind_core/routers/shares.py"
POLICY |= {
    ("GET", "/v1/shares/smb"): Row(grid(200, 200, 403, 403, 403), w.p_static("/v1/shares/smb"),
                                   f"{_SHR}: owner sees all shares, an adult their own; a guest has no home, a child has no scope, an agent never"),
    ("POST", "/v1/shares/smb/password"): Row(grid(409, 409, 403, 403, 403), w.p_missing("/v1/shares/smb/password"),
                                             f"{_SHR}: a person with files gets their own SMB password (409: none has a share in this world); guest, child and agent never"),
    ("POST", "/v1/shares/smb/{share_id}/stop"): Row(grid(404, 403, 403, 403, 403), w.p_missing("/v1/shares/smb/shr_0123456789abcdef/stop"),
                                                 f"{_SHR}: only an owner stops a share; the one probed does not exist"),
}

# ---- SSH keys and the SSH switch (P-06: core/onemind_core/routers/ssh.py) -----------------------------------------
# Owner only for reads and for asking; an agent never asks (the ssh.* types have no agent requesters). No host service
# in this world, so the owner's requests answer 409 ssh_unavailable (nothing is filed); the probed key id is unknown (404).
_SSH = "core/onemind_core/routers/ssh.py"
_SSH_KEY = ("ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIKyF1pG7Y3o0m5mK2yHn8sV6wq9Z4b1xT0uJ3eRcL7dN "
            "matrix@test")
POLICY |= {
    ("GET", "/v1/ssh"): Row(ONLY_OWNER, w.p_static("/v1/ssh"), f"{_SSH}: who may log in over SSH and the rules it runs under; owner only"),
    ("GET", "/v1/ssh/keys"): Row(ONLY_OWNER, w.p_static("/v1/ssh/keys"), f"{_SSH}: the authorised keys with fingerprints; owner only"),
    ("POST", "/v1/ssh/keys"): Row(grid(409, 403, 403, 403, 403), lambda _w: w.Req("/v1/ssh/keys", json={"public_key": _SSH_KEY}),
                                  f"{_SSH}: only an owner asks to let a key in (409: no host service here, nothing filed); never an agent"),
    ("DELETE", "/v1/ssh/keys/{key_id}"): Row(grid(404, 403, 403, 403, 403), w.p_missing("/v1/ssh/keys/unknown-key"),
                                             f"{_SSH}: only an owner asks to remove a key; the one probed does not exist"),
    ("PUT", "/v1/ssh"): Row(grid(409, 403, 403, 403, 403), lambda _w: w.Req("/v1/ssh", json={"enabled": False}),
                            f"{_SSH}: only an owner asks to switch SSH on or off (409: no host service here); never an agent"),
}

# ---- The TAK Server link (D-032: core/onemind_core/routers/tak.py) ---------------------------------------------------
# Owner only, except the marker list (map data, the box position's scope). This world has no client certificate, so the
# owner's connect request answers 409 (nothing filed); the probed certificate and enrollment bodies are incomplete (422).
_TAK = "core/onemind_core/routers/tak.py"
POLICY |= {
    ("GET", "/v1/tak/bridge"): Row(ONLY_OWNER, w.p_static("/v1/tak/bridge"), f"{_TAK}: the TAK link's state, settings and certificate; owner only"),
    ("PUT", "/v1/tak/bridge"): Row(grid(409, 403, 403, 403, 403),
                                   lambda _w: w.Req("/v1/tak/bridge", json={"host": "tak.example.org", "server_ca_pem": "x"}),
                                   f"{_TAK}: only an owner asks to send positions to a TAK Server (409: no client certificate); never an agent"),
    ("DELETE", "/v1/tak/bridge"): Row(ONLY_OWNER, w.p_static("/v1/tak/bridge"),
                                      f"{_TAK}: only an owner switches the TAK link off; it takes sharing away, so no approval"),
    ("POST", "/v1/tak/bridge/certificate"): Row(grid(422, 403, 403, 403, 403),
                                                lambda _w: w.Req("/v1/tak/bridge/certificate", json={"source": "p12"}),
                                                f"{_TAK}: only an owner sets the link's client certificate (422: no .p12 given)"),
    ("POST", "/v1/tak/bridge/enroll"): Row(grid(422, 403, 403, 403, 403),
                                           lambda _w: w.Req("/v1/tak/bridge/enroll", json={
                                               "host": "tak.example.org", "username": "u", "password": "p", "server_ca_pem": "x"}),
                                           f"{_TAK}: only an owner asks a TAK Server to sign a certificate (422: not a CA)"),
    ("GET", "/v1/tak/markers"): Row(CHILD_CANNOT, w.p_static("/v1/tak/markers"),
                                    f"{_TAK}: TAK markers on the map; the box position's scope, so no child or teen"),
}

# ---- WebDAV app passwords (files-webdav, #722: core/onemind_core/routers/webdav.py) --------------------------
# The /dav tree is a middleware outside the router (files/webdav.py): it takes only app passwords, so every
# bearer token gets 401 there; core/tests/test_files_webdav.py covers it, including each token kind.
_DAV = "core/onemind_core/routers/webdav.py"
POLICY |= {
    ("GET", "/v1/files/app-passwords"): Row(grid(200, 200, 403, 403, 403), w.p_static("/v1/files/app-passwords"),
                                            f"{_DAV}: owner sees all, an adult their own; guest, child and agent hold none"),
    ("POST", "/v1/files/app-passwords"): Row(grid(201, 201, 403, 403, 403), w.p_missing(
        "/v1/files/app-passwords", json={"label": "probe", "scopes": ["shared:r"]}),
        f"{_DAV}: the owner or an adult makes one for themself (tokens:self); guest, child and agent never"),
    ("POST", "/v1/files/app-passwords/{password_id}/revoke"): Row(grid(404, 404, 403, 403, 403), w.p_missing(
        "/v1/files/app-passwords/apw_missing/revoke"), f"{_DAV}: revoking your own (an owner anyone's); the one probed does not exist"),
}

# ---- OS updates (UMB-P05, #142: core/onemind_core/routers/osupdates.py) --------------------------------------
_OSUP = "core/onemind_core/routers/osupdates.py"
POLICY |= {
    ("GET", "/v1/os/updates"): Row(CHILD_CANNOT, w.p_static("/v1/os/updates"),
                                   f"{_OSUP}: versions and A/B slots, the facts /v1/nodes shows; a child has no nodes:read"),
    ("GET", "/v1/os/updates/history"): Row(CHILD_CANNOT, w.p_static("/v1/os/updates/history"),
                                           f"{_OSUP}: commits, rollbacks and install requests; same nodes:read gate"),
    ("PUT", "/v1/os/settings"): Row(grid(409, 403, 403, 403, 403), w.p_missing(
        "/v1/os/settings", json={"node_id": "ghost", "policy": "off", "window": "any"}),
        f"{_OSUP}: REL-02, only the owner files os.update.settings (updates:admin); an unknown node is refused 409"),
    # About this box (UMB-P14, #432: core/onemind_core/routers/about.py)
    ("GET", "/v1/os/about"): Row(CHILD_CANNOT, w.p_static("/v1/os/about"),
                                 "core/onemind_core/routers/about.py: device facts the nodes report, as /v1/nodes shows; a child has no nodes:read"),
}

# ---- service cards (#623: core/onemind_core/routers/services.py) ------------------------------------------------
POLICY |= {
    # Owner only, read only (scope system:admin, like /v1/system/controls). In this world there is no host
    # socket, so the owner gets 200 with available=false; everyone else is refused first.
    # Owner only, read only (scope system:admin): the TPM's PCR 7, security keys and NVMe sanitize support. No host socket here.
    ("GET", "/v1/system/hardware-keys"): Row(ONLY_OWNER, w.p_static("/v1/system/hardware-keys"),
                                             "core/onemind_core/routers/hostkeys.py: the TPM and security keys of this box; owner only, refusals audited"),
    ("GET", "/v1/system/services"): Row(OWNER_ONLY, w.p_static("/v1/system/services"),
                                        "core/onemind_core/routers/services.py: every systemd unit on the box and its state; owner only"),
    # #636: logs are owner only; with no host socket in this world the owner gets 409 host_unavailable.
    ("GET", "/v1/system/services/{unit}/logs"): Row(
        cells(403, **GONE, owner=409, plugin=DENIED, automation=DENIED, node=DENIED),
        w.p_static("/v1/system/services/onemind-gateway.service/logs"),
        "core/onemind_core/routers/services.py: a unit's redacted journal; owner only, audited"),
    # P-07: the whole-system journal is owner only and audited; with no host socket in this world the owner gets 409.
    ("GET", "/v1/system/journal"): Row(
        cells(403, **GONE, owner=409, plugin=DENIED, automation=DENIED, node=DENIED),
        w.p_static("/v1/system/journal"),
        "core/onemind_core/routers/journal.py: the redacted system journal; owner only, read only, audited, rate and size limited"),
    # #636: the owner and agents pass authorization and get 409 (no host socket: nothing is filed); with a host
    # the request is filed and waits for the owner's passkey approval (tests/test_service_actions.py).
    ("POST", "/v1/system/services/{unit}/restart"): Row(
        cells(403, **GONE, owner=409, agent=409, app_agent=409, plugin=DENIED, automation=DENIED, node=DENIED),
        lambda _w: w.Req("/v1/system/services/onemind-gateway.service/restart", json={}),
        "core/onemind_core/routers/services.py: owner or agent asks for a service restart; only an owner approves it"),
    # P-04: the clock is owner only, read only; in this world there is no host socket, so the owner gets 200 with available=false.
    ("GET", "/v1/system/time"): Row(OWNER_ONLY, w.p_static("/v1/system/time"),
                                    "core/onemind_core/routers/clock.py: the hub's time zone and clock sync state; owner only"),
    # P-04: the owner and agents pass authorization and get 409 (no host socket: nothing is filed); with a host the request
    # is filed and waits for the owner's approval (tests/test_system_time.py).
    ("POST", "/v1/system/time/zone"): Row(
        cells(403, **GONE, owner=409, agent=409, app_agent=409, plugin=DENIED, automation=DENIED, node=DENIED),
        lambda _w: w.Req("/v1/system/time/zone", json={"zone": "Europe/Berlin"}),
        "core/onemind_core/routers/clock.py: owner or agent asks for a time zone change; only an owner approves it"),
    # Storage housekeeping (P-10: core/onemind_core/routers/storage_care.py). Owner only; with no host socket in this
    # world the owner gets 200 with available=false. The eject request follows the service restart: the owner and agents
    # pass authorization and get 409 (nothing is filed); with a host it waits for the owner's approval
    # (tests/test_storage_care.py).
    ("GET", "/v1/storage/housekeeping"): Row(OWNER_ONLY, w.p_static("/v1/storage/housekeeping"),
                                             "core/onemind_core/routers/storage_care.py: last TRIM, smartd warnings and removable drives; owner only"),
    ("POST", "/v1/storage/removable/{name}/eject"): Row(
        cells(403, **GONE, owner=409, agent=409, app_agent=409, plugin=DENIED, automation=DENIED, node=DENIED),
        lambda _w: w.Req("/v1/storage/removable/sdb/eject", json={}),
        "core/onemind_core/routers/storage_care.py: owner or agent asks to safely remove a USB drive; only an owner approves it"),
    # The keyboard layout (P-11: core/onemind_core/routers/keyboard.py). Owner only, read only (scope system:admin); no host
    # socket in this world, so the owner gets 200 with available=false.
    ("GET", "/v1/system/keyboard"): Row(OWNER_ONLY, w.p_static("/v1/system/keyboard"),
                                        "core/onemind_core/routers/keyboard.py: the console layout and what the image offers; owner only"),
    # The owner and agents pass authorization and get 409 (no host socket: nothing is filed); with a host the request is
    # filed and waits for the owner's approval (tests/test_keyboard.py).
    ("POST", "/v1/system/keyboard"): Row(
        cells(403, **GONE, owner=409, agent=409, app_agent=409, plugin=DENIED, automation=DENIED, node=DENIED),
        lambda _w: w.Req("/v1/system/keyboard", json={"layout": "de"}),
        "core/onemind_core/routers/keyboard.py: owner or agent asks for a layout change; only an owner approves it"),
    # The UPS battery (IMG-06, #244: core/onemind_core/routers/ups.py). Read only; no upsd in this world, so a
    # reader gets 200 with present=false. Device health like /v1/os/about: a child has no nodes:read.
    ("GET", "/v1/system/ups"): Row(CHILD_CANNOT, w.p_static("/v1/system/ups"),
                                   "core/onemind_core/routers/ups.py: the UPS on this box, read from upsd on loopback; never a command"),
    # The box's own position (I2: core/onemind_core/routers/position.py). Read only, from gpsd on loopback; no gpsd in
    # this world, so a reader gets 200 with present=false. Same scope as the UPS: a child has no nodes:read.
    ("GET", "/v1/system/position"): Row(CHILD_CANNOT, w.p_static("/v1/system/position"),
                                        "core/onemind_core/routers/position.py: the box's GNSS position, read from gpsd on loopback; never sent to the receiver"),
}

# ---- Network screen (NET-UI-01, #239: core/onemind_core/routers/network.py) ---------------------------------
POLICY |= {
    ("GET", "/v1/network"): Row(grid(200, 403, 403, 403, 403), w.p_static("/v1/network"),
                                "core/onemind_core/routers/network.py: every address, MAC and open port of the box; owner only"),
    ("GET", "/v1/network/wifi"): Row(grid(200, 403, 403, 403, 403), w.p_static("/v1/network/wifi"),
                                     "network.py: nearby networks and the current trial are private to owners"),
    ("POST", "/v1/network/wifi/join"): Row(
        grid(409, 403, 403, 403, 403), w.p_missing("/v1/network/wifi/join", json={
            "interface": "wlan0", "ap": "/org/freedesktop/NetworkManager/AccessPoint/1",
            "name": "Fixture Network", "security": "open", "zone": "away", "idempotency_key": "matrix-wifi"}),
        "network.py: only an owner may request a Wi-Fi trial; no host means no request is filed"),
    ("POST", "/v1/network/wifi/keep"): Row(
        grid(404, 403, 403, 403, 403), w.p_missing("/v1/network/wifi/keep", json={"action_id": "act-1", "verified_reachable": True}),
        "network.py: only the requesting owner can confirm a matching approved trial"),
    ("GET", "/v1/network/firewall"): Row(grid(200, 403, 403, 403, 403), w.p_static("/v1/network/firewall"),
                                         "core/onemind_core/routers/network.py: every rule of the box's firewall (P-09 part 1); owner only, read only"),
    # P-09 part 2: the matrix world has no host socket, so an owner (or an agent, for the request) passes authorization
    # and gets 409 (nothing is filed); the switched-on paths are in tests/test_firewall_allow.py.
    ("POST", "/v1/network/check"): Row(grid(200, 403, 403, 403, 403), w.p_missing("/v1/network/check", json={}),
                                       "core/onemind_core/routers/network.py: 'Check my connection' sends a few probes from the box; owner only, audited; "
                                       "no host socket in this world, so the owner gets 200 with ok false"),
    ("POST", "/v1/network/firewall/allow"): Row(
        cells(403, **GONE, owner=409, agent=409, app_agent=409, plugin=DENIED, automation=DENIED, node=DENIED),
        lambda _w: w.Req("/v1/network/firewall/allow", json={"proto": "tcp", "port": 8123, "scope": "lan"}),
        "core/onemind_core/routers/network.py: owner or agent asks to open a port to the LAN or mesh; only an owner approves, with a passkey"),
    ("POST", "/v1/network/firewall/allow/{rule_id}/confirm"): Row(
        grid(409, 403, 403, 403, 403), w.p_static("/v1/network/firewall/allow/no-such-rule/confirm"),
        "core/onemind_core/routers/network.py: keep a pending allow rule; owner only, audited"),
    ("DELETE", "/v1/network/firewall/allow/{rule_id}"): Row(
        grid(409, 403, 403, 403, 403), w.p_static("/v1/network/firewall/allow/no-such-rule"),
        "core/onemind_core/routers/network.py: take an allow rule away; owner only, audited, no approval (removing exposure)"),
    # P-08 (netchange.py): only an owner asks for a wired address change or confirms one; agents and scoped tokens
    # never (HUMAN_ONLY in surfaces/parity.py). No host socket in this world, so the owner gets 409 host_unavailable
    # and nothing is filed; with a host the request waits for the owner's passkey (tests/test_network_change.py).
    ("PUT", "/v1/network/{iface}"): Row(grid(409, 403, 403, 403, 403), w.p_missing("/v1/network/eth0", json={"mode": "dhcp"}),
                                        "core/onemind_core/routers/network.py: an owner files a network change for approval; nobody else"),
    ("POST", "/v1/network/{iface}/confirm"): Row(grid(409, 403, 403, 403, 403), w.p_missing("/v1/network/eth0/confirm", json={"action_id": "act-1", "verified_reachable": True}),
                                                 "core/onemind_core/routers/network.py: an owner keeps a pending change; nothing is pending here"),
}

# ---- bring your own domain (NET-DOM-01, #238: core/onemind_core/routers/domains.py) -----------------------------
_DOM = "core/onemind_core/routers/domains.py"
_OFF = grid(409, 403, 403, 403, 403)  # owner reaches the service, which is off in this world (409 domains_disabled)
POLICY |= {
    ("GET", "/v1/domains"): Row(ONLY_OWNER, w.p_static("/v1/domains"), f"{_DOM}: owner only, no-store"),
    ("POST", "/v1/domains"): Row(_OFF, w.p_missing("/v1/domains", json={"domain": "example.org"}),
                                 f"{_DOM}: owner only; refused while the feature is off"),
    ("DELETE", "/v1/domains/{domain}"): Row(_OFF, w.p_missing("/v1/domains/example.org"), f"{_DOM}: owner only"),
    ("POST", "/v1/domains/{domain}/check"): Row(_OFF, w.p_missing("/v1/domains/example.org/check"),
                                                f"{_DOM}: owner only; the DNS check never runs while off"),
    ("POST", "/v1/domains/{domain}/hosts"): Row(_OFF, w.p_missing("/v1/domains/example.org/hosts", json={"app_id": "whoami"}),
                                                f"{_DOM}: owner only"),
    ("POST", "/v1/domains/hosts/{hostname}/approve"): Row(
        _OFF, w.p_missing("/v1/domains/hosts/whoami.example.org/approve", json={"confirm": "whoami.example.org"}),
        f"{_DOM}: only the owner approves a public name; an agent never does"),
    ("DELETE", "/v1/domains/hosts/{hostname}"): Row(_OFF, w.p_missing("/v1/domains/hosts/whoami.example.org"), f"{_DOM}: owner only"),
}


# DEV-PLG-3: real installed plugin summaries follow Market sharing.
POLICY.update({
    ("GET", "/v1/plugins/{plugin_id}/settings"): Row(cells(404, **GONE, plugin=DECIDE, automation=DECIDE, node=DECIDE),
                                          w.p_static("/v1/plugins/not-installed/settings"), "#178 installed settings require sharing"),
    ("POST", "/v1/plugins/{plugin_id}/settings"): Row(cells(403, **GONE, owner=404, plugin=DECIDE, automation=DECIDE, node=DECIDE),
                                          lambda x: w.Req("/v1/plugins/not-installed/settings", json={"settings": {}, "bundle_sha256": "sha256:" + "a" * 64, "idempotency_key": x.key(), "expires_at": x.action_body()["expires_at"]}), "#178 owner-approved plugin.configure"),
    ("GET", "/v1/plugins"): Row(ANY_PRINCIPAL, w.p_static("/v1/plugins"), "#178 apps:read; shared installed plugin summaries"),
    ("GET", "/v1/plugins/{plugin_id}"): Row(cells(404, **GONE, plugin=DECIDE, automation=DECIDE, node=DECIDE),
        w.p_static("/v1/plugins/not-installed"), "#178 unavailable or unshared plugin is 404"),
})

# #178 REST plugin tools never allow plugin backend tokens or ownerless mutation.
POLICY.update({
    ("GET", "/v1/plugins/{plugin_id}/tools"): Row(cells(404, **GONE, plugin=DECIDE, automation=DECIDE, node=DECIDE),
        w.p_static("/v1/plugins/not-installed/tools"), "#178 shared installed tool declarations"),
    ("POST", "/v1/plugins/{plugin_id}/tools/{tool_name}"): Row(cells(404, **GONE, plugin=DECIDE, automation=DECIDE, node=DECIDE),
        lambda world: w.Req("/v1/plugins/not-installed/tools/missing", json={"arguments": {}}),
        "#178 read tools or pending owner-approved invocation"),
})


def _plugin_key_proposal(world):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    public = Ed25519PrivateKey.generate().public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()
    return w.Req("/v1/plugin-trust/keys/requests", json={"name": "Test signing key", "public_key": public,
        "idempotency_key": world.key(), "expires_at": world.action_body()["expires_at"]})


POLICY.update({
    ("GET", "/v1/plugin-trust/keys"): Row(OWNER_ONLY, w.p_static("/v1/plugin-trust/keys"),
        "#180 only an owner reads private signing trust"),
    ("POST", "/v1/plugin-trust/keys/requests"): Row({**OWNER_ONLY, "owner": 202}, _plugin_key_proposal,
        "#180 owner proposal stays pending until approval"),
    ("POST", "/v1/plugin-trust/keys/{key_id}/revoke"): Row({**OWNER_ONLY, "owner": 404},
        lambda x: w.Req("/v1/plugin-trust/keys/sha256:" + "0" * 64 + "/revoke", json={
            "idempotency_key": x.key(), "expires_at": x.action_body()["expires_at"]}),
        "#180 owner approval required to revoke enrolled signing trust"),
})

# ---- host grants, the E2 capability broker (#186: core/onemind_core/routers/host_grants.py) ----------------
# An owner or an agent files a request (pending until an owner approves it on POST /v1/actions/{id}/approve);
# only an owner reads the grants or revokes one. The revoke probe names no grant: the owner learns 404.
def _host_grant_request(world):
    return w.Req("/v1/host-grants/requests", json={
        "app_id": "uptime-kuma", "kind": "device", "device_class": "usb-serial", "path": "/dev/ttyUSB0",
        "reason": "Zigbee stick", "idempotency_key": world.key(), "expires_at": world.action_body()["expires_at"]})


POLICY.update({
    ("GET", "/v1/host-grants"): Row(OWNER_ONLY, w.p_static("/v1/host-grants"),
        "#186 only an owner reads which apps hold host grants"),
    ("POST", "/v1/host-grants/requests"): Row(
        cells(403, **GONE, owner=202, agent=202, app_agent=202, plugin=DENIED, automation=DENIED, node=DENIED),
        _host_grant_request, "#186 an owner or agent files a host grant; it stays pending until an owner approves"),
    ("POST", "/v1/host-grants/{grant_id}/revoke"): Row({**OWNER_ONLY, "owner": 404},
        lambda x: w.Req("/v1/host-grants/hg_unknown/revoke"), "#186 only an owner revokes a host grant"),
})

# ---- browser windows, one profile per person (#692: core/onemind_core/routers/browsers.py) ----------------
# The probe names an app that is not a browser: a person learns only "no such browser app" (404). Only a
# signed-in person may ask at all, so every agent, plugin, automation and node is refused (403, audited).
_BROWSER = "core/onemind_core/routers/browsers.py"
BROWSER_PERSON = cells(404, **GONE, agent=403, app_agent=403, plugin=403, automation=403, node=403)
POLICY |= {
    ("POST", "/v1/browsers/{app_id}/session"): Row(BROWSER_PERSON, w.p_static("/v1/browsers/whoami/session"),
                                                   f"{_BROWSER}: a person opens their own browser; no token opens a person's"),
    ("POST", "/v1/browsers/{app_id}/session/close"): Row(BROWSER_PERSON, w.p_static("/v1/browsers/whoami/session/close"),
                                                         f"{_BROWSER}: a person stops their own browser"),
    ("POST", "/v1/browsers/{app_id}/profile/reset"): Row(BROWSER_PERSON, w.p_static("/v1/browsers/whoami/profile/reset"),
                                                         f"{_BROWSER}: files browser.profile.reset; only an owner's approval erases"),
}

# ---- the NATS subject tree (#600: core/onemind_core/routers/subjects.py) ------------------------------------
_SUBJ = "core/onemind_core/routers/subjects.py"
POLICY |= {
    ("GET", "/v1/subjects"): Row(CHILD_CANNOT, w.p_static("/v1/subjects"),
                                 f"{_SUBJ}: the public subject registry (§12.9), same events:read gate as /v1/events"),
    ("GET", "/v1/subjects/check"): Row(CHILD_CANNOT, w.p_static("/v1/subjects/check?subject=onemind.audit"),
                                       f"{_SUBJ}: read-only what-if check with a reason; never publishes"),
}

# ---- the box's own screen (UX-07, #242: core/onemind_core/routers/kiosk.py) ---------------------------------
_KIOSK = "core/onemind_core/routers/kiosk.py"
POLICY |= {
    ("GET", "/v1/instance/kiosk"): Row(ONLY_OWNER, w.p_static("/v1/instance/kiosk"),
                                       f"{_KIOSK}: owner only, reading too (the switch is the box's own screen); refusals audited"),
    # enabled=false only removes a flag file that is not there on a test box, so the probe changes nothing.
    ("PUT", "/v1/instance/kiosk"): Row(ONLY_OWNER, w.p_kiosk_put,
                                       f"{_KIOSK}: only the owner changes the screen; an agent can never switch it"),
    # The box code reaches only the box screen's account over loopback (screenpeer.py); every principal, token or
    # not, is 404 from anywhere else, so the route is no oracle.
    ("GET", "/v1/instance/kiosk/screen"): Row(cells(404), w.p_static("/v1/instance/kiosk/screen"),
                                              f"{_KIOSK}: the box's own screen only; 404 to every caller elsewhere"),
}

# ---- the box's own programs on its own screen (WO-75: core/onemind_core/routers/screen_programs.py) -----------
_SCREEN = "core/onemind_core/routers/screen_programs.py"
POLICY |= {
    ("GET", "/v1/instance/screen"): Row(cells(404), w.p_static("/v1/instance/screen"),
                                        f"{_SCREEN}: OneMind's page on the box's own screen only; 404 to every caller elsewhere"),
    # At the screen it also needs a person's own unlocked session there, and an owner for the terminal
    # (test_screen_programs.py); from anywhere else a caller with no live credential gets 401, everyone else the same 404.
    ("POST", "/v1/instance/screen/open"): Row(cells(404, **GONE), lambda world: w.Req("/v1/instance/screen/open", json={"program": "terminal"}),
                                              f"{_SCREEN}: 404 to every caller away from the box's screen, owners too"),
}

# ---- the box's screen settings (I17: core/onemind_core/routers/display.py) -----------------------------------
_DISPLAY = "core/onemind_core/routers/display.py"
POLICY |= {
    ("GET", "/v1/system/display"): Row(ONLY_OWNER, w.p_static("/v1/system/display"),
                                       f"{_DISPLAY}: owner only, reading too (it names the monitors); refusals audited"),
    # The world's display directory is a temporary folder, so saving the default setting changes nothing real.
    ("PUT", "/v1/system/display"): Row(ONLY_OWNER, lambda _: w.Req("/v1/system/display", json={"blank_after_minutes": 0}),
                                       f"{_DISPLAY}: only the owner changes the screen; an agent can never change it"),
    # WO-71: a brightness key asks from the box's own screen (screenpeer.py), where nobody has to be signed in.
    ("POST", "/v1/system/screen-keys"): Row(cells(404), lambda _: w.Req("/v1/system/screen-keys", json={"key": "brighter", "level": 50}),
                                            f"{_DISPLAY}: the box's own screen only; 404 to every caller elsewhere"),
}

# ---- the box's own sound, read only (WO-91: core/onemind_core/routers/sound.py) -------------------------------
POLICY |= {
    ("GET", "/v1/system/sound"): Row(ONLY_OWNER, w.p_static("/v1/system/sound"),
                                     "core/onemind_core/routers/sound.py: owner only; refusals audited; nothing sets it"),
}

# ---- hub-wide desktop mode (Spaces preview) ---------------------------------------------------------------
POLICY |= {
    ("GET", "/v1/instance/mode"): Row(grid(200, 200, 200, 200, 403), w.p_static("/v1/instance/mode"),
                                      "people can read the desktop mode; machine and agent tokens cannot"),
    ("PUT", "/v1/instance/mode"): Row(ONLY_OWNER, lambda _: w.Req("/v1/instance/mode", json={"mode": "calm"}),
                                      "only the owner changes modes; Omni specifically also needs step-up"),
}

# ---- glance for small surfaces (watch, car) ---------------------------------------------------------------
POLICY |= {
    ("GET", "/v1/glance"): Row(grid(200, 200, 200, 200, 403), w.p_static("/v1/glance"),
                               "people read their own role-filtered glance; machine and agent tokens cannot"),
}

# ---- rename the box (P-05: core/onemind_core/routers/instance_name.py) ---------------------------------------------
POLICY |= {
    # The owner and agents pass authorization and get 409 (first-run setup not saved in this world, so nothing is
    # filed); with a host the request waits for the owner's approval (tests/test_instance_rename.py).
    ("PUT", "/v1/instance/name"): Row(
        cells(403, **GONE, owner=409, agent=409, app_agent=409, plugin=DENIED, automation=DENIED, node=DENIED),
        lambda _w: w.Req("/v1/instance/name", json={"name": "kitchen"}),
        "core/onemind_core/routers/instance_name.py: an owner or agent asks to rename the box; only an owner approves it"),
}

# ---- bridge intake (#610: core/onemind_core/routers/bridges.py) --------------------------------------------
# Only the bridge's own installation token posts events (plugins/auth.allows_bridge_intake); every person and
# agent is refused. Owners and adults read status; the probe names a bridge that is not installed (404).
_BRIDGE = "core/onemind_core/routers/bridges.py"
BRIDGE_READ = cells(403, **GONE, owner=404, adult=404, plugin=DENIED, automation=DENIED, node=DENIED)
POLICY |= {
    ("POST", "/v1/bridges/{bridge_id}/events"): Row(
        cells(403, **GONE, plugin=DENIED, automation=DENIED, node=DENIED),
        lambda _: w.Req("/v1/bridges/whoami/events", json={"events": [{"id": "probe"}]}),
        f"{_BRIDGE}: a bridge posts only under its own app id; people and agents never post events"),
    ("GET", "/v1/bridges"): Row(cells(403, **GONE, owner=200, adult=200, plugin=DENIED, automation=DENIED, node=DENIED),
                                w.p_static("/v1/bridges"), f"{_BRIDGE}: owners and adults read bridge status"),
    ("GET", "/v1/bridges/{bridge_id}"): Row(BRIDGE_READ, w.p_static("/v1/bridges/not-a-bridge"),
                                            f"{_BRIDGE}: owners and adults read bridge status"),
    ("GET", "/v1/bridges/{bridge_id}/latest"): Row(BRIDGE_READ, w.p_static("/v1/bridges/not-a-bridge/latest"),
                                                   f"{_BRIDGE}: values need owner or adult, then the bridge's data class"),
    ("POST", "/v1/bridges/{bridge_id}/resume"): Row(
        cells(403, **GONE, owner=404, plugin=DENIED, automation=DENIED, node=DENIED),
        w.p_static("/v1/bridges/not-a-bridge/resume"), f"{_BRIDGE}: only an owner lets a paused bridge in again"),
}

# ---- device integrations (lane J1: core/onemind_core/routers/integrations.py) -------------------------------------
# Devices are public-class bridge assets: owners and adults read them, like GET /v1/bridges. An actuate command is
# POST /v1/actions (integration.actuate), approved by a person at that moment; it has no route of its own.
_INTEG = "core/onemind_core/routers/integrations.py"
INTEG_READ = cells(403, **GONE, owner=200, adult=200, plugin=DENIED, automation=DENIED, node=DENIED)
POLICY |= {
    ("GET", "/v1/integrations"): Row(INTEG_READ, w.p_static("/v1/integrations"),
                                     f"{_INTEG}: owners and adults see which integrations are joined"),
    ("GET", "/v1/integrations/devices"): Row(INTEG_READ, w.p_static("/v1/integrations/devices"),
                                             f"{_INTEG}: owners and adults read the devices integrations registered"),
}

# ---- integration devices (lane J3: core/onemind_core/routers/integration_devices.py) ------------------------------
# Reading the device list and the CoT feed needs nodes:read (owners and adults, like /v1/integrations/devices); every
# write, and the adapter's command poll, is owner-only. A device that is not there is a 404 for the owner.
_IDEV = "core/onemind_core/routers/integration_devices.py"
IDEV_WRITE = cells(403, **GONE, owner=200, plugin=DENIED, automation=DENIED, node=DENIED)
_NODEV = "/v1/integration-devices/no-such-device"
POLICY |= {
    ("GET", "/v1/integration-devices"): Row(INTEG_READ, w.p_static("/v1/integration-devices"),
                                            f"{_IDEV}: owners and adults read the devices joined integrations report"),
    ("GET", "/v1/integration-devices/cot"): Row(INTEG_READ, w.p_static("/v1/integration-devices/cot"),
                                                f"{_IDEV}: owners and adults read the CoT feed for the TAK bridge"),
    ("PUT", "/v1/integration-devices/{device_id}"): Row(
        IDEV_WRITE, w.p_missing("/v1/integration-devices/probe-device", json={
            "name": "Probe", "type": "sensor", "integration_id": "probe"}),
        f"{_IDEV}: only an owner registers a device"),
    ("POST", "/v1/integration-devices/{device_id}/telemetry"): Row(
        {**IDEV_WRITE, "owner": 404}, w.p_missing(_NODEV + "/telemetry", json={}),
        f"{_IDEV}: only an owner posts telemetry; a device nobody registered is a 404"),
    ("GET", "/v1/integration-devices/{device_id}/commands"): Row(
        {**IDEV_WRITE, "owner": 404}, w.p_missing(_NODEV + "/commands"),
        f"{_IDEV}: only an owner (the adapter's token) reads pending commands"),
    ("POST", "/v1/integration-devices/{device_id}/commands/claim"): Row(
        {**IDEV_WRITE, "owner": 404}, w.p_missing(_NODEV + "/commands/claim"),
        f"{_IDEV}: only an owner (the adapter's token) collects approved commands, each exactly once"),
    ("POST", "/v1/integration-devices/{device_id}/commands/{action_id}/ack"): Row(
        {**IDEV_WRITE, "owner": 404}, w.p_missing(_NODEV + "/commands/act_x/ack", json={"result": "done"}),
        f"{_IDEV}: only an owner (the adapter's token) acknowledges a delivered command"),
    ("DELETE", "/v1/integration-devices/{device_id}"): Row(
        {**IDEV_WRITE, "owner": 404}, w.p_missing(_NODEV), f"{_IDEV}: only an owner removes a device"),
}

# ---- radio-found cards (#732) ---------------------------------------------------------------------------------------
_RADIO = "core/onemind_core/routers/radios.py (#732)"
POLICY |= {
    ("GET", "/v1/radios"): Row(CHILD_CANNOT, w.p_static("/v1/radios"),
                               f"{_RADIO}: the USB serial lines of the hardware profile /v1/nodes shows; a child has no nodes:read"),
    # A radio that is not there: the owner reaches the (missing) card, everybody else is refused first.
    ("POST", "/v1/radios/{radio_id}/confirm"): Row(OWNER_ONLY_404, w.p_missing("/v1/radios/nosuchnode.lora0/confirm", json={
        "profile": "meshcore-companion-usb"}),
        f"{_RADIO}: only the owner says what a radio is; an agent never confirms one, and nothing is probed or sent"),
}

# ---- OneRadio (founder 2026-12-06: core/onemind_core/routers/oneradio.py) ------------------------------------------
POLICY |= {
    ("GET", "/v1/oneradio"): Row(CHILD_CANNOT, w.p_static("/v1/oneradio"),
                                 "core/onemind_core/routers/oneradio.py: the image's radio tools and kits with the receivers and "
                                 "radio cards of the hardware profile /v1/nodes shows; a child has no nodes:read"),
}

# ---- motion lockout (#723: core/onemind_core/routers/physical.py) ----------------------------------------------
# Owner only for reading too (MotionLockout.owner_only audits every refusal). The probe turns the lockout on,
# which never needs a passkey; turning it off needs a fresh passkey once passkeys are active
# (test_physical_actions.py covers that step-up).
_PHYS = "core/onemind_core/routers/physical.py"
POLICY |= {
    ("GET", "/v1/physical/lockout"): Row(ONLY_OWNER, w.p_static("/v1/physical/lockout"),
                                         f"{_PHYS}: whether every physical action is refused; owner only, refusals audited"),
    ("PUT", "/v1/physical/lockout"): Row(ONLY_OWNER, lambda _w: w.Req("/v1/physical/lockout", json={"locked": True, "reason": "matrix probe"}),
                                         f"{_PHYS}: only the owner locks or lifts motion; an agent can never lift it"),
}

# ---- the data commons (#615: core/onemind_core/routers/datagrants.py) -----------------------------------------
# No token scope opens these doors: everybody signed in reaches them and sees what their data grant allows
# (nothing, so an empty list or a stream that ends at once). Writing needs a write grant, revoking an owner.
_DATA = "core/onemind_core/routers/datagrants.py"
DATA_READ = cells(200, **GONE, plugin=200, automation=frozenset({200, 403}), node=frozenset({200, 403}))
DATA_OWNER = cells(403, **GONE, owner=201, automation=frozenset({403}), node=DENIED)
POLICY |= {
    ("GET", "/v1/data/classes"): Row(DATA_READ, w.p_static("/v1/data/classes"),
                                     f"{_DATA}: the five classes and the caller's own access"),
    ("GET", "/v1/data/classes/{data_class}"): Row(DATA_READ, w.p_static("/v1/data/classes/location"),
                                                  f"{_DATA}: count only with read or aggregate, else null"),
    ("GET", "/v1/data/classes/{data_class}/records"): Row(DATA_READ, w.p_static("/v1/data/classes/location/records"),
                                                          f"{_DATA}: empty without a read grant, never an error"),
    ("POST", "/v1/data/classes/{data_class}/records"): Row(
        DATA_OWNER, lambda world: w.Req("/v1/data/classes/location/records", json={"kind": "probe", "value": 1}),
        f"{_DATA}: a write grant (only an owner holds one by default); refusals audited"),
    ("GET", "/v1/data/classes/{data_class}/stream"): Row(
        DATA_READ, lambda world: w.Req("/v1/data/classes/location/stream", stream=True),
        f"{_DATA}: SSE; without read it sends end(no_grant) and closes"),
    ("GET", "/v1/data/grants"): Row(DATA_READ, w.p_static("/v1/data/grants"),
                                    f"{_DATA}: the owner sees every grant (the Privacy screen), others their own"),
    ("DELETE", "/v1/data/grants/{grant_id}"): Row(OWNER_ONLY_404, w.p_missing("/v1/data/grants/dgr_0123456789abcdef"),
                                                  f"{_DATA}: only an owner revokes; no approval, it only takes access away"),
}

# Asset locations use the node-inventory read scope. Only a human owner can edit map records.
POLICY |= {
    ("GET", "/v1/sites"): Row(CHILD_CANNOT, w.p_static("/v1/sites"), "Site inventory, nodes:read"),
    ("POST", "/v1/sites"): Row({**OWNER_ONLY, "owner": 422}, w.p_missing("/v1/sites", json={}),
                               "Only an owner may create a site; probe has no anchors"),
    ("PUT", "/v1/assets/{id}/position"): Row({**OWNER_ONLY, "owner": 422},
        w.p_missing("/v1/assets/probe/position", json={}), "Only an owner may place an asset; probe has no body"),
    ("GET", "/v1/assets/{id}/position"): Row({k: (404 if v == 200 else v) for k, v in CHILD_CANNOT.items()},
        w.p_static("/v1/assets/probe/position"), "Read asset position with nodes:read; probe has no observation"),
    ("GET", "/v1/map/twin"): Row(CHILD_CANNOT, w.p_static("/v1/map/twin"), "Map twin: where the owner placed the box and joined machines, nodes:read"),
    ("PUT", "/v1/map/twin/places/{key}"): Row({**OWNER_ONLY, "owner": 422}, w.p_missing("/v1/map/twin/places/box", json={}),
                                              "Only an owner places the box or a machine; the probe sends no position"),
    ("DELETE", "/v1/map/twin/places/{key}"): Row({**OWNER_ONLY, "owner": 404}, w.p_missing("/v1/map/twin/places/box"),
                                                 "Only an owner removes a placement; nothing is placed in the probe"),
    ("GET", "/v1/me/map-scenes"): Row(grid(200, 200, 200, 200, 403), w.p_static("/v1/me/map-scenes"),
                                      "Map scenes: a person reads only their own; agents have none"),
    ("PUT", "/v1/me/map-scenes"): Row(grid(200, 200, 200, 200, 403), w.p_missing("/v1/me/map-scenes", json={"scenes": []}),
                                      "Map scenes: a person replaces only their own"),
}

# ---- the agent browser (#694: core/onemind_core/routers/agentbrowser.py) --------------------------------------
# Only the owner and AI agents use it; every other person is refused (403, audited). The matrix gateway runs with
# the agent browser switched off, so starting a session is 409 agent_browser_off; test_agentbrowser.py has it on.
_AB = "core/onemind_core/routers/agentbrowser.py"
AB_USERS = grid(200, 403, 403, 403, 200)
POLICY |= {
    ("GET", "/v1/agent-browser/sites"): Row(AB_USERS, w.p_static("/v1/agent-browser/sites"),
                                            f"{_AB}: owner sees every agent's allowlist, an agent its own"),
    ("POST", "/v1/agent-browser/sites"): Row({**grid(201, 403, 403, 403, 201), "app-agent": 403},
                                             w.p_missing("/v1/agent-browser/sites", json={"entry": "example.org", "agent": "hermes"}),
                                             f"{_AB}: owner or agent files agentbrowser.site.allow (an app's agent may not ask for hermes); only an owner's approval adds it"),
    ("DELETE", "/v1/agent-browser/sites/{site_id}"): Row(OWNER_ONLY_404, w.p_missing("/v1/agent-browser/sites/abs_missing"),
                                                         f"{_AB}: only the owner takes a site away; the one probed does not exist"),
    ("GET", "/v1/agent-browser"): Row(AB_USERS, w.p_static("/v1/agent-browser"),
                                      "agent browser status: the same callers as the session list (owner, agent)"),
    ("GET", "/v1/agent-browser/sessions"): Row(AB_USERS, w.p_static("/v1/agent-browser/sessions"),
                                               f"{_AB}: owner sees all sessions, an agent its own"),
    ("POST", "/v1/agent-browser/sessions"): Row(grid(409, 403, 403, 403, 409), w.p_missing("/v1/agent-browser/sessions", json={}),
                                                f"{_AB}: owner or agent; switched off in the matrix world (409 agent_browser_off)"),
    ("DELETE", "/v1/agent-browser/sessions/{session_id}"): Row(grid(404, 403, 403, 403, 404),
                                                               w.p_missing("/v1/agent-browser/sessions/abs_missing"),
                                                               f"{_AB}: owner ends any session, an agent its own; none exists"),
    ("POST", "/v1/agent-browser/sessions/{session_id}/visit"): Row(
        grid(404, 403, 403, 403, 404),
        w.p_missing("/v1/agent-browser/sessions/abs_missing/visit", json={"url": "https://example.org/"}),
        f"{_AB}: owner or agent opens a page in its own session; none exists"),
}

# ---- desktop apps (#1097, PR #1142: core/onemind_core/routers/desktop_apps.py) and the NATS observer (N3, PR #1135) --
POLICY |= {
    ("GET", "/v1/desktop-apps"): Row(OWNER_ONLY, w.p_static("/v1/desktop-apps"),
                                     "core/onemind_core/routers/desktop_apps.py: owner-only list of desktop apps"),
    # owner only; no host socket in this world, so the owner's search is refused with 409 (nothing to ask)
    ("GET", "/v1/desktop-apps/search"): Row({**OWNER_ONLY, "owner": 409}, lambda _w: w.Req("/v1/desktop-apps/search?q=ob"),
                                            "core/onemind_core/routers/desktop_apps.py: owner-only Flathub search"),
    ("POST", "/v1/desktop-apps/{app_id}/launch"): Row(
        cells(403, **GONE, owner=409, plugin=DENIED, automation=DENIED, node=DENIED),
        lambda _w: w.Req("/v1/desktop-apps/org.example.App/launch", json={}),
        "core/onemind_core/routers/desktop_apps.py: only the owner can request a desktop app launch"),
    # owners and adults (audit:read); unlike the audit log, agents get no own-scope view of the bus's sign-ins
    ("GET", "/v1/fabric/events"): Row({**AUDIT_READ, "agent": 403, "app-agent": 403}, w.p_static("/v1/fabric/events"),
                                      "core/onemind_core/routers/fabric_events.py: owners and adults (audit:read)"),
}

# ---- built-in app records, Studio, connectors and Vault (the Apps train) ---------------------------------------------
# Records (routers/builtin_apps.py): BuiltinApps.entry() answers 404, never 403, for an app the caller may not see: an
# agent without a named builtin-records scope (the matrix agents hold none) and a child whose family policy does not share
# Notes. A guest reads but never writes (403, Records.change). A missing record is 404 for everyone allowed in.
_BA = "/v1/builtin-apps"
_REC = f"{_BA}/notes/records"
_NO_RECORD = "00000000-0000-4000-8000-000000000001"
_KEY = {"Idempotency-Key": "test-builtin-record"}
_RECORD = {"kind": "note", "title": "Probe"}
_UPDATE = {**_RECORD, "version": 1}
_UPLOAD = {"name": "probe.txt", "content_b64": "cHJvYmU="}
RECORD_READ = grid(200, 200, 200, 404, 404)
RECORD_ITEM_404 = grid(404, 404, 404, 404, 404)
POLICY |= {
    ("GET", _BA): Row(grid(200, 200, 200, 200, 200), w.p_static(_BA),
                      "built-in app list: any reader (apps:read); each sees only the apps its role and sharing allow"),
    ("GET", f"{_BA}/{{app_id}}/records"): Row(RECORD_READ, w.p_static(_REC),
                       "records: an allowed person lists their own; a child or an agent without builtin-records:read sees no such app (404)"),
    ("POST", f"{_BA}/{{app_id}}/records"): Row(grid(201, 201, 403, 404, 404), w.p_missing(_REC, json=_RECORD, headers=_KEY),
                        "records: an owner or adult writes their own (201); a guest never does (403); a child or an agent sees no such app (404)"),
    ("GET", f"{_BA}/{{app_id}}/records/{{record_id}}"): Row(RECORD_ITEM_404, w.p_static(f"{_REC}/{_NO_RECORD}"),
                                          "records: one record of the caller's own; a missing one is 404"),
    ("PUT", f"{_BA}/{{app_id}}/records/{{record_id}}"): Row(grid(404, 404, 403, 404, 404), w.p_missing(f"{_REC}/{_NO_RECORD}", json=_UPDATE),
                                          "records: an owner or adult updates their own (the probed record is missing: 404); a guest never writes (403)"),
    ("DELETE", f"{_BA}/{{app_id}}/records/{{record_id}}"): Row(grid(404, 404, 403, 404, 404), w.p_static(f"{_REC}/{_NO_RECORD}?version=1"),
                                             "records: an owner or adult deletes their own (the probed record is missing: 404); a guest never writes (403)"),
    ("POST", f"{_BA}/{{app_id}}/records/{{record_id}}/restore"): Row(grid(404, 404, 403, 404, 404), w.p_missing(
        f"{_REC}/{_NO_RECORD}/restore", json={"version": 1}),
        "records: an owner or adult brings back their own (the probed record is missing: 404); a guest never writes (403)"),
    ("GET", f"{_BA}/{{app_id}}/record-counts"): Row(RECORD_READ, w.p_static(f"{_BA}/notes/record-counts"),
        "record numbers: whoever may list the records, over what they may read; a child or an unscoped agent sees no such app (404)"),
    ("POST", f"{_BA}/{{app_id}}/record-changes"): Row(grid(200, 200, 403, 404, 404), w.p_missing(
        f"{_BA}/notes/record-changes", json={"changes": [{"change": "delete", "record_id": _NO_RECORD, "version": 1}]}),
        "several at once: an owner or adult, on their own items (200, and the missing one is refused in its own answer); a guest never writes (403)"),
    ("GET", f"{_BA}/{{app_id}}/deleted-records"): Row(RECORD_READ, w.p_static(f"{_BA}/notes/deleted-records"),
        "deleted items: a person sees only their own; an agent never does (404 without the scope, 403 with it)"),
    ("DELETE", f"{_BA}/{{app_id}}/deleted-records/{{record_id}}"): Row(grid(404, 404, 403, 404, 404), w.p_static(
        f"{_BA}/notes/deleted-records/{_NO_RECORD}?version=1"),
        "deleting for good: an owner or adult, their own deleted item (the probed one is missing: 404); a guest never writes (403)"),
    ("GET", f"{_BA}/{{app_id}}/records/{{record_id}}/history"): Row(RECORD_ITEM_404, w.p_static(f"{_REC}/{_NO_RECORD}/history"),
                                                  "records: the history of one of the caller's own records; missing is 404"),
    ("GET", f"{_BA}/notes/records/{{record_id}}/attachments"): Row(RECORD_ITEM_404, w.p_static(f"{_REC}/{_NO_RECORD}/attachments"),
                                                                  "Notes attachments follow the record: the caller's own; missing is 404"),
    ("POST", f"{_BA}/notes/records/{{record_id}}/attachments"): Row(RECORD_ITEM_404, w.p_missing(
        f"{_REC}/{_NO_RECORD}/attachments", json=_UPLOAD, headers=_KEY), "Notes attachments: only the record's author adds one; the probed record is missing (404) for everyone"),
    ("GET", f"{_BA}/notes/records/{{record_id}}/attachments/{{attachment_id}}"): Row(
        RECORD_ITEM_404, w.p_static(f"{_REC}/{_NO_RECORD}/attachments/{_NO_RECORD}"),
        "Notes attachments follow the record: the caller's own; missing is 404"),
    ("POST", f"{_BA}/{{app_id}}/record-requests"): Row(grid(201, 403, 403, 403, 404), w.p_missing(
        f"{_BA}/notes/record-requests", json={"change": "create", "record": _RECORD}, headers=_KEY),
        "records: only an owner or an agent holding the request scope files a change for approval (201); an unscoped agent sees no such app (404)"),
    ("GET", f"{_BA}/{{app_id}}/record-requests/{{action_id}}"): Row(
        OWNER_ONLY_404, w.p_static(f"{_BA}/notes/record-requests/no-such-draft"),
        "records: only the owner reviews a record proposal; a missing one is 404"),
    # Studio (routers/studio.py): the template list is any reader; planning fetches nothing but is the owner's.
    ("GET", "/v1/studio/templates"): Row(grid(200, 200, 200, 200, 200), w.p_static("/v1/studio/templates"),
                                         "Studio: the bundled templates are any reader's (apps:read)"),
    ("POST", "/v1/studio/plan"): Row(grid(409, 403, 403, 403, 403), w.p_missing("/v1/studio/plan", json={"template": "private-web", "app_id": "notes", "name": "Probe"}),
                                     "Studio: only the owner plans an app (409: the probe names the built-in Notes id, so nothing is fetched)"),
    # Connectors (routers/connectors.py): every route is actions:approve, so the owner's alone.
    ("GET", "/v1/connectors/{provider}"): Row(OWNER_ONLY_404, w.p_static("/v1/connectors/no-such-provider"),
                                              "connectors: connection state is the owner's; an unknown provider is 404"),
    ("POST", "/v1/connectors/{provider}/start"): Row(grid(404, 403, 403, 403, 403), w.p_missing(
        "/v1/connectors/no-such-provider/start", json={"sealed": {"alg": "X25519-AES256GCM", "epk": "AA", "ct": "AA"}}, headers=_KEY),
        "connectors: only the owner starts an import"),
    ("POST", "/v1/connectors/{provider}/sync"): Row(grid(404, 403, 403, 403, 403), w.p_missing(
        "/v1/connectors/no-such-provider/sync", headers=_KEY), "connectors: only the owner syncs an account"),
    ("GET", "/v1/connectors/github/offline-backup"): Row(ONLY_OWNER, w.p_static("/v1/connectors/github/offline-backup"),
                                                         "connectors: the GitHub Issues backup status is the owner's"),
    ("PUT", "/v1/connectors/github/offline-backup"): Row(grid(200, 403, 403, 403, 403), w.p_missing(
        "/v1/connectors/github/offline-backup", json={"enabled": False}, headers=_KEY), "connectors: only the owner schedules the GitHub backup"),
    # Settings > AI (routers/ai.py, #33/#34): the provider key and the built-in AI's rule are the owner's alone.
    ("GET", "/v1/ai"): Row(ONLY_OWNER, w.p_static("/v1/ai"), "AI settings: only the owner sees the provider set-up"),
    ("POST", "/v1/ai/settings"): Row(grid(422, 403, 403, 403, 403), w.p_missing("/v1/ai/settings", json={}, headers=_KEY),
                                     "AI settings: only the owner files a key or model change (422: empty probe body)"),
    ("POST", "/v1/ai/test"): Row(ONLY_OWNER, w.p_missing("/v1/ai/test", json={"provider": "anthropic"}, headers=_KEY),
                                 "AI settings: only the owner tries a key (none stored: answered without a call)"),
    ("PUT", "/v1/ai/rules"): Row(ONLY_OWNER, w.p_missing("/v1/ai/rules", json={"app_start": False}, headers=_KEY),
                                 "AI settings: only the owner sets the built-in AI's rule (off is a tightening)"),
    # Vault (routers/vault.py): sealed credentials are the owner's, always (actions:approve plus an owner check).
    ("GET", "/v1/vault/credentials"): Row(ONLY_OWNER, w.p_static("/v1/vault/credentials"),
                                          "Vault: only the owner lists credential names and versions"),
    ("POST", "/v1/vault/credentials"): Row(grid(422, 403, 403, 403, 403), w.p_missing("/v1/vault/credentials", json={}, headers=_KEY),
                                           "Vault: only the owner requests a sealed credential change (422: empty probe body)"),
}

# ---- features train (train/features): routes whose PRs were built on a base without this table ----------------
# Each row is read from the handler. Agent teams (MH-17, agent_teams.py) and run history (MH-13,
# routers/agents.py) are the owner's alone: AgentTeams._owner / the agents router deny everyone else (audited).
_TEAM = {"controller": "agent:probe", "scopes": ["nodes:read"]}
POLICY |= {
    ("GET", "/v1/agents/teams"): Row(ONLY_OWNER, w.p_static("/v1/agents/teams"),
                                     "MH-17: only the owner reads agent teams; the fixture has none"),
    ("PUT", "/v1/agents/teams/{team}"): Row(grid(422, 403, 403, 403, 403), w.p_missing("/v1/agents/teams/Not_A_Team", json=_TEAM),
                                            "MH-17: only the owner creates or changes a team; the probe's team name is "
                                            "invalid, so the owner gets 422 and nothing is created"),
    ("DELETE", "/v1/agents/teams/{team}"): Row(OWNER_ONLY_404, w.p_missing("/v1/agents/teams/probe-missing"),
                                               "MH-17: only the owner dissolves a team; no such team here"),
    ("PUT", "/v1/agents/teams/{team}/members/{member}/budget"): Row(
        OWNER_ONLY_404, w.p_missing("/v1/agents/teams/probe-missing/members/agent:probe/budget", json={"budget_per_day": 5}),
        "MH-17: only the owner sets a member's budget; the agent is on no team here"),
    ("DELETE", "/v1/agents/teams/{team}/members/{member}"): Row(
        OWNER_ONLY_404, w.p_missing("/v1/agents/teams/probe-missing/members/agent:probe"),
        "MH-17: only the owner takes a member off a team (a hire is an agent.team.hire action)"),
    ("GET", "/v1/agents/{name}/runs"): Row(ONLY_OWNER, w.p_static("/v1/agents/hermes/runs"),
                                           "MH-13: only the owner reads an agent's run history; the fixture has no bus (state off)"),
    # I6: any signed-in caller; the walk shows only items the caller may open, and a start it may not see is 404
    # (no difference between hidden and missing). The probe's tag is on nothing.
    ("GET", "/v1/graph"): Row(grid(404, 404, 404, 404, 404), w.p_static("/v1/graph?item=%23nothing-here"),
                              "I6 relation graph: any signed-in caller; a start the caller cannot see answers 404"),
    ("GET", "/v1/map/packs/{pack_id}/tak"): Row(
        cells(404, **GONE, child=403, plugin=DECIDE, automation=DECIDE, node=DECIDE),
        w.p_static("/v1/map/packs/missing/tak"),
        "Map tier 5: a TAK package of a pack uses nodes:read like the pack bytes; the fixture has no installed pack"),
    ("GET", "/v1/starter-kit"): Row(ANY_PRINCIPAL, w.p_static("/v1/starter-kit"),
                                    "L4: the starter kit is read with apps:read like the Market list; reading installs nothing"),
    ("POST", "/v1/notifications/test"): Row(PEOPLE_WRITE, w.p_static("/v1/notifications/test"),
                                            "NOTIFY-E2E: a person tests their own inbox, channels and phones "
                                            "(notifications:write; only a person has them); rate-limited"),
    ("POST", "/v1/voice/command"): Row(grid(422, 422, 422, 403, 403), w.p_missing(
        "/v1/voice/command", json={"audio_base64": "AAAAAAAAAAAA"}, headers={"Idempotency-Key": "probe"}),
        "I15 push-to-talk: a person with actions:request (owner, adult, guest; a child has none); an agent is refused (person_only). The probe's bytes are "
        "no audio format, so a caller allowed past the gates gets 422 and nothing is sent to Whisper"),
}


# ---- phone and desktop client train (train/apps-2) -----------------------------------------------------------
_CONT = "core/onemind_core/routers/continuity.py"
_DICT = "core/onemind_core/routers/dictation.py"
_PHONE = "core/onemind_core/routers/phone_nodes.py"
_MOVE = "core/onemind_core/routers/move_in.py, movein/service.py"
_VAULT = "core/onemind_core/routers/vault.py"
_IDEM = {"Idempotency-Key": "probe-key"}
_PICKUP = {"device": {"id": "probe-phone", "label": "Probe", "kind": "phone"},
           "pointer": {"kind": "space", "link": "onemind://spaces/home", "title": "Home"}}
_MOVE_JOB = "/v1/move/jobs/mvj_missing"
PERSON_ONLY_204 = cells(204, **GONE, **AGENTS_DENIED)
# A phone's own app session (bearer session with an install id) is the only caller; static tokens have none.
PHONE_SESSION = cells(403, **GONE, **PENDING_DENY)
# Move to OneMind: a person with a Home (owner, adult, teen, child); a guest has none; agents never move in.
MOVE_PEOPLE = grid(200, 200, 403, 200, 403)
MOVE_PEOPLE_404 = grid(404, 404, 403, 404, 403)
POLICY |= {
    ("PUT", "/v1/me/continuity"): Row(PEOPLE_READ, lambda _w: w.Req("/v1/me/continuity", json=_PICKUP),
                                      f"{_CONT}: a person tells the box what this device has open (their own pointer); agents have no devices"),
    ("GET", "/v1/me/continuity"): Row(PEOPLE_READ, w.p_static("/v1/me/continuity?device=probe-mac"),
                                      f"{_CONT}: a person reads only their own other devices' pointers; agents have none"),
    ("DELETE", "/v1/me/continuity"): Row(PERSON_ONLY_204, w.p_static("/v1/me/continuity?device=probe-mac"),
                                         f"{_CONT}: a person stops sharing from one of their own devices; agents have none"),
    ("GET", "/v1/dictation"): Row(grid(200, 200, 403, 403, 403), w.p_static("/v1/dictation"),
                                  f"{_DICT}: a person the Recorder app is open to (owner, adult) reads the dictation status"),
    ("GET", "/v1/dictation/history"): Row(grid(200, 200, 200, 403, 403), w.p_static("/v1/dictation/history"),
                                          f"{_DICT}: past dictations are notes, so a person the Notes app is open to reads their own"),
    ("PUT", "/v1/dictation/model"): Row(grid(404, 403, 403, 403, 403), lambda _w: w.Req("/v1/dictation/model", json={"id": "not-a-model"}),
                                        f"{_DICT}: only an owner picks the box's speech model; the probe names no model, so 404"),
    ("POST", "/v1/dictation/transcribe"): Row(grid(422, 422, 403, 403, 403), lambda _w: w.Req(
        "/v1/dictation/transcribe", json={"audio": "AAAAAAAA", "format": "wav", "save": False}),
        f"{_DICT}: a person with Recorder access dictates; the probe's bytes are no audio, so 422 and nothing is transcribed"),
    ("PUT", "/v1/me/phone-node"): Row(PHONE_SESSION, lambda _w: w.Req("/v1/me/phone-node", json={"label": "Probe"}, headers=_IDEM),
                                      f"{_PHONE}: G8, only the owner's phone app session reports the phone as a light node"),
    ("GET", "/v1/me/phone-node/requests"): Row(PHONE_SESSION, w.p_static("/v1/me/phone-node/requests"),
                                               f"{_PHONE}: G8, the sensor requests waiting on this phone, to its own app session only"),
    ("POST", "/v1/me/phone-node/requests/{request_id}"): Row(PHONE_SESSION, lambda _w: w.Req(
        "/v1/me/phone-node/requests/psr_00000000000000000000", json={"allow": False}, headers=_IDEM),
        f"{_PHONE}: G8, a sensor request is allowed or denied on the phone itself, by its app session only"),
    ("GET", "/v1/phone-nodes"): Row(PHONE_SESSION, w.p_static("/v1/phone-nodes"),
                                    f"{_PHONE}: G8, an owner's signed-in session lists their own phones; static tokens have no session"),
    ("POST", "/v1/phone-nodes/{phone_id}/sensor-requests"): Row(
        cells(403, **GONE, agent=404, app_agent=404, **PENDING_DENY), lambda _w: w.Req(
            "/v1/phone-nodes/mdv_000000000000000000000000/sensor-requests", json={"sensor": "gps", "reason": "probe"}, headers=_IDEM),
        f"{_PHONE}: G8, an owner session or an agent that may request actions asks (the person still allows it on the "
        "phone); static person tokens have no session; the probed phone does not exist, so the agent gets 404"),
    ("GET", "/v1/move/kinds"): Row(MOVE_PEOPLE, w.p_static("/v1/move/kinds"), f"{_MOVE}: what can move in, for a person with a Home"),
    ("GET", "/v1/move/jobs"): Row(MOVE_PEOPLE, w.p_static("/v1/move/jobs"), f"{_MOVE}: a person's own moves only"),
    ("POST", "/v1/move/jobs"): Row(grid(201, 201, 403, 201, 403), w.p_static("/v1/move/jobs"),
                                   f"{_MOVE}: a person with a Home starts their own move"),
    ("GET", "/v1/move/jobs/{job_id}"): Row(MOVE_PEOPLE_404, w.p_static(_MOVE_JOB), f"{_MOVE}: a person's own move; the probed one does not exist"),
    ("PUT", "/v1/move/jobs/{job_id}/found"): Row(MOVE_PEOPLE_404, lambda _w: w.Req(
        _MOVE_JOB + "/found", json={"kind": "contacts", "path": "phone", "found": 1}), f"{_MOVE}: counts for a person's own move; none here"),
    ("POST", "/v1/move/jobs/{job_id}/items"): Row(MOVE_PEOPLE_404, lambda _w: w.Req(_MOVE_JOB + "/items", json={"kind": "contacts"}),
                                                  f"{_MOVE}: contacts or events into a person's own move; none here"),
    ("POST", "/v1/move/jobs/{job_id}/files"): Row(MOVE_PEOPLE_404, lambda _w: w.Req(_MOVE_JOB + "/files", json={"kind": "contacts", "text": ""}),
                                                  f"{_MOVE}: a .vcf or .ics into a person's own move; the caller and the move are "
                                                  "checked before the file is read; none here"),
    ("POST", "/v1/ssh/sessions"): Row(ONLY_OWNER, lambda _w: w.Req("/v1/ssh/sessions", json={
        "event": "opened", "fingerprint": "SHA256:" + "A" * 43, "host": "home.mesh.example"}),
        f"{_SSH}: G9, the owner's phone writes its own SSH session event to the audit log; nothing changes access"),
    ("POST", "/v1/vault/imports"): Row(grid(422, 403, 403, 403, 403), lambda _w: w.Req("/v1/vault/imports", json={
        "sealed": [{"alg": "X25519-AES256GCM", "epk": "AAAA", "ct": "AAAA"}]}, headers=_IDEM),
        f"{_VAULT}: only an owner files a password import for approval; the probe's sealed part does not open, so 422"),
}
