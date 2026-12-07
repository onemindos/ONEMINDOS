# SPDX-License-Identifier: Apache-2.0
"""TAK native (D-032): the TAK Server link. `/v1/tak/bridge`, `/v1/tak/bridge/certificate`, `/v1/tak/bridge/enroll`,
`/v1/tak/markers`. The link itself is core/onemind_core/tak/bridge.py.

Owner only, except the marker list (map data, like the box position). Turning the link on and asking a TAK Server to
sign a certificate are requests in the approval queue: nothing connects anywhere before the owner approves. Switching
the link off is immediate. A certificate from the box CA or an uploaded .p12 is made on the box and connects nowhere.
"""

from __future__ import annotations

import base64
import binascii
import os
import uuid
from datetime import timedelta
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Header
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from ..apimodels import Action
from ..auth import Principal
from ..ca import BoxCA
from ..context import Gateway
from ..errors import ApiError, error_responses
from ..identity.scopes import register_route_scope
from ..jsonbody import JsonBody
from ..netconf import NetSettings
from ..tak import enroll
from ..tak.bridge import CONNECT, ENROLL, TakBridge, state_dir
from .position import ADDR_ENV, DEFAULT_ADDR

ORDER = 344  # right after the box position (343): the TAK link sends it
REQUEST_TTL = timedelta(hours=24)
ENROLL_TTL = timedelta(hours=1)   # the TAK password is held in memory at most this long
READ = {"security": [{"bearer": ["system:admin"]}]}
ASK = {"security": [{"bearer": ["actions:request"]}]}
IdemHeader = Annotated[str | None, Header(alias="Idempotency-Key", min_length=1, max_length=200)]

register_route_scope("GET,HEAD", r"/v1/tak/bridge", ("system:admin",))
register_route_scope("PUT,DELETE", r"/v1/tak/bridge", ("actions:request",))
register_route_scope("POST", r"/v1/tak/bridge/(certificate|enroll)", ("actions:request",))
# TAK markers are map data like the box's own position: the same scope reads them (no child or teen).
register_route_scope("GET,HEAD", r"/v1/tak/markers", ("nodes:read",))


class CaInfo(BaseModel):
    subject: str
    sha256: str
    not_after: str


class TakServer(BaseModel):
    host: str
    port: int
    verify_hostname: bool
    ca: list[CaInfo]


class ClientCertInfo(BaseModel):
    source: str = Field(description="box_ca | p12 | enroll")
    subject: str
    issuer: str
    sha256: str
    not_after: str


class TakCounters(BaseModel):
    sent: int
    received: int
    refused: int = Field(description="inbound events refused: malformed, oversized, stale, 0,0 or an echo of OneMind")
    tasking_ignored: int = Field(description="TAK tasking (t-*) received and never acted on")
    other_ignored: int = Field(description="chat and control messages, not shown on the map")
    oversize: int


class TakBridgeView(BaseModel):
    enabled: bool = Field(description="the owner approved the link and has not switched it off")
    state: str = Field(description="off | connecting | connected | retrying")
    connected_since: str | None
    last_error: str | None
    last_sent_at: str | None
    last_received_at: str | None
    counters: TakCounters
    markers: int = Field(description="TAK markers on the map now (not yet stale)")
    server: TakServer | None
    share: list[str] = Field(description="the assets sent, as <asset_class>.<asset_id>")
    share_box: bool
    callsign: str | None
    interval_s: int | None
    client_cert: ClientCertInfo | None
    updated_by: dict | None
    updated_at: str | None


class TakMarker(BaseModel):
    uid: str
    asset: str = Field(description="the asset key it rides on /v1/events: tak.<id>")
    type: str = Field(description="the CoT type, e.g. a-f-G-U-C")
    how: str
    callsign: str
    lat: float
    lon: float
    time: str
    stale: str
    hae: float | None
    accuracy_m: float | None
    course: float | None
    speed: float | None
    remarks: str | None
    group: str | None


class TakMarkers(BaseModel):
    markers: list[TakMarker]


class ConnectRequest(JsonBody):
    model_config = ConfigDict(extra="forbid")
    host: str = Field(min_length=1, max_length=253, description="The TAK Server's host name or IP address.")
    port: int = Field(default=8089, ge=1, le=65535, description="Its TLS streaming port (TAK Server default 8089).")
    server_ca_pem: str = Field(min_length=1, max_length=65536,
                               description="The TAK Server's CA certificate(s), PEM, from its truststore.")
    verify_hostname: bool = Field(default=True, description="Check the server certificate names the host.")
    share: list[str] = Field(default_factory=list, max_length=200,
                             description="Assets to send, as <asset_class>.<asset_id>. People are refused.")
    share_box: bool = Field(default=False, description="Send this box's own position (from its GNSS receiver).")
    callsign: str | None = Field(default=None, max_length=40, description="The box's name on TAK maps.")
    interval_s: int = Field(default=10, ge=5, le=300, description="Seconds between position updates.")
    reason: str | None = Field(default=None, max_length=500)
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=200)


class CertRequest(JsonBody):
    model_config = ConfigDict(extra="forbid")
    source: Literal["box_ca", "p12"]
    p12_base64: str | None = Field(default=None, max_length=90000, description="source p12: the .p12 file, base64.")
    password: str | None = Field(default=None, max_length=200, description="source p12: the .p12 password.")


class EnrollRequest(JsonBody):
    model_config = ConfigDict(extra="forbid")
    host: str = Field(min_length=1, max_length=253)
    port: int = Field(default=8446, ge=1, le=65535, description="The enrollment port (TAK Server default 8446).")
    username: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.@-]{0,63}$")
    password: str = Field(min_length=1, max_length=200, description="Sent to the TAK Server once; never stored.")
    server_ca_pem: str = Field(min_length=1, max_length=65536)
    verify_hostname: bool = True
    reason: str | None = Field(default=None, max_length=500)
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=200)


def register(app: FastAPI, gw: Gateway) -> None:
    net = gw.settings.section(NetSettings)
    tls_dir = net.tls_dir or gw.settings.audit_path.parent / "tls"
    box = net.tls_box(tls_dir)
    box_ca = BoxCA(tls_dir, box, clock=gw.clock, lan_addrs=net.lan_addrs)
    svc = TakBridge(gw, enroll.CertStore(state_dir(gw.settings)), box, box_ca,
                    gpsd_addr=os.environ.get(ADDR_ENV, DEFAULT_ADDR))
    svc.register()
    app.state.tak = svc

    @gw.on_startup
    async def _start_saved_link() -> None:
        svc.start_saved()

    @gw.on_shutdown
    async def _stop_link() -> None:
        svc.shutdown()

    def owner(p: Principal, what: str) -> None:
        if not p.is_owner:
            gw.audit.append("authz.denied", p.as_dict(), None, {"attempted": what, "reason": "permission_denied"})
            raise ApiError(403, "permission_denied", "only an owner may do this")

    def file(p: Principal, action_type: str, params: dict, idem: str | None, reason: str | None, ttl: timedelta):
        body, created = gw.actions.request_feature(
            p, action_type, params, idempotency_key=idem or f"tak:{uuid.uuid4()}",
            expires_at=gw.clock() + ttl, reason=reason, pending_cap=True)
        return JSONResponse(status_code=202 if created else 200, content=body, headers={"Location": f"/v1/actions/{body['id']}"})

    @app.get("/v1/tak/bridge", tags=["tak"], operation_id="tak.bridge.get", response_model=TakBridgeView,
             responses=error_responses(401, 403), openapi_extra=READ)
    def tak_bridge_get(p: Principal = Depends(gw.principal)):
        """The TAK Server link: on or off, connected or not, what it sends, its certificate and counters (owner only)."""
        owner(p, "read the TAK link")
        return svc.view()

    @app.put("/v1/tak/bridge", tags=["tak"], operation_id="tak.bridge.connect", status_code=202, response_model=Action,
             responses={200: {"model": Action, "description": "Idempotent replay"}, **error_responses(401, 403, 409, 422, 429)},
             openapi_extra=ASK)
    def tak_bridge_connect(req: ConnectRequest, p: Principal = Depends(gw.principal), idem: IdemHeader = None):
        """Ask to switch the TAK Server link on with these settings. It waits for the owner's approval; nothing
        connects before. 409 without a client certificate; 422 for a bad CA, host or share list (people and TAK's own
        markers are refused). Asking again with new settings replaces the link once approved."""
        owner(p, "request the TAK link")
        params = svc.connect_params(req.model_dump())
        return file(p, CONNECT, params, idem or req.idempotency_key, req.reason, REQUEST_TTL)

    @app.delete("/v1/tak/bridge", tags=["tak"], operation_id="tak.bridge.disconnect", response_model=TakBridgeView,
                responses=error_responses(401, 403), openapi_extra=ASK)
    def tak_bridge_disconnect(p: Principal = Depends(gw.principal)):
        """Switch the TAK link off now (owner only). It only takes sharing away, so it needs no approval; it stays
        off after a restart until the owner approves switching it on again."""
        owner(p, "switch the TAK link off")
        return svc.switch_off(p.as_dict())

    @app.post("/v1/tak/bridge/certificate", tags=["tak"], operation_id="tak.bridge.certificate",
              response_model=ClientCertInfo, responses=error_responses(401, 403, 422), openapi_extra=ASK)
    def tak_bridge_certificate(req: CertRequest, p: Principal = Depends(gw.principal)):
        """Give the TAK link its client certificate, made on the box: from the box CA (the TAK Server's admin then
        trusts the box CA), or from a .p12 a TAK Server admin made. Connects nowhere. Replaces the one before."""
        owner(p, "set the TAK link certificate")
        try:
            if req.source == "box_ca":
                return svc.cert_from_box_ca(p.as_dict())
            if not req.p12_base64:
                raise ApiError(422, "conflict", "source p12 needs p12_base64", reason="bad_p12")
            try:
                data = base64.b64decode(req.p12_base64, validate=True)
            except (binascii.Error, ValueError):
                raise ApiError(422, "conflict", "p12_base64 is not base64", reason="bad_p12") from None
            return svc.cert_from_p12(data, req.password, p.as_dict())
        except enroll.CertError as e:
            raise ApiError(422, "conflict", str(e), reason=e.reason) from None
        except ValueError as e:
            raise ApiError(422, "conflict", f"the box CA could not issue the certificate: {e}",
                           reason="box_ca_refused") from None

    @app.post("/v1/tak/bridge/enroll", tags=["tak"], operation_id="tak.bridge.enroll", status_code=202,
              response_model=Action,
              responses={200: {"model": Action, "description": "Idempotent replay"}, **error_responses(401, 403, 422, 429)},
              openapi_extra=ASK)
    def tak_bridge_enroll(req: EnrollRequest, p: Principal = Depends(gw.principal), idem: IdemHeader = None):
        """Ask the TAK Server's enrollment API (port 8446) to sign a certificate for this box. It waits for the owner's
        approval; the password stays in memory only (at most an hour) and is sent once, after approval."""
        owner(p, "request TAK enrollment")
        params = svc.enroll_params(req.model_dump(), req.password)
        try:
            resp = file(p, ENROLL, params, idem or req.idempotency_key, req.reason, ENROLL_TTL)
        except BaseException:
            svc.drop_hold(params["hold"])  # nothing was filed: the password goes now
            raise
        if resp.status_code != 202:
            svc.drop_hold(params["hold"])  # a replay of an earlier request: that one holds its own password
        return resp

    @app.get("/v1/tak/markers", tags=["tak"], operation_id="tak.markers.list", response_model=TakMarkers,
             responses=error_responses(401, 403), openapi_extra={"security": [{"bearer": ["nodes:read"]}]})
    def tak_markers(_: Principal = Depends(gw.principal)):
        """What TAK devices reported over the link and is not stale yet, newest first. Display data from outside the
        box: it never makes OneMind act. The same markers ride /v1/events as `tak` assets for the map."""
        return {"markers": svc.markers()}
