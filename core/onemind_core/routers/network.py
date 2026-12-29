# SPDX-License-Identifier: Apache-2.0
"""The Network screen's routes: the read (NET-UI-01, #239: interfaces, addresses, gateway, DNS, Wi-Fi signal
and listening ports of this box, from the host service, hostnet.py) and the wired change (P-08, netchange.py):
`PUT /v1/network/{iface}` files an owner action (static IP, DNS, or back to DHCP) and
`POST /v1/network/{iface}/confirm` keeps an identified change after the owner verifies reachability.

Owner only: the answer names every address, MAC and open port of the box. Wi-Fi joins use the
same gateway approval and NetworkManager rollback.
`POST /v1/network/check` (I26, "Check my connection") runs one `mtr` report from the box and returns the hops and loss.
`GET /v1/network/firewall` (P-09 part 1) shows the live firewall in plain words, read only.

P-09 part 2, allow rules with automatic revert (fwallow.py):
- `POST /v1/network/firewall/allow` files a `firewall.allow` action for one port from the home network (`lan`)
  or the mesh. An owner or an agent may ask; only an owner approves, with a passkey. The rule then starts
  pending and the box removes it again after `ttl_seconds` unless it is confirmed.
- `POST /v1/network/firewall/allow/{id}/confirm` keeps a pending rule (owner only, audited).
- `DELETE /v1/network/firewall/allow/{id}` takes a rule away (owner only, audited; removing exposure needs no approval).
"""

from __future__ import annotations

import re
import uuid
from datetime import timedelta
from typing import Annotated

from fastapi import Depends, FastAPI, Header, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from ..actions import FeatureAction
from ..apimodels import Action
from ..auth import Principal
from ..context import Gateway
from ..errors import ApiError, error_response, error_responses
from ..fwallow import (ACTION as ALLOW_ACTION, RULE_ID_RE, AllowParams, AllowRequest, HostAllowClient, HostAllowError, host_problem,
                       phrase, run_allow)
from ..hostfw import FirewallView
from ..hostfw import read_view as read_firewall
from ..hostmtr import DEFAULT_TARGET, TIMEOUT_S, MtrReport, run_check, valid_target
from ..hostnet import HostNetClient, NetworkView, read_view
from ..identity.scopes import register_route_scope
from ..netchange import (ACTION as NET_ACTION, IFACE_RE, HostNetChangeClient, NetChangeService, NetworkConfigBody,
                         NetworkConfirm, NetworkConfirmBody)
from ..netconf import NetSettings
from ..wifi import ACTION as WIFI_ACTION, PATH as WIFI_PATH, WiFiChange, WiFiJoin, WiFiService, WiFiView

# Route order in the app and in /openapi.json (routers/__init__.py).
ORDER = 275

# Owner only (the handler checks too): the row asks for every scope, so no scoped token reads it (#323).
register_route_scope("GET,HEAD", r"/v1/network", ("*",))
register_route_scope("GET,HEAD", r"/v1/network/firewall", ("*",))
register_route_scope("POST", r"/v1/network/firewall/allow", ("actions:request",))
register_route_scope("POST", r"/v1/network/firewall/allow/[^/]+/confirm", ("*",))
register_route_scope("DELETE", r"/v1/network/firewall/allow/[^/]+", ("*",))
register_route_scope("POST", r"/v1/network/check", ("*",))
register_route_scope("PUT", r"/v1/network/[^/]+", ("*",))
register_route_scope("POST", r"/v1/network/[^/]+/confirm", ("*",))

register_route_scope("GET,HEAD", WIFI_PATH, ("*",))
register_route_scope("POST", WIFI_PATH + r"/join", ("*",))
register_route_scope("POST", WIFI_PATH + r"/keep", ("*",))

OWNER_SECURITY = {"security": [{"bearer": ["*"]}]}

REQUESTERS = frozenset({"agent"})  # besides the owner; an agent asks, only an owner approves
REQUEST_TTL = timedelta(hours=24)


class CheckBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    target: str | None = Field(default=None, max_length=253, description="An IP address or host name; default 1.1.1.1.")


def network_step_up(gw: Gateway):
    """Approval guard: a network change is approved only with the owner's passkey, whatever
    `require_passkey_approval` says (D-027: a change of the box's address and DNS is security related). The
    identity guard (registered earlier, so it runs first) verifies the assertion: signed over this action, by an
    active owner. Same rule as a service restart (routers/services.py) and a factory reset."""

    def guard(p: Principal, action_id: str, body: dict, request: Request) -> None:
        if not p.is_owner:
            return  # actions.approve refuses and audits non-owners itself
        try:
            action = gw.actions.get(action_id)
        except ApiError:
            return  # unknown id: the approve route answers 404
        if action.get("type") not in (NET_ACTION, WIFI_ACTION):
            return
        identity_present = any(getattr(g, "__name__", "") == "approval_guard" for g in gw.approval_guards)
        proof_missing = body.get("webauthn") is None and (action["type"] == WIFI_ACTION or body.get("password") is None)
        if proof_missing or not identity_present:
            gw.events.publish_event(
                "auth", "step_up.required",
                {"attempted": "approve", "action_id": action_id, "type": action["type"], "reason": "network_change_needs_passkey"},
                principal=p.as_dict(), severity="warning", action_id=action_id)
            raise ApiError(401, "unauthenticated", "a network change needs your passkey: register one, then approve with it",
                           reason="step_up_required")

    return guard


def register(app: FastAPI, gw: Gateway) -> None:
    cfg = gw.settings.section(NetSettings)
    client = HostNetClient(str(cfg.host_socket), cfg.host_timeout_s)
    probe_client = HostNetClient(str(cfg.host_socket), TIMEOUT_S)  # a report takes ten seconds or more
    allow_client = HostAllowClient(cfg.host_socket, cfg.host_timeout_s)

    def deny(p: Principal, what: str, msg: str) -> ApiError:
        gw.audit.append("authz.denied", p.as_dict(), None, {"attempted": what, "reason": "permission_denied"})
        return ApiError(403, "permission_denied", msg)

    def allow_problem(proto: str, port: int, scope: str) -> str | None:
        """Why this rule cannot be opened now, read from the box each time; None when it can."""
        view = read_firewall(client)
        if not view.available:
            return view.message or "the box's firewall cannot be read"
        if view.exposure == "no_firewall" or view.allow is None or not view.allow.supported:
            return (view.allow.reason if view.allow and view.allow.reason else None) or "this box cannot take allow rules: its firewall is not loaded or the OS is too old"
        if any(r.proto == proto and r.port == port and r.scope == scope for r in view.allow.rules):
            return f"{phrase(proto, port, scope)} is already allowed"
        return None

    def card_reason(req: AllowRequest) -> str:
        """The approval card shows the reason first, so it always says what would be opened, then the asker's words."""
        what = f"Open {phrase(req.proto, req.port, req.scope)}"
        return f"{what}: {req.reason}"[:500] if req.reason else what

    def recheck(a) -> str | None:
        prm = a.params or {}
        return allow_problem(prm.get("proto", ""), prm.get("port", 0), prm.get("scope", ""))

    def run(a, finish) -> None:
        finish(run_allow(allow_client, a.id, a.params or {}))

    gw.actions.register_type(ALLOW_ACTION, FeatureAction("actuate", run, REQUESTERS, check=recheck))
    gw.approval_guards.append(firewall_step_up(gw))

    svc = NetChangeService(gw, client, HostNetChangeClient(cfg.host_socket, cfg.change_timeout_s, cfg.host_timeout_s))
    svc.register()
    gw.approval_guards.append(network_step_up(gw))
    app.state.netchange = svc

    def owner(p: Principal, what: str) -> None:
        if not p.is_owner:
            gw.audit.append("authz.denied", p.as_dict(), None, {"attempted": what, "reason": "permission_denied"})
            raise ApiError(403, "permission_denied", "only an owner may see or change the box's network")

    wifi = WiFiService(gw, svc.host)

    def redact_wifi_body(request: Request, _errors: list):
        if request.url.path == WIFI_PATH + "/join":
            return error_response(422, "conflict", "The Wi-Fi request is invalid. Check the selected network and password.")
        return None

    app.state.validation_overrides = [*getattr(app.state, "validation_overrides", ()), redact_wifi_body]

    @app.get(WIFI_PATH, tags=["net"], operation_id="network.wifi.view", response_model=WiFiView, openapi_extra=OWNER_SECURITY,
             responses=error_responses(401, 403))
    def wifi_view(response: Response, scan: bool = False, p: Principal = Depends(gw.principal)) -> WiFiView:
        """Read nearby networks and the current Wi-Fi trial. An explicit scan refreshes NetworkManager's list."""
        owner(p, "read Wi-Fi connections")
        response.headers["Cache-Control"] = "no-store"
        return wifi.view(scan)

    @app.post(WIFI_PATH + "/join", tags=["net"], operation_id="network.wifi.join", status_code=202,
              response_model=Action, openapi_extra=OWNER_SECURITY,
              responses={200: {"model": Action, "description": "Idempotent replay"}, **error_responses(401, 403, 409, 422, 429)})
    def wifi_join(req: WiFiJoin, request: Request, p: Principal = Depends(gw.principal)):
        """Request one selected Wi-Fi connection. The requesting owner must approve with their passkey."""
        owner(p, "request Wi-Fi join")
        if not p.may_request_action(WIFI_ACTION):
            raise deny(p, "request Wi-Fi join", "This session cannot request network changes.")
        local = request.client is not None and request.client.host in ("127.0.0.1", "::1") and request.url.hostname in ("localhost", "127.0.0.1", "::1")
        if req.password is not None and request.url.scheme != "https" and not local:
            raise ApiError(403, "permission_denied", "Use an HTTPS hub connection to submit a Wi-Fi password.")
        action, created = wifi.request(p, req)
        return JSONResponse(status_code=202 if created else 200, content=action,
                            headers={"Location": f"/v1/actions/{action['id']}", "Cache-Control": "no-store"})

    @app.post(WIFI_PATH + "/keep", tags=["net"], operation_id="network.wifi.keep", response_model=WiFiChange, openapi_extra=OWNER_SECURITY,
              responses=error_responses(401, 403, 404, 409, 422, 503))
    def wifi_keep(body: NetworkConfirmBody, p: Principal = Depends(gw.principal)) -> WiFiChange:
        """Keep an approved trial after independently opening the hub from another device.

        For a home network, use the new Wi-Fi address. For an away network, use the existing mesh
        address from a mesh device because the away firewall blocks inbound LAN access.
        """
        owner(p, "keep Wi-Fi trial")
        if not p.may_request_action(WIFI_ACTION):
            raise deny(p, "keep Wi-Fi trial", "This session cannot keep network changes.")
        return wifi.keep(p, body.action_id)

    @app.get("/v1/network", tags=["net"], operation_id="network.view", response_model=NetworkView,
             responses=error_responses(401, 403))
    def network_view(p: Principal = Depends(gw.principal)) -> NetworkView:
        """This box's interfaces, addresses, gateway, DNS, Wi-Fi signal and listening ports (read only).

        `available` is false, with a reason, when the host service cannot be reached: the screen then
        says so instead of showing nothing. Firewall rules are in `/v1/network/firewall`.
        """
        owner(p, "read network")
        view = read_view(client)
        if view.available:
            view.changes = svc.changes()
        return view

    @app.post("/v1/network/check", tags=["net"], operation_id="network.check", response_model=MtrReport,
              responses=error_responses(401, 403, 422))
    def network_check(body: CheckBody | None = None, p: Principal = Depends(gw.principal)) -> MtrReport:
        """"Check my connection": ten probes from the box to `target` (default 1.1.1.1), the hops on the way and the
        loss at each. Owner only; it sends a few small packets and changes nothing. A box with no network, an unknown
        name or an image without the checker answers 200 with `ok` false and a plain `message`."""
        owner(p, "check connection")
        target = (body.target if body and body.target else DEFAULT_TARGET)
        if not valid_target(target):
            raise ApiError(422, "conflict", "the target must be an IP address or a host name, such as 1.1.1.1 or example.com", reason="invalid_target")
        rep = run_check(probe_client, target)
        gw.audit.append("network.check", p.as_dict(), None, {"target": target, "ok": rep.ok, "problem": rep.problem})
        return rep

    @app.get("/v1/network/firewall", tags=["net"], operation_id="network.firewall", response_model=FirewallView,
             responses=error_responses(401, 403))
    def network_firewall(p: Principal = Depends(gw.principal)) -> FirewallView:
        """The box's live firewall (nftables), checked and explained in plain words: what is open, and to whom
        (this box, the mesh, the apps on it, the home network, or any address). Read only.

        `exposure` answers the headline question; `open_to_anywhere` is empty on a normal box. `available`
        is false, with a reason, when the host service cannot be reached. Allow rules with automatic revert
        are a later step (P-09 part 2): `editable` is false until then.
        """
        if not p.is_owner:
            gw.audit.append("authz.denied", p.as_dict(), None, {"attempted": "read firewall", "reason": "permission_denied"})
            raise ApiError(403, "permission_denied", "only an owner may see the box's firewall")
        return read_firewall(client)

    @app.post("/v1/network/firewall/allow", tags=["net"], operation_id="network.firewall.allow", status_code=202, response_model=Action,
              responses={200: {"model": Action, "description": "Idempotent replay"}, **error_responses(401, 403, 409, 422, 429)})
    def network_firewall_allow(req: AllowRequest, p: Principal = Depends(gw.principal),
                               idem: Annotated[str | None, Header(alias="Idempotency-Key", min_length=1, max_length=200)] = None):
        """Ask to open one port to the home network (`lan`) or your mesh (`mesh`). The internet is not an option.

        It waits for the owner, who approves it with a passkey; the response is the action, whose id is the
        approval to look for. After approval the rule is *pending*: the box removes it again after
        `ttl_seconds` (see the firewall view) unless the owner confirms it. An agent may ask, never approve.

        409 when the box cannot take the rule now (host unreachable, firewall not loaded, image too old, or the
        same rule already exists); nothing is filed then."""
        if not p.can_request_actions or not (p.is_owner or p.kind in REQUESTERS):
            raise deny(p, f"request {ALLOW_ACTION}", "only an owner or an agent may ask to open a port")
        problem = allow_problem(req.proto, req.port, req.scope)
        if problem is not None:
            raise ApiError(409, "conflict", problem, reason="firewall_unavailable")
        body, created = gw.actions.request_feature(
            p, ALLOW_ACTION, AllowParams(proto=req.proto, port=req.port, scope=req.scope).model_dump(),
            idempotency_key=idem or req.idempotency_key or f"firewall-allow:{uuid.uuid4()}",
            expires_at=gw.clock() + REQUEST_TTL, reason=card_reason(req), pending_cap=True)
        return JSONResponse(status_code=202 if created else 200, content=body, headers={"Location": f"/v1/actions/{body['id']}"})

    def owner_call(p: Principal, rule_id: str, method: str, suffix: str, what: str):
        if not p.is_owner:
            raise deny(p, what, f"only an owner may {what}")
        if not RULE_ID_RE.fullmatch(rule_id):
            raise ApiError(404, "not_found", "no such allow rule")
        try:
            status, doc = allow_client.call(method, f"/v1/firewall/allow/{rule_id}{suffix}")
        except HostAllowError as exc:
            raise ApiError(409, "conflict", exc.message, reason=exc.reason) from None
        if status == 404:
            raise ApiError(404, "not_found", "there is no such allow rule (a rule that was not confirmed in time is already gone)")
        if status != 200:
            reason, msg = host_problem(status, doc)
            raise ApiError(409, "conflict", msg, reason=reason)
        return doc

    @app.post("/v1/network/firewall/allow/{rule_id}/confirm", tags=["net"], operation_id="network.firewall.allow.confirm",
              responses=error_responses(401, 403, 404, 409))
    def network_firewall_allow_confirm(rule_id: str, p: Principal = Depends(gw.principal)):
        """Keep a pending allow rule for good. Owner only and audited. A rule nobody confirmed in time is already gone: 404.

        Deliberately no step-up here: the passkey approval of the request came first, this only keeps what the owner
        already approved open (it widens nothing), and the caller must be an owner."""
        doc = owner_call(p, rule_id, "POST", "/confirm", "confirm a firewall rule")
        gw.audit.append("firewall.allow.confirmed", p.as_dict(), None, {"rule_id": rule_id, "proto": doc.get("proto"), "port": doc.get("port"), "scope": doc.get("scope")})
        return {"id": rule_id, "state": "confirmed"}

    @app.delete("/v1/network/firewall/allow/{rule_id}", tags=["net"], operation_id="network.firewall.allow.remove",
                responses=error_responses(401, 403, 404, 409))
    def network_firewall_allow_remove(rule_id: str, p: Principal = Depends(gw.principal)):
        """Take an allow rule away, pending or confirmed. Owner only and audited; removing exposure needs no approval."""
        owner_call(p, rule_id, "DELETE", "", "remove a firewall rule")
        gw.audit.append("firewall.allow.removed", p.as_dict(), None, {"rule_id": rule_id})
        return {"id": rule_id, "removed": True}

    def iface_name(iface: str) -> str:
        if not re.fullmatch(IFACE_RE, iface):
            raise ApiError(404, "not_found", "this box has no network interface with that name")
        return iface

    @app.put("/v1/network/{iface}", tags=["net"], operation_id="network.configure", status_code=202, response_model=Action,
             responses={200: {"model": Action, "description": "Idempotent replay"}, **error_responses(401, 403, 404, 409, 422, 429)})
    def network_configure(iface: str, body: NetworkConfigBody, p: Principal = Depends(gw.principal),
                          idem: Annotated[str | None, Header(alias="Idempotency-Key", min_length=1, max_length=200)] = None):
        """Ask to give a wired interface a fixed IPv4 address and DNS, or to go back to DHCP. Nothing changes yet.

        The request waits for an owner, who approves it with a passkey. After approval the box applies it
        and the owner has `rollback_seconds` (default 120) to open the box at the new address and confirm
        (`POST /v1/network/{iface}/confirm`); without that the old settings come back by themselves.

        409 `host_unavailable` while the box cannot change its network, `unknown_interface` / `not_wired` for an
        interface that is not a cable, `change_pending` while an earlier change waits for confirmation (nothing
        is filed in these cases); 422 for an address, gateway or DNS no network can use. The `Idempotency-Key` header
        (or the body's `idempotency_key`) makes a retry replay the same request."""
        owner(p, "change network")
        if not p.can_request_actions:
            raise ApiError(403, "permission_denied", "this token cannot request actions")
        body_out, created = svc.request(p, iface_name(iface), body, idem)
        return JSONResponse(status_code=202 if created else 200, content=body_out,
                            headers={"Location": f"/v1/actions/{body_out['id']}"})

    @app.post("/v1/network/{iface}/confirm", tags=["net"], operation_id="network.confirm", response_model=NetworkConfirm,
              responses=error_responses(401, 403, 404, 409, 422))
    def network_confirm(iface: str, body: NetworkConfirmBody, p: Principal = Depends(gw.principal)) -> NetworkConfirm:
        """Keep the pending change identified by the approved action ID.

        Before sending this request, use another device on the wired network to open the dashboard directly at
        the changed interface's IPv4 address, sign in, and verify that this box's Network page loads. For DHCP,
        find the address assigned to this interface in the router. The request records the owner's attestation;
        the gateway cannot infer that the check succeeded from the request's network path.

        409 `no_pending_change` if nothing waits for confirmation or `change_mismatch` if a different action is pending."""
        owner(p, "confirm network change")
        return svc.confirm(p, iface_name(iface), body.action_id)


def firewall_step_up(gw: Gateway):
    """Approval guard: opening a port is approved only with the owner's passkey (D-027/D-028), whatever
    `require_passkey_approval` says. The identity guard (registered earlier, so it runs first) verifies the
    assertion: signed over this action, by an active owner. Same rule as a service restart (routers/services.py)."""

    def guard(p: Principal, action_id: str, body: dict, request: Request) -> None:
        if not p.is_owner:
            return  # actions.approve refuses and audits non-owners itself
        try:
            action = gw.actions.get(action_id)
        except ApiError:
            return  # unknown id: the approve route answers 404
        if action.get("type") != ALLOW_ACTION:
            return
        identity_present = any(getattr(g, "__name__", "") == "approval_guard" for g in gw.approval_guards)
        proof_missing = body.get("webauthn") is None and (action["type"] == WIFI_ACTION or body.get("password") is None)
        if proof_missing or not identity_present:
            gw.events.publish_event(
                "auth", "step_up.required",
                {"attempted": "approve", "action_id": action_id, "type": ALLOW_ACTION, "reason": "firewall_allow_needs_passkey"},
                principal=p.as_dict(), severity="warning", action_id=action_id)
            raise ApiError(401, "unauthenticated", "opening a port needs your passkey: register one, then approve with it",
                           reason="step_up_required")

    return guard
