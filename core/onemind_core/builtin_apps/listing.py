# SPDX-License-Identifier: Apache-2.0
"""How a list of items is put in order, where its next page starts, and what is kept so that it opens no file twice."""

import json
import threading
from base64 import urlsafe_b64decode, urlsafe_b64encode
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from ..errors import ApiError
from ..monitoring.redact import redact_text
from .store import BuiltinRecord, RecordStore, Stamp

Order = Literal["changed", "created", "title"]

EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
TITLE_KEY = 100                    # letters of a title that decide its place; items alike in them go by id
MAX_CURSOR = 1000
KEEP_CHARS = 32 * 1024 * 1024      # letters of text kept for one app; items beyond it are read again when needed


def newest_first(moment: datetime) -> int:
    aware = moment if moment.tzinfo else moment.replace(tzinfo=UTC)
    return -((aware - EPOCH) // timedelta(microseconds=1))


def place(order: Order, row: BuiltinRecord, for_agent: bool) -> tuple[int | str, str]:
    """Where an item stands in a list. The id makes it unique, so no two items ever share a place.

    For an agent, order by title goes by the title as an agent is shown it, with secrets blacked out: the place is
    written into the mark for the next page, and the order itself would tell something about what is hidden."""
    if order == "title":
        key = (redact_text(row.title) if for_agent else row.title).casefold()[:TITLE_KEY]
    else:
        key = newest_first(row.updated_at if order == "changed" else row.created_at)
    return key, str(row.id)


def cursor_of(order: Order, row: BuiltinRecord, for_agent: bool) -> str:
    """The mark for the page after this item. It holds the item's place, not its number in the list, so items that
    come or go between two pages move nothing. A client only hands it back."""
    mark = json.dumps([order, *place(order, row, for_agent)], ensure_ascii=False)
    return urlsafe_b64encode(mark.encode()).decode().rstrip("=")


def read_cursor(order: Order, cursor: str) -> tuple[int | str, str] | None:
    """The place a cursor stands for; None for the first page. A cursor of another order is refused."""
    if not cursor:
        return None
    try:
        made_for, key, id = json.loads(urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)))
        if len(cursor) > MAX_CURSOR or made_for != order or type(key) is not (str if order == "title" else int):
            raise ValueError
        return key, str(UUID(id))
    except (ValueError, TypeError, AttributeError, RecursionError):
        raise ApiError(422, "conflict", "bad cursor", reason="invalid_cursor") from None


@dataclass(frozen=True, slots=True)
class Kept:
    """An item's newest version. `whole` is false when its text was left out to save memory."""
    stamp: Stamp
    row: BuiltinRecord
    author_only: bool
    whole: bool


class Shelf:
    """The newest version of every item of one app, read again only when the item's file changed."""

    def __init__(self, store: RecordStore, app_id: str, author_only: Callable[[list[BuiltinRecord]], bool],
                 keep_chars: int = KEEP_CHARS):
        self.store, self.app_id, self.author_only, self.keep_chars = store, app_id, author_only, keep_chars
        self._kept: dict[str, Kept] = {}
        self._chars = 0
        self._lock = threading.Lock()

    def _drop(self, id: str) -> None:
        old = self._kept.pop(id, None)
        if old is not None:
            self._chars -= len(old.row.body)

    def items(self) -> list[Kept]:
        with self._lock:
            # The stamp is taken before the file is read. A write in between leaves an old stamp on new text, and the
            # next list reads the file once more; the other way round it would miss the change.
            stamps = self.store.stamps(self.app_id)
            for id in self._kept.keys() - stamps.keys():
                self._drop(id)
            for id, stamp in stamps.items():
                if (old := self._kept.get(id)) is not None and old.stamp == stamp:
                    continue
                self._drop(id)
                if not (rows := self.store.read(self.app_id, id)):
                    continue
                row = rows[-1]
                whole = self._chars + len(row.body) <= self.keep_chars
                if not whole:
                    row = row.model_copy(update={"body": ""})
                self._chars += len(row.body)
                self._kept[id] = Kept(stamp, row, self.author_only(rows), whole)
            return list(self._kept.values())


class NamedCount(BaseModel):
    id: str
    count: int


class RecordCounts(BaseModel):
    """How many items the caller may read. Items they may not read are in no number."""
    all: int
    shared_with_me: int = Field(description="Written by someone else and shared with the caller")
    kinds: list[NamedCount]
    tags: list[NamedCount] = Field(description="Upper and lower case count as one tag, as in the tag filter")
    places: list[NamedCount]
    deleted: int | None = Field(description="The caller's own recently deleted items; null for an agent, which never sees them")


def count(kinds: list[str], rows: Iterable[BuiltinRecord], me: str | None, deleted: int | None) -> RecordCounts:
    total = shared = 0
    by_kind, places = dict.fromkeys(kinds, 0), {}
    tags: dict[str, list] = {}
    for row in rows:
        total += 1
        shared += row.author != me
        by_kind[row.kind] = by_kind.get(row.kind, 0) + 1
        for folded, tag in {tag.casefold(): tag for tag in row.tags}.items():
            seen = tags.setdefault(folded, [tag, 0])
            seen[0], seen[1] = min(seen[0], tag), seen[1] + 1
        if row.place_id is not None:
            places[row.place_id] = places.get(row.place_id, 0) + 1
    named = [NamedCount(id=tag, count=n) for _, (tag, n) in sorted(tags.items())]
    return RecordCounts(all=total, shared_with_me=shared, kinds=[NamedCount(id=k, count=n) for k, n in by_kind.items()],
                        tags=named, places=[NamedCount(id=p, count=n) for p, n in sorted(places.items())], deleted=deleted)
