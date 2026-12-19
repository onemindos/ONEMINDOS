# SPDX-License-Identifier: Apache-2.0
"""Search providers for Files, Settings and the bundled Tips pack.

files     every file and folder in the Files sync index (files/index.py), followed by its per-root
          revision so a refresh reads only what changed. A hit is shown to a person by role (their own
          Home, the Shared folder) and to an agent only under a folder grant the owner approved:
          exactly who may list that folder through GET /v1/files/list.
settings  every Settings page a built-in declares (descriptor spec.settingsPages). A page is shown to
          a person whose scopes allow the route the page reads; agents and apps do not browse Settings.
tips      the signed image pack, snapshotted when the provider is built. Only people see hits,
          filtered by role and OS version through TipsService.visible.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
from collections.abc import Callable
from time import monotonic
from urllib.parse import quote

from sqlalchemy import func, or_, select

from ..builtins import Descriptor
from ..files import paths
from ..files.access import is_person, parse_root, person_access
from ..files.errors import FilesError
from ..files.index import IndexRootRow, IndexRow
from ..identity import scopes as sc
from ..tips import TipsService
from . import documenttext, pdftext
from .index import Item, Writer
from .service import Asker, Provider, register_provider

FILE_TYPES = {"file": "file", "dir": "folder"}  # files_index type -> search type; symlinks are not searched
FILES_READ = "GET /v1/files/list"
TEXT_PER_REFRESH = 20  # the rest wait in a cursor so one query never reads a whole library
TEXT_SECONDS_PER_REFRESH = 0.5
PARSER_SECONDS = 2
log = logging.getLogger("onemind.search")


def files_link(root: str, path: str) -> str:
    return f"onemind://app/files/open?root={quote(root, safe='')}&path={quote(path, safe='')}"


def settings_link(app_id: str, page_id: str) -> str:
    return f"onemind://app/settings/{app_id}/{page_id}"


class FilesProvider(Provider):
    def __init__(self, descriptor: Descriptor, files):
        super().__init__(descriptor)
        self.files = files  # files.service.FilesService
        self.extract_pdf = pdftext.default_extractor(seconds=PARSER_SECONDS)
        self.extract_docx = documenttext.docx_extractor(seconds=PARSER_SECONDS)

    def _extractor(self, row: IndexRow) -> tuple[pdftext.Extractor, int] | None:
        if row.type != "file":
            return None
        name = row.name.lower()
        if name.endswith(".txt"):
            return documenttext.plain, documenttext.PLAIN_MAX_BYTES
        if name.endswith(".pdf") and self.extract_pdf is not None:
            return self.extract_pdf, pdftext.PDF_MAX_BYTES
        if name.endswith(".docx") and self.extract_docx is not None:
            return self.extract_docx, documenttext.DOCX_MAX_BYTES
        return None

    def _read_text(self, row: IndexRow, extract: pdftext.Extractor, max_bytes: int) -> str:
        """Open the indexed file through the same confined tree that Files reads."""
        try:
            with self.files._space(parse_root(row.root)) as space:
                parts = paths.split_path(row.path)
                with paths.dir_at(space, parts[:-1]) as d:
                    fd, st = paths.open_file_at(d, parts[-1])
            try:
                if st.st_size > max_bytes:
                    return ""
                with os.fdopen(fd, "rb", closefd=False) as f:
                    data = f.read(max_bytes + 1)
            finally:
                os.close(fd)
        except (FilesError, OSError):
            return ""
        return (extract(data) or "") if len(data) <= max_bytes else ""

    def _item(self, row: IndexRow, text: str = "") -> Item:
        parent = row.path.rsplit("/", 1)[0] or "/"
        where = "Shared" if row.root == "shared" else "Home"
        return Item(id=row.file_id, type=FILE_TYPES[row.type], app_id=self.app_id, scope=row.root, key=row.path,
                    title=row.name, subtitle=f"{where} {parent}", body=(row.path.replace("/", " ") + " " + text).strip(),
                    link=files_link(row.root, row.path))

    def refresh(self, w: Writer) -> None:
        db = self.files.index.db
        with db.session() as s:
            roots = {r.root: (r.revision, r.floor) for r in s.scalars(select(IndexRootRow))}
        for gone in w.scopes() - set(roots):
            w.delete_scope(gone)
            w.set_cursor(gone, None)
            w.set_cursor(f"text-todo:{gone}", None)
            w.set_cursor(f"text-version:{gone}", None)
            w.set_cursor(f"pdf-todo:{gone}", None)
        for root, (revision, floor) in sorted(roots.items()):
            cur = w.cursor(root)
            after = int(cur) if cur is not None else None
            self._queue_older_text(w, root, after is not None)
            if after == revision:
                continue
            q = select(IndexRow).where(IndexRow.root == root)
            # No cursor, or one the feed can no longer answer from (tombstones pruned): read the live tree again.
            full = after is None or after < floor or after > revision
            if full:
                w.delete_scope(root)
                q = q.where(IndexRow.deleted.is_(False))
                todo: dict[str, None] = {}
            else:
                q = q.where(IndexRow.revision > after)
                todo = dict.fromkeys(self._todo(w, root))
            with db.session() as s:
                for row in s.scalars(q.execution_options(yield_per=1000)):
                    if row.deleted or row.type not in FILE_TYPES:
                        w.delete(row.file_id)
                        todo.pop(row.file_id, None)
                    else:
                        w.put(self._item(row))
                        if self._extractor(row) is not None:
                            todo[row.file_id] = None
                        else:
                            todo.pop(row.file_id, None)
            w.set_cursor(f"text-todo:{root}", json.dumps(list(todo)) if todo else None)
            w.set_cursor(root, str(revision))
        # Names and revisions land even when a parser uses the rest of this refresh's time.
        budget = [TEXT_PER_REFRESH]
        deadline = monotonic() + TEXT_SECONDS_PER_REFRESH
        for root in sorted(roots):
            self._catch_up_text(w, root, budget, deadline)

    def _queue_older_text(self, w: Writer, root: str, indexed: bool) -> None:
        """Keep existing filename and PDF hits while backfilling newly searchable documents."""
        key = f"text-version:{root}"
        prior = w.cursor(key)
        version = f"{self.extract_pdf is not None}:{self.extract_docx is not None}"
        if prior == version:
            return
        if indexed:
            extensions = [".txt"]
            if self.extract_docx is not None:
                extensions.append(".docx")
            if prior is not None and self.extract_pdf is not None:
                extensions.append(".pdf")
            old_pdf = f"pdf-todo:{root}"
            todo = dict.fromkeys(self._todo(w, root) + json.loads(w.cursor(old_pdf) or "[]"))
            q = select(IndexRow.file_id).where(
                IndexRow.root == root, IndexRow.type == "file", IndexRow.deleted.is_(False),
                or_(*(func.lower(IndexRow.name).endswith(ext) for ext in extensions)),
            )
            with self.files.index.db.session() as s:
                todo.update(dict.fromkeys(s.scalars(q)))
            w.set_cursor(f"text-todo:{root}", json.dumps(list(todo)) if todo else None)
            w.set_cursor(old_pdf, None)
        w.set_cursor(key, version)

    @staticmethod
    def _todo(w: Writer, root: str) -> list[str]:
        raw = w.cursor(f"text-todo:{root}")
        return json.loads(raw) if raw else []

    def _catch_up_text(self, w: Writer, root: str, budget: list[int], deadline: float) -> None:
        if budget[0] <= 0 or monotonic() >= deadline:
            return
        todo = self._todo(w, root)
        if not todo:
            return
        take = todo[:budget[0]]
        q = select(IndexRow).where(IndexRow.file_id.in_(take), IndexRow.root == root, IndexRow.deleted.is_(False))
        with self.files.index.db.session() as s:
            rows = {row.file_id: row for row in s.scalars(q)}
        done = 0
        for file_id in take:
            if monotonic() >= deadline:
                break
            if (row := rows.get(file_id)) is not None and (reader := self._extractor(row)) is not None:
                budget[0] -= 1
                w.put(self._item(row, self._read_text(row, *reader)))
            done += 1
        rest = todo[done:]
        w.set_cursor(f"text-todo:{root}", json.dumps(rest) if rest else None)

    def visible(self, asker: Asker) -> Callable[[Item], bool]:
        p = asker.principal
        if not asker.may_call(FILES_READ):
            return lambda item: False
        if is_person(p):
            seen: dict[str, bool] = {}

            def by_role(item: Item) -> bool:
                if item.scope not in seen:
                    try:
                        seen[item.scope] = person_access(p, parse_root(item.scope)).read
                    except FilesError:
                        seen[item.scope] = False
                return seen[item.scope]
            return by_role
        grants = [(g.root, paths.split_path(g.path)) for g in self.files.grants_for(p)]  # agents only; else none

        def by_grant(item: Item) -> bool:
            try:
                parts = paths.split_path(item.key)
            except FilesError:
                return False
            return any(root == item.scope and paths.is_within(parts, prefix) for root, prefix in grants)
        return by_grant


class SettingsProvider(Provider):
    def __init__(self, descriptor: Descriptor, builtins):
        super().__init__(descriptor)
        self.builtins = builtins  # builtins.Builtins: every descriptor, switched on or off

    def refresh(self, w: Writer) -> None:
        pages = [(d.id, d.name, p) for _, d in sorted(self.builtins.descriptors.items())
                 for p in d.spec.get("settingsPages", [])]
        digest = hashlib.sha256(json.dumps(pages, sort_keys=True).encode()).hexdigest()
        if w.cursor("pages") == digest:
            return
        w.clear()
        for app_id, name, page in pages:
            w.put(Item(id=f"{app_id}.{page['id']}", type="page", app_id=app_id, scope=app_id, key=page["source"],
                       title=page["title"], subtitle=f"{name} settings",
                       body=f"{name} settings {page['id'].replace('-', ' ')}",
                       link=settings_link(app_id, page["id"])))
        w.set_cursor("pages", digest)

    def visible(self, asker: Asker) -> Callable[[Item], bool]:
        p = asker.principal
        if not is_person(p):
            return lambda item: False
        # A tokens-file person has no identity scopes: judge the page by the scopes of their role.
        who = asker if asker.scopes is not None else Asker(p, sc.role_scopes(p.role), asker.app_visible)
        return lambda item: who.may_call(item.key)


class TipsProvider(Provider):
    def __init__(self, descriptor: Descriptor, tips: TipsService):
        super().__init__(descriptor)
        self.tips = tips
        # The image pack stays fixed for the life of this provider. When #790 adds a signed /data
        # pack that can change at runtime, refresh() must rebuild from self.tips.loaded.
        pack = tips.loaded.pack
        self.items = [
            Item(id=tip.id, type="tip", app_id=self.app_id, scope=self.app_id, key=tip.id,
                 title=tip.title, subtitle="Tips", body=tip.body, link=f"onemind://app/tips/{tip.id}")
            for tip in pack.tips if tip.shows_on(tips.version)
        ] if pack is not None else []
        self.digest = hashlib.sha256(json.dumps([item.__dict__ for item in self.items], sort_keys=True).encode()).hexdigest()

    def refresh(self, w: Writer) -> None:
        if w.cursor("items") == self.digest:
            return
        w.clear()
        for item in self.items:
            w.put(item)
        w.set_cursor("items", self.digest)

    def visible(self, asker: Asker) -> Callable[[Item], bool]:
        if not is_person(asker.principal):
            return lambda item: False
        allowed = {tip.id for tip in self.tips.visible(asker.principal)}
        return lambda item: item.id in allowed


def _files(descriptor: Descriptor, app) -> Provider | None:
    svc = getattr(app.state, "files_service", None)
    return FilesProvider(descriptor, svc) if svc is not None else None


def _settings(descriptor: Descriptor, app) -> Provider | None:
    reg = getattr(app.state, "builtins", None)
    return SettingsProvider(descriptor, reg) if reg is not None else None


def _tips(descriptor: Descriptor, app) -> Provider | None:
    svc = getattr(app.state, "tips", None)
    return TipsProvider(descriptor, svc) if svc is not None and svc.loaded.pack is not None else None


register_provider("files", _files)
register_provider("settings", _settings)
register_provider("tips", _tips)
