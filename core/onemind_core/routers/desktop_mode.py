# SPDX-License-Identifier: Apache-2.0
"""A hub-wide desktop setting. Modes do not change any action, data or approval policy."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Literal

from fastapi import Depends, FastAPI, Request
from pydantic import BaseModel, ConfigDict
from sqlalchemy import DateTime, String, case, or_, update
from sqlalchemy.orm import Mapped, mapped_column

from ..auth import Principal
from ..context import Gateway
from ..errors import error_responses
from ..identity import ctx_of
from ..identity.scopes import register_route_scope
from ..jsonbody import JsonBody
from ..ledger import Base, utc
from ..store import FeatureSchema, SqlRepository

ORDER = 176
SCHEMA = FeatureSchema("desktop_mode")
PATH = "/v1/instance/mode"
SET_OP = "instance.mode.set"
MODES = Literal["calm", "focus", "away", "night", "ops", "omni"]
OMNI_TTL = timedelta(minutes=30)

register_route_scope("GET,HEAD", PATH, ("instance:read",))
register_route_scope("PUT", PATH, ("users:admin",))


class DesktopModeRow(Base):
    __tablename__ = "desktop_mode_state"
    id: Mapped[str] = mapped_column(String(16), primary_key=True)
    mode: Mapped[str] = mapped_column(String(16))
    previous_mode: Mapped[str | None] = mapped_column(String(16))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class DesktopModeState(BaseModel):
    mode: MODES
    previous_mode: MODES | None = None
    expires_at: datetime | None = None
    observed_at: datetime


class DesktopModeChange(JsonBody):
    model_config = ConfigDict(extra="forbid")
    mode: MODES | Literal["end-omni"]


def state_of(row: DesktopModeRow | None, now: datetime) -> DesktopModeState:
    if row is None:
        return DesktopModeState(mode="calm", observed_at=now)
    expiry = utc(row.expires_at) if row.expires_at else None
    if expiry is not None and expiry <= now:
        return DesktopModeState(mode=row.previous_mode or "calm", observed_at=now)
    return DesktopModeState(mode=row.mode, previous_mode=row.previous_mode, expires_at=expiry, observed_at=now)


class DesktopModeRepository(SqlRepository):
    def get(self, now: datetime) -> DesktopModeState:
        with self.db.session() as session:
            return state_of(session.get(DesktopModeRow, "hub"), now)

    def set(self, mode: str, now: datetime) -> tuple[DesktopModeState, bool]:
        row_type = DesktopModeRow
        with self.db.session.begin() as session:
            if mode == "end-omni":
                statement = (update(row_type).where(row_type.id == "hub", row_type.mode == "omni", row_type.expires_at > now)
                             .values(mode=row_type.previous_mode, previous_mode=None, expires_at=None))
            else:
                omni = mode == "omni"
                values = {"mode": mode, "previous_mode": "calm" if omni else None,
                          "expires_at": now + OMNI_TTL if omni else None}
                updates = dict(values)
                different = row_type.mode != mode
                if omni:
                    # Capture the prior mode in the same write. An already active Omni keeps its original expiry.
                    updates["previous_mode"] = case((row_type.mode == "omni", row_type.previous_mode), else_=row_type.mode)
                    different = or_(different, row_type.expires_at <= now)
                statement = self.db.insert()(row_type).values(id="hub", **values).on_conflict_do_update(
                    index_elements=[row_type.id], set_=updates, where=different,
                )
            row = session.execute(statement.returning(row_type)).scalar_one_or_none()
            return state_of(row or session.get(row_type, "hub"), now), row is not None


def register(app: FastAPI, gw: Gateway) -> None:
    repo = DesktopModeRepository(gw.db)

    @app.get(PATH, tags=["instance"], operation_id="instance.mode.get", response_model=DesktopModeState,
             responses=error_responses(401, 403), openapi_extra={"security": [{"bearer": ["instance:read"]}]})
    def get_mode(p: Principal = Depends(gw.principal)):
        """Read the hub's desktop mode. Expired Omni resolves to the prior mode."""
        if p.kind != "person":
            raise gw.actions._deny(p, "read the desktop mode")
        return repo.get(gw.clock())

    @app.put(PATH, tags=["instance"], operation_id=SET_OP, response_model=DesktopModeState,
             responses=error_responses(401, 403, 422), openapi_extra={"security": [{"bearer": ["users:admin"]}]})
    def set_mode(body: DesktopModeChange, request: Request, p: Principal = Depends(gw.principal)):
        """Choose the desktop mode as owner. Activating Omni requires step-up and lasts thirty minutes."""
        if not p.is_owner:
            raise gw.actions._deny(p, "change the desktop mode")
        ident = getattr(app.state, "identity", None)
        if body.mode == "omni" and ident is not None:
            ident.require_step_up(ctx_of(request), p, "activate Omni mode", op=SET_OP,
                                  body=body.model_dump(mode="json"))
        state, changed = repo.set(body.mode, gw.clock())
        if changed:
            gw.events.publish_event("system", "mode", state.model_dump(mode="json"), principal=p.as_dict())
        return state
