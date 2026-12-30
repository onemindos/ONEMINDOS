# SPDX-License-Identifier: Apache-2.0
"""GET /v1/search: one query over the local search index (search/, #611).

Any signed-in caller may search; what comes back is filtered per hit by the caller's own grants
(search/service.py), so the route needs no scope of its own. The query text is never logged or
audited: an agent's search is audited with its length and hit count only.

After FILES (ORDER 300), whose service the Files provider reads, and the built-in registry (135),
whose descriptors switch providers on.
"""

from __future__ import annotations

import base64
import binascii
import urllib.parse

from fastapi import Depends, FastAPI, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import select

from ..auth import Principal
from ..builtin_apps.search import RecordProvider
from ..context import Gateway
from ..errors import ApiError, error_responses
from ..files.access import parse_root
from ..files.index import IndexRow, mtime_from_ns
from ..files.paths import split_path
from ..files.preview import guess_mime, kind_of_mime
from ..identity.scopes import register_route_scope
from ..identity.service import ctx_of
from ..ledger import iso
from ..search.actions import ActionsProvider
from ..search import Asker, SearchIndex, SearchService, SearchSettings, SearchUnavailable
from ..search.embed import Embedder
from ..search.index import MAX_DEPTH
from ..search.service import MAX_GRAPH_NODES, MAX_SKIP
from ..search import providers as _providers  # noqa: F401  (registers the search providers)

ORDER = 310
TYPES_RE = r"^[a-z][a-z0-9_.-]{0,62}(,[a-z][a-z0-9_.-]{0,62}){0,19}$"
PROVIDERS_HEADER = "OneMind-Search-Providers"  # the providers searched, comma-separated (may be empty)
MODE_HEADER = "OneMind-Search-Mode"  # "semantic" when the embedding re-rank ran, else "keyword" (also on fallback)

register_route_scope("GET,HEAD", r"/v1/search", None)
register_route_scope("GET,HEAD", r"/v1/graph", None)
ITEM_RE = r"^(#[^\s]{1,100}|[a-z][a-z0-9_]{0,62}:.{1,200})$"


class SearchHit(BaseModel):
    provider: str           # the descriptor's spec.search.provider
    app_id: str             # the app the item belongs to
    type: str               # one of that provider's spec.search.types
    id: str                 # unique within the provider
    title: str
    subtitle: str | None = None
    link: str               # deep link that opens the item: onemind://app/<app id>/<route>
    size: int | None = None
    kind: str | None = None
    modified_at: str | None = None


class GraphNodeOut(BaseModel):
    id: str                 # `<provider>:<item id>` for an item, `#<tag>` for a tag
    kind: str               # item | tag | ref
    type: str | None = None
    title: str
    link: str | None = None  # deep link that opens the item; none for a tag or a ref
    degree: int             # links to nodes the caller may see


class GraphEdgeOut(BaseModel):
    source: str
    target: str
    rel: str                # at | on | tag | link | in | mentions


class Graph(BaseModel):
    nodes: list[GraphNodeOut]
    edges: list[GraphEdgeOut]
    truncated: bool


_LIST_HEADERS = {
    "Link": {"description": 'RFC 8288 `<...>; rel="next"` when more hits remain (contract §12.1)',
             "schema": {"type": "string"}},
    PROVIDERS_HEADER: {"description": "the providers searched, comma-separated: those of switched-on built-ins "
                                      "shared with the caller", "schema": {"type": "string"}},
    MODE_HEADER: {"description": "`semantic` when the meaning re-rank ran for this page, `keyword` otherwise "
                                 "(including when `semantic` was asked for but the embedder was unavailable)",
                  "schema": {"type": "string", "enum": ["keyword", "semantic"]}},
}


def _cursor_out(skip: int) -> str:
    return base64.urlsafe_b64encode(f"o:{skip}".encode()).decode().rstrip("=")


def _cursor_in(cursor: str | None) -> int:
    if not cursor:
        return 0
    try:
        raw = base64.urlsafe_b64decode(cursor.encode() + b"==").decode()
        if not raw.startswith("o:"):
            raise ValueError(raw)
        skip = int(raw[2:])
        if not 0 <= skip <= MAX_SKIP:
            raise ValueError(skip)
        return skip
    except (ValueError, UnicodeDecodeError, binascii.Error):
        raise ApiError(422, "conflict", "invalid cursor", reason="invalid_cursor") from None


def file_details(files, p: Principal, hits) -> dict[str, dict]:
    links = {hit.id: hit.link for hit in hits if hit.provider == "files" and hit.type == "file"}
    if not links:
        return {}
    with files.index.db.session() as session:
        rows = session.scalars(select(IndexRow).where(
            IndexRow.file_id.in_(links), IndexRow.deleted.is_(False), IndexRow.type == "file",
        ))
        # A search snapshot can be older than a move or grant change. Attach metadata only for
        # the still-authorized entry at the location carried by that hit.
        return {
            row.file_id: {
                "size": row.size,
                "kind": kind_of_mime(guess_mime(row.name)),
                "modified_at": iso(mtime_from_ns(row.mtime_ns)),
            }
            for row in rows if links[row.file_id] == _providers.files_link(row.root, row.path)
            and files.access(p, parse_root(row.root), split_path(row.path)).read
        }


def register(app: FastAPI, gw: Gateway) -> None:
    cfg = gw.settings.section(SearchSettings)
    path = cfg.index_path or gw.settings.audit_path.parent / "cache" / "search" / "index.sqlite3"
    index = SearchIndex(path)
    builtins = app.state.builtin_apps
    extra = tuple(RecordProvider(entry, builtins.records) for entry in builtins.registry.values()
                  if entry.state == "records")
    for provider in extra:
        provider.watch(gw.events)  # an edit marks its record dirty; the timed walk fixes any dropped event
    embedder = Embedder(cfg.embed_url, cfg.embed_model) if cfg.embed_model else None
    svc = SearchService(index, app.state.builtins, app, (*extra, ActionsProvider(builtins.registry)), embedder,
                        cfg.embed_min_cosine)
    app.state.search = svc
    gw.on_shutdown(index.close)

    @app.get("/v1/search", operation_id="search.query", tags=["search"], response_model=list[SearchHit],
             responses={200: {"headers": _LIST_HEADERS}, **error_responses(401, 422, 503)})
    async def search(request: Request,
                     q: str = Query(min_length=1, max_length=200, description="free text; every word must match"),
                     types: str | None = Query(None, max_length=1300, pattern=TYPES_RE,
                                               description="comma-separated item types, e.g. file,folder"),
                     limit: int = Query(20, ge=1, le=100),
                     semantic: bool = Query(False, description="re-rank the best word matches by meaning with the box's own "
                                                               "embedding model; 503 when none is configured"),
                     cursor: str | None = Query(None, max_length=32,
                                                description="opaque: the next page, from the Link header"),
                     p: Principal = Depends(gw.principal)):
        """Search every switched-on built-in's items at once, best match first. Each hit carries a deep
        link that opens the exact item, and only hits the caller may open are returned."""
        if semantic and svc.embedder is None:
            raise ApiError(503, "unavailable", "semantic search is off: no embedding model is configured",
                           reason="semantic_off")
        skip = _cursor_in(cursor)
        ctx = ctx_of(request)
        asker = Asker(p, frozenset(ctx.scopes) if ctx is not None else None,
                      lambda app_id: all(f(request, p, app_id) for f in gw.app_filters))
        wanted = frozenset(types.split(",")) if types else None
        try:
            page = await run_in_threadpool(svc.search, asker, q, types=wanted, limit=limit, skip=skip,
                                             semantic=semantic)
        except SearchUnavailable as exc:
            raise ApiError(503, "unavailable", f"search is not available: {exc}", reason="search_unavailable") from None
        if p.kind != "person":
            gw.audit.append("search.query", p.as_dict(), None,
                            {"q_chars": len(q), "hits": len(page.hits), "providers": page.providers})
        headers = {PROVIDERS_HEADER: ",".join(page.providers), MODE_HEADER: page.mode}
        if page.more:
            query = dict(request.query_params) | {"cursor": _cursor_out(skip + len(page.hits)), "limit": str(limit)}
            headers["Link"] = f'<{request.url.path}?{urllib.parse.urlencode(query)}>; rel="next"'
        metadata = await run_in_threadpool(file_details, app.state.files_service, p, page.hits)
        body = [SearchHit(provider=h.provider, app_id=h.app_id, type=h.type, id=h.id, title=h.title,
                          subtitle=h.subtitle, link=h.link).model_dump(exclude={"size", "kind", "modified_at"})
                | (metadata.get(h.id, {}) if h.provider == "files" else {}) for h in page.hits]
        return JSONResponse(body, headers=headers)

    @app.get("/v1/graph", operation_id="search.graph", tags=["search"], response_model=Graph,
             responses=error_responses(401, 404, 422, 503))
    async def graph(request: Request,
                    item: str = Query(pattern=ITEM_RE, description="the start: `<provider>:<item id>` from a search hit, or `#tag`"),
                    depth: int = Query(1, ge=1, le=MAX_DEPTH, description="hops from the start (1 or 2)"),
                    max_nodes: int = Query(300, ge=1, le=MAX_GRAPH_NODES),
                    p: Principal = Depends(gw.principal)):
        """How one item relates to others: its place, box and tags, and the other items that share them. Only
        items the caller may open are drawn, and a hidden record changes no node, link or count."""
        ctx = ctx_of(request)
        asker = Asker(p, frozenset(ctx.scopes) if ctx is not None else None,
                      lambda app_id: all(f(request, p, app_id) for f in gw.app_filters))
        try:
            page = await run_in_threadpool(svc.graph, asker, item, depth, max_nodes)
        except SearchUnavailable as exc:
            raise ApiError(503, "unavailable", f"search is not available: {exc}", reason="search_unavailable") from None
        if page is None:
            raise ApiError(404, "not_found", "no such item", reason="not_found")
        if p.kind != "person":
            gw.audit.append("search.graph", p.as_dict(), None,
                            {"nodes": len(page.nodes), "edges": len(page.edges), "depth": depth})
        return Graph(nodes=[GraphNodeOut(id=n.id, kind=n.kind, type=n.type, title=n.title, link=n.link, degree=n.degree)
                            for n in page.nodes],
                     edges=[GraphEdgeOut(source=s, target=t, rel=r) for s, t, r in page.edges],
                     truncated=page.truncated)
