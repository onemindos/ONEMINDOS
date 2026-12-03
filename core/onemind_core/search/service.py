# SPDX-License-Identifier: Apache-2.0
"""Search providers and the query path of GET /v1/search (#611).

A provider is the code that feeds one app's items into the one index. It is switched on by the app's
descriptor, never by itself: for each switched-on built-in whose descriptor has a `spec.search`
block, the provider registered under `spec.search.provider` is built (register_provider) and only
the item types that block declares are returned. A descriptor naming a provider nobody has
registered yet (Photos, Market today) is skipped; a provider no descriptor names never runs.

Every query: each active provider brings its rows up to date (a cheap cursor check when nothing
changed), then hits are read best first and each one is kept only when
- the app it belongs to is switched on and shared with the asker (gw.app_filters), and
- its provider says this asker may see it (Files: the asker's role or folder grants; Settings:
  the asker's scopes for the route the page reads).
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..auth import Principal
from ..builtins import Builtins, Descriptor
from ..identity import scopes as sc
from ..sections import config_section
from .embed import Embedder, EmbedError, check_embed_settings, dot
from .index import Item, SearchIndex, Writer, match_any_expression, match_expression, node_key, trigram_expression

log = logging.getLogger("onemind.search")

MAX_LIMIT = 100
MAX_GRAPH_NODES = 300
CANDIDATES = 200      # semantic re-rank: the FTS5 hits (any word) that are re-ordered by meaning
EMBED_BUDGET = 48     # most texts one query may embed; the rest wait for the next query, so a cold index fills up over use
EMBEDDED_POOL = 2000  # most already-embedded items a meaning-only query compares against
RRF_K = 60            # reciprocal-rank fusion constant
# Providers whose items take part in the re-rank only when their words match: the Actions provider (I8) lists
# dozens of tool descriptions, which would otherwise fill the meaning-only pool and the embed budget first.
WORDS_ONLY = frozenset({"actions"})
MAX_SKIP = 1000   # deepest page a cursor may ask for: search is for finding, not for listing everything


@dataclass(frozen=True)
class SearchPage:
    """One page of GET /v1/search: the hits, the providers searched, and whether more hits remain."""

    hits: list[Item]
    providers: list[str]
    more: bool = False
    mode: str = "keyword"   # "semantic" only when the embedding step ran for this page


@dataclass(frozen=True)
class GraphNode:
    id: str            # node key: `<provider>:<item id>` for an item, `#<tag>` for a tag
    kind: str          # item | tag | ref (an id a visible item points at, with no indexed item behind it)
    type: str | None   # the item's search type; None for a tag or a ref
    title: str
    link: str | None
    degree: int        # links to nodes the asker may see, counted after filtering


@dataclass(frozen=True)
class GraphPage:
    nodes: list[GraphNode]
    edges: list[tuple[str, str, str]]   # (source, target, rel)
    truncated: bool


@config_section("search")
@dataclass(frozen=True)
class SearchSettings:
    # The index file. None: $ONEMIND_DATA_DIR/cache/search/index.sqlite3, or the cache folder next to
    # the audit log when Settings was built in code. Under cache/: rebuildable, so never backed up.
    index_path: Path | None = None    # ONEMIND_SEARCH_INDEX_PATH
    # Semantic re-rank is off unless a local Ollama embedding model is named (task I12; the model kit loads
    # onemind/embed-nomic). Vector-only hits must score at least embed_min_cosine (UNVERIFIED default: calibrate
    # on the lab box).
    embed_model: str | None = None    # ONEMIND_SEARCH_EMBED_MODEL
    embed_url: str = "http://127.0.0.1:11434"    # ONEMIND_SEARCH_EMBED_URL
    embed_min_cosine: float = 0.55    # ONEMIND_SEARCH_EMBED_MIN_COSINE

    @classmethod
    def from_env(cls, env) -> "SearchSettings":
        explicit = (env.get("ONEMIND_SEARCH_INDEX_PATH") or "").strip()
        data_dir = (env.get("ONEMIND_DATA_DIR") or "").strip()
        path = Path(explicit) if explicit else (Path(data_dir) / "cache" / "search" / "index.sqlite3" if data_dir else None)
        kw = {}
        if (env.get("ONEMIND_SEARCH_EMBED_URL") or "").strip():
            kw["embed_url"] = env["ONEMIND_SEARCH_EMBED_URL"].strip()
        if (env.get("ONEMIND_SEARCH_EMBED_MIN_COSINE") or "").strip():
            try:
                kw["embed_min_cosine"] = float(env["ONEMIND_SEARCH_EMBED_MIN_COSINE"])
            except ValueError:
                raise ValueError("ONEMIND_SEARCH_EMBED_MIN_COSINE must be a number") from None
        return cls(index_path=path, embed_model=(env.get("ONEMIND_SEARCH_EMBED_MODEL") or "").strip() or None, **kw)

    def validate(self) -> None:
        check_embed_settings(self.embed_url, self.embed_model)
        if not 0.0 <= self.embed_min_cosine <= 1.0:
            raise ValueError("Search embed_min_cosine must be between 0 and 1")


@dataclass(frozen=True)
class Asker:
    """Who is searching, as the providers need to know it."""

    principal: Principal
    # The identity scopes of a session or issued token; None for a tokens-file principal, which the
    # gateway does not check against the route scope table (contract v0 behaviour).
    scopes: frozenset[str] | None
    app_visible: Callable[[str], bool]

    def may_call(self, call: str) -> bool:
        """Whether the route scope table lets this asker call `METHOD /v1/path` (always, without scopes)."""
        if self.scopes is None:
            return True
        method, _, path = call.partition(" ")
        required = sc.required_scopes(method, path)
        return required is None or sc.has_any(self.scopes, required)


class Provider:
    """Base class of a search provider. One instance per (provider id, app) pair, kept across queries."""

    def __init__(self, descriptor: Descriptor):
        search = descriptor.spec["search"]
        self.id: str = search["provider"]
        self.app_id = descriptor.id
        self.types = frozenset(search["types"])

    def active(self) -> bool:
        """Whether this provider is switched on for the next query (checked per query, so keep it cheap).

        A descriptor's provider always is. A provider handed to the service without a descriptor (a
        built-in record app) says here whether it has anything to search: until it does it is off,
        is not searched and is not named in OneMind-Search-Providers."""
        return True

    def refresh(self, w: Writer) -> None:
        """Bring this provider's rows up to date. Called before every query, so make "nothing changed" cheap."""
        raise NotImplementedError

    def visible(self, asker: Asker) -> Callable[[Item], bool]:
        """A test for one hit, built once per query (load grants here, not per hit)."""
        raise NotImplementedError


# provider id -> factory(descriptor, app) -> Provider | None (None: what it needs is not mounted).
ProviderFactory = Callable[[Descriptor, Any], "Provider | None"]
_FACTORIES: dict[str, ProviderFactory] = {}


def register_provider(provider_id: str, factory: ProviderFactory) -> None:
    """Make `provider_id` available to descriptors that name it in spec.search.provider."""
    prev = _FACTORIES.get(provider_id)
    if prev is not None and prev is not factory:
        raise ValueError(f"search provider {provider_id!r} registered twice")
    _FACTORIES[provider_id] = factory


class SearchService:
    def __init__(self, index: SearchIndex, builtins: Builtins, app: Any, extra: tuple[Provider, ...] = (),
                 embedder: Embedder | None = None, min_cosine: float = 0.55):
        self.embedder = embedder      # None: semantic search is off
        self.min_cosine = min_cosine
        self.index = index
        self.builtins = builtins
        self.app = app
        self.extra = extra
        self._built: dict[tuple[str, str], Provider | None] = {}

    def providers(self) -> list[Provider]:
        """The providers of the switched-on built-ins, in app id order."""
        out: list[Provider] = []
        for d in self.builtins.enabled():
            search = d.spec.get("search")
            if not search:
                continue
            if any(p.id == search["provider"] for p in out):  # one provider id, one app: the index is keyed by it
                log.warning("search: %s names provider %r, which another built-in already uses", d.id, search["provider"])
                continue
            k = (search["provider"], d.id)
            if k not in self._built:
                factory = _FACTORIES.get(search["provider"])
                self._built[k] = factory(d, self.app) if factory else None
                if self._built[k] is None:
                    log.info("search: no provider %r for %s yet; its items are not searchable", *k)
            if self._built[k] is not None:
                out.append(self._built[k])
        return [*out, *(p for p in self.extra if p.active())]

    def refresh(self, providers: list[Provider]) -> None:
        for prov in providers:
            try:
                with self.index.writer(prov.id) as w:
                    prov.refresh(w)
            except Exception:  # one broken provider must not take search down: its last good rows stay
                log.exception("search: provider %s could not refresh", prov.id)

    def search(self, asker: Asker, q: str, *, types: frozenset[str] | None = None,
               limit: int = 20, skip: int = 0, semantic: bool = False) -> SearchPage:
        """The hits the asker may see, best first, after skipping the first `skip` of them."""
        limit = max(1, min(limit, MAX_LIMIT))
        skip = max(0, min(skip, MAX_SKIP))
        providers = self.providers()
        enabled = ({d.id for d in self.builtins.enabled()}
                   | {a for p in self.extra for a in getattr(p, "app_ids", (p.app_id,))}) - self.builtins.disabled()
        visible_app: dict[str, bool] = {}

        def app_ok(app_id: str) -> bool:
            if app_id not in visible_app:
                visible_app[app_id] = app_id in enabled and asker.app_visible(app_id)
            return visible_app[app_id]

        live = [p for p in providers if app_ok(p.app_id)]
        searched = [p.id for p in live]
        expr = match_expression(q)
        if expr is None or not live:
            return SearchPage([], searched)
        with self.index.lock:
            self.refresh(live)
        by_id = {p.id: p for p in live}
        tests = {p.id: p.visible(asker) for p in live}
        if semantic and self.embedder is not None:
            def allowed(item: Item) -> bool:
                return (item.type in by_id[item.provider].types and (not types or item.type in types)
                        and app_ok(item.app_id) and tests[item.provider](item))
            try:
                ranked = self._semantic(q, list(by_id), allowed, self.embedder)
            except EmbedError as exc:   # the embedder is down: keyword results, marked as keyword
                log.warning("search: semantic step skipped (%s)", exc)
            else:
                page = ranked[skip:skip + limit + 1]
                return SearchPage(page[:limit], searched, more=len(page) > limit and skip + limit <= MAX_SKIP, mode="semantic")
        # Words first; only when no hit the asker may see comes back is a part of a title tried (trigram).
        tri = trigram_expression(q)
        for rows in (self.index.matches(expr, list(by_id)),
                     self.index.matches(tri, list(by_id), trigram=True) if tri else iter(())):
            hits: list[Item] = []
            seen = 0
            for item in rows:
                prov = by_id[item.provider]
                if item.type not in prov.types or (types and item.type not in types):
                    continue
                if not app_ok(item.app_id) or not tests[item.provider](item):
                    continue
                seen += 1
                if seen <= skip:
                    continue
                if len(hits) == limit:  # one more visible hit than the page holds: there is a next page
                    return SearchPage(hits, searched, more=skip + limit <= MAX_SKIP)
                hits.append(item)
            if seen:
                break
        return SearchPage(hits, searched)

    def graph(self, asker: Asker, start: str, depth: int = 1, limit: int = 300) -> GraphPage | None:
        """The neighbourhood of `start` (`<provider>:<item id>` or `#<tag>`) as far as the asker may see it, or
        None when the asker may not see the start (no difference between "hidden" and "not there").

        Every reached item passes the same app and provider tests as a search hit. A link survives only when
        its item end is visible, a tag or ref node only while a surviving link touches it, and the walk is
        repeated over what survived, so a hidden record never bridges two visible ones and never changes a
        count, a degree or the order of the answer."""
        from .index import MAX_DEPTH
        depth = max(1, min(depth, MAX_DEPTH))
        limit = max(1, min(limit, MAX_GRAPH_NODES))
        providers = self.providers()
        enabled = ({d.id for d in self.builtins.enabled()} | {p.app_id for p in self.extra}) - self.builtins.disabled()
        visible_app: dict[str, bool] = {}

        def app_ok(app_id: str) -> bool:
            if app_id not in visible_app:
                visible_app[app_id] = app_id in enabled and asker.app_visible(app_id)
            return visible_app[app_id]

        live = {p.id: p for p in providers if app_ok(p.app_id)}
        if not live:
            return None
        with self.index.lock:
            self.refresh(list(live.values()))
        tests = {pid: p.visible(asker) for pid, p in live.items()}
        raw, links, capped = self.index.neighbours(start, depth)

        items: dict[str, Item] = {}
        for key in raw:
            if key.startswith("#"):
                continue
            provider, _, item_id = key.partition(":")
            prov = live.get(provider)
            item = self.index.item(provider, item_id) if prov else None
            if item is None or item.type not in prov.types or not app_ok(item.app_id) or not tests[provider](item):
                continue
            items[key] = item
        kept = [(s, t, r) for s, r, t in links if s in items]
        # Walk again over what survived, from the start, so hidden nodes cannot connect anything.
        adj: dict[str, set[str]] = {}
        for s, t, _ in kept:
            adj.setdefault(s, set()).add(t)
            adj.setdefault(t, set()).add(s)
        if start.startswith("#"):
            if start not in adj:
                return None
        elif start not in items:
            return None
        order, seen, frontier = [start], {start}, [start]
        for _ in range(depth):
            nxt = []
            for n in frontier:
                for m in sorted(adj.get(n, ())):
                    if m not in seen:
                        seen.add(m)
                        order.append(m)
                        nxt.append(m)
            frontier = nxt
        truncated = capped or len(order) > limit
        shown = set(order[:limit])
        edges = sorted((s, t, r) for s, t, r in kept if s in shown and t in shown)
        degree: dict[str, int] = {}
        for s, t, _ in edges:
            degree[s] = degree.get(s, 0) + 1
            degree[t] = degree.get(t, 0) + 1
        nodes = []
        for key in order[:limit]:
            if key in items:
                it = items[key]
                nodes.append(GraphNode(key, "item", it.type, it.title, it.link, degree.get(key, 0)))
            elif key.startswith("#"):
                nodes.append(GraphNode(key, "tag", None, key[1:], None, degree.get(key, 0)))
            else:
                nodes.append(GraphNode(key, "ref", None, key.partition(":")[2], None, degree.get(key, 0)))
        return GraphPage(nodes, edges, truncated)

    def _semantic(self, q: str, providers: list[str], allowed: Callable[[Item], bool], emb: Embedder) -> list[Item]:
        """FTS5 stays primary: its top hits (any word) are fused by reciprocal rank with their cosine to the query.

        `allowed` runs before an item is embedded, so text the asker may not see is never sent to the embedder
        for their query (a later query by someone who may see it embeds it then). Items found only by meaning
        must reach `min_cosine`. At most EMBED_BUDGET texts are embedded per query: items matched by words first,
        then older not-yet-embedded items, so a meaning-only query gets better as the index fills."""
        any_expr = match_any_expression(q)
        fts: list[Item] = []
        for item in self.index.matches(any_expr, providers) if any_expr else ():
            if allowed(item):
                fts.append(item)
                if len(fts) == CANDIDATES:
                    break
        pool = {i.rowid: i for i in fts}
        content = [p for p in providers if p not in WORDS_ONLY]
        for item in self.index.embedded(content, emb.model, EMBEDDED_POOL):
            if item.rowid not in pool and allowed(item):
                pool[item.rowid] = item
        have = self.index.vectors(list(pool), emb.model)
        todo = [i for i in fts if i.rowid not in have][:EMBED_BUDGET]
        if len(todo) < EMBED_BUDGET:
            for item in self.index.unembedded(content, emb.model, EMBED_BUDGET * 8):
                if item.rowid not in pool and allowed(item):
                    pool[item.rowid] = item
                    todo.append(item)
                    if len(todo) == EMBED_BUDGET:
                        break
        texts = [emb.query_text(q)] + [emb.doc_text(i.title, i.subtitle, i.body) for i in todo]
        qvec, *dvecs = emb.embed(texts)
        fresh = {i.rowid: v for i, v in zip(todo, dvecs)}
        if fresh:
            self.index.save_vectors(emb.model, fresh)
        have.update(fresh)
        fts_rank = {i.rowid: n for n, i in enumerate(fts)}
        scored = sorted(((dot(qvec, have[r]), r) for r in pool if r in have and len(have[r]) == len(qvec)), reverse=True)
        sem_rank = {r: n for n, (c, r) in enumerate(scored) if r in fts_rank or c >= self.min_cosine}
        score = {r: (1 / (RRF_K + fts_rank[r]) if r in fts_rank else 0) + (1 / (RRF_K + sem_rank[r]) if r in sem_rank else 0)
                 for r in pool if r in fts_rank or r in sem_rank}
        order = sorted(score, key=lambda r: (-score[r], fts_rank.get(r, CANDIDATES + r)))
        return [pool[r] for r in order]
