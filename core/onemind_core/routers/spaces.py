# SPDX-License-Identifier: Apache-2.0
"""Read or replace the signed-in person's Spaces document."""
import hashlib

from fastapi import Depends, FastAPI, Request, Response
from pydantic import ValidationError

from ..auth import Principal
from ..context import Gateway
from ..errors import ApiError, error_responses
from ..identity.scopes import register_route_scope
from ..spaces import SpacesDocument, SpacesStore, desktop_view

ORDER = 216
PATH = "/v1/me/spaces"
SECURITY = {"security": [{"bearer": ["*"]}]}
ETAG_HEADER = {"headers": {"ETag": {"schema": {"type": "string"}, "description": "The document revision."}}}

# Like /v1/me/home, the handler checks the caller is a person.
register_route_scope("GET,HEAD,PUT", PATH, None)


def etag(document: SpacesDocument, revision: int) -> str:
    digest = hashlib.sha256(document.model_dump_json().encode()).hexdigest()
    return f'"{revision}-{digest[:20]}"'


def send(response: Response, document: SpacesDocument, revision: int) -> SpacesDocument:
    response.headers["ETag"] = etag(document, revision)
    response.headers["Cache-Control"] = "no-store"
    return document


def stale() -> ApiError:
    return ApiError(412, "stale_precondition", "Spaces changed elsewhere; read them again", reason="etag_mismatch")


def register(app: FastAPI, gw: Gateway) -> None:
    spaces = SpacesStore(gw.db)

    def person(p: Principal = Depends(gw.principal)) -> Principal:
        if p.kind != "person":
            gw.audit.append("authz.denied", p.as_dict(), None, {"attempted": "me.spaces", "reason": "permission_denied"})
            raise ApiError(403, "permission_denied", "only a person has Spaces")
        return p

    @app.get(PATH, operation_id="me.spaces.get", tags=["me"], response_model=SpacesDocument,
             responses={200: ETAG_HEADER, **error_responses(401, 403)}, openapi_extra=SECURITY)
    def read(response: Response, p: Principal = Depends(person)) -> SpacesDocument:
        current, revision = spaces.get(p.id, role=p.role)
        return send(response, desktop_view(current, p.role, fresh=revision == 0), revision)

    @app.put(PATH, operation_id="me.spaces.save", tags=["me"], response_model=SpacesDocument,
             responses={200: ETAG_HEADER, **error_responses(401, 403, 412, 422, 428)},
             openapi_extra={**SECURITY, "parameters": [{"name": "If-Match", "in": "header", "required": True,
                                                        "schema": {"type": "string"},
                                                        "description": "The latest ETag from /v1/me/spaces."}]})
    def save(body: SpacesDocument, request: Request, response: Response, p: Principal = Depends(person)) -> SpacesDocument:
        """New or changed layouts accept at most eight windows. Existing larger layouts can be kept unchanged.

        A larger layout that is left out of the list is kept as well.
        """
        match = request.headers.get("If-Match")
        if match is None:
            raise ApiError(428, "conflict", "send the ETag you read in If-Match", reason="precondition_required")
        current, revision = spaces.get(p.id, role=p.role)
        if match.strip() != etag(desktop_view(current, p.role, fresh=revision == 0), revision):
            raise stale()
        try:
            document = body.preserve_saved_layouts(current)
        except ValidationError as error:
            if any(e["loc"][-1:] == ("saved_layouts",) for e in error.errors(include_input=False)):
                raise ApiError(422, "conflict", "A Space can keep up to nine saved layouts",
                               reason="invalid_saved_layout") from error
            raise ApiError(422, "conflict", "active_layout_id must reference a saved layout in this Space",
                           reason="invalid_saved_layout") from error
        if document.has_new_large_layout(current):
            raise ApiError(422, "conflict", "New or changed layouts can save up to eight windows",
                           reason="invalid_saved_layout")
        keep = {space.id for space in document.spaces}
        # Read the field set from the request body: the merged document always carries display_pins.
        pins = body.display_pins if "display_pins" in body.model_fields_set else current.display_pins
        missing = {key: space_id for key, space_id in pins.items() if space_id not in keep}
        if any(current.display_pins.get(key) != space_id for key, space_id in missing.items()):
            raise ApiError(422, "conflict", "display pins must reference existing spaces")
        # A layout editor may delete a Space while sending the pins it last read.
        document = document.model_copy(update={"display_pins": {key: space_id for key, space_id in pins.items() if key not in missing}})
        # An older client does not know the field: keep the person's saved choice.
        if "classic_desktop" not in body.model_fields_set:
            document = document.model_copy(update={"classic_desktop": current.classic_desktop})
        saved = spaces.save(p.id, document, gw.clock(), revision)
        if saved is None:
            raise stale()
        # Names and contents of a person's Spaces do not go into the audit log.
        gw.audit.append("spaces.updated", p.as_dict(), None, {"revision": revision + 1})
        return send(response, desktop_view(saved, p.role), revision + 1)
