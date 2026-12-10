# SPDX-License-Identifier: Apache-2.0
"""UMB-P07 (#144): `/v1/me/home`, the caller's own Home document (docs/umbrel2/desktop-ui.md §4.3).

A person reads and writes only their own document. A write is a direct self write (API.md P3), audited as
`home.updated` with the names of the changed fields (never their values, so link names and addresses are not logged). `If-Match` is required on a write.
"""
from fastapi import Depends, FastAPI, Request, Response

from ..auth import Principal
from ..context import Gateway
from ..errors import ApiError, error_responses
from ..home import (HomeBody, HomeService, HomeView, drop_invisible, etag_of, item_ids, link_ids, normalise)
from ..identity.scopes import register_route_scope

# Route order in the app and in /openapi.json (routers/__init__.py).
ORDER = 215

# Self-service like /v1/auth/*: the handler checks the caller is a person.
register_route_scope("GET,HEAD,PUT", r"/v1/me/home", None)


def register(app: FastAPI, gw: Gateway) -> None:
    svc = HomeService(gw.db)
    app.state.home = svc

    def person(p: Principal = Depends(gw.principal)) -> Principal:
        if p.kind != "person":
            gw.audit.append("authz.denied", p.as_dict(), None, {"attempted": "me.home", "reason": "permission_denied"})
            raise ApiError(403, "permission_denied", "only a person has a Home")
        return p

    def visible_fn(request: Request, p: Principal, links: frozenset[str] = frozenset()):
        apps = gw.catalog.load()
        nodes = {n["node_id"] for n in gw.registry.list()}
        off = gw.disabled_apps()  # a switched-off app has no dock tile

        def visible(item: str) -> bool:
            kind, _, ident = item.partition(":")
            if kind == "app":
                return ident in apps and ident not in off and all(f(request, p, ident) for f in gw.app_filters)
            if kind == "node":
                return ident in nodes
            if kind == "link":
                return item in links  # a link exists only because this person's own document defines it
            return kind == "sys"

        return visible

    def available_defaults(choices: dict[str, str], visible) -> dict[str, str]:
        if not choices:
            return {}
        apps = gw.catalog.load()
        states = gw.repo.list_app_states()
        allowed = {}
        for purpose, app_id in choices.items():
            state = states.get(app_id)
            entry = apps.get(app_id)
            if entry is None or not state or state.status != "installed" or not visible(f"app:{app_id}"):
                continue
            app = entry.summary()
            if app["web_port"] and purpose == ("browser" if app["browser"] else app["category"]):
                allowed[purpose] = app_id
        return allowed

    def resolved(request: Request, p: Principal, stored: dict | None) -> dict:
        doc = stored or HomeBody().model_dump()
        doc = normalise(doc, owner=p.is_owner)
        doc.setdefault("links", [])
        doc.setdefault("dock_customized", None)
        visible = visible_fn(request, p, frozenset(link_ids(doc)))
        doc["default_apps"] = available_defaults(doc.get("default_apps", {}), visible)
        return drop_invisible(doc, visible)

    def send(response: Response, doc: dict) -> dict:
        response.headers["ETag"] = etag_of(doc)
        response.headers["Cache-Control"] = "no-store"
        return doc

    @app.get("/v1/me/home", operation_id="me.home.get", tags=["me"], response_model=HomeView,
             responses=error_responses(401, 403))
    def read(request: Request, response: Response, p: Principal = Depends(person)):
        return send(response, resolved(request, p, svc.stored(p.id)))

    @app.put("/v1/me/home", operation_id="me.home.save", tags=["me"], response_model=HomeView,
             responses=error_responses(401, 403, 412, 422, 428),
             # Keep the handler's 428 for a missing header, rather than FastAPI's validation 422.
             openapi_extra={"parameters": [{"name": "If-Match", "in": "header", "required": True,
                                            "schema": {"type": "string"},
                                            "description": "The ETag read from GET /v1/me/home."}]})
    def save(body: HomeBody, request: Request, response: Response, p: Principal = Depends(person)):
        match = request.headers.get("if-match")
        if match is None:
            raise ApiError(428, "conflict", "send the ETag you read in If-Match", reason="precondition_required")
        before = svc.stored(p.id)
        current = resolved(request, p, before)
        if match.strip() != "*" and match.strip().removeprefix("W/") != etag_of(current):
            raise ApiError(412, "stale_precondition", "Home changed elsewhere; read it again", reason="etag_mismatch")
        doc = normalise(body.model_dump(exclude={"updated_at"}), owner=p.is_owner)
        visible = visible_fn(request, p, frozenset(link_ids(doc)))
        if "recent" not in body.model_fields_set:
            # Older clients replace the document without knowing its history field.
            doc["recent"] = [item for item in current["recent"] if visible(item)]
        if "dock_customized" not in body.model_fields_set:
            doc["dock_customized"] = current["dock_customized"]
        # A stored id must never reveal an app this person may not see: refuse it, as if it did not exist.
        bad = [i for i in item_ids(doc) if not visible(i)]
        if bad:
            raise ApiError(422, "conflict", "unknown or hidden item: " + ", ".join(sorted(set(bad))), reason="unknown_item")
        prior_layout = (before or {}).get("dashboard_layout")
        if "dashboard_layout" not in body.model_fields_set or doc["dashboard_layout"] == current["dashboard_layout"]:
            # An older client omits the layout and an unrelated write may echo the filtered view.
            # Neither action removes stored tiles or pins for an app that is temporarily hidden.
            doc["dashboard_layout"] = prior_layout
        if "default_apps" not in body.model_fields_set:
            doc["default_apps"] = current["default_apps"]  # older clients do not send this field
        elif available_defaults(doc["default_apps"], visible) != doc["default_apps"]:
            raise ApiError(422, "conflict", "app unavailable for this purpose", reason="unknown_item")
        previous = {**current, "dashboard_layout": prior_layout}
        changed = sorted(k for k in doc if k != "updated_at" and doc[k] != previous.get(k))
        stored = svc.save(p.id, doc, gw.clock(), current.get("updated_at"))
        if stored is None:
            raise ApiError(412, "stale_precondition", "Home changed elsewhere; read it again", reason="etag_mismatch")
        gw.audit.append("home.updated", p.as_dict(), None, {"changed": changed})
        return send(response, drop_invisible(stored, visible))
