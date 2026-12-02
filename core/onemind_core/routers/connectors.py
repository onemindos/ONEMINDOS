# SPDX-License-Identifier: Apache-2.0
"""Owner API for importing an external account into Work and Files."""

from typing import Annotated

from fastapi import Depends, FastAPI, Header, Response
from pydantic import BaseModel, ConfigDict, Field

from ..appsecrets.api import SealedInput
from ..auth import Principal
from ..connectors.service import ConnectorService
from ..connectors.todoist import TodoistProvider
from ..context import Gateway
from ..errors import error_responses
from ..identity.scopes import register_route_scope
from .appstore import CUSTOM_READ, CUSTOM_WRITE

ORDER = 308
BASE = "/v1/connectors/{provider}"
ROUTE = r"/v1/connectors/[a-z][a-z0-9-]{0,39}"
register_route_scope("GET,HEAD", ROUTE, ("actions:approve",))
register_route_scope("POST", ROUTE + r"/(start|sync)", ("actions:approve",))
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


class ConnectorStatus(BaseModel):
    provider: str
    connected: bool
    move_offer: bool
    last: ConnectorSnapshot | None = None


def mark_replay(response: Response) -> None:
    response.headers["OneMind-Idempotent-Replay"] = "true"


def register(app: FastAPI, gw: Gateway) -> None:
    state = app.state
    service = ConnectorService(state.app_secrets, state.files_service, state.work, {"todoist": TodoistProvider()}, gw.events)
    state.connectors = service
    failures = error_responses(401, 403, 404, 409, 413, 422, 429, 503)

    @app.get(BASE, operation_id="connectors.status", tags=["connectors"], dependencies=CUSTOM_READ,
             response_model=ConnectorStatus, responses=error_responses(401, 403, 404))
    def status(provider: str, p: Principal = Depends(gw.principal)):
        """Read connection state and the most recent successful import. No account credentials are returned."""
        return service.status(p, provider)

    @app.post(BASE + "/start", operation_id="connectors.start", tags=["connectors"], dependencies=CUSTOM_WRITE,
              response_model=ConnectorStatus, responses=failures)
    def start(provider: str, body: ConnectorStart, idempotency_key: IdempotencyKey, response: Response,
              p: Principal = Depends(gw.principal)):
        """Test a sealed API key, keep it in the gateway's encrypted store and run the first import."""
        return service.sync(p, provider, idempotency_key, sealed=body.sealed.model_dump(exclude_none=True),
                            source=body.source, on_replay=lambda: mark_replay(response))

    @app.post(BASE + "/sync", operation_id="connectors.sync", tags=["connectors"], dependencies=CUSTOM_WRITE,
              response_model=ConnectorStatus, responses=failures)
    def sync(provider: str, idempotency_key: IdempotencyKey, response: Response, p: Principal = Depends(gw.principal)):
        """Read the connected account and keep a private copy and newly imported tasks."""
        return service.sync(p, provider, idempotency_key,
                            on_replay=lambda: mark_replay(response))
