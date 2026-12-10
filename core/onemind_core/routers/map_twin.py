# SPDX-License-Identifier: Apache-2.0
"""The map twin: GET /v1/map/twin, PUT and DELETE /v1/map/twin/places/{key}, GET and PUT /v1/me/map-scenes.

The owner says where the box, a joined node or a machine is (a position kept on this box only; the Map labels it as
placed by the owner). Anyone who may read the node list reads the placements; only an owner writes them. Scenes are one
person's saved Map views: a person reads and replaces only their own."""
from typing import Annotated

from fastapi import Depends, FastAPI, Path, Response

from ..auth import Principal
from ..context import Gateway
from ..errors import ApiError, error_responses
from ..identity.scopes import register_route_scope
from ..maptwin import PLACE_KEY_RE, MapTwin, MapTwinStore, PlaceBody, SceneDocument, TwinPlace

ORDER = 254
SECURITY = {"security": [{"bearer": ["*"]}]}
READ = {"security": [{"bearer": ["nodes:read"]}]}
ADMIN = {"security": [{"bearer": ["geo:admin"]}]}

register_route_scope("GET,HEAD", r"/v1/map/twin", ("nodes:read",))
register_route_scope("PUT,DELETE", r"/v1/map/twin/places/.+", ("geo:admin",))
# Like /v1/me/spaces, the handler checks the caller is a person.
register_route_scope("GET,HEAD,PUT", r"/v1/me/map-scenes", None)


def register(app: FastAPI, gw: Gateway) -> None:
    store = MapTwinStore(gw.db)

    def owner(p: Principal = Depends(gw.principal)) -> Principal:
        if not p.is_owner:
            gw.audit.append("authz.denied", p.as_dict(), None, {"attempted": "place on the map"})
            raise ApiError(403, "permission_denied", "Only an owner can place things on the map")
        return p

    def person(p: Principal = Depends(gw.principal)) -> Principal:
        if p.kind != "person":
            gw.audit.append("authz.denied", p.as_dict(), None, {"attempted": "me.map_scenes", "reason": "permission_denied"})
            raise ApiError(403, "permission_denied", "only a person has map scenes")
        return p

    @app.get("/v1/map/twin", tags=["geo"], operation_id="map.twin_get", response_model=MapTwin,
             responses=error_responses(401, 403), openapi_extra=READ)
    def twin(_: Principal = Depends(gw.principal)) -> MapTwin:
        """Where the owner placed the box and its joined machines. Empty until the owner places something."""
        return MapTwin(places=store.places())

    @app.put("/v1/map/twin/places/{key}", tags=["geo"], operation_id="map.twin_place", response_model=TwinPlace,
             responses=error_responses(401, 403, 409, 422), openapi_extra=ADMIN)
    def place(body: PlaceBody, key: Annotated[str, Path(pattern=PLACE_KEY_RE.pattern)], p: Principal = Depends(owner)) -> TwinPlace:
        """Set where `box`, `node:<id>` or `machine:<name>` is. The owner's word, not a measurement."""
        saved = store.place(key, body, p.id, gw.clock())
        if saved is None:
            raise ApiError(409, "conflict", "This item already has a map position", reason="map_position_exists")
        gw.audit.append("map.twin_placed", p.as_dict(), None, {"key": key})  # the position itself stays out of the log
        return saved

    @app.delete("/v1/map/twin/places/{key}", tags=["geo"], operation_id="map.twin_unplace", status_code=204,
                responses=error_responses(401, 403, 404), openapi_extra=ADMIN)
    def unplace(key: Annotated[str, Path(pattern=PLACE_KEY_RE.pattern)], p: Principal = Depends(owner)) -> Response:
        if not store.unplace(key):
            raise ApiError(404, "not_found", "nothing is placed there")
        gw.audit.append("map.twin_unplaced", p.as_dict(), None, {"key": key})
        return Response(status_code=204)

    @app.get("/v1/me/map-scenes", tags=["me"], operation_id="me.map_scenes_get", response_model=SceneDocument,
             responses=error_responses(401, 403), openapi_extra=SECURITY)
    def scenes(response: Response, p: Principal = Depends(person)) -> SceneDocument:
        response.headers["Cache-Control"] = "no-store"
        return store.scenes(p.id)

    @app.put("/v1/me/map-scenes", tags=["me"], operation_id="me.map_scenes_save", response_model=SceneDocument,
             responses=error_responses(401, 403, 422), openapi_extra=SECURITY)
    def save_scenes(body: SceneDocument, response: Response, p: Principal = Depends(person)) -> SceneDocument:
        """Replace this person's saved Map scenes (at most 24). Names stay out of the audit log."""
        saved = store.save_scenes(p.id, body, gw.clock())
        gw.audit.append("map.scenes_saved", p.as_dict(), None, {"count": len(saved.scenes)})
        response.headers["Cache-Control"] = "no-store"
        return saved
