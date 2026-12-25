# SPDX-License-Identifier: Apache-2.0
"""Who may read and change a built-in app's items, and what a change means: versions, deleting, bringing back.

Where the text lies is store.py, below this file. Order, pages and numbers are listing.py. Search is an index that can
be built again at any time."""

import json
import logging
from collections.abc import Callable, Iterator, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Literal
from uuid import NAMESPACE_URL, UUID, uuid5

from pydantic import BaseModel, Field

from ..auth import Principal
from ..errors import ApiError
from ..jsonbody import JsonBody
from ..sections import config_section
from . import BuiltinAppEntry
from .listing import Kept, Order, RecordCounts, Shelf, count, place, read_cursor
from .store import BuiltinRecord, RecordInput, RecordStore, SmallText, Stamp, extension
from .store import LinkID as LinkID, atomic_write as atomic_write  # callers import both from here

log = logging.getLogger("onemind.records")


@config_section("builtin_records")
@dataclass(frozen=True)
class RecordSettings:
    root: Path | None = None


class RecordUpdate(RecordInput):
    version: int = Field(ge=1, strict=True)


class CreateRecordRequest(JsonBody):
    change: Literal["create"]
    record: RecordInput


class UpdateRecordRequest(JsonBody):
    change: Literal["update"]
    record_id: UUID
    record: RecordUpdate


class DeleteRecordRequest(JsonBody):
    change: Literal["delete"]
    record_id: UUID
    version: int = Field(ge=1, strict=True)


class BringBack(JsonBody):
    version: int = Field(ge=1, strict=True, description="The item's newest version. Deleting made one too: an item "
                                                        "deleted at version 3 is at version 4.")
    from_version: int | None = Field(default=None, ge=1, strict=True, description=(
        "Leave out to bring a deleted item back as it was. Name an earlier version to make its content the newest "
        "version; who the item is shared with stays as it is now, and every version stays in the history."))


class RestoreRecordRequest(BringBack):
    change: Literal["restore"]
    record_id: UUID


class TagRecordRequest(JsonBody):
    change: Literal["add_tag", "remove_tag"]
    record_id: UUID
    version: int = Field(ge=1, strict=True)
    tag: SmallText


RecordChange = Annotated[CreateRecordRequest | UpdateRecordRequest | DeleteRecordRequest | RestoreRecordRequest,
                         Field(discriminator="change")]
OneOfMany = Annotated[DeleteRecordRequest | RestoreRecordRequest | TagRecordRequest, Field(discriminator="change")]


class ManyChanges(JsonBody):
    changes: list[OneOfMany] = Field(min_length=1, max_length=100)


class ChangeAnswer(BaseModel):
    record_id: UUID
    ok: bool
    version: int | None = Field(default=None, description="The item's newest version after the change")
    error: str | None = None
    message: str | None = None


DELETED_FOR_GOOD = "deleted_for_good"
CONTENT = ("kind", "title", "body", "place_id", "node_id", "tags")   # what an earlier version gives back


def missing() -> ApiError:
    return ApiError(404, "not_found", "no such built-in app record")


def stale() -> ApiError:
    return ApiError(409, "stale_precondition", "record changed; reload it and try again")


def asked_version(change) -> int:
    return change.record.version if change.change == "update" else change.version


def source_of(history: list[BuiltinRecord], change: BringBack, agent_id: str | None) -> BuiltinRecord:
    """The version whose content comes back. The caller has checked who may ask."""
    current = history[-1]
    if change.version != current.version:
        # An agent is not told that an item is deleted, so a wrong guess looks like an item that is not there.
        raise missing() if current.deleted and agent_id is not None else stale()
    if change.from_version is None:
        if not current.deleted:
            raise ApiError(409, "stale_precondition", "this item is not deleted; name the earlier version to go back to")
        return current
    source = next((row for row in history if row.version == change.from_version), None)
    if source is None or (agent_id is not None and agent_id not in source.shared_agents):
        raise missing()
    if source is current and not current.deleted:
        raise ApiError(409, "stale_precondition", "this version is already the newest one")
    return source


def retagged(record: BuiltinRecord, change: TagRecordRequest) -> list[str] | None:
    """The item's tags after the change, or None when it changes nothing. Upper and lower case are one tag."""
    others = [tag for tag in record.tags if tag.casefold() != change.tag.casefold()]
    if (len(others) == len(record.tags)) == (change.change == "remove_tag"):
        return None
    if change.change == "remove_tag":
        return others
    if len(others) >= 20:
        raise ApiError(422, "conflict", "an item can have at most 20 tags")
    return [*others, change.tag]


def may_read(p: Principal, record: BuiltinRecord) -> bool:
    if p.kind == "agent":
        return p.id in record.shared_agents
    return p.kind == "person" and (p.id == record.author or p.role in record.shared_roles)


def managed_records(app: BuiltinAppEntry) -> bool:
    return getattr(extension(app.id), "READ_ONLY", False)


def record_events(app: BuiltinAppEntry) -> tuple[str, ...]:
    return getattr(extension(app.id), "EVENTS", ("created", "updated", "deleted", "restored", "purged"))


def private_records(app: BuiltinAppEntry) -> bool:
    return getattr(extension(app.id), "PRIVATE", False)


def author_only(app: BuiltinAppEntry, rows: list[BuiltinRecord]) -> bool:
    # A later edit cannot make a private revision shareable by removing its tag.
    check = getattr(extension(app.id), "author_only", None)
    return check is not None and any(check(row) for row in rows)


def validate_record(app: BuiltinAppEntry, record: RecordInput) -> None:
    if record.kind not in app.kinds:
        raise ApiError(422, "conflict", "record kind is not in this app's manifest")
    own = extension(app.id)
    if validator := getattr(own, "validate_input", None):
        validator(record)
    elif validator := getattr(own, "validate_body", None):
        validator(record.body)


def searchable_body(app_id: str, body: str) -> str:
    formatter = getattr(extension(app_id), "search_body", None)
    return formatter(body) if formatter else body


class Records:
    def __init__(self, root: Path, gw):
        self.root = root
        self.gw = gw
        self.store = RecordStore(root)
        self._shelves: dict[str, Shelf] = {}

    # ---- the store, by app ------------------------------------------------------------------------------
    def available(self) -> None:
        self.store.available()

    def app_dir(self, app: BuiltinAppEntry) -> Path:
        return self.store.folder(app.id)

    def locked(self, app: BuiltinAppEntry) -> AbstractContextManager[None]:
        return self.store.locked(app.id)

    def path(self, app: BuiltinAppEntry, id: UUID | str) -> Path:
        return self.store.path(app.id, id)

    def stamps(self, app: BuiltinAppEntry) -> dict[str, Stamp]:
        return self.store.stamps(app.id)

    def used(self, app: BuiltinAppEntry) -> bool:
        return self.store.used(app.id)

    def versions(self, app: BuiltinAppEntry, id: UUID | str) -> list[BuiltinRecord]:
        """Every version of an item with no check of who asks: for the gateway's own work, never for an answer."""
        return self.store.read(app.id, id)

    @staticmethod
    def id_for_create(app: BuiltinAppEntry, p: Principal, key: str) -> UUID:
        return uuid5(NAMESPACE_URL, json.dumps([app.id, p.id, key]))

    create_id = id_for_create

    # ---- reading ----------------------------------------------------------------------------------------
    def current(self, app: BuiltinAppEntry, id: UUID, p: Principal) -> BuiltinRecord:
        history = self.history(app, id, p)
        if history[-1].deleted:
            raise missing()
        return history[-1]

    def history(self, app: BuiltinAppEntry, id: UUID, p: Principal) -> list[BuiltinRecord]:
        rows = self._readable(app, id, p)
        if p.kind == "person" and p.id == rows[-1].author:
            return rows
        if rows[-1].deleted:
            raise missing()
        return [row for row in rows if may_read(p, row)]

    def _readable(self, app: BuiltinAppEntry, id: UUID, p: Principal) -> list[BuiltinRecord]:
        self.available()
        rows = self.versions(app, id)
        if not rows or not may_read(p, rows[-1]):
            raise missing()
        if (p.kind != "person" or p.id != rows[-1].author) and author_only(app, rows):
            raise missing()
        return rows

    def _shelf(self, app: BuiltinAppEntry) -> list[Kept]:
        shelf = self._shelves.get(app.id) or self._shelves.setdefault(
            app.id, Shelf(self.store, app.id, lambda rows: author_only(app, rows)))
        return shelf.items()

    @staticmethod
    def _shows(p: Principal, row: BuiltinRecord, private: bool, deleted: bool) -> bool:
        mine = p.kind == "person" and p.id == row.author
        if deleted or row.deleted:
            return deleted and row.deleted and mine   # deleted items are their author's alone
        return may_read(p, row) and (mine or not private)

    def _whole(self, app: BuiltinAppEntry, kept: Kept) -> BuiltinRecord | None:
        """The item with its text. If the file must be read again and holds a newer version by now, the item is left
        out: who may read it and its place in the list were decided for the version before."""
        if kept.whole:
            return kept.row
        rows = self.versions(app, kept.row.id)
        return rows[-1] if rows and rows[-1].version == kept.row.version else None

    def list(self, app: BuiltinAppEntry, p: Principal, q: str = "", after: str = "", *, order: Order = "changed",
             kind: str | None = None, shared_with_me: bool = False, place_id: str | None = None,
             tag: str | None = None, deleted: bool = False) -> Iterator[BuiltinRecord]:
        """The items this person or agent may read, in order, from the place after the cursor `after`."""
        start, for_agent = read_cursor(order, after), p.kind != "person"
        terms = q.casefold().split()

        def wanted(kept: Kept) -> bool:
            row = kept.row
            return (self._shows(p, row, kept.author_only, deleted)
                    and (kind is None or row.kind == kind)
                    and (not shared_with_me or p.kind != "person" or row.author != p.id)
                    and (place_id is None or row.place_id == place_id)
                    and (tag is None or any(value.casefold() == tag.casefold() for value in row.tags)))

        def rows() -> Iterator[BuiltinRecord]:
            placed = ((place(order, kept.row, for_agent), kept) for kept in self._shelf(app) if wanted(kept))
            for at, kept in sorted(placed, key=lambda pair: pair[0]):
                if (start is not None and at <= start) or (row := self._whole(app, kept)) is None:
                    continue
                content = " ".join([row.title, searchable_body(app.id, row.body), *row.tags]).casefold() if terms else ""
                if all(term in content for term in terms):
                    yield row

        return rows()

    def counts(self, app: BuiltinAppEntry, p: Principal,
               allowed: Callable[[BuiltinRecord], bool] = lambda _: True) -> RecordCounts:
        """Numbers for the places to look, over what the caller may read and nothing else."""
        items = self._shelf(app)
        person = p.kind == "person"
        return count(app.kinds, (kept.row for kept in items
                                 if self._shows(p, kept.row, kept.author_only, False) and allowed(kept.row)),
                     p.id if person else None,
                     sum(self._shows(p, kept.row, kept.author_only, True) for kept in items) if person else None)

    def restorable(self, app: BuiltinAppEntry, p: Principal,
                   change: RestoreRecordRequest) -> tuple[BuiltinRecord, BuiltinRecord]:
        """The item as it is now and the version that would come back, for whoever asks an owner to approve it."""
        rows = self._readable(app, change.record_id, p)
        if p.kind == "person" and p.id != rows[-1].author:
            raise missing()
        return rows[-1], source_of(rows, change, p.id if p.kind == "agent" else None)

    # ---- changing ---------------------------------------------------------------------------------------
    @staticmethod
    def _may_write(p: Principal) -> None:
        if p.kind != "person" or p.role == "guest":
            raise ApiError(403, "permission_denied", "this principal cannot edit built-in app records")

    def change(self, app: BuiltinAppEntry, p: Principal, change: RecordChange | TagRecordRequest, key: str = "", *,
               agent_id: str | None = None) -> tuple[BuiltinRecord, bool]:
        """Make one change and say whether anything was written. `agent_id` is the agent that asked for it."""
        self._may_write(p)
        if change.change in ("create", "update"):
            validate_record(app, change.record)
        with self.locked(app):
            if change.change == "create":
                return self._create(app, p, change.record, self.id_for_create(app, p, key))
            history = self.versions(app, change.record_id)
            if not history or history[-1].author != p.id:
                raise missing()
            current = history[-1]
            if agent_id is not None and (agent_id not in current.shared_agents or author_only(app, history)):
                raise missing()
            if change.change == "restore":
                verb = "restored"
                fields = source_of(history, change, agent_id).model_dump(include=set(CONTENT)) | {"deleted": False}
            elif current.version != asked_version(change) or current.deleted:
                raise stale()
            elif change.change == "delete":
                verb, fields = "deleted", {"deleted": True}
            elif change.change == "update":
                verb, fields = "updated", change.record.model_dump(exclude={"version"})
            elif (tags := retagged(current, change)) is None:
                return current, False
            else:
                verb, fields = "updated", {"tags": tags}
            row = current.model_copy(update={**fields, "updated_at": self.gw.clock(), "version": current.version + 1})
            self._save(app, p, [*history, row], verb)
            return row, True

    def _create(self, app: BuiltinAppEntry, p: Principal, record: RecordInput, id: UUID) -> tuple[BuiltinRecord, bool]:
        data = record.model_dump(exclude={"version"})
        if history := self.versions(app, id):
            original = history[0]
            if original.author != p.id or original.model_dump(include=set(data)) != data:
                raise ApiError(409, "conflict", "idempotency key belongs to a different record")
            return original, False
        if self.store.removed(app.id, id):
            raise ApiError(409, "conflict", "this item was deleted for good", reason=DELETED_FOR_GOOD)
        now = self.gw.clock()
        row = BuiltinRecord(**data, id=id, author=p.id, created_at=now, updated_at=now, version=1)
        self._save(app, p, [row], "created")
        return row, True

    def _save(self, app: BuiltinAppEntry, p: Principal, history: Sequence[BuiltinRecord], verb: str) -> None:
        row = history[-1]
        if (row.shared_roles or row.shared_agents) and not row.deleted and author_only(app, history):
            raise ApiError(422, "conflict", "a private record cannot be shared")
        self.store.write(app.id, row.id, history)
        self._tell(app, p, row, verb)

    def _tell(self, app: BuiltinAppEntry, p: Principal, row: BuiltinRecord, verb: str) -> None:
        """One line in the audit log and one event, with ids only."""
        self.gw.events.publish_event(app.id, verb, {"record_id": str(row.id), "version": row.version},
                                     principal=p.as_dict(), resource={"kind": "record", "id": str(row.id)})

    def change_many(self, app: BuiltinAppEntry, p: Principal, changes: Sequence[OneOfMany]) -> Sequence[ChangeAnswer]:
        """Each change stands alone: it is saved, logged and answered by itself, and a refused one stops no other."""
        self._may_write(p)
        answers = []
        for change in changes:
            try:
                row, _ = self.change(app, p, change)
                answers.append(ChangeAnswer(record_id=row.id, ok=True, version=row.version))
            except ApiError as exc:
                answers.append(ChangeAnswer(record_id=change.record_id, ok=False, error=exc.error, message=exc.message))
            except Exception as exc:   # a full disk, or a damaged file: each app's format fails in its own way
                # Only the kind of error: its text can hold a piece of the item.
                log.error("could not change item %s in %s: %s", change.record_id, app.id, type(exc).__name__)
                answers.append(ChangeAnswer(record_id=change.record_id, ok=False, error="unavailable",
                                            message="the box could not read or save this item"))
        return answers

    def purge(self, app: BuiltinAppEntry, p: Principal, id: UUID, version: int) -> None:
        """Delete one of the person's own deleted items for good: its text, its history and its files."""
        self._may_write(p)
        with self.locked(app):
            history = self.versions(app, id)
            if not history or history[-1].author != p.id:
                raise missing()
            if not history[-1].deleted or history[-1].version != version:
                raise ApiError(409, "stale_precondition", "only a deleted item can be deleted for good; reload the list")
            self.store.remove(app.id, id)
            self._tell(app, p, history[-1], "purged")
