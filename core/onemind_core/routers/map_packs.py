# SPDX-License-Identifier: Apache-2.0
"""Gateway catalogue and byte ranges for installed basemap packs."""
from contextlib import nullcontext
from typing import Annotated

from fastapi import Depends, FastAPI, Header, Path, Query, Request
from fastapi.responses import StreamingResponse

from ..auth import Principal
from ..context import Gateway
from ..errors import ApiError, ErrorBody, error_responses
from ..geo.map_packs import (
    PACK_ID_PATTERN,
    Imports,
    MapPacks,
    MapSettings,
    Packs,
    Regions,
)
from ..geo.places import PlaceMatches, Places
from ..identity.scopes import register_route_scope
from .files import file_response

ORDER = 253

# Same read scope as Map sites (routers/geo.py).
register_route_scope("GET,HEAD", r"/v1/map/packs", ("nodes:read",))
register_route_scope("GET", r"/v1/map/packs/[^/]+/archive", ("nodes:read",))
register_route_scope("GET,HEAD", r"/v1/map/regions", ("nodes:read",))
register_route_scope("GET,HEAD", r"/v1/map/imports", ("nodes:read",))
register_route_scope("GET", r"/v1/map/packs/[^/]+/tak", ("nodes:read",))
register_route_scope("GET,HEAD", r"/v1/map/places", ("nodes:read",))

PackPath = Annotated[str, Path(max_length=64, json_schema_extra={"pattern": PACK_ID_PATTERN})]
ArchiveRange = Annotated[str | None, Header(alias="Range", max_length=256)]
ARCHIVE_CONTENT = {"application/octet-stream": {"schema": {"type": "string", "format": "binary"}}}


def register(app: FastAPI, gw: Gateway) -> None:
    service = MapPacks(gw, gw.settings.section(MapSettings))
    app.state.map_packs = service
    places = Places(service.settings.places_index)
    app.state.map_places = places

    @app.get("/v1/map/places", tags=["map"], operation_id="map.places_search",
             openapi_extra={"security": [{"bearer": ["nodes:read"]}]},
             response_model_exclude_unset=False, responses=error_responses(401, 403, 422, 503))
    def search_places(q: Annotated[str, Query(min_length=1, max_length=256)],
                      _: Principal = Depends(gw.principal),
                      limit: Annotated[int, Query(ge=1, le=20, alias="max")] = 5) -> PlaceMatches:
        """Find a typed town or city on this box, offline (GeoNames index in the image). City-level positions only:
        no street index exists on the box yet. Nothing is sent to an outside service. `max` caps the matches (1-20): a
        bounded search, not a paged list, so it takes no `limit` or `cursor` (contract §12.1 paging is for lists)."""
        return places.search(q, limit)

    @app.get("/v1/map/packs", tags=["map"], operation_id="map.packs_list",
             response_model_exclude_unset=True, responses=error_responses(401, 403, 404, 409, 422, 503))
    def list_packs(_: Principal = Depends(gw.principal),
                   region: Annotated[str | None, Query(pattern=PACK_ID_PATTERN, max_length=64)] = None) -> Packs:
        """List installed packs and optionally preview a region from the signed catalogue."""
        return service.list(region)

    @app.get("/v1/map/regions", tags=["map"], operation_id="map.regions_list",
             openapi_extra={"security": [{"bearer": ["nodes:read"]}]},
             response_model_exclude_unset=True, responses=error_responses(401, 403))
    def list_regions(_: Principal = Depends(gw.principal)) -> Regions:
        """The signed catalogue of regions this box can add, or why it has none (state not_configured)."""
        return service.regions()

    @app.get("/v1/map/imports", tags=["map"], operation_id="map.imports_list",
             openapi_extra={"security": [{"bearer": ["nodes:read"]}]},
             responses=error_responses(401, 403, 409, 503))
    def list_imports(p: Principal = Depends(gw.principal)) -> Imports:
        """Map files the owner copied into the .incoming folder of the packs volume, each checked."""
        if not p.is_owner:
            gw.audit.append("authz.denied", p.as_dict(), None,
                            {"attempted": "list map files to import", "reason": "permission_denied"})
            raise ApiError(403, "permission_denied", "Only an owner can see the files waiting to be imported")
        return service.imports()

    def open_pack(pack_id: PackPath, _: Principal = Depends(gw.principal)):
        # Keep the descriptor in the request dependency so it closes even on a disconnected stream.
        with service.open_archive(pack_id) as opened:
            yield opened

    @app.get("/v1/map/packs/{pack_id}/archive", tags=["map"], operation_id="map.pack_archive",
             openapi_extra={"security": [{"bearer": ["nodes:read"]}]},
             response_class=StreamingResponse, responses={
                 200: {"description": "Installed PMTiles archive", "content": ARCHIVE_CONTENT},
                 206: {"description": "Partial content (Range)", "content": ARCHIVE_CONTENT},
                 416: {"description": "Range not satisfiable", "model": ErrorBody},
                 **error_responses(401, 403, 404, 422, 503),
             })
    def pack_archive(request: Request, opened=Depends(open_pack, scope="request"),
                     _range: ArchiveRange = None):
        fd, stat, digest = opened
        return file_response(request, nullcontext((fd, stat, "archive.pmtiles")), inline=False,
                             cache="private, no-cache, no-transform", etag=f'"{digest}"')

    def open_tak(pack_id: PackPath, _: Principal = Depends(gw.principal)):
        with service.open_tak(pack_id) as opened:
            yield opened

    @app.get("/v1/map/packs/{pack_id}/tak", tags=["map"], operation_id="map.pack_tak",
             openapi_extra={"security": [{"bearer": ["nodes:read"]}]},
             response_class=StreamingResponse, responses={
                 200: {"description": "TAK data package (MBTiles) exported from the pack", "content": ARCHIVE_CONTENT},
                 206: {"description": "Partial content (Range)", "content": ARCHIVE_CONTENT},
                 416: {"description": "Range not satisfiable", "model": ErrorBody},
                 **error_responses(401, 403, 404, 422, 503),
             })
    def pack_tak(request: Request, opened=Depends(open_tak, scope="request"), _range: ArchiveRange = None):
        return file_response(request, nullcontext(opened), inline=False, cache="private, no-cache, no-transform")
