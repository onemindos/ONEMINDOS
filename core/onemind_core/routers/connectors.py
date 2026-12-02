# SPDX-License-Identifier: Apache-2.0
"""Owner API for importing an external account into Work and Files."""

from typing import Annotated

from fastapi import Depends, FastAPI, Header, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from ..jsonbody import JsonBody
from ..appsecrets.api import SealedInput
from ..auth import Principal
from ..connectors.drive_service import CALENDAR_BLOCKED, DriveConnector
from ..connectors.github import GithubProvider
from ..connectors.github_backup import GithubIssueBackups
from ..connectors.google_drive import GoogleDriveProvider
from ..connectors.service import ConnectorService
from ..connectors.todoist import TodoistProvider
from ..context import Gateway
from ..errors import ApiError, error_responses
from ..identity.scopes import register_route_scope
from .appstore import CUSTOM_READ, CUSTOM_WRITE

ORDER = 308
BASE = "/v1/connectors/{provider}"
ROUTE = r"/v1/connectors/[a-z][a-z0-9-]{0,39}"
GITHUB_BACKUP = "/v1/connectors/github/offline-backup"
register_route_scope("GET,HEAD", ROUTE, ("actions:approve",))
register_route_scope("POST", ROUTE + r"/(start|sync)", ("actions:approve",))
register_route_scope("GET,HEAD,PUT", GITHUB_BACKUP, ("actions:approve",))
IdempotencyKey = Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=200)]


class ConnectorStart(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sealed: SealedInput
    source: str | None = Field(default=None, max_length=200)


class ConnectorSnapshot(BaseModel):
    tasks: int
    created: int
    projects: int
    snapshot_path: str
    files: int | None = None
    skipped: int | None = None


class DeviceAuthorization(BaseModel):
    user_code: str
    verification_url: str
    interval: int
    retry_after_seconds: int


class ConnectorStatus(BaseModel):
    provider: str
    connected: bool
    move_offer: bool
    last: ConnectorSnapshot | None = None
    authorization: DeviceAuthorization | None = None
    unavailable_reason: str | None = None


class GithubBackupSettings(JsonBody):
    model_config = ConfigDict(extra="forbid")
    enabled: bool
    repository: str | None = Field(default=None, max_length=140, description="The repository shown in status, required to enable the schedule")


class GithubBackupStatus(BaseModel):
    connected: bool
    repository: str | None
    enabled: bool
    next_run_at: str | None
    last_success_at: str | None
    snapshot_path: str | None
    error: str | None


def calendar_status(actor: Principal) -> dict:
    if not actor.is_owner:
        raise ApiError(403, "permission_denied", "Only an owner may connect an external account")
    return {"provider": "google-calendar", "connected": False, "move_offer": False,
            "unavailable_reason": CALENDAR_BLOCKED}


def mark_replay(response: Response) -> None:
    response.headers["OneMind-Idempotent-Replay"] = "true"


def register(app: FastAPI, gw: Gateway) -> None:
    state = app.state
    drive = GoogleDriveProvider()
    service = ConnectorService(state.app_secrets, state.files_service, state.work,
                               {"todoist": TodoistProvider(), "github": GithubProvider()}, gw.events)
    drive_service = DriveConnector(service, state.builtin_apps, gw.clock, drive)
    state.connectors = service
    state.drive_connector = drive_service
    github_backup = GithubIssueBackups(gw, service)
    state.github_issue_backups = github_backup
    gw.on_startup(github_backup.start)
    gw.on_shutdown(github_backup.stop)
    failures = error_responses(401, 403, 404, 409, 413, 422, 429, 503)

    def owner(p: Principal = Depends(gw.principal)) -> Principal:
        """Every connector route is the owner's; a refusal is audited here, before the service repeats the check."""
        if not p.is_owner:
            gw.audit.append("authz.denied", p.as_dict(), None, {"attempted": "use connectors", "reason": "permission_denied"})
            raise ApiError(403, "permission_denied", "Only an owner may connect an external account")
        return p

    @app.get(GITHUB_BACKUP, operation_id="connectors.github_backup.status", tags=["connectors"],
             dependencies=CUSTOM_READ, response_model=GithubBackupStatus, responses=error_responses(401, 403))
    def github_backup_status(response: Response, p: Principal = Depends(owner)):
        """Read your GitHub Issues backup schedule and latest private Files copy."""
        response.headers["Cache-Control"] = "no-store"
        return github_backup.status(p)

    @app.put(GITHUB_BACKUP, operation_id="connectors.github_backup.configure", tags=["connectors"],
             dependencies=CUSTOM_WRITE, response_model=GithubBackupStatus, responses=error_responses(401, 403, 409, 422, 429))
    def github_backup_configure(body: GithubBackupSettings, idempotency_key: IdempotencyKey, response: Response,
                                p: Principal = Depends(owner)):
        """Enable or disable daily backups of the currently connected GitHub repository."""
        response.headers["Cache-Control"] = "no-store"
        return github_backup.configure(p, body.enabled, body.repository, idempotency_key, lambda: mark_replay(response))

    @app.get(BASE, operation_id="connectors.status", tags=["connectors"], dependencies=CUSTOM_READ,
             response_model=ConnectorStatus, responses=error_responses(401, 403, 404))
    def status(provider: str, p: Principal = Depends(owner)):
        """Read connection state and the most recent successful import. No account credentials are returned."""
        if provider == drive.id:
            return drive_service.status(p)
        if provider == "google-calendar":
            return calendar_status(p)
        return service.status(p, provider)

    @app.post(BASE + "/start", operation_id="connectors.start", tags=["connectors"], dependencies=CUSTOM_WRITE,
              response_model=ConnectorStatus, responses=failures)
    def start(provider: str, body: ConnectorStart, idempotency_key: IdempotencyKey, response: Response,
              p: Principal = Depends(owner)):
        """Import with a sealed provider credential or start a device authorization."""
        if provider == "google-calendar":
            calendar_status(p)
            raise ApiError(503, "unavailable", CALENDAR_BLOCKED, reason="device_scope_unavailable")
        sealed = body.sealed.model_dump(exclude_none=True)
        if provider == drive.id:
            return drive_service.start(p, idempotency_key, sealed, body.source)
        return service.sync(p, provider, idempotency_key, sealed=sealed, source=body.source, on_replay=lambda: mark_replay(response))

    @app.post(BASE + "/sync", operation_id="connectors.sync", tags=["connectors"], dependencies=CUSTOM_WRITE,
              response_model=ConnectorStatus, responses=failures)
    def sync(provider: str, request: Request, response: Response, idempotency_key: IdempotencyKey,
             p: Principal = Depends(owner)):
        """Poll a pending authorization or sync the connected account into a private copy and native apps."""
        if provider == "google-calendar":
            calendar_status(p)
            raise ApiError(503, "unavailable", CALENDAR_BLOCKED, reason="device_scope_unavailable")
        if provider == drive.id:
            notes = state.builtin_apps.registry["notes"]
            return drive_service.sync(p, idempotency_key, notes_allowed=state.builtin_apps.allows(notes, request, p))
        return service.sync(p, provider, idempotency_key, on_replay=lambda: mark_replay(response))
