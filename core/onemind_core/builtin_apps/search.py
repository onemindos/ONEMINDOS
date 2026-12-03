# SPDX-License-Identifier: Apache-2.0
"""Index the record files in the gateway's existing cross-app FTS index."""

from hashlib import sha256
from uuid import UUID

from ..builtins import Descriptor
from ..errors import ApiError
from ..search.index import Item, node_key
from ..search.service import Provider
from .records import searchable_body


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

    def active(self):
        """On only once the app holds a record: a record app has no descriptor to switch search on,
        so an app nobody has used is not a search provider (and a store that is not there is off)."""
        try:
            return bool(self.records.paths(self.entry))
        except (ApiError, OSError):
            return False

    def refresh(self, writer):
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
            rows = self.records.read_revisions(self.records.path(self.entry, path.stem))
            if rows and not (row := rows[-1]).deleted:
                writer.put(Item(str(row.id), row.kind, self.entry.id, self.entry.id, str(row.version), row.title,
                                f"onemind://app/{self.entry.id}/records/{row.id}",
                                body=" ".join([searchable_body(self.entry.id, row.body), *row.tags]),
                                edges=record_edges(row)))
        writer.set_cursor("files", signature)

    def visible(self, asker):
        def check(item):
            try:
                row = self.records.current(self.entry, UUID(item.id), asker.principal)
            except ApiError:
                return False
            return item.key == str(row.version) and item.title == row.title

        return check if (asker.principal.kind == "person" and asker.principal.role in self.entry.roles
                         and asker.may_call(f"GET /v1/builtin-apps/{self.entry.id}/records")) else lambda _: False
