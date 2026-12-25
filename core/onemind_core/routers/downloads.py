# SPDX-License-Identifier: Apache-2.0
"""Browser downloads held in quarantine (#693; files/downloads.py has the model).

- GET    /v1/files/downloads                     held downloads: a person sees their own, an owner all
- GET    /v1/files/downloads/{id}                where one download is now: held, in Files with its place, or gone
- POST   /v1/files/downloads/{id}/release        an owner files files.download.release; the file moves
                                                 to the person's Files only after an owner approves it
- DELETE /v1/files/downloads/{id}                discard a held download (the person who downloaded it, or an owner)

The quarantine worker starts with the gateway. Runs after routers/files.py, whose FilesService it shares.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Header
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from ..actions import FeatureAction
from ..apimodels import Action
from ..auth import Principal
from ..context import Gateway
from ..errors import ApiError, error_responses
from ..files.downloads import NO_HOME, NO_RELEASE, RELEASE_ACTION, DownloadSettings, Downloads
from ..identity.scopes import register_route_scope
from ..identity.screenpeople import people_at

ORDER = 301  # after files (300): it reads app.state.files_service
# Listing and discarding use the Files scope. Requesting release is owner-scoped.
register_route_scope("GET,HEAD", r"/v1/files/downloads", ("files:use",))  # a person sees their own held downloads (#1232)
register_route_scope("GET,HEAD", r"/v1/files/downloads/[^/]+", ("files:use",))
register_route_scope("POST", r"/v1/files/downloads/[^/]+/release", ("*",))
register_route_scope("DELETE", r"/v1/files/downloads/[^/]+", ("files:use",))
RELEASE_TTL = timedelta(days=7)
TAG = ["files"]
# Contract §12.1: unsafe routes take an Idempotency-Key; a retried release files one action, not two.
IdemKey = Annotated[str | None, Header(alias="Idempotency-Key", min_length=1, max_length=200)]


class ReleaseParams(BaseModel):
    model_config = ConfigDict(extra="forbid")
    download_id: str = Field(pattern=r"^dl_[0-9a-f]{24}$")
    verdict: Literal["infected", "name", "executable", "archive", "unscanned", "clean", "no_home"]


class HeldDownload(BaseModel):
    id: str
    name: str = Field(description="The file name it gets in Files (a name Files refuses was replaced)")
    size: int
    sha256: str
    verdict: str = Field(description="Why it is held: infected | name | executable | archive | unscanned | "
                                     "no_home (its person has no Files of their own, so an owner decides); "
                                     "clean = it passed and waits for room in Files. unscanned with the state "
                                     "waiting_for_space = nobody checked it for viruses (this box has no scanner) "
                                     "and it waits for room")
    reason: str
    received_at: str
    state: Literal["held", "waiting_for_space"]
    person_id: str | None = Field(default=None, description="Who downloaded it (owners only)")
    display_name: str = Field(description="The name to show: marks that turn the reading direction as \"[mark]\", and a "
                                          "long name shortened in the middle, so its ending always shows")
    message: str = Field(description="In plain words: why it is held, what it waits for, or where it is")


class HeldDownloads(BaseModel):
    items: list[HeldDownload]


class DownloadPlace(HeldDownload):
    state: Literal["held", "waiting_for_space", "in_files", "gone"] = Field(
        description="gone = it was discarded, or the file was moved, renamed or deleted since")
    root: str | None = Field(default=None, description="The space it is in (in_files only)")
    path: str | None = Field(default=None, description="Its path in that space (in_files only)")


def register(app: FastAPI, gw: Gateway) -> None:
    downloads = Downloads(app.state.files_service, gw.settings.section(DownloadSettings))
    app.state.downloads = downloads

    def screen_person() -> Callable[[datetime], set[str]] | None:
        """The box screen's downloads go to whoever was signed in there when the file was finished (worklist 60, WO-98)."""
        identity = getattr(app.state, "identity", None)
        return (lambda when: people_at(identity, when)) if identity is not None else None

    downloads.screen_person = screen_person
    gw.actions.register_type(RELEASE_ACTION, FeatureAction(
        risk="sensitive", run=downloads.run_release, check=downloads.check_release, params_model=ReleaseParams,
        # Releasing a file ClamAV flagged is a destructive-risk approval (hold to approve).
        risk_for=lambda params: "destructive" if params.get("verdict") == "infected" else "sensitive",
    ))
    gw.on_startup(downloads.start)
    gw.on_shutdown(downloads.stop)
    principal = gw.principal

    def refuse(p: Principal, what: str, message: str) -> ApiError:
        gw.audit.append("authz.denied", p.as_dict(), None, {"attempted": what, "reason": "permission_denied"})
        return ApiError(403, "permission_denied", message)

    @app.get("/v1/files/downloads", operation_id="files.downloads.list", tags=TAG, response_model=HeldDownloads,
             responses=error_responses(401, 403, 503))
    def list_downloads(p: Principal = Depends(principal)):
        """Downloads held in quarantine. Nothing listed here is in Files or has been opened."""
        if p.kind != "person":
            raise refuse(p, "list held downloads", "only a person lists held downloads")
        return {"items": downloads.list(p)}

    @app.get("/v1/files/downloads/{download_id}", operation_id="files.downloads.show", tags=TAG,
             response_model=DownloadPlace, responses=error_responses(401, 403, 404, 503),
             openapi_extra={"security": [{"bearer": ["files:use"]}]})
    def show_download(download_id: str, p: Principal = Depends(principal)):
        """Where a download is now. A person asks about their own, an owner about any. The hub remembers a
        download that left quarantine for one day; after that, and for an unknown id, it answers 404."""
        if p.kind != "person":
            raise refuse(p, "look up a download", "only a person looks up a download")
        return downloads.where(p, download_id)

    @app.post("/v1/files/downloads/{download_id}/release", operation_id="files.downloads.release", tags=TAG,
              status_code=202, response_model=Action, responses=error_responses(401, 403, 404, 409))
    def release(download_id: str, idem: IdemKey = None, p: Principal = Depends(principal)):
        """Ask to move a held download into its person's Files. Nothing moves until an owner approves it. Refused (409)
        while that person has no Files of their own."""
        if not p.is_owner:
            raise refuse(p, "release a held download", "only an owner may ask to release a held download")
        rec = downloads.get(p, download_id)
        if downloads.no_home(rec.person_id):
            raise ApiError(409, "conflict", NO_RELEASE, reason=NO_HOME)
        action, _ = gw.actions.request_feature(
            p, RELEASE_ACTION, {"download_id": rec.id, "verdict": rec.verdict},
            idempotency_key=f"download-release-{p.id}-{idem or uuid.uuid4().hex}", expires_at=gw.clock() + RELEASE_TTL,
            reason=f"release held download {rec.name}")
        return JSONResponse(status_code=202, content=action)

    @app.delete("/v1/files/downloads/{download_id}", operation_id="files.downloads.discard", tags=TAG,
                responses=error_responses(401, 403, 404))
    def discard(download_id: str, idem: IdemKey = None, p: Principal = Depends(principal)):
        """Delete a held download for good. It never reaches Files. A repeated discard answers 404
        (the file is gone); the Idempotency-Key is accepted for the contract and needs no replay store."""
        if p.kind != "person":
            raise refuse(p, "discard a held download", "only a person discards a held download")
        return downloads.discard(p, download_id)
