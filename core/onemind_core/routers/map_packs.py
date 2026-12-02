# SPDX-License-Identifier: Apache-2.0
"""Gateway catalogue and byte ranges for installed basemap packs."""
from contextlib import nullcontext
from typing import Annotated

from fastapi import Depends, FastAPI, Header, Path, Query, Request
from fastapi.responses import StreamingResponse

from ..auth import Principal
from ..context import Gateway
from ..errors import ErrorBody, error_responses
from ..geo.map_packs import PACK_ID_PATTERN, MapPacks, MapSettings, Packs
from ..identity.scopes import register_route_scope
from .files import file_response

ORDER = 253

# Same read scope as Map sites (routers/geo.py).
register_route_scope("GET,HEAD", r"/v1/map/packs", ("nodes:read",))
register_route_scope("GET", r"/v1/map/packs/[^/]+/archive", ("nodes:read",))
register_route_scope("GET", r"/v1/map/packs/[^/]+/tak", ("nodes:read",))

PackPath = Annotated[str, Path(max_length=64, json_schema_extra={"pattern": PACK_ID_PATTERN})]
ArchiveRange = Annotated[str | None, Header(alias="Range", max_length=256)]
ARCHIVE_CONTENT = {"application/octet-stream": {"schema": {"type": "string", "format": "binary"}}}


def register(app: FastAPI, gw: Gateway) -> None:
    service = MapPacks(gw, gw.settings.section(MapSettings))
    app.state.map_packs = service

    @app.get("/v1/map/packs", tags=["map"], operation_id="map.packs_list",
             response_model_exclude_unset=True, responses=error_responses(401, 403, 404, 409, 422, 503))
    def list_packs(_: Principal = Depends(gw.principal),
                   region: Annotated[str | None, Query(pattern=PACK_ID_PATTERN, max_length=64)] = None) -> Packs:
        """List installed packs and optionally preview a region from the signed catalogue."""
        return service.list(region)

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
