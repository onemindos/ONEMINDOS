# SPDX-License-Identifier: Apache-2.0
"""Map site configuration and asset locations (#651).

PUT /v1/assets/{id}/position stores one surveyed position per asset and publishes it on the asset subject
and into the asset-state bucket, so the Map's live asset feed (GET /v1/events?types=asset.*) draws it.
"""
import json

from fastapi import Depends, FastAPI
from sqlalchemy import select

from ..auth import Principal
from ..context import Gateway
from ..errors import ApiError, error_responses
from ..geo.positions import AssetId, AssetPosition, GeoObservation, current, observe
from ..geo.sites import GeoSite, SiteRow
from ..identity.scopes import register_route_scope

ORDER = 252
register_route_scope("GET,HEAD", r"/v1/sites", ("nodes:read",))
register_route_scope("POST", r"/v1/sites", ("geo:admin",))
register_route_scope("GET,HEAD", r"/v1/assets/[^/]+/position", ("nodes:read",))
register_route_scope("PUT", r"/v1/assets/[^/]+/position", ("geo:admin",))
ASSET_KV_BUCKET = "asset-state"  # jetstream.KV_BUCKETS["ONEMIND_ASSET_STATE"], read by fanout.AssetState


def register(app: FastAPI, gw: Gateway) -> None:
    def owner(p: Principal = Depends(gw.principal)) -> Principal:
        if not p.is_owner:
            gw.audit.append("authz.denied", p.as_dict(), None, {"attempted": "write geo records"})
            raise ApiError(403, "permission_denied", "Only an owner can write map records")
        return p

    @app.post("/v1/sites", tags=["geo"], operation_id="geo.create_site", status_code=201,
              responses=error_responses(401, 403, 409))
    def create_site(body: GeoSite, p: Principal = Depends(owner)) -> GeoSite:
        with gw.db.session.begin() as s:
            stmt = gw.db.insert()(SiteRow).values(id=body.id, record=body.model_dump())
            created = s.scalar(stmt.on_conflict_do_nothing(index_elements=["id"]).returning(SiteRow.id))
            if created is None:
                raise ApiError(409, "conflict", "Site ID already exists")
        gw.audit.append("geo.site_created", p.as_dict(), None, {"site_id": body.id})
        return body

    @app.get("/v1/sites", tags=["geo"], operation_id="geo.list_sites", responses=error_responses(401, 403))
    def list_sites(p: Principal = Depends(gw.principal)) -> list[GeoSite]:
        with gw.db.session() as s:
            sites = [GeoSite.model_validate(row) for row in s.scalars(select(SiteRow.record).order_by(SiteRow.id))]
        # The owner's address text is the owner's own data: other readers (family, guests, agents with
        # nodes:read) get the site without it. Its anchors still carry the position (flagged for the Map work).
        return sites if p.is_owner else [site.model_copy(update={"address": None}) for site in sites]

    def publish(pos: AssetPosition) -> None:
        """The subject for live listeners, and the asset-state bucket the Map's feed is built from (fanout.py).
        Best effort, like the bridges: the stored row is the record; NATS down never fails the owner's write."""
        envelope = pos.datapoint()
        data = json.dumps(envelope, separators=(",", ":")).encode()
        subject = envelope["nats_subject"]
        for target in (subject, f"$KV.{ASSET_KV_BUCKET}.{subject.removeprefix('onemind.asset.')}"):
            try:
                gw.bus.publish_threadsafe(target, data)
            except Exception:  # noqa: BLE001
                pass

    @app.put("/v1/assets/{id}/position", tags=["geo"], operation_id="geo.set_position",
             responses=error_responses(401, 403, 404, 409, 422), openapi_extra={"security": [{"bearer": ["geo:admin"]}]})
    def set_position(id: AssetId, body: GeoObservation, p: Principal = Depends(owner)) -> AssetPosition:
        """Place an asset on a surveyed site (metres in the site's frame); the gateway works out lat/lon from the
        site's anchors. An older observation than the stored one is 409, so a late retry never moves it back."""
        pos = observe(gw.db, id, body, gw.clock())
        gw.audit.append("geo.asset_positioned", p.as_dict(), None,
                        {"asset_id": id, "kind": body.kind, "site_id": body.site_id, "source": body.source})
        publish(pos)
        return pos

    @app.get("/v1/assets/{id}/position", tags=["geo"], operation_id="geo.get_position",
             responses=error_responses(401, 403, 404), openapi_extra={"security": [{"bearer": ["nodes:read"]}]})
    def get_position(id: AssetId, _: Principal = Depends(gw.principal)) -> AssetPosition:
        """The asset's newest stored position, with its age in seconds."""
        return current(gw.db, id, gw.clock())
