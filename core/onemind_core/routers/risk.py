# SPDX-License-Identifier: Apache-2.0
"""GET /v1/apps/{id}/risk: the app's risk level and plain reasons (risk.py), for the approval card."""

from __future__ import annotations

from typing import Literal

from fastapi import Depends, FastAPI, Request, Security
from fastapi.security import HTTPBearer
from pydantic import BaseModel

from ..auth import Principal
from ..context import Gateway
from ..errors import error_responses
from ..risk import RiskGate, RiskSettings
from ..vexkev import load_kev
from .apps import app_visible

ORDER = 125
_BEARER = HTTPBearer(scheme_name="bearer", auto_error=False, description="A gateway token or a signed-in session (contract §3)")
READ = [Security(_BEARER, scopes=["apps:read"])]


class RiskReason(BaseModel):
    code: str
    text: str


class RiskCard(BaseModel):
    app_id: str
    level: Literal["green", "amber", "red", "blocked"]
    approvable: bool
    approval: Literal["L1", "L2"] | None = None
    standing_rule_allowed: bool
    red_enabled: bool
    reasons: list[RiskReason]
    fix: str | None = None
    scan: dict | None = None
    unchecked: list[str]


def register(app: FastAPI, gw: Gateway) -> None:
    gate = RiskGate(gw.settings.section(RiskSettings).allow_red, gw.audit, lambda: load_kev(gw.catalog.release_dir()))
    gw.actions.risk_gate = gate
    principal = gw.principal

    @app.get("/v1/apps/{app_id}/risk", tags=["apps"], operation_id="apps.risk.get", response_model=RiskCard,
             dependencies=READ,
             responses=error_responses(401, 403, 404, 409))
    def app_risk(app_id: str, request: Request, p: Principal = Depends(principal)):
        """Green, Amber, Red or Blocked for this app, with the reasons. It never approves anything."""
        app_visible(gw, app_id, request, p)
        return gate.describe(gw.catalog.load()[app_id], gw.clock())
