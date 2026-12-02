# SPDX-License-Identifier: Apache-2.0
"""The phone as a light node (G8): phone-side report and answers, owner-side list and sensor requests.

Phone side (a signed-in app session only): PUT /v1/me/phone-node, GET and POST /v1/me/phone-node/requests.
Box side: GET /v1/phone-nodes (owner), POST /v1/phone-nodes/{id}/sensor-requests (owner or agent; the
person still has to allow it on the phone). Logic and limits are in phone_nodes.py."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, FastAPI, Header, Path, Request

from ..auth import Principal
from ..context import Gateway
from ..devices.service import device_id
from ..errors import ApiError, error_responses
from ..identity import ctx_of
from ..identity.scopes import register_route_scope
from ..phone_nodes import PhoneNode, PhoneNodes, PhoneReport, SensorAnswer, SensorAsk, SensorRequest

ORDER = 264
PHONE = r"/v1/me/phone-node"
register_route_scope("PUT", PHONE, None)
register_route_scope("GET,HEAD", PHONE + "/requests", None)
register_route_scope("POST", PHONE + r"/requests/[^/]+", None)
register_route_scope("GET,HEAD", r"/v1/phone-nodes", None)
register_route_scope("POST", r"/v1/phone-nodes/[^/]+/sensor-requests", None)
SECURITY = {"security": [{"bearer": ["*"]}]}
Key = Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=128)]
PhoneId = Annotated[str, Path(pattern=r"^mdv_[a-f0-9]{24}$")]


def register(app: FastAPI, gw: Gateway) -> None:
    store = PhoneNodes(gw.clock)
    app.state.phone_nodes = store
    principal = Depends(gw.principal)

    def phone_session(request: Request, p: Principal):
        """The app session of the phone itself: its install id names the node."""
        ctx = ctx_of(request)
        s = ctx.session if ctx else None
        if not (s and ctx.user and p.is_owner and s.transport == "bearer" and s.install_id):
            raise app.state.identity.deny(p, "report as a phone", reason="session_required", tell=True)
        return s.user_id, device_id(s.user_id, f"install:{s.install_id}")

    def owner(request: Request, p: Principal) -> str:
        ctx = ctx_of(request)
        if not (ctx and ctx.session and ctx.user and p.is_owner):
            raise app.state.identity.deny(p, "see your phones", reason="session_required", tell=True)
        return ctx.session.user_id

    @app.put("/v1/me/phone-node", operation_id="me.phone_node.report", tags=["nodes"], openapi_extra=SECURITY, response_model=PhoneNode,
             responses=error_responses(401, 403, 409, 422))
    def report(body: PhoneReport, request: Request, key: Key, p: Principal = principal):
        """This phone reports itself: battery, storage, network and (only if shared) position."""
        user, pid = phone_session(request, p)
        if not store.report(user, pid, body):
            raise ApiError(409, "conflict", "the box already tracks the most phones it will")
        return store.get(user, pid)

    @app.get("/v1/me/phone-node/requests", operation_id="me.phone_node.requests", tags=["nodes"], openapi_extra=SECURITY,
             response_model=list[SensorRequest], responses=error_responses(401, 403))
    def my_requests(request: Request, p: Principal = principal):
        """Sensor requests waiting for this phone's person."""
        user, pid = phone_session(request, p)
        return store.requests(user, pid, pending_only=True)

    @app.post("/v1/me/phone-node/requests/{request_id}", operation_id="me.phone_node.answer", tags=["nodes"], openapi_extra=SECURITY,
              response_model=SensorRequest, responses=error_responses(401, 403, 404, 409, 422))
    def answer(request_id: Annotated[str, Path(pattern=r"^psr_[a-f0-9]{20}$")], body: SensorAnswer,
               request: Request, key: Key, p: Principal = principal):
        """Allow or deny one waiting request, on the phone. Allow lends that sensor for five minutes."""
        user, pid = phone_session(request, p)
        res = store.answer(user, pid, request_id, body.allow)
        if res == "unknown":
            raise ApiError(404, "not_found", "no such request")
        if isinstance(res, str):
            raise ApiError(409, "conflict", "this request is no longer waiting")
        return res

    @app.get("/v1/phone-nodes", operation_id="phone_nodes.list", tags=["nodes"], openapi_extra=SECURITY, response_model=list[PhoneNode],
             responses=error_responses(401, 403))
    def list_phones(request: Request, p: Principal = principal):
        """Your phones as light nodes, with the sensors each lends right now."""
        return store.list(owner(request, p))

    @app.post("/v1/phone-nodes/{phone_id}/sensor-requests", operation_id="phone_nodes.request_sensor", tags=["nodes"], openapi_extra=SECURITY,
              response_model=SensorRequest, responses=error_responses(401, 403, 404, 409, 422))
    def ask(phone_id: PhoneId, body: SensorAsk, request: Request, key: Key, p: Principal = principal):
        """Ask to use one sensor the phone lends. Nothing is used until its person allows it on the phone."""
        if p.is_owner:
            user = owner(request, p)
        elif p.kind == "agent" and p.can_request_actions:
            user = store.owner_of(phone_id)  # the phone id is unguessable and the person still decides on the phone
        else:
            raise app.state.identity.deny(p, "ask a phone for a sensor", reason="not_allowed", tell=True)
        if user is None:
            raise ApiError(404, "not_found", "no such phone")
        res = store.ask(user, phone_id, body, p.id)
        if res == "unknown":
            raise ApiError(404, "not_found", "no such phone")
        if res == "not_lent":
            raise ApiError(409, "conflict", "this phone is not lending that sensor")
        if isinstance(res, str):
            raise ApiError(409, "conflict", "this phone has too many requests waiting")
        return res
