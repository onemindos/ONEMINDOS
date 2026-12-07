# SPDX-License-Identifier: Apache-2.0
"""GET /v1/kits: kits as catalogue entries (Market 3.0 task 13), and POST /v1/kits/{kit_id}/install, which files one
kit.install request (appstore/kitinstall.py): every member's install plan on one card, approved once by the owner,
installed in order with an undo when one app fails. Filing approves nothing."""

from __future__ import annotations

import uuid
from datetime import timedelta

from fastapi import Depends, FastAPI, Header, Request, Security
from fastapi.responses import JSONResponse
from fastapi.security import HTTPBearer
from pydantic import BaseModel, ConfigDict, Field

from ..apimodels import Action
from ..appstore.kitinstall import KIT_INSTALL, MAX_KIT_APPS, KitInstaller, KitInstallParams
from ..appstore.kits import KIT_ID_RE, read_kits, view
from ..auth import Principal
from ..context import Gateway
from ..errors import ApiError, error_responses
from ..identity.scopes import register_route_scope
from ..risk import assess

ORDER = 126
_BEARER = HTTPBearer(scheme_name="bearer", auto_error=False, description="A gateway token or a signed-in session (contract §3)")
READ = [Security(_BEARER, scopes=["apps:read"])]
REQUEST = [Security(_BEARER, scopes=["actions:request"])]
REQUEST_TTL = timedelta(hours=24)  # within the 72 hours an agent's request may wait (actions.check_pending_lifetime)

# The Market list's scope: `/v1/apps(/.*)?` does not match this path. Members a caller cannot see are filtered out.
register_route_scope("GET,HEAD", r"/v1/kits(/.*)?", ("apps:read",))
register_route_scope("POST", r"/v1/kits/[^/]+/install", ("actions:request",))


class KitMember(BaseModel):
    id: str
    optional: bool
    why: str
    in_catalog: bool
    status: str
    tier: str | None = None
    risk: str | None = None
    installable: bool


class KitInstallBody(BaseModel):
    """Which apps of the kit to install (default: every app of the kit that is not installed yet)."""

    model_config = ConfigDict(extra="forbid")
    apps: list[str] | None = Field(default=None, min_length=1, max_length=MAX_KIT_APPS)
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=200)


class Kit(BaseModel):
    id: str
    name: str
    description: str
    profiles: list[str]
    apps: list[KitMember]
    ready: bool


def register(app: FastAPI, gw: Gateway) -> None:
    principal = gw.principal
    installer = KitInstaller(gw)

    def build(request: Request, p: Principal, only: str | None = None) -> list[dict]:
        docs, _ = read_kits(gw.settings.apps_dir)
        catalog = gw.catalog.load()
        statuses = {a: s.status for a, s in gw.repo.list_app_states().items() if s.status != "removed"}
        allow_red = getattr(getattr(gw.actions, "risk_gate", None), "allow_red", False)
        now = gw.clock()
        return [view(d, catalog, statuses, lambda a: all(f(request, p, a) for f in gw.app_filters),
                     lambda e, t: assess(e, t, allow_red), now)
                for k, d in docs.items() if only in (None, k)]

    @app.get("/v1/kits", tags=["apps"], operation_id="kits.list", response_model=list[Kit], dependencies=READ,
             responses=error_responses(401, 403))
    def list_kits(request: Request, p: Principal = Depends(principal)):
        """Every kit on this box's catalogue, with each member's status, tier and risk level."""
        return build(request, p)

    @app.get("/v1/kits/{kit_id}", tags=["apps"], operation_id="kits.get", response_model=Kit, dependencies=READ,
             responses=error_responses(401, 403, 404))
    def get_kit(kit_id: str, request: Request, p: Principal = Depends(principal)):
        rows = build(request, p, kit_id) if KIT_ID_RE.match(kit_id) else []
        if not rows:
            raise ApiError(404, "not_found", "no such kit")
        return rows[0]

    @app.post("/v1/kits/{kit_id}/install", tags=["apps"], operation_id="kits.install", dependencies=REQUEST,
              responses={202: {"model": Action, "description": "kit.install filed; an owner approves it once for every app"},
                         **error_responses(401, 403, 404, 409, 422)})
    def install_kit(kit_id: str, p: Principal = Depends(principal), body: KitInstallBody | None = None,
                    idem_header: str | None = Header(default=None, alias="Idempotency-Key", min_length=1, max_length=200)):
        """Ask for every app of a kit under one approval (owner or agent; only the owner approves). The plan lists each
        app's own install plan and every risk; at approval each app is checked again, and one that cannot be installed
        fails the whole kit with its reason. A repeat with the same Idempotency-Key answers 200 with the same request."""
        if not installer.may_request(p):
            raise gw.actions._deny(p, f"request {KIT_INSTALL}")
        if not KIT_ID_RE.match(kit_id):
            raise ApiError(404, "not_found", "no such kit")
        body = body or KitInstallBody()
        try:
            params = KitInstallParams.model_validate(
                {"kit_id": kit_id, **({"apps": body.apps} if body.apps is not None else {})}).model_dump(exclude_none=True)
        except ValueError as exc:
            raise ApiError(422, "conflict", f"request failed validation: {exc}"[:500]) from None
        idem = idem_header or body.idempotency_key
        if idem is None or gw.repo.get_by_idempotency_key(idem) is None:
            installer.check_request(params, p)
        out, created = gw.actions.request_feature(
            p, KIT_INSTALL, params, idempotency_key=idem or f"kit-install:{uuid.uuid4()}",
            expires_at=gw.clock() + REQUEST_TTL, pending_cap=True)
        return JSONResponse(status_code=202 if created else 200, content=out, headers={"Location": f"/v1/actions/{out['id']}"})
