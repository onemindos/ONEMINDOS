# SPDX-License-Identifier: Apache-2.0
"""Rolling back one app: the kept releases of an app and the app.rollback hooks (appstore/releases.py).

`GET /v1/apps/{app_id}/releases` lists what is kept, which release a rollback would return to, whether its
data can come back, and the owner's automatic-rollback setting. Rolling back itself is the ordinary request
`POST /v1/actions {"type": "app.rollback", ...}`: the owner approves its plan like any other change. The
setting lives in the update policy (`PUT /v1/update-policy`, `after_update_unhealthy`, `unhealthy_minutes`).
"""

from __future__ import annotations

from fastapi import Depends, FastAPI, Request
from pydantic import BaseModel, Field

from ..appstore.releases import AppReleases, ReleaseStore
from ..auth import Principal
from ..context import Gateway
from ..errors import error_responses
from .apps import app_visible

# After backups (200: the agent and its kubectl), monitoring (250: the health the watch reads) and the update
# policy (285: the owner's setting).
ORDER = 290


class ReleaseData(BaseModel):
    available: bool = Field(description="a snapshot of this release's data from just before the next update exists")
    taken_at: str | None = None
    reason: str | None = Field(default=None, description="why no snapshot exists (no btrfs data disk, no backup agent, ...)")


class AppRelease(BaseModel):
    revision: int
    version: str | None
    bundle_sha256: str
    images: list[str]
    recorded_at: str
    installed_by: str = Field(description="app.install | app.update")
    current: bool = Field(description="the release running now")
    data_snapshot: ReleaseData | None = Field(description="null until an update replaced this release")
    rolled_back_at: str | None = Field(description="when the owner rolled back away from this release")


class DataRollback(BaseModel):
    available: bool
    reason: str | None = None


class AutoRollback(BaseModel):
    mode: str = Field(description="off | notify | rollback (PUT /v1/update-policy after_update_unhealthy)")
    unhealthy_minutes: int


class AppReleasesView(BaseModel):
    """The kept releases of one app, newest first, and what `app.rollback` would do now."""

    app_id: str
    current_revision: int | None
    can_roll_back: bool
    reason: str | None = Field(description="why there is nothing to roll back to; null when there is")
    rollback_to: AppRelease | None = Field(description="the release app.rollback returns to without to_revision")
    data_rollback: DataRollback = Field(description="whether restore_data can bring back that release's data")
    auto_rollback: AutoRollback
    releases: list[AppRelease]


def register(app: FastAPI, gw: Gateway) -> None:
    store = ReleaseStore(gw.settings.audit_path.parent / "app-releases")

    def policy():
        svc = getattr(app.state, "update_policy", None)
        return svc.policy() if svc is not None else None

    svc = AppReleases(gw, store, backups=lambda: getattr(app.state, "backups", None),
                      monitoring=lambda: getattr(app.state, "monitoring", None), policy=policy)
    app.state.app_releases = svc
    gw.actions.releases = svc
    gw.actions.after_dispatch.append(svc.after_dispatch)

    @gw.on_startup
    def _watch() -> None:
        mon = getattr(app.state, "monitoring", None)
        if mon is not None:  # the automatic-rollback check rides on the monitoring pass's look at the pods
            mon.app_observers.append(svc.observe)

    @app.get("/v1/apps/{app_id}/releases", tags=["apps"], operation_id="apps.releases",
             openapi_extra={"security": [{"bearer": ["apps:read"]}]},
             response_model=AppReleasesView, responses=error_responses(401, 403, 404))
    def app_releases(app_id: str, request: Request, p: Principal = Depends(gw.principal)):
        """The app's kept releases and what rolling it back would return (app.rollback). Changes nothing."""
        app_visible(gw, app_id, request, p)
        return svc.view(app_id)
