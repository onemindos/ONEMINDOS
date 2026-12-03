# SPDX-License-Identifier: Apache-2.0
"""Index the record files in the gateway's existing cross-app FTS index."""

import logging
import threading
import time
from hashlib import sha256
from uuid import UUID

from ..builtins import Descriptor
from ..errors import ApiError
from ..search.index import Item, node_key
from ..search.service import Provider
from .records import searchable_body

log = logging.getLogger("onemind.search")

FULL_WALK_SECONDS = 600   # with events on, the stat walk over every record file runs at start-up and this often
MAX_DIRTY = 500           # more changed records than this at once: a full walk is cheaper than re-reading each


def record_edges(row):
    """Links a record carries: where it is (`at` a place), what it is on (`on` a box) and its tags."""
    edges = []
    if row.place_id:
        edges.append(("at", "item", node_key("onemap", row.place_id)))
    if row.node_id:
        edges.append(("on", "item", node_key("fabric", row.node_id)))
    edges += [("tag", "tag", tag) for tag in row.tags]
    return tuple(edges)


class RecordProvider(Provider):
    def __init__(self, entry, records):
        super().__init__(Descriptor(entry.id, entry.name, None,
                                    {"search": {"provider": f"builtin_{entry.id}", "types": entry.kinds}}))
        self.entry = entry
        self.records = records
        self.clock = time.monotonic
        self._live = False          # True once watch() subscribed: only then may refresh skip the walk
        self._dirty: set[str] = set()
        self._overflow = False
        self._walked_at: float | None = None
        self._lock = threading.Lock()

    def watch(self, events) -> None:
        """Mark a record dirty when its change event arrives (events are hints: the timed walk is the backup)."""
        self._live = True
        events.subscribe(f"{self.entry.id}.*", self.on_event)

    def on_event(self, envelope) -> None:
        raw = (envelope.get("data") or {}).get("record_id")
        try:
            record_id = str(UUID(str(raw)))
        except ValueError:
            return
        with self._lock:
            if len(self._dirty) >= MAX_DIRTY:
                self._overflow = True
            else:
                self._dirty.add(record_id)

    def active(self):
        """On only once the app holds a record: a record app has no descriptor to switch search on,
        so an app nobody has used is not a search provider (and a store that is not there is off)."""
        try:
            return bool(self.records.paths(self.entry))
        except (ApiError, OSError):
            return False

    def refresh(self, writer):
        now = self.clock()
        fresh_index = writer.cursor("files") is None   # the index was rebuilt (a format change): read everything again
        with self._lock:
            walk = (not self._live or self._walked_at is None or self._overflow or fresh_index
                    or now - self._walked_at >= FULL_WALK_SECONDS)
            dirty, self._dirty = self._dirty, set()   # a walk reads everything, so it covers these too
            if walk:
                self._overflow = False
        if not walk:
            for record_id in sorted(dirty):
                self._reread(writer, record_id)
            return
        self._walked_at = now
        paths = self.records.paths(self.entry)
        stamp = sha256()
        for path in paths:
            try:
                stat = path.stat()
            except FileNotFoundError:
                continue
            stamp.update(f"{path.name}:{stat.st_mtime_ns}:{stat.st_size}:{stat.st_ino}\n".encode())
        signature = stamp.hexdigest()
        if writer.cursor("files") == signature:
            return
        writer.clear()
        for path in paths:
            self._put(writer, self.records.read_revisions(self.records.path(self.entry, path.stem)))
        writer.set_cursor("files", signature)

    def _put(self, writer, rows):
        if rows and not (row := rows[-1]).deleted:
            writer.put(Item(str(row.id), row.kind, self.entry.id, self.entry.id, str(row.version), row.title,
                            f"onemind://app/{self.entry.id}/records/{row.id}",
                            body=" ".join([searchable_body(self.entry.id, row.body), *row.tags]),
                            edges=record_edges(row)))
            return True
        return False

    def _reread(self, writer, record_id):
        """Re-read one changed record file; a record that is gone or deleted leaves the index."""
        try:
            rows = self.records.read_revisions(self.records.path(self.entry, record_id))
        except (ApiError, OSError):
            with self._lock:
                self._overflow = True   # cannot trust this one: the next refresh walks everything
            return
        if not self._put(writer, rows):
            writer.delete(record_id)

    def visible(self, asker):
        def check(item):
            try:
                row = self.records.current(self.entry, UUID(item.id), asker.principal)
            except ApiError:
                return False
            return item.key == str(row.version) and item.title == row.title

        return check if (asker.principal.kind == "person" and asker.principal.role in self.entry.roles
                         and asker.may_call(f"GET /v1/builtin-apps/{self.entry.id}/records")) else lambda _: False
