# SPDX-License-Identifier: Apache-2.0
"""Accounts and connections (#775): a person's own API-key connections.

GET    /v1/connections                  a person: their connections, the providers, the stale window
POST   /v1/connections                  owner or adult: connect with a sealed key (201); agents refused
GET    /v1/connections/{id}             a person: one of their own (another person's is 404)
POST   /v1/connections/{id}/check       a person: check the key with its provider now
DELETE /v1/connections/{id}             a person: disconnect; the key and the record are deleted

Logic: connections/service.py. Keys are sealed to GET /v1/secrets/public-key, so this module comes
after secrets (ORDER 160), whose store key it shares.
"""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Header, Path
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from ..appsecrets.api import SealedInput
from ..auth import Principal
from ..connections.service import ConnectionsService
from ..connections.store import ConnectionsRepository
from ..context import Gateway
from ..errors import error_responses
from ..identity.scopes import register_route_scope
from ..jsonbody import JsonBody

ORDER = 161

# Self-service: the handlers check for a person and look records up by that person only. At module
# level, so creating the app twice does not grow the scope registry (#323).
register_route_scope("GET,HEAD,POST,DELETE", r"/v1/connections(/.*)?", None)

ConnectionId = Annotated[str, Path(min_length=1, max_length=40)]


class ConnectRequest(JsonBody):
    """Only a sealed key is accepted: a plaintext key would sit in proxy and client request logs."""

    model_config = ConfigDict(extra="forbid")
    provider: str = Field(min_length=1, max_length=40)
    label: str | None = Field(default=None, max_length=80)
    sealed: SealedInput


class Connection(BaseModel):
    id: str
    provider: str
    provider_name: str
    label: str
    state: Literal["live", "stale", "needs-sign-in"]
    created_at: str
    last_sync_at: str | None
    last_check_at: str | None
    last_error: str | None


class ConnectionProvider(BaseModel):
    id: str
    name: str


class Connections(BaseModel):
    connections: list[Connection]
    providers: list[ConnectionProvider]
    stale_after_s: int


class ConnectionRemoved(BaseModel):
    id: str
    removed: bool


def register(app: FastAPI, gw: Gateway) -> None:
    svc = ConnectionsService(ConnectionsRepository(gw.db), app.state.app_secrets.key, gw.audit, gw.clock)
    app.state.connections = svc
    principal = gw.principal
    tags = ["connections"]

    @app.get("/v1/connections", tags=tags, operation_id="connections.list", response_model=Connections,
             responses=error_responses(401, 403))
    def listing(p: Principal = Depends(principal)):
        return svc.listing(p)

    @app.post("/v1/connections", tags=tags, operation_id="connections.connect", status_code=201, response_model=Connection,
              responses={200: {"description": "Idempotent replay: the connection the first request made", "model": Connection},
                         **error_responses(401, 403, 409, 422)})
    def connect(body: ConnectRequest, p: Principal = Depends(principal),
                idempotency_key: str | None = Header(default=None, max_length=200)):
        con, created = svc.connect(p, body.provider, body.label, body.sealed.model_dump(exclude_none=True), idempotency_key)
        return JSONResponse(status_code=201 if created else 200, content=con)

    @app.get("/v1/connections/{connection_id}", tags=tags, operation_id="connections.get", response_model=Connection,
             responses=error_responses(401, 403, 404, 422))
    def status(connection_id: ConnectionId, p: Principal = Depends(principal)):
        return svc.get(p, connection_id)

    @app.post("/v1/connections/{connection_id}/check", tags=tags, operation_id="connections.check", response_model=Connection,
              responses=error_responses(401, 403, 404, 422))
    def check(connection_id: ConnectionId, p: Principal = Depends(principal)):
        return svc.check(p, connection_id)

    @app.delete("/v1/connections/{connection_id}", tags=tags, operation_id="connections.disconnect",
                response_model=ConnectionRemoved, responses=error_responses(401, 403, 404, 422))
    def disconnect(connection_id: ConnectionId, p: Principal = Depends(principal)):
        return svc.disconnect(p, connection_id)
