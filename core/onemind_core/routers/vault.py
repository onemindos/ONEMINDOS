# SPDX-License-Identifier: Apache-2.0
"""Vault metadata and sealed credential changes for the owner of the box."""

from typing import Annotated

from fastapi import Depends, FastAPI, Header, Query, Request, Response
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from ..apimodels import Action
from ..appsecrets.crypto import VAULT_NAMESPACE
from ..auth import Principal
from ..appsecrets.api import SealedInput
from ..builtin_apps.vault.importer import TYPE as IMPORT_TYPE, VaultImport
from ..builtin_apps.vault.service import KEY, TYPE, CredentialChange, Name, Vault
from ..context import Gateway
from ..errors import ApiError, error_responses
from ..identity.scopes import register_route_scope
from ..ledger import utc
from .builtin_apps import PAGE_HEADERS, page

ORDER = 161
PATH = "/v1/vault/credentials"
SCOPE = ("actions:approve",)
SECURITY = {"security": [{"bearer": list(SCOPE)}]}
IMPORTS = "/v1/vault/imports"
register_route_scope("GET,HEAD,POST", PATH, SCOPE)
register_route_scope("POST", IMPORTS, SCOPE)


class VaultCredential(BaseModel):
    name: str
    version: int
    updated_at: AwareDatetime


class VaultImportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sealed: list[SealedInput] = Field(min_length=1, max_length=64, description=(
        "The CSV export in order, each part sealed to GET /v1/secrets/public-key with the context "
        "onemind/app-secrets/@vault/import/<index> (index from 0). It is read on the box and never stored as a file."))
    job_id: str | None = Field(default=None, max_length=40, description="The caller's Move to OneMind job, to count it there")


def register(app: FastAPI, gw: Gateway) -> None:
    service = Vault(gw, app.state.app_secrets)
    gw.actions.register_type(TYPE, service.action())
    importer = VaultImport(gw, app.state.app_secrets, lambda: getattr(app.state, "move_in", None))
    gw.actions.register_type(IMPORT_TYPE, importer.action())

    def owner(p: Principal = Depends(gw.principal)) -> Principal:
        if not p.is_owner:
            gw.audit.append("authz.denied", p.as_dict(), None, {"attempted": "open Vault", "reason": "permission_denied"})
            raise ApiError(403, "permission_denied", "Only an owner may open Vault")
        return p

    @app.get(PATH, operation_id="vault.list", tags=["secrets"], openapi_extra=SECURITY,
             response_model=list[VaultCredential], responses={200: {"headers": PAGE_HEADERS}, **error_responses(401, 403, 422)})
    def list_credentials(request: Request, response: Response, _: Principal = Depends(owner),
                         limit: int = Query(50, ge=1, le=100), cursor: Name | None = None):
        response.headers["Cache-Control"] = "no-store"
        rows = (VaultCredential(name=name, version=version, updated_at=utc(at))
                for name, version, at in service.repo.metadata(VAULT_NAMESPACE, KEY, cursor or "", limit + 1))
        return page(request, response, rows, limit, lambda credential: credential.name)

    @app.post(PATH, operation_id="vault.request_change", tags=["secrets"], openapi_extra=SECURITY, status_code=202,
              response_model=Action, responses={200: {"model": Action}, **error_responses(401, 403, 409, 422)})
    def request_change(body: CredentialChange, response: Response,
                       key: Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=200)],
                       p: Principal = Depends(owner)):
        action, created = service.request(p, body, key)
        response.headers["Cache-Control"] = "no-store"
        response.headers["Location"] = f"/v1/actions/{action['id']}"
        if not created:
            response.status_code = 200
        return action

    @app.post(IMPORTS, operation_id="vault.request_import", tags=["secrets"], openapi_extra=SECURITY, status_code=202,
              response_model=Action, responses={200: {"model": Action}, **error_responses(401, 403, 409, 413, 422)})
    def request_import(body: VaultImportRequest, response: Response,
                       key: Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=200)],
                       p: Principal = Depends(owner)):
        """Passwords from a Chrome, Apple, Bitwarden or 1Password CSV export, as one request the owner approves."""
        action, created = importer.request(p, [s.model_dump(exclude_none=True) for s in body.sealed], body.job_id, key)
        response.headers["Cache-Control"] = "no-store"
        response.headers["Location"] = f"/v1/actions/{action['id']}"
        if not created:
            response.status_code = 200
        return action
