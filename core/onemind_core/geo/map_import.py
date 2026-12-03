# SPDX-License-Identifier: Apache-2.0
"""Check an owner-supplied map file before it is recorded as an installed pack.

The owner copies a PMTiles archive (for example the planet they built themselves) into the `.incoming`
folder of the map packs volume. This module only reads the 127-byte PMTiles v3 header: it proves the file is
a vector PMTiles archive whose directories lie inside the file, and reports its zoom range and bounds. It
never trusts a file name or a file extension.
"""
from __future__ import annotations

import re
import struct
from dataclasses import dataclass
from typing import Literal

HEADER_BYTES = 127
PMTILES_VERSION = 3
TILE_TYPE_MVT = 1
SQLITE_MAGIC = b"SQLite format 3\x00"
INBOX = ".incoming"
FILE_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._ -]{0,199}$"
_FILE_RE = re.compile(FILE_PATTERN)
Format = Literal["pmtiles", "mbtiles", "unknown"]


class ImportProblem(Exception):
    """A map file the box will not install. `reason` is a stable machine word; the message is for people."""

    def __init__(self, reason: str, message: str):
        super().__init__(message)
        self.reason, self.message = reason, message


@dataclass(frozen=True)
class MapFile:
    format: Format
    min_zoom: int
    max_zoom: int
    bounds: tuple[float, float, float, float]


def valid_name(name: str) -> bool:
    return _FILE_RE.fullmatch(name) is not None and ".." not in name


def sniff(head: bytes) -> Format:
    if head.startswith(b"PMTiles"):
        return "pmtiles"
    if head.startswith(SQLITE_MAGIC):
        return "mbtiles"
    return "unknown"


def inspect(head: bytes, size: int) -> MapFile:
    """Validate a file from its first bytes and its size, or raise ImportProblem."""
    kind = sniff(head)
    if kind == "mbtiles":
        raise ImportProblem(
            "map_import_mbtiles",
            "This is an MBTiles file. The box serves maps from PMTiles archives only, so convert it first "
            "(for example: pmtiles convert planet.mbtiles planet.pmtiles) and copy the result here.")
    if kind != "pmtiles":
        raise ImportProblem("map_import_unknown_format", "This is not a PMTiles map archive.")
    if len(head) < HEADER_BYTES or head[7] != PMTILES_VERSION:
        raise ImportProblem("map_import_bad_header", "This PMTiles file is not version 3 or its header is cut short.")
    sections = struct.unpack_from("<8Q", head, 8)
    for offset, length in zip(sections[0::2], sections[1::2], strict=True):
        if offset + length > size:
            raise ImportProblem("map_import_truncated", "This PMTiles file is shorter than its header says. "
                                "Copy it again and wait for the copy to finish.")
    if sections[1] == 0 or sections[7] == 0:
        raise ImportProblem("map_import_bad_header", "This PMTiles file holds no tiles.")
    tile_type, min_zoom, max_zoom = head[99], head[100], head[101]
    if tile_type != TILE_TYPE_MVT:
        raise ImportProblem("map_import_not_vector", "This PMTiles file holds picture tiles. The street map "
                            "needs vector tiles (OpenStreetMap data cut as MVT).")
    if min_zoom > max_zoom or max_zoom > 30:
        raise ImportProblem("map_import_bad_header", "This PMTiles file has an invalid zoom range.")
    min_lon, min_lat, max_lon, max_lat = (v / 1e7 for v in struct.unpack_from("<4i", head, 102))
    if not (-180 <= min_lon < max_lon <= 180 and -90 <= min_lat < max_lat <= 90):
        raise ImportProblem("map_import_bad_header", "This PMTiles file has invalid bounds.")
    return MapFile("pmtiles", min_zoom, max_zoom, (min_lon, min_lat, max_lon, max_lat))


def slug(stem: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", stem.lower()).strip("-")[:64].strip("-")
