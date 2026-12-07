# SPDX-License-Identifier: Apache-2.0
"""Owner-only recovery bundle export, download, inspect and approved import (BOX-EXPORT-IMPORT.md §9)."""

import base64
import binascii
import secrets
from typing import Annotated

from fastapi import Depends, FastAPI, Header, Path
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from ..apimodels import Action
from ..auth import Principal
from ..boxbundle.manifest import BundleRefused, sha256
from ..boxbundle.recovery import MAX_BUNDLE, BoxBundles
from ..boxbundle.sovereign import KEY
from ..context import Gateway
from ..errors import ApiError, error_responses
from ..identity.scopes import register_route_scope
from ..jsonbody import JsonBody

ORDER = 295  # after backups (the kit and the export key) and config
SECURITY = {"security": [{"bearer": ["*"]}]}
TAGS = ["box"]
ACTION_ID = r"^[A-Za-z0-9-]{1,64}$"
for method, path in (("GET", r"/v1/box/bundle/preview"), ("POST", r"/v1/box/exports"),
                     ("GET", r"/v1/box/exports/[^/]+/file"), ("POST", r"/v1/box/imports(/inspect)?")):
    register_route_scope(method, path, ("*",))

Passphrase = Annotated[str, Field(min_length=12, max_length=1024, json_schema_extra={"writeOnly": True})]
RecoveryKey = Annotated[str, Field(pattern=KEY, json_schema_extra={"writeOnly": True})]


class BoxExportBody(JsonBody):
    model_config = ConfigDict(extra="forbid")
    recovery_key: RecoveryKey
    passphrase: Passphrase | None = Field(default=None, description="Optional second way to open the file.")
    reason: str | None = Field(default=None, max_length=500)


class BoxBundleBody(JsonBody):
    model_config = ConfigDict(extra="forbid")
    bundle: str = Field(min_length=1, max_length=(MAX_BUNDLE * 4) // 3 + 4, description="The .omb file, base64.")
    root_fingerprint: str | None = Field(default=None, pattern="^[a-f0-9]{64}$",
                                         description="Printed with the recovery kit; this box's own root if omitted.")
    recovery_key: RecoveryKey | None = None
    passphrase: Passphrase | None = None


class BoxImportBody(BoxBundleBody):
    sections: list[str] = Field(default_factory=lambda: ["box", "updates"], min_length=1, max_length=2)
    reason: str | None = Field(default=None, max_length=500)


class BundlePreview(BaseModel):
    layers: list[dict]
    excluded: list[dict]
    not_yet: list[str] = Field(description="Layers this box cannot export yet.")


class BundleFile(BaseModel):
    filename: str
    sha256: str
    size: int
    bundle: str = Field(description="The sealed .omb file, base64. It opens only with the kit or the passphrase.")


class BundleInspection(BaseModel):
    bundle_sha256: str
    source: dict
    layers: list[dict]
    unknown_layers: list[str]
    excluded: list[dict]
    skipped: list[str]
    plan: list[dict]


def register(app: FastAPI, gw: Gateway) -> None:
    bundles = BoxBundles(gw, app.state.backups)
    app.state.box_bundles = bundles

    def owner(p: Principal = Depends(gw.principal)) -> Principal:
        if not p.is_owner:
            gw.audit.append("authz.denied", p.as_dict(), None,
                            {"attempted": "box bundle", "reason": "permission_denied"})
            raise ApiError(403, "permission_denied", "box bundles are the owner's alone")
        return p

    def raw(body: BoxBundleBody) -> bytes:
        try:
            return base64.b64decode(body.bundle, validate=True)
        except (binascii.Error, ValueError):
            raise ApiError(422, "conflict", "bundle must be base64") from None

    def filed(action: dict, created: bool) -> JSONResponse:
        headers = {"Location": f"/v1/actions/{action['id']}", "Cache-Control": "no-store"}
        if not created:
            headers["OneMind-Idempotent-Replay"] = "true"
        return JSONResponse(status_code=202, content=action, headers=headers)

    Idem = Annotated[str | None, Header(alias="Idempotency-Key", min_length=1, max_length=200)]

    @app.get("/v1/box/bundle/preview", operation_id="box.bundle.preview", tags=TAGS, response_model=BundlePreview,
             responses=error_responses(401, 403, 409), openapi_extra=SECURITY)
    def preview(_: Principal = Depends(owner)):
        """What a recovery bundle export would hold now: layers, sizes and what is left out. Writes nothing."""
        try:
            return bundles.preview()
        except BundleRefused:
            raise ApiError(409, "conflict", "box settings did not pass the bundle checks") from None

    @app.post("/v1/box/exports", operation_id="box.exports.request", tags=TAGS, status_code=202, response_model=Action,
              responses=error_responses(401, 403, 409, 422), openapi_extra=SECURITY)
    def request_export(body: BoxExportBody, p: Principal = Depends(owner), idem: Idem = None):
        """File an owner approval to seal a recovery bundle for download. The kit key is held in memory only."""
        action, created = bundles.request_export(p, body.recovery_key, body.passphrase,
                                                 idem or "auto:" + secrets.token_hex(16), body.reason)
        return filed(action, created)

    @app.get("/v1/box/exports/{export_id}/file", operation_id="box.exports.file", tags=TAGS, response_model=BundleFile,
             responses=error_responses(401, 403, 404), openapi_extra=SECURITY)
    def export_file(export_id: Annotated[str, Path(pattern=ACTION_ID)], p: Principal = Depends(owner)):
        """Download an approved export's sealed file, once, within an hour."""
        bundle, filename = bundles.take_file(p, export_id)
        content = BundleFile(filename=filename, sha256=sha256(bundle), size=len(bundle),
                             bundle=base64.b64encode(bundle).decode("ascii"))
        return JSONResponse(content=content.model_dump(), headers={"Cache-Control": "no-store"})

    @app.post("/v1/box/imports/inspect", operation_id="box.imports.inspect", tags=TAGS, response_model=BundleInspection,
              responses=error_responses(401, 403, 413, 422), openapi_extra=SECURITY)
    def inspect(body: BoxBundleBody, _: Principal = Depends(owner)):
        """Open a bundle in memory, check it and show what an import would change. Writes nothing."""
        opened = bundles.open(raw(body), body.root_fingerprint, body.recovery_key, body.passphrase)
        return JSONResponse(content=bundles.inspect(opened), headers={"Cache-Control": "no-store"})

    @app.post("/v1/box/imports", operation_id="box.imports.request", tags=TAGS, status_code=202, response_model=Action,
              responses=error_responses(401, 403, 409, 413, 422, 429), openapi_extra=SECURITY)
    def request_import(body: BoxImportBody, p: Principal = Depends(owner), idem: Idem = None):
        """File a plan-bound box.import approval for the chosen sections. Nothing changes until the owner approves."""
        opened = bundles.open(raw(body), body.root_fingerprint, body.recovery_key, body.passphrase)
        action, created = bundles.request_import(p, opened, body.sections, idem or "auto:" + secrets.token_hex(16),
                                                 body.reason)
        return filed(action, created)
