# SPDX-License-Identifier: Apache-2.0
"""GET /v1/kits: kits as catalogue entries (Market 3.0 task 13). Read-only: each member app is installed by
its own app.install, which waits for an owner; a kit never approves or installs anything."""

from __future__ import annotations

from fastapi import Depends, FastAPI, Request, Security
from fastapi.security import HTTPBearer
from pydantic import BaseModel

from ..appstore.kits import KIT_ID_RE, read_kits, view
from ..auth import Principal
from ..context import Gateway
from ..errors import ApiError, error_responses
from ..identity.scopes import register_route_scope
from ..risk import assess

ORDER = 126
_BEARER = HTTPBearer(scheme_name="bearer", auto_error=False, description="A gateway token or a signed-in session (contract §3)")
READ = [Security(_BEARER, scopes=["apps:read"])]

# The Market list's scope: `/v1/apps(/.*)?` does not match this path. Members a caller cannot see are filtered out.
register_route_scope("GET,HEAD", r"/v1/kits(/.*)?", ("apps:read",))


class KitMember(BaseModel):
    id: str
    optional: bool
    why: str
    in_catalog: bool
    status: str
    tier: str | None = None
    risk: str | None = None
    installable: bool


class Kit(BaseModel):
    id: str
    name: str
    description: str
    profiles: list[str]
    apps: list[KitMember]
    ready: bool


def register(app: FastAPI, gw: Gateway) -> None:
    principal = gw.principal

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
