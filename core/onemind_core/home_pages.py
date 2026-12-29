# SPDX-License-Identifier: Apache-2.0
"""Personal Home pages with a first-page widget list kept by the v3 Home document."""

from datetime import datetime, timedelta
from itertools import combinations
from typing import Annotated, Literal, Self
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import ConfigDict, Field, model_validator
from sqlalchemy import JSON, DateTime, Integer, String, select, update
from sqlalchemy.orm import Mapped, mapped_column

from .files.access import parse_root
from .files.errors import FilesError
from .files.paths import split_path
from .home import ITEM_ID, MAX_WIDGETS, HomeBody, HomeRow, Widget
from .jsonbody import JsonBody
from .ledger import Base, utc
from .store import FeatureSchema, SqlRepository

SCHEMA = FeatureSchema("home_pages")
HOME = "home"
COLUMNS = 12
LAST_ROW = 512
MAX_CARDS = 24
PAGE_ID = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9-]{0,49}$")]
CARD_ID = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,79}$")]
SLUG = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9-]{0,62}$")]


class PageModel(JsonBody):
    model_config = ConfigDict(extra="forbid")


class FileLocation(PageModel):
    root: str = Field(max_length=205)
    path: str = Field(max_length=4096)

    @model_validator(mode="after")
    def valid_location(self) -> Self:
        try:
            parse_root(self.root)
            if not split_path(self.path):
                raise ValueError("a file card needs a file path")
        except FilesError:
            raise ValueError("a file card needs a valid file location") from None
        return self


class FileCardRef(PageModel):
    kind: Literal["file"]
    location: FileLocation


class NoteCardRef(PageModel):
    kind: Literal["note"]
    id: str = Field(max_length=80)

    @model_validator(mode="after")
    def valid_note(self) -> Self:
        UUID(self.id)
        return self


class MachineCardRef(PageModel):
    kind: Literal["machine"]
    id: str = Field(pattern=r"^(node|hub|vm):[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


class SurfaceCardRef(PageModel):
    kind: Literal["screen", "app", "builtin", "settings"]
    id: SLUG


CardReference = Annotated[FileCardRef | NoteCardRef | MachineCardRef | SurfaceCardRef, Field(discriminator="kind")]


class CardContent(PageModel):
    kind: Literal["heading", "text", "website"]
    title: str = Field(min_length=1, max_length=80)
    value: str | None = Field(default=None, max_length=2048)

    @model_validator(mode="after")
    def safe_content(self) -> Self:
        if not self.title.strip() or any(ord(c) < 32 or ord(c) == 127 for c in self.title):
            raise ValueError("a card title must fit on one line")
        if self.kind == "website":
            value = self.value or ""
            if any(c.isspace() or ord(c) < 32 or c == "\\" for c in value):
                raise ValueError("a website card needs a plain HTTPS address")
            address = urlsplit(value)
            if address.scheme != "https" or not address.hostname or address.username is not None or address.password is not None:
                raise ValueError("a website card needs a plain HTTPS address")
            address.port  # reject a malformed port
        return self


class HomePageCard(PageModel):
    id: CARD_ID
    size: Literal["regular", "large"]
    x: int = Field(ge=0, lt=COLUMNS)
    y: int = Field(ge=0, le=LAST_ROW)
    width: int = Field(ge=3, le=COLUMNS)
    height: int = Field(ge=2, le=12)
    reference: CardReference | None = None
    content: CardContent | None = None
    unavailable: bool = False

    @property
    def is_widget(self) -> bool:
        return ITEM_ID.fullmatch(self.id) is not None

    @model_validator(mode="after")
    def valid_card(self) -> Self:
        if self.x + self.width > COLUMNS:
            raise ValueError("a card must fit within twelve columns")
        if self.reference is not None and self.content is not None:
            raise ValueError("a card cannot have both a reference and plain content")
        if self.unavailable and (self.reference is not None or self.content is not None):
            raise ValueError("an unavailable card must not send a target")
        if self.is_widget:
            if self.reference is not None or self.content is not None:
                raise ValueError("a legacy widget ID cannot identify another kind of card")
            Widget(id=self.id, size=self.size)
        elif self.reference is None and self.content is None and not self.unavailable:
            raise ValueError("a card needs a reference or plain content")
        return self

    def overlaps(self, other: Self) -> bool:
        return (self.x < other.x + other.width and other.x < self.x + self.width
                and self.y < other.y + other.height and other.y < self.y + self.height)


class HomePage(PageModel):
    id: PAGE_ID
    name: str = Field(min_length=1, max_length=50)
    cards: list[HomePageCard] = Field(max_length=MAX_CARDS)

    @model_validator(mode="after")
    def valid_page(self) -> Self:
        if not self.name.strip() or any(ord(c) < 32 or ord(c) == 127 for c in self.name):
            raise ValueError("a page name must fit on one line")
        if len({card.id for card in self.cards}) != len(self.cards):
            raise ValueError("card IDs must be unique on a page")
        if any(left.overlaps(right) for left, right in combinations(self.cards, 2)):
            raise ValueError("cards cannot overlap")
        return self


class HomePagesDocument(PageModel):
    version: Literal[1] = 1
    pages: list[HomePage] = Field(min_length=1, max_length=21)

    @model_validator(mode="after")
    def first_is_home(self) -> Self:
        if self.pages[0].id != HOME or self.pages[0].name != "Home":
            raise ValueError("Home is the first page")
        if len({page.id for page in self.pages}) != len(self.pages):
            raise ValueError("page IDs must be unique")
        widgets = sum(card.is_widget for card in self.pages[0].cards)
        if widgets > MAX_WIDGETS or len(self.pages[0].cards) - widgets > MAX_WIDGETS:
            raise ValueError("Home can hold twelve legacy widgets and twelve other cards")
        return self


class HomePagesView(HomePagesDocument):
    initialised: bool = False


class HomePagesRow(Base):
    __tablename__ = "home_pages_documents"
    person_id: Mapped[str] = mapped_column(String(200), primary_key=True)
    doc: Mapped[dict] = mapped_column(JSON)
    revision: Mapped[int] = mapped_column(Integer)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


def first_free(widgets: list[HomePageCard], widget: Widget) -> HomePageCard:
    width, height = (8, 5) if widget.size == "large" else (4, 3)
    for y in range(LAST_ROW + 1):
        for x in range(COLUMNS - width + 1):
            card = HomePageCard(id=widget.id, size=widget.size, x=x, y=y, width=width, height=height)
            if not any(card.overlaps(placed) for placed in widgets):
                return card
    raise ValueError("the first page has no room for this widget")


def compose(doc: HomePagesDocument, widgets: list[Widget], *, initialised: bool) -> HomePagesDocument:
    by_id = {widget.id: widget for widget in widgets}
    first, *personal = doc.pages
    cards = [card for card in first.cards if not card.is_widget or card.id in by_id]
    placed = {card.id for card in cards if card.is_widget}
    missing = [widget for widget in by_id.values() if widget.id not in placed]
    if initialised:
        # V3 order and size do not set the modern geometry once Home has been edited.
        missing = [Widget(id=widget.id) for widget in sorted(missing, key=lambda widget: widget.id)]
    for widget in missing:
        cards.append(first_free(cards, widget))
    return doc.model_copy(update={"pages": [first.model_copy(update={"cards": cards}), *personal]})


def legacy_widgets(row: HomeRow | None) -> list[Widget]:
    return [Widget.model_validate(widget) for widget in row.doc.get("widgets", [])] if row is not None else []


class HomePagesStore(SqlRepository):
    def get(self, person_id: str) -> tuple[HomePagesDocument, int, list[Widget], frozenset[str]]:
        with self.db.session() as session:
            row = session.get(HomePagesRow, person_id)
            legacy = session.get(HomeRow, person_id)
            widgets = legacy_widgets(legacy)
            links = frozenset(link["id"] for link in legacy.doc.get("links", [])) if legacy is not None else frozenset()
            if row is None:
                return HomePagesDocument(pages=[HomePage(id=HOME, name="Home", cards=[])]), 0, widgets, links
            return HomePagesDocument.model_validate(row.doc), row.revision, widgets, links

    def save(self, person_id: str, doc: HomePagesDocument, revision: int, widgets: list[Widget],
             now: datetime) -> bool:
        requested = [Widget(id=card.id, size=card.size) for card in doc.pages[0].cards if card.is_widget]
        keep = {widget.id for widget in requested}
        before = {widget.id for widget in widgets}
        with self.db.session.begin() as session:
            values = {"doc": doc.model_dump(), "revision": revision + 1, "updated_at": now}
            if revision == 0:
                statement = self.db.insert()(HomePagesRow).values(person_id=person_id, **values)
                statement = statement.on_conflict_do_nothing(index_elements=[HomePagesRow.person_id])
            else:
                statement = update(HomePagesRow).where(
                    HomePagesRow.person_id == person_id, HomePagesRow.revision == revision,
                ).values(**values)
            if session.scalar(statement.returning(HomePagesRow.revision)) != revision + 1:
                return False
            row = session.scalar(select(HomeRow).where(HomeRow.person_id == person_id).with_for_update())
            latest = legacy_widgets(row)
            if {widget.id for widget in latest} != before:
                session.rollback()
                return False
            if keep == before:
                return True
            next_widgets = [w for w in latest if w.id in keep] + [w for w in requested if w.id not in before]
            if len(next_widgets) > MAX_WIDGETS:
                next_widgets = list({w.id: w for w in next_widgets}.values())
            if row is not None:
                row.doc = {**row.doc, "widgets": [widget.model_dump() for widget in next_widgets]}
                row.updated_at = max(now, utc(row.updated_at) + timedelta(microseconds=1))
                return True
            initial = HomeBody(widgets=next_widgets).model_dump(exclude={"updated_at"})
            inserted = self.db.insert()(HomeRow).values(person_id=person_id, doc=initial, updated_at=now)
            inserted = inserted.on_conflict_do_nothing(index_elements=[HomeRow.person_id]).returning(HomeRow.person_id)
            if session.scalar(inserted) is None:
                session.rollback()
                return False
            return True
