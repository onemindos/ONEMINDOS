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
from urllib.parse import quote

from sqlalchemy import select

from ..builtins import Descriptor
from ..files import paths
from ..files.access import is_person, parse_root, person_access
from ..files.errors import FilesError
from ..files.index import IndexRootRow, IndexRow
from ..files.visibility import system_artifact
from ..identity import scopes as sc
from ..tips import TipsService
from . import pdftext
from .index import Item, Writer
from .service import Asker, Provider, register_provider

FILE_TYPES = {"file": "file", "dir": "folder"}  # files_index type -> search type; symlinks are not searched
FILES_READ = "GET /v1/files/list"
PDF_PER_REFRESH = 20  # PDFs read per refresh; the rest wait in a cursor so one query never reads a whole library
log = logging.getLogger("onemind.search")


def files_link(root: str, path: str) -> str:
    return f"onemind://app/files/open?root={quote(root, safe='')}&path={quote(path, safe='')}"


def settings_link(app_id: str, page_id: str) -> str:
    return f"onemind://app/settings/{app_id}/{page_id}"


class FilesProvider(Provider):
    def __init__(self, descriptor: Descriptor, files):
        super().__init__(descriptor)
        self.files = files  # files.service.FilesService
        self.extract_pdf = pdftext.default_extractor()  # None where the sandbox is missing: names only

    def _pdf_text(self, row: IndexRow) -> str:
        """Body text of a PDF row, read by the gateway and parsed in the sandbox; "" if unavailable."""
        try:
            with self.files._space(parse_root(row.root)) as space:
                parts = paths.split_path(row.path)
                with paths.dir_at(space, parts[:-1]) as d:
                    fd, st = paths.open_file_at(d, parts[-1])
            try:
                if st.st_size > pdftext.PDF_MAX_BYTES:
                    return ""
                with os.fdopen(fd, "rb", closefd=False) as f:
                    data = f.read(pdftext.PDF_MAX_BYTES + 1)
            finally:
                os.close(fd)
        except (FilesError, OSError):
            return ""
        return self.extract_pdf(data) or ""

    def _item(self, row: IndexRow, pdf: str = "") -> Item:
        parent = row.path.rsplit("/", 1)[0] or "/"
        where = "Shared" if row.root == "shared" else "Home"
        return Item(id=row.file_id, type=FILE_TYPES[row.type], app_id=self.app_id, scope=row.root, key=row.path,
                    title=row.name, subtitle=f"{where} {parent}", body=(row.path.replace("/", " ") + " " + pdf).strip(),
                    link=files_link(row.root, row.path))

    def refresh(self, w: Writer) -> None:
        db = self.files.index.db
        with db.session() as s:
            roots = {r.root: (r.revision, r.floor) for r in s.scalars(select(IndexRootRow))}
        budget = [PDF_PER_REFRESH]
        for root in sorted(roots):  # PDFs left over from an earlier refresh get their text first
            self._catch_up_pdfs(w, root, budget)
        for gone in w.scopes() - set(roots):
            w.delete_scope(gone)
            w.set_cursor(gone, None)
        for root, (revision, floor) in sorted(roots.items()):
            cur = w.cursor(root)
            after = int(cur) if cur is not None else None
            if after == revision:
                continue
            q = select(IndexRow).where(IndexRow.root == root)
            # No cursor, or one the feed can no longer answer from (tombstones pruned): read the live tree again.
            full = after is None or after < floor or after > revision
            if full:
                w.delete_scope(root)
                q = q.where(IndexRow.deleted.is_(False))
            else:
                q = q.where(IndexRow.revision > after)
            with db.session() as s:
                for row in s.scalars(q.execution_options(yield_per=1000)):
                    if row.deleted or row.type not in FILE_TYPES or system_artifact(row.path):
                        w.delete(row.file_id)
                    else:
                        w.put(self._item(row, self._pdf_for(w, row, budget)))
            w.set_cursor(root, str(revision))

    def _is_pdf(self, row: IndexRow) -> bool:
        return self.extract_pdf is not None and row.type == "file" and row.name.lower().endswith(".pdf")

    def _pdf_for(self, w: Writer, row: IndexRow, budget: list[int]) -> str:
        if not self._is_pdf(row):
            return ""
        if budget[0] <= 0:
            self._defer(w, row)
            return ""
        budget[0] -= 1
        return self._pdf_text(row)

    @staticmethod
    def _todo(w: Writer, root: str) -> list[str]:
        raw = w.cursor(f"pdf-todo:{root}")
        return json.loads(raw) if raw else []

    def _defer(self, w: Writer, row: IndexRow) -> None:
        todo = self._todo(w, row.root)
        if row.file_id not in todo:
            w.set_cursor(f"pdf-todo:{row.root}", json.dumps([*todo, row.file_id]))

    def _catch_up_pdfs(self, w: Writer, root: str, budget: list[int]) -> None:
        todo = self._todo(w, root)
        if not todo or self.extract_pdf is None:
            return
        take, rest = todo[:budget[0]], todo[budget[0]:]
        budget[0] -= len(take)
        with self.files.index.db.session() as s:
            rows = list(s.scalars(select(IndexRow).where(IndexRow.file_id.in_(take), IndexRow.root == root)))
        for row in rows:
            if not row.deleted and not system_artifact(row.path) and self._is_pdf(row):
                w.put(self._item(row, self._pdf_text(row)))
        w.set_cursor(f"pdf-todo:{root}", json.dumps(rest) if rest else None)

    def visible(self, asker: Asker) -> Callable[[Item], bool]:
        p = asker.principal
        if not asker.may_call(FILES_READ):
            return lambda item: False
        if is_person(p):
            seen: dict[str, bool] = {}

            def by_role(item: Item) -> bool:
                if system_artifact(item.key):
                    return False
                if item.scope not in seen:
                    try:
                        seen[item.scope] = person_access(p, parse_root(item.scope)).read
                    except FilesError:
                        seen[item.scope] = False
                return seen[item.scope]
            return by_role
        grants = [(g.root, paths.split_path(g.path)) for g in self.files.grants_for(p)]  # agents only; else none

        def by_grant(item: Item) -> bool:
            if system_artifact(item.key):
                return False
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
