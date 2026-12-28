# SPDX-License-Identifier: Apache-2.0
"""Read and save only the signed-in person's Home pages."""

import hashlib
import json
from functools import cached_property
from uuid import UUID

from fastapi import Depends, FastAPI, Request, Response
from pydantic import ValidationError

from ..auth import Principal
from ..context import Gateway
from ..errors import ApiError, error_responses
from ..files.access import parse_root
from ..files.errors import FilesError
from ..files.paths import split_path
from ..home_pages import (
    FileCardRef, HomePage, HomePageCard, HomePagesDocument, HomePagesStore, HomePagesView,
    MachineCardRef, NoteCardRef, compose,
)
from ..identity import ctx_of
from ..identity.scopes import ALL, has_any, register_route_scope, required_scopes, role_scopes

ORDER = 347  # Files, Machines, built-in records and the surface registry are mounted.
PATH = "/v1/me/home/pages"
# Like /v1/me/spaces, the handler checks the caller: a person, with their own sign-in or a token that holds "*".
register_route_scope("GET,HEAD,PUT", PATH, None)
ETAG_HEADER = {"headers": {"ETag": {"schema": {"type": "string"}, "description": "Personal page version"}}}
SECURITY = {"security": [{"bearer": ["*"]}]}
# These native Settings entries have no manifest. Their data uses the same self-service routes.
NATIVE_SURFACES = {"desktop": "/v1/me/spaces", "home": "/v1/me/home", "settings": "/v1/me/home",
                   "files": "/v1/files/roots", "machines": "/v1/machines", "apps": "/v1/apps",
                   "approvals": "/v1/actions", "activity": "/v1/events", "users": "/v1/users",
                   "network": "/v1/mesh/devices", "backups": "/v1/backups/status"}
NATIVE_SETTINGS = {"appearance": "/v1/me/home", "desktop": "/v1/me/spaces"}


class CardAccess:
    def __init__(self, request: Request, person: Principal, gw: Gateway, links: frozenset[str],
                 *, quiet_files: bool = False):
        self.request, self.person, self.gw, self.links = request, person, gw, links
        self.app = request.app
        self.quiet_files = quiet_files
        auth = ctx_of(request)
        self.scopes = auth.scopes if auth is not None else role_scopes(person.role)

    @cached_property
    def disabled(self) -> set[str]:
        return self.gw.disabled_apps()

    @cached_property
    def apps(self) -> dict:
        return self.gw.catalog.load()

    @cached_property
    def states(self) -> dict:
        return self.gw.repo.list_app_states()

    @cached_property
    def surfaces(self) -> dict:
        return self.app.state.surfaces.view(self.app_visible)

    def app_visible(self, app_id: str) -> bool:
        return app_id not in self.disabled and all(f(self.request, self.person, app_id) for f in self.gw.app_filters)

    def route(self, path: str) -> bool:
        required = required_scopes("GET", path)
        owner = self.app.state.builtins.owner_of(path)
        return (required is None or has_any(self.scopes, required)) and (owner is None or self.app_visible(owner.id))

    def builtin(self, app_id: str) -> bool:
        if not self.route("/v1/builtin-apps"):
            return False
        registry = self.app.state.builtin_apps
        entry = registry.registry.get(app_id)
        if entry is not None:
            return registry.allows(entry, self.request, self.person)
        return any(app["id"] == app_id and app["origin"] == "builtin" for app in self.surfaces["apps"])

    def market(self, app_id: str) -> bool:
        state = self.states.get(app_id)
        return (self.route("/v1/apps") and app_id in self.apps and self.app_visible(app_id)
                and state is not None and state.status == "installed")

    def node(self, node_id: str) -> bool:
        return self.route("/v1/nodes") and self.gw.registry.get(node_id) is not None

    def screen(self, ident: str) -> bool:
        path = NATIVE_SURFACES.get(ident)
        if path is not None and not self.route(path):
            return False
        descriptors = self.app.state.builtins.descriptors
        if ident in descriptors or ident in self.app.state.builtin_apps.registry:
            return self.builtin(ident)
        owners = [app_id for app_id, d in descriptors.items() if d.spec["phone"].get("screen") == ident]
        return not owners or any(self.builtin(app_id) for app_id in owners)

    def settings(self, ident: str) -> bool:
        path = NATIVE_SETTINGS.get(ident)
        if path is not None and not self.route(path):
            return False
        pages = [
            (app_id, page["source"]) for app_id, d in self.app.state.builtins.descriptors.items()
            for page in d.spec.get("settingsPages", []) if page["id"] == ident
        ]
        if pages:
            return any(self.builtin(app_id) and source.startswith("GET ") and self.route(source[4:])
                       for app_id, source in pages)
        return self.screen(ident)

    def widget(self, card_id: str) -> bool:
        kind, _, ident = card_id.partition(":")
        if kind == "app":
            return self.market(ident)
        if kind == "node":
            return self.node(ident)
        if kind == "link":
            return ident in self.links
        return kind == "sys" and self.screen(ident)

    def reference(self, card: HomePageCard) -> bool:
        ref = card.reference
        if ref is None:
            return True
        if isinstance(ref, FileCardRef):
            if not self.route("/v1/files/stat"):
                return False
            files = self.app.state.files_service
            try:
                if self.quiet_files and not files.access(
                    self.person, parse_root(ref.location.root), split_path(ref.location.path)
                ).read:
                    return False
                with files.open_file(self.person, ref.location.root, ref.location.path):
                    return True
            except FilesError:
                return False
        if isinstance(ref, NoteCardRef):
            if not self.route(f"/v1/builtin-apps/notes/records/{ref.id}"):
                return False
            records = self.app.state.builtin_apps
            try:
                entry = records.entry("notes", self.request, self.person)
                records.records.current(entry, UUID(ref.id), self.person)
            except ApiError:
                return False
            return True
        if isinstance(ref, MachineCardRef):
            kind, _, key = ref.id.partition(":")
            if kind == "vm":
                return self.route("/v1/machines") and self.app.state.machines.repo.get(key) is not None
            if kind == "hub":
                return self.route("/v1/nodes") and key == self.gw.settings.node_id
            return self.node(key)
        if ref.kind == "app":
            return self.market(ref.id)
        if ref.kind == "builtin":
            return self.builtin(ref.id)
        if ref.kind == "settings":
            return self.settings(ref.id)
        return self.screen(ref.id)

    def card(self, card: HomePageCard) -> bool:
        return self.widget(card.id) if card.is_widget else self.reference(card)


def etag(person_id, revision, widgets) -> str:
    version = json.dumps([person_id, revision, sorted({widget.id for widget in widgets})], separators=(",", ":"))
    return '"' + hashlib.sha256(version.encode()).hexdigest()[:32] + '"'


def stale() -> ApiError:
    return ApiError(412, "stale_precondition", "Home changed elsewhere. Read the latest pages and retry.",
                    reason="etag_mismatch")


def invalid_card() -> ApiError:
    return ApiError(422, "conflict", "A Home card is unavailable", reason="unknown_item")


def register(app: FastAPI, gw: Gateway) -> None:
    store = HomePagesStore(gw.db)

    def person(request: Request, p: Principal = Depends(gw.principal)) -> Principal:
        if p.kind != "person":
            gw.audit.append("authz.denied", p.as_dict(), None,
                            {"attempted": "me.home.pages", "reason": "permission_denied"})
            raise ApiError(403, "permission_denied", "Only people have personal Home pages")
        auth = ctx_of(request)
        if auth is not None and auth.token is not None and ALL not in auth.scopes:
            # The cards name a person's files, notes and machines, so a token for some things does not open them.
            raise app.state.identity.deny(p, "open personal Home pages", reason="session_required", tell=True)
        return p

    def view(response, doc, revision, widgets, access):
        pages = [
            page.model_copy(update={"cards": [
                card if access.card(card) else card.model_copy(
                    update={"unavailable": True, "reference": None, "content": None}
                ) for card in page.cards
            ]})
            for page in doc.pages
        ]
        response.headers["ETag"] = etag(access.person.id, revision, widgets)
        response.headers["Cache-Control"] = "no-store"
        return HomePagesView(pages=pages, initialised=revision > 0)

    @app.get(PATH, operation_id="me.home.pages.get", tags=["me"], response_model=HomePagesView,
             responses={200: ETAG_HEADER, **error_responses(401, 403)}, openapi_extra=SECURITY)
    def read(request: Request, response: Response, p: Principal = Depends(person)) -> HomePagesView:
        doc, revision, widgets, links = store.get(p.id)
        return view(response, compose(doc, widgets, initialised=revision > 0), revision, widgets,
                    CardAccess(request, p, gw, links, quiet_files=True))

    @app.put(PATH, operation_id="me.home.pages.save", tags=["me"], response_model=HomePagesView,
             responses={200: ETAG_HEADER, **error_responses(401, 403, 412, 422, 428)},
             openapi_extra={**SECURITY, "parameters": [{"name": "If-Match", "in": "header", "required": True,
                                             "schema": {"type": "string"}}]})
    def save(body: HomePagesView, request: Request, response: Response,
             p: Principal = Depends(person)) -> HomePagesView:
        match = request.headers.get("If-Match")
        if match is None:
            raise ApiError(428, "conflict", "Send the latest Home pages ETag", reason="precondition_required")
        current, revision, widgets, links = store.get(p.id)
        if match.strip() != etag(p.id, revision, widgets):
            raise stale()
        access = CardAccess(request, p, gw, links)
        previous = {page.id: page for page in compose(current, widgets, initialised=revision > 0).pages}
        pages = []
        for page in body.pages:
            old = {card.id: card for card in previous[page.id].cards} if page.id in previous else {}
            cards = []
            for card in page.cards:
                prior = old.get(card.id)
                if card.unavailable:
                    if prior is None:
                        raise invalid_card()
                    card = card.model_copy(update={"unavailable": False, "reference": prior.reference,
                                                   "content": prior.content})
                unchanged = prior is not None and (prior.reference, prior.content) == (card.reference, card.content)
                if not unchanged and not access.card(card):
                    raise invalid_card()
                cards.append(card)
            try:
                pages.append(HomePage(id=page.id, name=page.name, cards=cards))
            except ValidationError:
                raise ApiError(422, "conflict", "The cards do not fit on the Home page", reason="invalid_layout") from None
        try:
            document = HomePagesDocument(pages=pages)
        except ValidationError:
            raise ApiError(422, "conflict", "The cards do not fit on the Home page", reason="invalid_layout") from None
        if not store.save(p.id, document, revision, widgets, gw.clock()):
            raise stale()
        gw.audit.append("home.pages.updated", p.as_dict(), None, {"revision": revision + 1})
        latest, next_revision, next_widgets, next_links = store.get(p.id)
        return view(response, compose(latest, next_widgets, initialised=True), next_revision, next_widgets,
                    CardAccess(request, p, gw, next_links, quiet_files=True))
