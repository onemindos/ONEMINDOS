# SPDX-License-Identifier: Apache-2.0
"""The one local search index: a SQLite FTS5 file in the gateway's cache folder (#611).

The file is a cache, never a source of truth: every row comes from a provider (service.py), so a
missing, corrupt or older-format file is deleted and filled again from the providers on the next
query. It lives on the box only (mode 0600 in a 0700 folder), is not in any backup unit, and nothing
here opens a network connection.

items      one row per searchable thing: (provider, item_id) is unique; `app_id` is the app the item
           belongs to (a disabled app's items are dropped at query time); `scope` and `key` are what
           the provider needs to decide who may see it (a Files root and path, an app and a route).
items_fts  the FTS5 index over title and body (external content: the text lives in `items`).
titles_tri the FTS5 trigram index over titles only, tried when a word match finds nothing, so a part of a
           word ("frig") finds "Fridge" (I8; the trigram tokenizer is built into the box's SQLite).
edges      the relation graph (#I6): one row per link that starts at an item and is deleted with it.
           `src` is that item's rowid; `src_key` and `dst_key` are node keys, `<provider>:<item_id>` for an
           item and `#<casefolded text>` for a tag, so a walk joins on text and a link may point at an item
           that is not indexed (yet).
embeddings one unit-length float32 vector per embedded item (rowid, model, dims, BLOB), only when an embed
           model is configured (embed.py). Dropped with its item or when the item's title or body changes.
meta       the format version and each provider's cursors (where its last refresh stopped).
"""

from __future__ import annotations

import logging
import os
import re
import sqlite3
import threading
from array import array
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger("onemind.search")

FORMAT = "5"  # 2 = relation edges (I6), 3 = title trigrams (I8), 4 = both, 5 = plus embeddings (I12)
TOKEN_RE = re.compile(r"\w+")
MAX_TOKENS = 12
MAX_DEPTH = 2       # hops a graph walk may take from its start
WALK_MAX = 2000     # most node keys one walk may reach before it stops, so a hub (a tag on every record) stays cheap
PAGE = 200          # rows read from the index per step while filtering by the asker's grants
SCAN_MAX = 5000     # most rows looked at for one query, so a query that matches only hidden items stays cheap

_SCHEMA = """
CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE items(
  rowid INTEGER PRIMARY KEY,
  provider TEXT NOT NULL, item_id TEXT NOT NULL, type TEXT NOT NULL, app_id TEXT NOT NULL,
  scope TEXT NOT NULL, key TEXT NOT NULL, title TEXT NOT NULL, subtitle TEXT, body TEXT NOT NULL,
  link TEXT NOT NULL, UNIQUE(provider, item_id));
CREATE TABLE embeddings(rowid INTEGER PRIMARY KEY, model TEXT NOT NULL, dims INTEGER NOT NULL, vec BLOB NOT NULL);
CREATE INDEX items_scope ON items(provider, scope);
CREATE TABLE edges(
  src INTEGER NOT NULL REFERENCES items(rowid) ON DELETE CASCADE,
  src_key TEXT NOT NULL, rel TEXT NOT NULL CHECK (rel IN ('at','on','tag','link','in','mentions')),
  dst_key TEXT NOT NULL, PRIMARY KEY (src, rel, dst_key)) WITHOUT ROWID;
CREATE INDEX edges_src ON edges(src_key, rel);
CREATE INDEX edges_dst ON edges(dst_key, rel);
CREATE VIRTUAL TABLE items_fts USING fts5(title, body, content='items', content_rowid='rowid',
  tokenize='unicode61 remove_diacritics 2');
CREATE VIRTUAL TABLE titles_tri USING fts5(title, content='items', content_rowid='rowid', tokenize='trigram');
CREATE TRIGGER items_ai AFTER INSERT ON items BEGIN
  INSERT INTO items_fts(rowid, title, body) VALUES (new.rowid, new.title, new.body);
  INSERT INTO titles_tri(rowid, title) VALUES (new.rowid, new.title); END;
CREATE TRIGGER items_ad AFTER DELETE ON items BEGIN
  DELETE FROM embeddings WHERE rowid = old.rowid;
  INSERT INTO items_fts(items_fts, rowid, title, body) VALUES ('delete', old.rowid, old.title, old.body);
  INSERT INTO titles_tri(titles_tri, rowid, title) VALUES ('delete', old.rowid, old.title); END;
CREATE TRIGGER items_au AFTER UPDATE ON items BEGIN
  INSERT INTO items_fts(items_fts, rowid, title, body) VALUES ('delete', old.rowid, old.title, old.body);
  INSERT INTO titles_tri(titles_tri, rowid, title) VALUES ('delete', old.rowid, old.title);
  INSERT INTO items_fts(rowid, title, body) VALUES (new.rowid, new.title, new.body);
  INSERT INTO titles_tri(rowid, title) VALUES (new.rowid, new.title); END;
CREATE TRIGGER items_au_embedding AFTER UPDATE OF title, body ON items
  WHEN old.title IS NOT new.title OR old.body IS NOT new.body BEGIN
  DELETE FROM embeddings WHERE rowid = old.rowid; END;
"""
_COLS = ("item_id", "type", "app_id", "scope", "key", "title", "subtitle", "body", "link")
_SELECT = "i.provider, " + ", ".join("i." + c for c in _COLS) + ", i.rowid"


def _item(r) -> "Item":
    return Item(provider=r[0], id=r[1], type=r[2], app_id=r[3], scope=r[4], key=r[5], title=r[6], subtitle=r[7],
                body=r[8], link=r[9], rowid=r[10])


class SearchUnavailable(Exception):
    """The index cannot be opened (no FTS5 in this SQLite build, or the cache folder is not writable)."""


@dataclass(frozen=True)
class Item:
    """One searchable thing, as a provider hands it to the index and as a query returns it."""

    id: str              # unique within the provider
    type: str            # one of the provider's declared types (descriptor spec.search.types)
    app_id: str          # the app it belongs to: hidden while that app is switched off or not shared with the asker
    scope: str           # provider-defined: what visibility is decided on (a Files root, an app id)
    key: str             # provider-defined: the rest of it (a path inside the root, the route a page reads)
    title: str
    link: str            # deep link: onemind://app/<app id>/<route>
    subtitle: str | None = None
    body: str = ""       # extra searchable text, never returned
    provider: str = ""   # set by the index on the way out
    rowid: int = 0       # set by the index on the way out; the key of the item's embedding
    # Links that start at this item, as (rel, kind, target): kind "item" with target `<provider>:<item id>`,
    # or kind "tag" with the tag text. Replaced as a set every time the item is put.
    edges: tuple[tuple[str, str, str], ...] = ()


def node_key(provider: str, item_id: str) -> str:
    return f"{provider}:{item_id}"


def tag_key(tag: str) -> str:
    return "#" + tag.strip().casefold()


def match_expression(q: str) -> str | None:
    """A safe FTS5 query from free text: each word must appear, as a word or a word prefix."""
    tokens = TOKEN_RE.findall(q)[:MAX_TOKENS]
    return " ".join(f'"{t}"*' for t in tokens) or None


def trigram_expression(q: str) -> str | None:
    """A safe trigram query: every word of three or more characters must appear inside a title.

    Shorter words are left out (a trigram index cannot match them); none left means no query."""
    tokens = [t for t in TOKEN_RE.findall(q)[:MAX_TOKENS] if len(t) >= 3]
    return " ".join(f'"{t}"' for t in tokens) or None


def match_any_expression(q: str) -> str | None:
    """Like match_expression, but a hit needs only one of the words: the candidate net for semantic re-rank."""
    tokens = TOKEN_RE.findall(q)[:MAX_TOKENS]
    return " OR ".join(f'"{t}"*' for t in tokens) or None


def pack_vector(vec: list[float]) -> bytes:
    return array("f", vec).tobytes()


def unpack_vector(blob: bytes) -> list[float]:
    a = array("f")
    a.frombytes(blob)
    return list(a)


class Writer:
    """What one provider may change in the index: only its own rows and cursors."""

    def __init__(self, conn: sqlite3.Connection, provider: str):
        self._c = conn
        self.provider = provider

    def cursor(self, name: str) -> str | None:
        row = self._c.execute("SELECT value FROM meta WHERE key = ?", (f"cursor:{self.provider}:{name}",)).fetchone()
        return row[0] if row else None

    def set_cursor(self, name: str, value: str | None) -> None:
        k = f"cursor:{self.provider}:{name}"
        if value is None:
            self._c.execute("DELETE FROM meta WHERE key = ?", (k,))
        else:
            self._c.execute("INSERT INTO meta(key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                            (k, value))

    def put(self, item: Item) -> None:
        vals = [getattr(item, "id" if c == "item_id" else c) for c in _COLS]
        sets = ", ".join(f"{c} = excluded.{c}" for c in _COLS[1:])
        self._c.execute(f"INSERT INTO items(provider, {', '.join(_COLS)}) VALUES (?{', ?' * len(_COLS)}) "
                        f"ON CONFLICT(provider, item_id) DO UPDATE SET {sets}", [self.provider, *vals])
        # The upsert keeps the rowid, so the cascade does not fire: replace this item's links by hand.
        rowid = self._c.execute("SELECT rowid FROM items WHERE provider = ? AND item_id = ?",
                                (self.provider, item.id)).fetchone()[0]
        self._c.execute("DELETE FROM edges WHERE src = ?", (rowid,))
        src = node_key(self.provider, item.id)
        rows = {(rowid, src, rel, tag_key(target) if kind == "tag" else target) for rel, kind, target in item.edges
                if kind in ("item", "tag") and target.strip()}
        self._c.executemany("INSERT INTO edges(src, src_key, rel, dst_key) VALUES (?, ?, ?, ?)", sorted(rows))

    def delete(self, item_id: str) -> None:
        self._c.execute("DELETE FROM items WHERE provider = ? AND item_id = ?", (self.provider, item_id))

    def scopes(self) -> set[str]:
        return {r[0] for r in self._c.execute("SELECT DISTINCT scope FROM items WHERE provider = ?", (self.provider,))}

    def delete_scope(self, scope: str) -> None:
        self._c.execute("DELETE FROM items WHERE provider = ? AND scope = ?", (self.provider, scope))

    def clear(self) -> None:
        self._c.execute("DELETE FROM items WHERE provider = ?", (self.provider,))
        self._c.execute("DELETE FROM meta WHERE key LIKE ?", (f"cursor:{self.provider}:%",))


class SearchIndex:
    """One SQLite connection, used under a lock by every gateway thread."""

    def __init__(self, path: Path):
        self.path = path
        self.lock = threading.RLock()
        self._conn: sqlite3.Connection | None = None

    def _open(self) -> sqlite3.Connection:
        try:
            self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        except OSError as exc:
            raise SearchUnavailable(f"cannot create the search cache folder: {exc.__class__.__name__}") from None
        for attempt in (1, 2):
            try:
                self._create_private()
                conn = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None)
                conn.execute("PRAGMA foreign_keys = ON")
                os.chmod(self.path, 0o600)
                row = None
                try:
                    row = conn.execute("SELECT value FROM meta WHERE key = 'format'").fetchone()
                except sqlite3.OperationalError:
                    pass  # a new file (or one that is not ours)
                if row is None or row[0] != FORMAT:
                    conn.close()
                    self._drop()
                    self._create_private()
                    conn = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None)
                    conn.execute("PRAGMA foreign_keys = ON")
                    os.chmod(self.path, 0o600)
                    conn.executescript("BEGIN;" + _SCHEMA + f"INSERT INTO meta VALUES ('format', '{FORMAT}'); COMMIT;")
                return conn
            except sqlite3.DatabaseError as exc:
                if "fts5" in str(exc).lower():
                    raise SearchUnavailable("this SQLite build has no FTS5") from None
                log.warning("search index unreadable (%s); rebuilding it", exc.__class__.__name__)
                self._drop()
                if attempt == 2:
                    raise SearchUnavailable("the search index cannot be created") from None
            except OSError as exc:
                raise SearchUnavailable(f"the search index cannot be opened: {exc.__class__.__name__}") from None
        raise SearchUnavailable("the search index cannot be created")  # pragma: no cover

    def _create_private(self) -> None:
        """Create the file 0600 before SQLite opens it, so it is never readable by others, even briefly."""
        os.close(os.open(self.path, os.O_WRONLY | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0), 0o600))

    def _drop(self) -> None:
        for suffix in ("", "-journal", "-wal", "-shm"):
            try:
                os.unlink(f"{self.path}{suffix}")
            except FileNotFoundError:
                pass

    def conn(self) -> sqlite3.Connection:
        """The open connection; reopened (and rebuilt) when the file was removed or replaced."""
        with self.lock:
            if self._conn is not None and not self.path.exists():
                self._conn.close()
                self._conn = None
            if self._conn is None:
                self._conn = self._open()
            return self._conn

    @contextmanager
    def writer(self, provider: str) -> Iterator[Writer]:
        """One transaction for one provider's refresh: all of it lands, or none of it."""
        with self.lock:
            c = self.conn()
            c.execute("BEGIN")
            try:
                yield Writer(c, provider)
            except BaseException:
                c.execute("ROLLBACK")
                raise
            c.execute("COMMIT")

    def matches(self, expr: str, providers: list[str], *, trigram: bool = False) -> Iterator[Item]:
        """Items matching `expr` from these providers, best first, read a page at a time.

        `trigram`: `expr` is a trigram_expression and is matched against titles only."""
        if not providers:
            return
        marks = ",".join("?" * len(providers))
        table, rank = ("titles_tri", "bm25(titles_tri)") if trigram else ("items_fts", "bm25(items_fts, 10.0, 1.0)")
        sql = (f"SELECT {_SELECT} FROM {table} JOIN items i "
               f"ON i.rowid = {table}.rowid WHERE {table} MATCH ? AND i.provider IN ({marks}) "
               f"ORDER BY {rank}, i.rowid LIMIT ? OFFSET ?")
        offset = 0
        while offset < SCAN_MAX:
            with self.lock:
                rows = self.conn().execute(sql, [expr, *providers, PAGE, offset]).fetchall()
            for r in rows:
                yield _item(r)
            if len(rows) < PAGE:
                return
            offset += PAGE

    def item(self, provider: str, item_id: str) -> Item | None:
        with self.lock:
            r = self.conn().execute(f"SELECT {_SELECT} FROM items i WHERE i.provider = ? AND i.item_id = ?",
                                    (provider, item_id)).fetchone()
        return None if r is None else _item(r)

    def neighbours(self, start: str, depth: int, cap: int = WALK_MAX) -> tuple[list[str], list[tuple[str, str, str]], bool]:
        """Node keys within `depth` hops of `start` (either direction), every link between them, and whether
        the walk hit `cap`. One recursive join on (src = node OR dst = node) uses both edge indexes."""
        depth = max(0, min(depth, MAX_DEPTH))
        sql = ("WITH RECURSIVE hop(node, d) AS (SELECT ?1, 0 UNION "
               "SELECT CASE WHEN e.src_key = h.node THEN e.dst_key ELSE e.src_key END, h.d + 1 FROM hop h "
               "JOIN edges e ON (e.src_key = h.node OR e.dst_key = h.node) WHERE h.d < ?2 LIMIT ?4) "
               "SELECT node FROM hop GROUP BY node ORDER BY MIN(d), node LIMIT ?3")
        with self.lock:
            c = self.conn()
            nodes = [r[0] for r in c.execute(sql, (start, depth, cap + 1, 4 * (cap + 1)))]
            capped = len(nodes) > cap
            nodes = nodes[:cap]
            links: list[tuple[str, str, str]] = []
            for i in range(0, len(nodes), 400):  # stay under SQLite's variable limit
                chunk = nodes[i:i + 400]
                marks = ",".join("?" * len(chunk))
                links += c.execute(f"SELECT src_key, rel, dst_key FROM edges WHERE src_key IN ({marks})", chunk).fetchall()
        known = set(nodes)
        return nodes, sorted({link for link in links if link[2] in known}), capped

    def vectors(self, rowids: list[int], model: str) -> dict[int, list[float]]:
        """The stored vectors of these items made by `model` (rows made by another model are ignored)."""
        out: dict[int, list[float]] = {}
        with self.lock:
            for i in range(0, len(rowids), 500):
                chunk = rowids[i:i + 500]
                rows = self.conn().execute(
                    f"SELECT rowid, vec FROM embeddings WHERE model = ? AND rowid IN ({','.join('?' * len(chunk))})",
                    [model, *chunk]).fetchall()
                out.update({r[0]: unpack_vector(r[1]) for r in rows})
        return out

    def save_vectors(self, model: str, rows: dict[int, list[float]]) -> None:
        with self.lock:
            c = self.conn()
            c.execute("BEGIN")
            try:
                c.executemany("INSERT OR REPLACE INTO embeddings(rowid, model, dims, vec) VALUES (?, ?, ?, ?)",
                              [(rid, model, len(v), pack_vector(v)) for rid, v in rows.items()])
            except BaseException:
                c.execute("ROLLBACK")
                raise
            c.execute("COMMIT")

    def embedded(self, providers: list[str], model: str, limit: int) -> list[Item]:
        """Items that already have a vector from `model`, newest first: the pool a meaning-only query searches."""
        return self._scan(providers, "JOIN embeddings e ON e.rowid = i.rowid WHERE e.model = ? AND", model, limit)

    def unembedded(self, providers: list[str], model: str, limit: int) -> list[Item]:
        """Items with no vector from `model` yet, newest first: what a query may embed with its spare budget."""
        return self._scan(providers, "LEFT JOIN embeddings e ON e.rowid = i.rowid WHERE (e.rowid IS NULL OR e.model != ?) AND",
                          model, limit)

    def _scan(self, providers: list[str], join_where: str, model: str, limit: int) -> list[Item]:
        if not providers:
            return []
        marks = ",".join("?" * len(providers))
        sql = f"SELECT {_SELECT} FROM items i {join_where} i.provider IN ({marks}) ORDER BY i.rowid DESC LIMIT ?"
        with self.lock:
            return [_item(r) for r in self.conn().execute(sql, [model, *providers, limit]).fetchall()]

    def close(self) -> None:
        with self.lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None
