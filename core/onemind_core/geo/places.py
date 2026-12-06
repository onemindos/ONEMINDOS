# SPDX-License-Identifier: Apache-2.0
"""Offline place lookup: a typed town or city to a position, from the index the image ships.

The index (os/rootfs/build-gazetteer.py, GeoNames cities1000, CC BY 4.0) lists every populated place of 1,000
people or more with its state or province, country and position. Nothing here makes a network request, so the
address the owner types never leaves the box. Precision is the centre of a town or city: no street index exists
on the box yet (no regional pack carries address data; apps/offline-maps/README.md says "No search box").
"""
from __future__ import annotations

import re
import sqlite3
import unicodedata
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from ..errors import ApiError

MAX_QUERY = 256
MAX_PHRASE_WORDS = 4
ATTRIBUTION = "Places: GeoNames (geonames.org), CC BY 4.0"


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Place(Record):
    name: str
    admin1: str | None = None
    country: str = Field(description="ISO 3166-1 alpha-2 country code")
    lat: float
    lon: float
    population: int = Field(ge=0)
    label: str = Field(description="Name, state or province, country: what the screen shows")


class PlaceMatches(Record):
    # "not_installed": this box has no place index (a development box, or an image built without it).
    state: Literal["ready", "not_installed"]
    # Always "city": positions are the centre of a town or city. Street addresses need a regional address pack,
    # which does not exist yet.
    precision: Literal["city"] = "city"
    street_level: bool = False
    places: list[Place]
    attribution: str = ATTRIBUTION


def place_key(text: str) -> str:
    """The same key os/rootfs/build-gazetteer.py stores: lower case, no accents, one space between words."""
    plain = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
    return re.sub(r"[\W_]+", " ", plain.casefold()).strip()


def _phrases(part: str) -> list[str]:
    """Candidate place names in one comma-separated part: the whole part, then runs of up to four words.
    "12 Orchard Lane Springfield" yields "springfield" among others; pure numbers are never a name."""
    words = [w for w in place_key(part).split() if not w.isdigit()]
    out: list[str] = []
    for size in range(min(len(words), MAX_PHRASE_WORDS), 0, -1):
        for start in range(len(words) - size + 1):
            phrase = " ".join(words[start:start + size])
            if len(phrase) >= 2 and phrase not in out:
                out.append(phrase)
    return out


class Places:
    def __init__(self, index: Path | None):
        self.index = index

    def _connect(self) -> sqlite3.Connection | None:
        path = self.index
        if path is None or path.is_symlink() or not path.is_file():
            return None
        try:
            # immutable=1: the file sits on the read-only root; SQLite takes no locks and writes nothing.
            return sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro&immutable=1", uri=True, check_same_thread=False)
        except sqlite3.Error:
            return None

    def search(self, query: str, limit: int = 5) -> PlaceMatches:
        db = self._connect()
        if db is None:
            return PlaceMatches(state="not_installed", places=[])
        try:
            return PlaceMatches(state="ready", places=self._search(db, query[:MAX_QUERY], limit))
        except sqlite3.Error:
            raise ApiError(503, "unavailable", "The place index on this box could not be read",
                           reason="places_unavailable") from None
        finally:
            db.close()

    @staticmethod
    def _search(db: sqlite3.Connection, query: str, limit: int) -> list[Place]:
        parts = [p for p in query.split(",") if place_key(p)]
        if not parts:
            return []
        qualifiers = {place_key(p) for p in parts}
        found: dict[int, tuple[tuple, Place]] = {}
        sql = ("SELECT p.id, p.name, p.admin1, p.admin1_code, p.country, p.lat, p.lon, p.population "
               "FROM name n JOIN place p ON p.id = n.place WHERE n.key = ? ORDER BY p.population DESC LIMIT 50")
        for index, part in enumerate(parts):
            for phrase in _phrases(part):
                for gid, name, admin1, code, cc, lat, lon, pop in db.execute(sql, (phrase,)):
                    # Another part naming its state, province or country ("Springfield, IL", "Paris, FR") ranks it first.
                    keys = {place_key(x) for x in (admin1 or "", code or "", cc, f"{cc}-{code}" if code else "") if x}
                    hits = len((qualifiers - {place_key(part)}) & keys)
                    score = (hits, len(phrase.split()), -index, pop)
                    label = ", ".join(x for x in (name, admin1, cc) if x)
                    place = Place(name=name, admin1=admin1, country=cc, lat=lat, lon=lon, population=pop, label=label)
                    if gid not in found or found[gid][0] < score:
                        found[gid] = (score, place)
        if not found:
            # Nothing matched a whole name: offer places that start with what was typed (while typing a name).
            prefix = place_key(parts[0])
            if len(prefix) >= 3:
                rows = db.execute(
                    "SELECT DISTINCT p.id, p.name, p.admin1, p.country, p.lat, p.lon, p.population FROM name n "
                    "JOIN place p ON p.id = n.place WHERE n.key >= ? AND n.key < ? ORDER BY p.population DESC LIMIT ?",
                    (prefix, prefix + "\U0010ffff", limit))
                return [Place(name=n, admin1=a, country=c, lat=la, lon=lo, population=po,
                              label=", ".join(x for x in (n, a, c) if x)) for _, n, a, c, la, lo, po in rows]
        ranked = sorted(found.values(), key=lambda item: item[0], reverse=True)
        return [place for _, place in ranked[:limit]]
