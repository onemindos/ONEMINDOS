# SPDX-License-Identifier: Apache-2.0
"""Networking in the gateway (CORE-NET-12): fabric joins (§12.11), the mesh view, the box CA
(§12.7), forward-auth, and the app proxy for <app>.<box>.local (NETWORKING.md §9).

One registry line in app.py. What it registers:
- the `node.join` action handler (fabric.py) and its background loop;
- the app reverse proxy as an ASGI middleware (proxy.py: sign-in first, then the app's access);
- the mDNS publisher for onemind.local and the app names, when ONEMIND_NET_MDNS=1 (lan.py);
- routes under /v1/fabric, /v1/mesh, /v1/tls and /v1/auth;
- the owner's mesh state (CORE-NET-8): PUT /v1/mesh/settings. Turning the mesh off applies at once;
  any change that adds reach (on, a provider, a control URL) files the action `mesh.settings.set`,
  which an owner approves like its siblings mesh.reach.set and mesh.device.add (endpoint audit
  2026-12-06). On approval it is stored (mesh.py, table mesh_state), audited and applied: the
  coordinator client, the box CA and the join bundle follow it. With no provider chosen the mesh
  answers 'not set up' with the next step;
- people's phones and laptops (mesh_devices.py): the `mesh.device.add` action and /v1/mesh/devices*.
"""

from __future__ import annotations

import asyncio
import contextlib
import ipaddress
import logging
import plistlib
import socket
import threading
import uuid
from dataclasses import replace
from datetime import timedelta
from typing import Literal
from urllib.parse import quote, urlsplit

from fastapi import Body, Depends, FastAPI, Header, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator

from ..actions import FeatureAction
from ..agent_callout import CalloutService
from ..appsession import (
    COOKIE, COOKIE_WITHOUT_TLS, AppSessions, SealedSession, load_key as load_app_session_key,
)
from ..screenapps import APP_HOST, ScreenAppHandoffs, dashboard_request
from ..screenpeer import from_box_screen
from ..auth import Principal
from ..ca import MESH_NETS, BoxCA, box_name_from_hostname
from ..context import Gateway
from ..errors import ApiError, error_responses
from ..executors import ExecResult
from ..backups.jobs import load_or_create_job_key, public_pem
from ..backups.settings import BackupsSettings
from ..fabric import FabricDeps, FabricService, JoinRequestBody, JoinTicketIssued, K3sBootstrapTokens, TicketRequest
from ..identity import IdentitySettings, ctx_of, named_cookie
from ..identity.scopes import register_route_scope
from ..jsonbody import JsonBody
from ..lan import AvahiPublisher, desired_names
from ..apimodels import Action
from ..mesh import (
    NEXT_PICK, OWNER_DEVICE_OP, TAG_HUB, HeadscaleClient, HeadscaleError, MeshPerson, MeshRefused, MeshService,
    MeshState, MeshStateRepository, mesh_person_id, setup_view, tls_transport,
)
from ..mesh_devices import (
    ACTION as MESH_DEVICE_ADD, MeshDeviceAddBody, MeshDeviceAddParams, MeshDeviceKey, MeshDeviceList, MeshDevices,
    MeshKeyCollect,
)
from ..netconf import FabricSettings, MeshSettings, NetSettings
from ..phonepair import PhoneDisplay
from ..reach import ReachBody, ReachParams, ReachService
from ..netpath import PathClassifier, parse_networks
from ..proxy import (
    AppProxy, AppProxyMiddleware, Decision, KubectlServiceResolver, gateway_session_resolver, sharing_check, sign_in_watch,
)


def trust_profile(box: str, ca_der: bytes) -> bytes:
    """An unsigned Apple configuration profile holding only the box CA as a root certificate.

    Apple shows it as "Not Verified", which is honest: the box signs nothing for Apple. The ids
    derive from the CA bytes, so installing a profile for the same CA twice replaces, not stacks.
    The profile cannot set anything but trust; the person still enables full trust in Settings on
    iOS (the instructions on the sign-in page say so)."""
    seed = uuid.uuid5(uuid.NAMESPACE_URL, "onemind-ca:" + ca_der.hex())
    cert_uuid = str(uuid.uuid5(seed, "cert")).upper()
    doc = {
        "PayloadType": "Configuration", "PayloadVersion": 1, "PayloadScope": "System",
        "PayloadIdentifier": f"com.onemindos.ca.{box}", "PayloadUUID": str(seed).upper(),
        "PayloadDisplayName": f"OneMind box {box}: trust this box",
        "PayloadDescription": "Lets this device trust the OneMind box at its own address, so passkeys and the dashboard work with no certificate warning.",
        "PayloadContent": [{
            "PayloadType": "com.apple.security.root", "PayloadVersion": 1,
            "PayloadIdentifier": f"com.onemindos.ca.{box}.cert", "PayloadUUID": cert_uuid,
            "PayloadDisplayName": f"OneMind box {box} CA", "PayloadContent": ca_der,
        }],
    }
    return plistlib.dumps(doc, fmt=plistlib.FMT_XML)

log = logging.getLogger("onemind.net")

TICK_S = 5.0
LAN_SYNC_S = 10.0


def _source(request: Request) -> str:
    return request.client.host if request.client else "unknown"


class PhoneClaim(JsonBody):
    model_config = ConfigDict(extra="forbid")
    join_code: str = Field(min_length=12, max_length=20)


def _is_loopback(request: Request) -> bool:
    try:
        return ipaddress.ip_address(_source(request)).is_loopback
    except ValueError:
        return False


def web_apps(gw: Gateway) -> list[str]:
    """Installed apps with a web port: the ones that get names and links."""
    states = gw.repo.list_app_states()
    out = []
    for app_id, entry in gw.catalog.load().items():
        st = states.get(app_id)
        web = (entry.manifest.get("spec") or {}).get("web")
        if st and st.status == "installed" and isinstance(web, dict) and isinstance(web.get("port"), int):
            out.append(app_id)
    return sorted(out)


def relay_view(cfg: MeshSettings, show_addr: bool = False) -> dict:
    """What the box says about the owner's relay: plainly, never an error (NETWORKING §4.3).

    The mesh works on the home network with or without a relay, and with no internet at all; the
    relay only adds reach from outside. The address is an internet-facing machine, so like every
    address it is left out unless the owner asks (?addresses=1, contract §2)."""
    if cfg.relay_addr:
        return {"state": "configured", **({"addr": cfg.relay_addr} if show_addr else {}),
                "detail": "Your relay's address is saved, but reaching this box from outside does not work yet: "
                          "the relay cannot reach a box behind a home router until the box dials out to it "
                          "(a later step). At home and off grid everything works as before."}
    return {"state": "none",
            "detail": "No relay is set up. Everything works on your home network, with or without internet. "
                      "To reach this box from outside, turn one of your own machines into a relay."}


# Route order in the app and in /openapi.json (routers/__init__.py).
ORDER = 270

# Changing the mesh is the owner's (fabric:admin is in no other role's defaults); the handler checks too.
register_route_scope("PUT", r"/v1/mesh/settings", ("fabric:admin",))
register_route_scope("POST", r"/v1/fabric/phone-pairings/display", ("fabric:admin",))
# People's devices (§5.5): an adult adds and removes their own, an owner anyone's; the handlers decide whose.
register_route_scope("GET,HEAD", r"/v1/mesh/devices", ("fabric:read",))
register_route_scope("POST", r"/v1/mesh/devices", ("actions:request",))
register_route_scope("DELETE", r"/v1/mesh/devices/[^/]+", ("actions:request",))
register_route_scope("POST", r"/v1/mesh/devices/key", ("actions:request",))
register_route_scope("DELETE", r"/v1/mesh/devices/key/[^/]+", ("actions:request",))
# Reach from anywhere (reach.py): anyone signed in reads where the apps may dial; only an owner changes or tests it.
register_route_scope("GET,HEAD", r"/v1/mesh/reach", ("fabric:read",))
register_route_scope("POST", r"/v1/mesh/reach", ("fabric:admin",))
register_route_scope("POST", r"/v1/mesh/reach/test", ("fabric:admin",))
DEVICE_REQUEST_TTL = timedelta(hours=24)
register_route_scope("POST", r"/v1/mesh/device-keys", ("fabric:admin",))
HUB_MESH_NAME = "hub.onemind.internal"


class MeshDeviceKeyBody(JsonBody):
    """G10: the signed-in owner asks for a mesh key for the device sending this (the OneMind app is the
    Headscale client). Both flags are part of the contract and must be true: the owner approved on this
    device's screen, and the app confirms with a biometric-unlocked passkey. The gateway does not take the
    flags as proof: the body-bound step-up (operation mesh.device_keys.create, row admin.high_risk, sent
    as OneMind-Step-Up) is the proof, and its grant is single-use."""

    model_config = ConfigDict(extra="forbid")
    label: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9][A-Za-z0-9 ._'()-]*$",
                       description="This device's name as the owner sees it")
    platform: Literal["android", "ios", "macos", "windows", "linux"]
    owner_approval: Literal[True]
    biometric_step_up: Literal[True]


class MeshOwnerDeviceKey(BaseModel):
    """The mesh join payload, handed out once (Cache-Control: no-store). `ca_sha256` is the box CA the
    join QR (onemind-join:v2 `ca=`) pinned; the app refuses a payload whose CA differs."""

    v: Literal[1]
    provider: Literal["headscale"]
    control_url: str
    ca_sha256: str
    auth_key: str
    key_id: str
    expires_at: str
    single_use: Literal[True]
    user: str
    hub_name: str
    names: list[str]
    routes: list[str]


class MeshSettingsBody(JsonBody):
    """The owner's mesh choice. Fields left out keep their value; provider "none" clears the choice."""

    model_config = ConfigDict(extra="forbid")
    enabled: bool | None = None
    provider: Literal["headscale", "none"] | None = None
    control_url: str | None = Field(default=None, max_length=255,
                                    description="The https URL machines and phones reach the coordinator at")

    @field_validator("control_url")
    @classmethod
    def _https(cls, v: str | None) -> str | None:
        if v is not None:
            u = urlsplit(v)
            if u.scheme != "https" or not u.hostname:
                raise ValueError("control_url must be an https URL")
        return v


MESH_SETTINGS_SET = "mesh.settings.set"


class MeshSettingsParams(BaseModel):
    """What the owner approves: exactly the fields the request changes."""

    model_config = ConfigDict(extra="forbid")
    enabled: bool | None = None
    provider: Literal["headscale", "none"] | None = None
    control_url: str | None = Field(default=None, max_length=255)

    @field_validator("control_url")
    @classmethod
    def _https(cls, v: str | None) -> str | None:
        return MeshSettingsBody._https(v)


def mesh_settings_plan(params: dict) -> dict:
    steps = []
    if params.get("enabled") is True:
        steps.append("Turn the mesh on: the box starts minting keys for machines and devices that join.")
    elif params.get("enabled") is False:
        steps.append("Turn the mesh off.")
    if "provider" in params:
        steps.append("Clear the mesh provider." if params["provider"] == "none" else f"Use {params['provider']} as the mesh provider.")
    if "control_url" in params:
        steps.append(f"Machines and phones reach the mesh coordinator at {params['control_url']}.")
    return {"summary": "Change this box's mesh: " + " ".join(steps), "steps": steps}


def register(app: FastAPI, gw: Gateway) -> None:
    settings = gw.settings
    net = settings.section(NetSettings)
    env_mesh = settings.section(MeshSettings)  # what the installer wrote; the owner's stored state wins
    fab_cfg = settings.section(FabricSettings)
    tls_dir = net.tls_dir or settings.audit_path.parent / "tls"
    box = net.tls_box(tls_dir)  # the CA's name: a rename does not move TLS names (P-05)
    box_ca = BoxCA(tls_dir, box, clock=gw.clock, lan_addrs=net.lan_addrs)  # a CA made here permits only this LAN
    if net.tls:  # H-05: agent app pods verify the gateway's HTTPS with this CA (ONEMIND_GATEWAY_CA)
        gw.actions.gateway_ca = lambda: box_ca.ca_pem().decode()
    state_repo = MeshStateRepository(gw.db)
    state_lock = threading.Lock()
    # The provider's pieces are on this box: Headscale's 0600 key file and the hub's mesh address.
    installed = env_mesh.headscale_key_file is not None and env_mesh.hub_ip is not None

    def mesh_state() -> MeshState:
        return state_repo.get() or MeshState(enabled=env_mesh.enabled,
                                             provider="headscale" if env_mesh.enabled or installed else None,
                                             control_url=env_mesh.control_url)

    def build(state: MeshState) -> tuple[MeshSettings, MeshService | None]:
        """The settings and the coordinator client for `state`. Raises before anything changes."""
        on = state.enabled and state.provider == "headscale" and installed
        cfg = replace(env_mesh, enabled=on, control_url=state.control_url)
        if not on:
            return cfg, None
        assert cfg.headscale_key_file is not None  # installed
        box_ca.ensure()  # the box CA starts with the mesh: Headscale's TLS and every node pin it
        extra = {}
        if cfg.headscale_url.startswith("https:"):  # Headscale's own TLS, verified with the box CA
            extra["transport"] = tls_transport(box_ca.dir / "ca.crt", urlsplit(cfg.control_url).hostname or "")
        return cfg, MeshService(HeadscaleClient.from_key_file(cfg.headscale_url, cfg.headscale_key_file, **extra),
                                gw.audit, gw.clock)

    mesh_cfg, mesh = build(mesh_state())
    app.state.mesh = mesh  # read by GET /v1/status (FD-01)
    def job_pubkey() -> str:
        cfg = settings.section(BackupsSettings)
        key_file = cfg.job_key_file or (settings.audit_path.parent / "custodian" / "job.key")
        return public_pem(load_or_create_job_key(key_file)).decode("ascii")

    fabric = FabricService(FabricDeps(
        actions=gw.actions, audit=gw.audit, events=gw.events, registry=gw.registry, db=gw.db, clock=gw.clock,
        box_ca=box_ca, net=net, mesh_settings=mesh_cfg, fabric=fab_cfg, mesh=mesh,
        k3s=K3sBootstrapTokens(settings.kubectl, fab_cfg.k3s_ca_hash) if fab_cfg.k3s else None,
        hub_node_id=settings.node_id, job_pubkey=job_pubkey,
    ))
    app.state.fabric = fabric
    gw.actions.register_handler("node.join", fabric)
    if fab_cfg.nats_auth_callout and fab_cfg.nats_accounts_file is not None:  # MH-5, default off
        lobby = getattr(app.state, "agent_lobby", None)  # MH-6 (routers/agents.py)
        if lobby is not None:
            lobby.enabled = True
        callout = CalloutService(settings.nats_url, fab_cfg.nats_accounts_file.parent, fabric.broker_agents, lobby)
        gw.on_startup(callout.start)
        gw.on_shutdown(callout.stop)
    phone_display = PhoneDisplay(fabric, fab_cfg.screen_pairing_file) if fab_cfg.screen_pairing_file else None
    app.state.phone_display = phone_display

    def apply(cfg: MeshSettings, svc: MeshService | None) -> None:
        """Swap the running mesh: the view, GET /v1/status and fabric joins read these on every request."""
        nonlocal mesh_cfg, mesh
        old = mesh
        mesh_cfg, mesh = cfg, svc
        app.state.mesh = svc
        fabric.d.mesh_settings, fabric.d.mesh = cfg, svc
        if old is not None and svc is None:
            # Off: joins handed a key can no longer be bind-checked (§5.1), so they fail now, cleaned up
            # with the old client. Members that already joined stay (setup_view says so).
            stopped = fabric.mesh_switched_off(old)
            if stopped:
                log.info("mesh turned off: %d join(s) awaiting the mesh check were stopped", stopped)

    def people() -> dict[str, str]:
        """person id -> role: the tokens file (v0 static principals), then every people source (identity)."""
        out: dict[str, str] = {}
        for pr in gw.tokens.principals():
            if pr.kind == "person":
                out.setdefault(pr.id, pr.role)
        for source in gw.people_sources:
            for pid, role in source().items():
                out.setdefault(pid, role)
        return out

    # G10: the owners' own app devices (POST /v1/mesh/device-keys) join the policy with the household's (#1498).
    devices = MeshDevices(gw, lambda: mesh, lambda: mesh_cfg.control_url, people, owner_devices=lambda: mesh_people())
    app.state.mesh_devices = devices
    reach = ReachService(gw, lan_ip=net.lan_addr, control_url=lambda: mesh_cfg.control_url,
                         mesh_on=lambda: mesh is not None, ca_file=lambda: box_ca.dir / "ca.crt")
    app.state.reach = reach

    def mesh_settings_json() -> dict:
        state = mesh_state()
        return {"settings": state.to_json(), "setup": setup_view(state, installed)}

    # ---- the app proxy: <app>.<box>.local, <app>.onemind.local, <app>.apps.onemind.internal ----------
    def exposure_of(app_id: str) -> str:
        """The app's tier (§12.22, default private), read when a request arrives on a mesh name."""
        return app.state.appstore.repo.get_exposure(app_id)[0]

    # The app-host cookie's own credential (appsession.py): sealed by this box, app hosts only, short-lived.
    app_cookie = COOKIE if settings.section(IdentitySettings).cookie_secure else COOKIE_WITHOUT_TLS
    app_sessions = AppSessions(load_app_session_key(settings.audit_path.parent / "app-session.key"), gw.clock, app_cookie)
    app.state.app_sessions = app_sessions
    open_session = app.state.identity.app_session  # a browser sign-in, asked again at every use
    classify = PathClassifier(parse_networks(net.trusted_proxies))  # the tier is enforced by network path too (#285)
    proxy = AppProxy(
        gw.catalog, lambda i: (st := gw.repo.get_app_state(i)) and st.status,
        gateway_session_resolver(gw.tokens, gw.authenticators, app_cookie, app_sessions, open_session),
        KubectlServiceResolver(settings.kubectl),
        box_domains=net.box_domains(), audit=gw.audit.append, path_routes=net.path_routes,
        exposure=exposure_of, shared=sharing_check(gw.authenticators, gw.app_filters, app_cookie, app_sessions, open_session),
        watch=sign_in_watch(gw.app_filters, app_sessions, open_session, app_cookie),
        classify=classify, path_aware_sessions=True,
        browsers=getattr(app.state, "browsers", None),  # routers/browsers.py (#692)
    )
    app.state.app_proxy = proxy
    screen_handoffs = ScreenAppHandoffs(gw.clock)
    app.add_middleware(AppProxyMiddleware, proxy=proxy, screen_handoffs=screen_handoffs, app_sessions=app_sessions)

    # ---- background work ----------------------------------------------------------------------------
    tasks: list[asyncio.Task] = []
    publisher: AvahiPublisher | None = None

    async def fabric_loop() -> None:
        while True:
            try:
                await asyncio.to_thread(fabric.tick)
                if phone_display is not None:
                    await asyncio.to_thread(phone_display.tick)
            except Exception:
                log.exception("fabric tick failed")
            await asyncio.sleep(TICK_S)

    async def lan_loop() -> None:
        assert publisher is not None
        hostname = box_name_from_hostname(socket.gethostname())
        while True:
            try:
                names = desired_names(box, web_apps(gw), hostname_label=hostname)
                await asyncio.to_thread(publisher.sync, names)
            except Exception:
                log.exception("mDNS sync failed")
            await asyncio.sleep(LAN_SYNC_S)

    def conflict(name: str) -> None:
        gw.events.publish_event("lan", "name_conflict", {"name": name, "fallback": f"{box}.local"},
                                severity="warning", dedupe_key=f"lan:{name}")

    def mesh_people() -> list[MeshPerson]:
        """The active owners whose own app devices join through POST /v1/mesh/device-keys (G10), named by
        mesh_person_id. People's devices added through mesh.device.add (#1498) come from MeshDevices."""
        ident = getattr(app.state, "identity", None)
        out = []
        for uid in (ident.active_owner_ids() if ident is not None else []):
            try:
                out.append(MeshPerson(mesh_person_id(uid), "owner"))
            except MeshRefused:
                log.warning("owner account id cannot name a mesh user; left out of the mesh policy")
        return out

    def push_policy() -> None:
        """The mesh access rules from OneMind roles (NETWORKING §6): the machine grants plus the group of
        every household person who holds a mesh user, and the owners' own devices (G10) to the hub's port 443.
        A rejected policy leaves the old one in force (audited)."""
        svc = mesh
        if svc is None:
            return
        digest = devices.push_policy(svc)
        if digest is not None:
            log.info("mesh policy applied (%s)", digest[:12])

    async def reach_loop() -> None:
        while True:  # NAT-PMP forwards last two hours; renew them while Reach from anywhere is on
            await asyncio.sleep(1800)
            with contextlib.suppress(Exception):
                await asyncio.to_thread(reach.renew)

    def start() -> None:
        nonlocal publisher
        fabric.reconcile()
        tasks.append(asyncio.ensure_future(fabric_loop()))
        tasks.append(asyncio.ensure_future(reach_loop()))
        if mesh is not None:
            tasks.append(asyncio.ensure_future(asyncio.to_thread(push_policy)))
        if net.mdns and net.lan_addr:
            publisher = AvahiPublisher(net.lan_addr, on_conflict=conflict)
            tasks.append(asyncio.ensure_future(lan_loop()))

    async def stop() -> None:
        for t in tasks:
            t.cancel()
        for t in tasks:
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await t
        if publisher is not None:
            publisher.stop_all()
        if phone_display is not None:
            phone_display.close()

    gw.on_startup(start)
    gw.on_shutdown(stop)
    principal = gw.principal

    # ---- fabric (§12.11) ------------------------------------------------------------------------------
    @app.post("/v1/fabric/join-tickets", operation_id="fabric.ticket_create", tags=["fabric"], status_code=201,
              response_model=JoinTicketIssued, response_model_exclude_none=True, responses=error_responses(401, 403, 409, 422))
    def create_ticket(body: TicketRequest = Body(default_factory=TicketRequest), p: Principal = Depends(principal)):
        return fabric.create_ticket(p, body)

    @app.post("/v1/fabric/phone-pairings/claim", operation_id="fabric.phone_claim", tags=["fabric"],
              status_code=204, responses=error_responses(401, 409, 422, 429))
    def claim_phone(body: PhoneClaim, request: Request):
        """Consume a phone's QR after box verification. This grants no session or account access."""
        fabric.claim_phone(_source(request), body.join_code)
        return Response(status_code=204, headers={"Cache-Control": "no-store"})

    @app.post("/v1/fabric/phone-pairings/display", include_in_schema=False)
    def show_phone_pairing(request: Request, p: Principal = Depends(principal)):
        """The loopback console can arm the root screen. The response contains no QR or code."""
        server = request.scope.get("server") or ("", 0)
        if (not p.is_owner or not _is_loopback(request) or server[0] not in {"127.0.0.1", "::1"}
                or any(name in request.headers for name in ("forwarded", "x-forwarded-for", "x-forwarded-host"))):
            raise gw.actions._deny(p, "show a phone pairing code at the box")
        if phone_display is None:
            raise ApiError(503, "unavailable", "this gateway has no physical phone pairing display")
        return phone_display.arm(p)

    @app.get("/v1/fabric/join-tickets", operation_id="fabric.ticket_list", tags=["fabric"], responses=error_responses(401, 403))
    def list_tickets(p: Principal = Depends(principal)):
        return fabric.list_tickets(p)

    @app.delete("/v1/fabric/join-tickets/{ticket_id}", operation_id="fabric.ticket_revoke", tags=["fabric"], status_code=204,
                responses=error_responses(401, 403, 404, 409))
    def revoke_ticket(ticket_id: str, p: Principal = Depends(principal)):
        fabric.revoke_ticket(p, ticket_id)
        return Response(status_code=204)

    @app.post("/v1/fabric/join-requests", operation_id="fabric.join_request", tags=["fabric"], status_code=202,
              responses=error_responses(401, 409, 422, 429))
    def create_join_request(body: JoinRequestBody, request: Request):
        """No session: the one-time join code authenticates. Files node.join and nothing else."""
        out = fabric.create_request(_source(request), body)
        return JSONResponse(status_code=202, content=out, headers={"Location": out["poll"]})

    @app.get("/v1/fabric/join-requests/{request_id}", operation_id="fabric.join_status", tags=["fabric"], responses=error_responses(401, 404, 429, 503))
    def poll_join_request(request_id: str, request: Request,
                          onemind_join_code: str = Header(default=""), onemind_join_proof: str = Header(default="")):
        """The joining node polls with its code and a signature by its own key; credentials come once."""
        out = fabric.poll(_source(request), request_id, onemind_join_code, onemind_join_proof)
        return JSONResponse(content=out, headers={"Cache-Control": "no-store"})

    @app.get("/v1/fabric", operation_id="fabric.get", tags=["fabric"], responses=error_responses(401))
    def fabric_summary(request: Request, p: Principal = Depends(principal)):
        """The hub, its nodes and joins, and (owners and adults) every device a joined integration registered,
        each as a Fabric node of kind device (sdk/contracts/integrations.md)."""
        out = fabric.summary()
        integrations = getattr(request.app.state, "integrations", None)
        out["devices"] = integrations.fabric_nodes() if integrations is not None and integrations.may_read(p) else []
        out["counts"]["device"] = len(out["devices"])
        return out

    # ---- box CA and HTTPS (§12.7) -----------------------------------------------------------------------
    @app.get("/v1/tls", operation_id="tls.get", tags=["tls"], responses=error_responses(401))
    def tls_info(_: Principal = Depends(principal)):
        cert = box_ca.ensure_https_cert() if net.tls else None
        return {"ca_sha256": box_ca.ca_fingerprint(), "names": list(box_ca.https_names()),
                "not_after": cert.not_after.isoformat().replace("+00:00", "Z") if cert else None,
                "https": net.tls, "acme": None}

    @app.get("/v1/tls/ca.crt", operation_id="tls.ca", tags=["tls"], response_class=Response,
             responses={200: {"description": "The box CA certificate: DER by default, PEM with ?format=pem",
                              "content": {"application/x-x509-ca-cert": {"schema": {"type": "string", "format": "binary"}},
                                          "application/x-pem-file": {"schema": {"type": "string"}}}}})
    def ca_cert(format: str = "der"):
        """Open, like /healthz: a phone or a joining node needs the CA before it can sign in. It is
        public data; clients pin it by the sha256 shown in the pairing QR."""
        if format == "pem":
            return Response(box_ca.ca_pem(), media_type="application/x-pem-file")
        return Response(box_ca.ca_der(), media_type="application/x-x509-ca-cert",
                        headers={"Content-Disposition": f'attachment; filename="onemind-{box}-ca.crt"'})

    @app.get("/v1/tls/onemind.mobileconfig", operation_id="tls.profile", tags=["tls"], response_class=Response,
             responses={200: {"description": "Apple configuration profile that makes an iPhone, iPad or Mac trust the box CA",
                              "content": {"application/x-apple-aspen-config": {"schema": {"type": "string", "format": "binary"}}}}})
    def ca_profile():
        """Open, like ca.crt: it carries only the public CA certificate. Same trust, one tap on Apple devices."""
        return Response(trust_profile(box, box_ca.ca_der()), media_type="application/x-apple-aspen-config",
                        headers={"Content-Disposition": f'attachment; filename="onemind-{box}-trust.mobileconfig"'})

    # ---- mesh view (NETWORKING §15, proposed §12.16) ----------------------------------------------------
    @app.get("/v1/mesh", operation_id="mesh.get", tags=["mesh"], responses=error_responses(401))
    def mesh_view(addresses: bool = False, p: Principal = Depends(principal)):
        show_ips = addresses and p.is_owner  # owner-only toggle, never the default (contract §2)
        scheme = "https" if net.tls else "http"
        apps = [{"app_id": a, "lan": f"{scheme}://{a}.{box}.local", "lan_alias": f"{scheme}://{a}.onemind.local",
                 "mesh": f"{scheme}://{a}.apps.onemind.internal"} for a in web_apps(gw)]
        out: dict = {
            "mode": "lan" if mesh_cfg.enabled else "off", "box": box,
            "control": {"state": "off", "checked_at": None},
            "relay": relay_view(mesh_cfg, show_ips), "nodes": [], "devices": [],
            "names": {"lan": ["onemind.local", f"{box}.local"], "mesh": ["hub.onemind.internal"] if mesh_cfg.enabled else []},
            "apps": apps, "https": net.tls,
            # Reading the view never creates the CA: it starts with the mesh, HTTPS or a join ticket.
            "ca_sha256": box_ca.ca_fingerprint() if mesh_cfg.enabled or net.tls or box_ca.started() else "",
            **mesh_settings_json(),
        }
        svc = mesh
        if svc is None:
            return out
        checked = gw.clock().isoformat().replace("+00:00", "Z")
        try:
            hs_nodes = svc.client.list_nodes()
            out["control"] = {"state": "up", "checked_at": checked}
        except HeadscaleError:
            out["control"] = {"state": "down", "checked_at": checked}
            return out
        for n in hs_nodes:
            node_id = n.name[5:] if n.name.startswith("node-") else None
            if TAG_HUB in n.tags:
                node_id = settings.node_id
            if not n.tags:  # people's devices: user-owned, never tagged
                out["devices"].append({"id": n.id, "label": n.name, "online": n.online,
                                       **({"mesh_ip": (n.ip_addresses or [None])[0]} if show_ips else {})})
                continue
            hb = gw.registry.get(node_id) if node_id else None
            hb_mesh = (hb or {}).get("mesh") or {}
            role = "hub" if TAG_HUB in n.tags else ("leaf" if "tag:onemind-leaf" in n.tags else "worker")
            out["nodes"].append({
                "node_id": node_id, "name": n.name, "role": role, "online": n.online,
                "state": hb_mesh.get("state", "up" if n.online else "down"),
                "path": hb_mesh.get("path", "none"),
                **({"mesh_ip": (n.ip_addresses or [None])[0]} if show_ips else {}),
            })
        return out

    app.state.mesh_view = lambda p: mesh_view(False, p)  # the get_mesh MCP read tool (mcp/read_tools.py)

    # ---- people's phones and laptops (§5.5, mesh_devices.py) ----------------------------------------
    @app.get("/v1/mesh/devices", operation_id="mesh.device_list", tags=["mesh"], response_model=MeshDeviceList,
             responses=error_responses(401, 403), openapi_extra={"security": [{"bearer": ["fabric:read"]}]})
    def list_mesh_devices(p: Principal = Depends(principal)):
        """People's devices on the mesh: an owner sees everyone's, anyone else only their own, plus the
        approved one-time keys waiting for the caller to collect."""
        return devices.list_devices(p)

    @app.post("/v1/mesh/devices", operation_id="mesh.device_add", tags=["mesh"], status_code=202, response_model=Action,
              responses={200: {"model": Action, "description": "Idempotent replay"}, **error_responses(401, 403, 409, 422, 429)},
              openapi_extra={"security": [{"bearer": ["actions:request"]}]})
    def add_mesh_device(body: MeshDeviceAddBody, p: Principal = Depends(principal),
                        idem_header: str | None = Header(default=None, alias="Idempotency-Key", min_length=1,
                                                         max_length=200)):
        """Ask to add a phone or laptop to the mesh (the action mesh.device.add). It waits for an owner's
        approval; then the person who asked collects the one-time key with POST /v1/mesh/devices/key.

        person_id defaults to the caller. An owner may name any household person who may hold mesh devices;
        an adult only themselves. method register (iOS) approves the auth id the device shows instead."""
        params = {"person_id": body.person_id or p.id, "method": body.method, "label": body.label,
                  **({"auth_id": body.auth_id} if body.auth_id is not None else {})}
        try:
            params = MeshDeviceAddParams.model_validate(params).model_dump(exclude_none=True)
        except ValueError as exc:
            raise ApiError(422, "conflict", f"request failed validation: {exc}"[:500]) from None
        idem = idem_header or body.idempotency_key
        if idem is None or gw.repo.get_by_idempotency_key(idem) is None:
            devices.check_request(params, p)
        out, created = gw.actions.request_feature(
            p, MESH_DEVICE_ADD, params, idempotency_key=idem or f"mesh-device:{uuid.uuid4()}",
            expires_at=gw.clock() + DEVICE_REQUEST_TTL, pending_cap=True)
        return JSONResponse(status_code=202 if created else 200, content=out, headers={"Location": f"/v1/actions/{out['id']}"})

    @app.delete("/v1/mesh/devices/{device_id}", operation_id="mesh.device_remove", tags=["mesh"], status_code=204,
                responses=error_responses(401, 403, 404, 409, 503),
                openapi_extra={"security": [{"bearer": ["actions:request"]}]})
    def remove_mesh_device(device_id: str, p: Principal = Depends(principal),
                           idem: str | None = Header(default=None, alias="Idempotency-Key", min_length=1, max_length=200)):
        """Take a person's device off the mesh at once (owner, or the device's own person). Audited; not an
        action, because removing only reduces reach. Machines are removed as nodes, never here. A repeat
        with the same Idempotency-Key answers 204 again."""
        devices.remove_device(p, device_id, idem)
        return Response(status_code=204)

    @app.post("/v1/mesh/devices/key", operation_id="mesh.device_key_collect", tags=["mesh"], response_model=MeshDeviceKey,
              responses=error_responses(401, 403, 404, 409, 422),
              openapi_extra={"security": [{"bearer": ["actions:request"]}]})
    def collect_mesh_device_key(body: MeshKeyCollect, p: Principal = Depends(principal),
                                idem: str | None = Header(default=None, alias="Idempotency-Key", min_length=1, max_length=200)):
        """The approved one-time key, once, to the person who asked for it. The box keeps no copy, so a
        repeat with the same Idempotency-Key answers 409 mesh_key_collected, never the key again."""
        return JSONResponse(content=devices.collect_key(p, body.action_id, idem), headers={"Cache-Control": "no-store"})

    @app.delete("/v1/mesh/devices/key/{action_id}", operation_id="mesh.device_key_revoke", tags=["mesh"],
                status_code=204, responses=error_responses(401, 403, 404, 409),
                openapi_extra={"security": [{"bearer": ["actions:request"]}]})
    def revoke_mesh_device_key(action_id: str, p: Principal = Depends(principal),
                               idem: str | None = Header(default=None, alias="Idempotency-Key", min_length=1, max_length=200)):
        """Expire an approved key that was not used yet (the person who asked, or an owner). A repeat with
        the same Idempotency-Key answers 204 again."""
        devices.revoke_key(p, action_id, idem)
        return Response(status_code=204)

    # ---- Reach from anywhere (reach.py; TASKS-I I23 follow-up) ------------------------------------
    @app.get("/v1/mesh/reach", operation_id="mesh.reach_get", tags=["mesh"], responses=error_responses(401, 403),
             openapi_extra={"security": [{"bearer": ["fabric:read"]}]})
    def reach_view(p: Principal = Depends(principal)):
        """How this box is reached away from home: the mode, and `away` (domain, relay) that the desktop and phone apps
        dial while still checking the box's own certificate. An owner also sees the router's answer and the last test."""
        return reach.view(p)

    @app.post("/v1/mesh/reach", operation_id="mesh.reach_set", tags=["mesh"],
              responses={202: {"model": Action, "description": "mesh.reach.set filed; an owner approves it"},
                         **error_responses(401, 403, 409, 422)},
              openapi_extra={"security": [{"bearer": ["fabric:admin"]}]})
    def reach_set(body: ReachBody, p: Principal = Depends(principal),
                  idem_header: str | None = Header(default=None, alias="Idempotency-Key", min_length=1, max_length=200)):
        """The Reach from anywhere switch (owner only). Off applies at once (it only takes reach away). Any other mode
        files mesh.reach.set: it adds exposure, so it waits for an owner's approval with step-up."""
        if body.mode == "off":
            return reach.turn_off(p)
        try:
            params = ReachParams.model_validate(body.model_dump(exclude={"idempotency_key"}, exclude_none=True)).model_dump(exclude_none=True)
        except ValueError as exc:
            raise ApiError(422, "conflict", f"request failed validation: {exc}"[:500]) from None
        reach.check_request(params, p)
        out, created = gw.actions.request_feature(
            p, "mesh.reach.set", params, idempotency_key=idem_header or body.idempotency_key or f"mesh-reach:{uuid.uuid4()}",
            expires_at=gw.clock() + DEVICE_REQUEST_TTL, pending_cap=True)
        return JSONResponse(status_code=202 if created else 200, content=out, headers={"Location": f"/v1/actions/{out['id']}"})

    @app.post("/v1/mesh/reach/test", operation_id="mesh.reach_test", tags=["mesh"], responses=error_responses(401, 403),
              openapi_extra={"security": [{"bearer": ["fabric:admin"]}]})
    def reach_test(p: Principal = Depends(principal)):
        """The live test (owner only): each piece of the way in as this box sees it, and what the final proof is."""
        return reach.test(p)

    def change_mesh(changes: dict, by: dict, action_id: str | None) -> None:
        """Store, apply and audit `changes` on top of the current state (the PUT and the approved action)."""
        with state_lock:
            before = mesh_state()
            after = before.values()
            if changes.get("enabled") is not None:
                after["enabled"] = changes["enabled"]
            if changes.get("provider") is not None:
                after["provider"] = None if changes["provider"] == "none" else changes["provider"]
            if changes.get("control_url") is not None:
                after["control_url"] = changes["control_url"]
            if after["enabled"] and after["provider"] is None:
                raise ApiError(409, "conflict", f"No mesh provider is chosen. {NEXT_PICK}", reason="mesh_no_provider")
            if after == before.values():
                return
            try:
                cfg, svc = build(MeshState(**after, saved=True))
            except (OSError, ValueError) as exc:  # the key file went missing or lost its 0600 mode
                raise ApiError(409, "conflict", f"The mesh provider on this box cannot be used: {exc.__class__.__name__}. "
                               "Run the box installer again, then retry.", reason="mesh_provider_unusable") from None
            state_repo.put(after, by=by, now=gw.clock())
            apply(cfg, svc)
            gw.audit.append("mesh.settings.changed", by, action_id, {"before": before.values(), "after": after})
            if svc is not None:
                push_policy()

    def only_takes_reach_away(changes: dict) -> bool:
        return changes == {"enabled": False}

    def check_mesh_settings(params: dict, p: Principal | None) -> None:
        if p is not None and not p.is_owner:
            raise gw.actions._deny(p, "change the mesh settings")
        before = mesh_state().values()
        enabled = params["enabled"] if params.get("enabled") is not None else before["enabled"]
        provider = before["provider"] if params.get("provider") is None else (
            None if params["provider"] == "none" else params["provider"])
        if enabled and provider is None:
            raise ApiError(409, "conflict", f"No mesh provider is chosen. {NEXT_PICK}", reason="mesh_no_provider")

    def run_mesh_settings(a, finish) -> None:
        try:
            decided = gw.repo.get(a.id)
            change_mesh(a.params, (decided.decided_by if decided and decided.decided_by else a.requested_by), a.id)
        except ApiError as exc:
            finish(ExecResult("failed", exc.message))
            return
        finish(ExecResult("succeeded", mesh_settings_plan(a.params)["summary"]))

    def recheck_mesh_settings(a) -> str | None:
        try:
            check_mesh_settings(a.params, None)
        except ApiError as exc:
            return exc.message
        return None

    gw.actions.register_type(MESH_SETTINGS_SET, FeatureAction(
        "sensitive", run_mesh_settings, frozenset({"person"}), check=recheck_mesh_settings,
        params_model=MeshSettingsParams, check_request=check_mesh_settings, plan_for=mesh_settings_plan))

    @app.put("/v1/mesh/settings", operation_id="mesh.settings_update", tags=["mesh"],
             responses={202: {"model": Action, "description": "mesh.settings.set filed; an owner approves it"},
                        **error_responses(401, 403, 409, 422)})
    def put_mesh_settings(body: MeshSettingsBody, p: Principal = Depends(principal),
                          idem: str | None = Header(default=None, alias="Idempotency-Key", min_length=1, max_length=200)):
        """Change the mesh (owner only, audited): on or off, the provider, the control URL.

        Turning it off applies at once (200, the settings): it stops minting keys and fails joins still
        waiting for their mesh check; it does not stop the coordinator or disconnect machines and phones
        that already joined. Any change that adds reach (turning it on, a provider, a control URL) files
        the action mesh.settings.set (202), which an owner approves with step-up like mesh.reach.set; the
        change applies when it is approved. The same values again change nothing (200).

        Turning the mesh on with no provider chosen is refused with the next step. A provider that is
        chosen but not installed on this box is stored, and GET /v1/mesh says how to install it."""
        if not p.is_owner:
            gw.audit.append("authz.denied", p.as_dict(), None,
                            {"attempted": "change the mesh settings", "reason": "permission_denied"})
            raise ApiError(403, "permission_denied", f"{p.kind}/{p.role} may not change the mesh settings")
        changes = body.model_dump(exclude_none=True)
        before = mesh_state().values()
        same = all(before[k] == (None if k == "provider" and v == "none" else v) for k, v in changes.items())
        if same:
            return mesh_settings_json()
        if only_takes_reach_away(changes):
            change_mesh(changes, p.as_dict(), None)
            return mesh_settings_json()
        check_mesh_settings(changes, p)
        out, created = gw.actions.request_feature(
            p, MESH_SETTINGS_SET, changes, idempotency_key=idem or f"mesh-settings:{uuid.uuid4()}",
            expires_at=gw.clock() + DEVICE_REQUEST_TTL, pending_cap=True)
        return JSONResponse(status_code=202 if created else 200, content=out, headers={"Location": f"/v1/actions/{out['id']}"})

    @app.post("/v1/mesh/device-keys", operation_id=OWNER_DEVICE_OP, tags=["mesh"], status_code=201,
              response_model=MeshOwnerDeviceKey, responses=error_responses(401, 403, 409, 422, 503),
              openapi_extra={"security": [{"bearer": ["fabric:admin"]}]})
    def issue_device_key(body: MeshDeviceKeyBody, request: Request, response: Response,
                         p: Principal = Depends(principal)):
        """A single-use, 10-minute Headscale pre-auth key for the signed-in owner's own device (G10).

        Owner session only (never an API token or an agent), behind the body-bound step-up the 401 names.
        Audited (mesh.key.minted; the key itself never). The box's own Headscale only: the payload names
        no other coordinator."""
        ident, ctx = getattr(app.state, "identity", None), ctx_of(request)
        if ident is None or not p.is_owner or p.kind != "person" or ctx is None or ctx.session is None:
            gw.audit.append("authz.denied", p.as_dict(), None,
                            {"attempted": "get a mesh key for a device", "reason": "owner_session_required"})
            raise ApiError(403, "permission_denied", "only a signed-in owner gets a mesh key for their own device",
                           reason="owner_session_required")
        svc = mesh
        if svc is None:
            raise ApiError(409, "conflict", f"The mesh is not on. {setup_view(mesh_state(), installed)['detail']}",
                           reason="mesh_off")
        via = ident.require_step_up(ctx, p, "add a device to the mesh", op=OWNER_DEVICE_OP, body=body.model_dump())
        try:
            minted = svc.issue_owner_device_key(p.as_dict(), label=body.label, platform=body.platform, via=via)
        except HeadscaleError:
            raise ApiError(503, "unavailable", "The mesh coordinator did not answer; no key was issued.",
                           reason="mesh_control_down") from None
        except MeshRefused as exc:
            raise ApiError(409, "conflict", str(exc), reason="mesh_refused") from None
        push_policy()
        response.headers["Cache-Control"] = "no-store"
        return {"v": 1, "provider": "headscale", "control_url": mesh_cfg.control_url,
                "ca_sha256": box_ca.ca_fingerprint(), "auth_key": minted.key, "key_id": minted.key_id,
                "expires_at": minted.expiration or "", "single_use": True, "user": minted.user,
                "hub_name": HUB_MESH_NAME, "names": [f"{a}.apps.onemind.internal" for a in web_apps(gw)],
                "routes": [str(n) for n in MESH_NETS]}

    # ---- forward-auth for an edge in front of the gateway (§9.3) ---------------------------------------
    @app.get("/v1/auth/forward", operation_id="auth.forward", tags=["auth"], status_code=204, responses=error_responses(401, 403, 404))
    def forward_auth(request: Request, x_forwarded_host: str = Header(default="")):
        """Loopback only. The same decision the in-gateway proxy makes: sign-in first, then access."""
        if not _is_loopback(request):
            raise ApiError(404, "not_found", "no such resource")
        host = x_forwarded_host.split(":", 1)[0].lower()
        matched = proxy.match({"type": "http", "headers": [(b"host", host.encode())], "path": "/"})
        if matched is None:
            raise ApiError(404, "not_found", "not an app host")
        headers = {k.lower(): v for k, v in request.headers.items()}
        headers["host"] = host  # the name the person used, not the gateway's own: the exposure tier depends on it
        # Only the edge calls this (loopback), so its X-OneMind-Path is the path; absent means unknown.
        status, who, _route = proxy.decide(headers, matched[0], classify.from_edge(headers))
        if status == 204 and who is not None:
            return Response(status_code=204, headers={"X-OneMind-Principal": f"person:{who.id}", "X-OneMind-Role": who.role})
        code = {401: "unauthenticated", 403: "permission_denied", 404: "not_found"}[status]
        raise ApiError(status, code, {401: "sign in first", 403: "no access to this app", 404: "no such app"}[status])

    # ---- the app-host session cookie (v0 bridge until CORE-SEC sessions) --------------------------------
    def _cookie_domain(request: Request) -> str | None:
        host = (request.headers.get("host") or "").split(":", 1)[0].lower()
        for d in net.box_domains():
            if host == d or host.endswith("." + d):
                return d
        return None

    @app.post("/v1/auth/app-session", operation_id="auth.app_session_set", tags=["auth"], status_code=204, responses=error_responses(401, 403))
    def app_session(request: Request, p: Principal = Depends(principal)):
        """Set the HttpOnly cookie app hosts accept, for the box domain this request came in on.

        A bearer token or a browser session may call it. The browser session needs its OneMind-CSRF header, as for
        every change, so a cross-site page cannot plant a session. The proxy strips this cookie before a request
        reaches an app (proxy.py).
        """
        if p.kind != "person":
            gw.audit.append("authz.denied", p.as_dict(), None, {"attempted": "open an app session", "reason": "permission_denied"})
            raise ApiError(403, "permission_denied", "only people open apps")
        ctx = ctx_of(request)
        browser = ctx.session if ctx is not None and ctx.session is not None and ctx.session.transport == "cookie" else None
        screen_host = request.headers.get("X-OneMind-Screen-App")
        if screen_host is not None:
            if (not dashboard_request(request) or not from_box_screen(request)
                    or browser is None or not browser.screen or not browser.screen_app_epoch
                    or request.headers.get("authorization")
                    or not APP_HOST.fullmatch(screen_host)):
                raise ApiError(404, "not_found", "no such resource")
            sealed = SealedSession(browser.id, screen_epoch=browser.screen_app_epoch)
            cookie, _ = app_sessions.mint(sealed, None, screen_host=screen_host)
            status, _, route = proxy.decide_session(
                {"host": screen_host, "cookie": f"{app_cookie}={cookie}"}, screen_host.split(".", 1)[0], "lan")
            if status != Decision.ALLOW or route is None:
                raise ApiError(404, "not_found", "no such resource")
            code = screen_handoffs.issue(screen_host, sealed)
            if code is None:
                raise ApiError(503, "unavailable", "could not open the app")
            return Response(status_code=204, headers={"X-OneMind-App-Handoff": code,
                                                      "X-OneMind-App-Name": quote(route.name or route.app_id),
                                                      "Cache-Control": "no-store"})
        token = request.headers.get("authorization", "").partition(" ")[2].strip()
        if browser is None and not token:
            raise ApiError(401, "unauthenticated", "sign in first")  # nothing an app credential could stand for
        domain = _cookie_domain(request)
        # Never the caller's own token or cookie: a separate credential the proxy alone accepts (appsession.py).
        value, ttl = app_sessions.mint(SealedSession(browser.id) if browser is not None else token, domain)
        resp = Response(status_code=204)
        resp.set_cookie(app_cookie, value, max_age=ttl, path="/",
                        domain=domain, secure=True, httponly=True, samesite="lax")
        gw.audit.append("auth.app_session.set", p.as_dict(), None, {"domain": domain, "ttl_s": ttl})
        return resp

    @app.delete("/v1/auth/app-session", operation_id="auth.app_session_clear", tags=["auth"], status_code=204)
    def app_session_clear(request: Request):
        """Clear the app-host cookie and revoke the credential it held, so a copy of it opens nothing either."""
        if app_sessions.revoke(named_cookie(request, app_cookie)):
            gw.audit.append("auth.app_session.cleared", None, None, {"domain": _cookie_domain(request)})
        resp = Response(status_code=204)
        resp.delete_cookie(app_cookie, path="/", domain=_cookie_domain(request), secure=True, httponly=True,
                           samesite="lax")
        return resp
