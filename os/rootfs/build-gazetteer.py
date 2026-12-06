#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Turn GeoNames cities1000 + admin1 codes into the read-only place index the gateway searches offline.

    build-gazetteer.py <cities1000.txt> <admin1CodesASCII.txt> <out.sqlite>

Why: the onboarding place step and the Map find a typed town or city on the box itself, with no network
(founder 2026-12-06: the map works 100% offline). GeoNames (CC BY 4.0, https://www.geonames.org/) lists every
populated place with at least 1,000 people. We keep the name, the ASCII name, the state or province, the
country code, the position and the population, and drop the long list of alternate names (it is three
quarters of the file). The result is about 15 MB; the gateway opens it read-only (core geo/places.py).
Standard library only, so it runs in the image builder and in the tests.
"""
from __future__ import annotations

import re
import sqlite3
import sys
import unicodedata
from pathlib import Path

SCHEMA = "onemind.places/v1"
ATTRIBUTION = "Places: GeoNames (geonames.org), CC BY 4.0"


def place_key(text: str) -> str:
    """Lower case, accents removed, anything but letters and digits made one space: "São Paulo" -> "sao paulo"."""
    plain = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
    return re.sub(r"[\W_]+", " ", plain.casefold()).strip()


def build(cities: Path, admin1: Path, out: Path) -> int:
    names: dict[str, str] = {}
    for line in admin1.read_text(encoding="utf-8").splitlines():
        cols = line.split("\t")
        if len(cols) >= 3:
            names[cols[0]] = cols[2] or cols[1]
    tmp = out.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    db = sqlite3.connect(tmp)
    db.executescript("""
        PRAGMA journal_mode=OFF;
        CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE place (id INTEGER PRIMARY KEY, name TEXT NOT NULL, admin1 TEXT, admin1_code TEXT,
                            country TEXT NOT NULL, lat REAL NOT NULL, lon REAL NOT NULL, population INTEGER NOT NULL);
        CREATE TABLE name (key TEXT NOT NULL, place INTEGER NOT NULL, PRIMARY KEY (key, place)) WITHOUT ROWID;
    """)
    count = 0
    with cities.open(encoding="utf-8") as rows:
        for line in rows:
            cols = line.rstrip("\n").split("\t")
            if len(cols) < 15 or cols[6] != "P":
                continue
            gid, name, ascii_name, lat, lon, cc, a1 = int(cols[0]), cols[1], cols[2], float(cols[4]), float(cols[5]), cols[8], cols[10]
            db.execute("INSERT INTO place VALUES (?,?,?,?,?,?,?,?)",
                       (gid, name, names.get(f"{cc}.{a1}"), a1 or None, cc, round(lat, 5), round(lon, 5), int(cols[14] or 0)))
            for key in {place_key(name), place_key(ascii_name)} - {""}:
                db.execute("INSERT OR IGNORE INTO name VALUES (?,?)", (key, gid))
            count += 1
    db.executemany("INSERT INTO meta VALUES (?,?)", [
        ("schema", SCHEMA), ("source", "GeoNames cities1000 + admin1CodesASCII"), ("attribution", ATTRIBUTION),
        ("precision", "city"), ("places", str(count)),
    ])
    db.commit()
    db.execute("VACUUM")
    db.close()
    tmp.replace(out)
    return count


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    n = build(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]))
    print(f"place index: {n} places -> {sys.argv[3]}")
