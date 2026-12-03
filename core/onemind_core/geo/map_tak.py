# SPDX-License-Identifier: Apache-2.0
"""TAK map package from an installed pack: the same PMTiles data, converted to MBTiles and wrapped in a TAK data
package (a zip with MANIFEST/manifest.xml) that ATAK and iTAK import. The tiles are the pack's own bytes; nothing is
fetched. go-pmtiles only converts MBTiles to PMTiles, so the PMTiles v3 archive is read here (stdlib only; spec:
github.com/protomaps/PMTiles, spec/v3) and written out as an MBTiles file. Tiles are copied as stored. A vector
(MVT) pack gives vector MBTiles; whether a given ATAK/iTAK build draws vector MBTiles is UNVERIFIED on a device.
"""
from __future__ import annotations

import gzip
import json
import sqlite3
import struct
import uuid
import zipfile
from collections.abc import Iterator
from pathlib import Path
from xml.sax.saxutils import quoteattr

MAX_DIR_BYTES = 64 * 1024 * 1024
_FORMATS = {1: "pbf", 2: "png", 3: "jpg", 4: "webp", 5: "avif"}

TAK_FILE = "tak-package.zip"
_NAMESPACE = uuid.UUID("6f0f3c0e-3c1e-5a52-9b6e-0c9b0f4d1d11")


def manifest(pack_id: str, region: str, sha256: str) -> str:
    """The data package manifest. The uid is derived from the pack hash, so the same data is the same package."""
    uid = uuid.uuid5(_NAMESPACE, f"{pack_id}:{sha256}")
    entry = f"{pack_id}/{pack_id}.mbtiles"
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<MissionPackageManifest version="2">\n'
        "  <Configuration>\n"
        f'    <Parameter name="uid" value={quoteattr(str(uid))}/>\n'
        f'    <Parameter name="name" value={quoteattr(pack_id + ".zip")}/>\n'
        "  </Configuration>\n"
        "  <Contents>\n"
        f'    <Content ignore="false" zipEntry={quoteattr(entry)}>\n'
        f'      <Parameter name="name" value={quoteattr(region)}/>\n'
        "    </Content>\n"
        "  </Contents>\n"
        "</MissionPackageManifest>\n"
    )


def _varint(data: bytes, pos: int) -> tuple[int, int]:
    value = shift = 0
    while True:
        byte = data[pos]
        pos += 1
        value |= (byte & 0x7F) << shift
        if byte < 0x80:
            return value, pos
        shift += 7
        if shift > 63:
            raise ValueError("bad varint in a PMTiles directory")


def _plain(data: bytes, compression: int) -> bytes:
    if compression == 1:
        return data
    if compression == 2:
        out = gzip.decompress(data)
        if len(out) > MAX_DIR_BYTES:
            raise ValueError("a PMTiles directory is too large")
        return out
    raise ValueError("this PMTiles pack uses an unsupported internal compression")


def _directory(data: bytes) -> list[tuple[int, int, int, int]]:
    """(tile_id, run_length, length, offset) entries; run_length 0 points at a leaf directory."""
    count, pos = _varint(data, 0)
    if count > len(data):
        raise ValueError("bad PMTiles directory")
    ids, runs, lengths, offsets = [], [], [], []
    last = 0
    for _ in range(count):
        delta, pos = _varint(data, pos)
        last += delta
        ids.append(last)
    for _ in range(count):
        run, pos = _varint(data, pos)
        runs.append(run)
    for _ in range(count):
        length, pos = _varint(data, pos)
        lengths.append(length)
    for i in range(count):
        offset, pos = _varint(data, pos)
        offsets.append(offsets[i - 1] + lengths[i - 1] if offset == 0 and i > 0 else max(offset - 1, 0))
    return list(zip(ids, runs, lengths, offsets, strict=True))


def tile_zxy(tile_id: int) -> tuple[int, int, int]:
    """Hilbert-curve tile id to (z, x, y), as in the PMTiles v3 spec."""
    acc = 0
    for z in range(32):
        num = (1 << z) * (1 << z)
        if acc + num > tile_id:
            n, t, x, y, s = 1 << z, tile_id - acc, 0, 0, 1
            while s < n:
                rx = 1 & (t // 2)
                ry = 1 & (t ^ rx)
                if ry == 0:
                    if rx == 1:
                        x, y = s - 1 - x, s - 1 - y
                    x, y = y, x
                x, y = x + s * rx, y + s * ry
                t //= 4
                s *= 2
            return z, x, y
        acc += num
    raise ValueError("tile id out of range")


def _tiles(file, head: dict, directory: bytes, depth: int = 0) -> Iterator[tuple[int, int, int, bytes]]:
    if depth > 3:
        raise ValueError("PMTiles directories nest too deeply")
    for tile_id, run, length, offset in _directory(directory):
        if run == 0:
            file.seek(head["leaf_off"] + offset)
            leaf = _plain(file.read(length), head["compression"])
            yield from _tiles(file, head, leaf, depth + 1)
            continue
        file.seek(head["data_off"] + offset)
        data = file.read(length)
        if len(data) != length:
            raise ValueError("the PMTiles archive is truncated")
        for i in range(run):
            yield (*tile_zxy(tile_id + i), data)


def to_mbtiles(archive: Path, output: Path) -> int:
    """Write the archive's tiles to a new MBTiles file; returns the tile count."""
    with archive.open("rb") as file:
        raw = file.read(127)
        if len(raw) != 127 or raw[:7] != b"PMTiles" or raw[7] != 3:
            raise ValueError("not a PMTiles v3 archive")
        (root_off, root_len, meta_off, meta_len, leaf_off, _leaf_len, data_off, _data_len,
         *_counts) = struct.unpack_from("<8Q3Q", raw, 8)
        compression, tile_comp, kind, minz, maxz = struct.unpack_from("<5B", raw, 97)
        west, south, east, north = (v / 1e7 for v in struct.unpack_from("<4i", raw, 102))
        head = {"leaf_off": leaf_off, "data_off": data_off, "compression": compression}
        file.seek(meta_off)
        try:
            meta = json.loads(_plain(file.read(meta_len), compression) or b"{}")
        except ValueError:
            meta = {}
        file.seek(root_off)
        root = _plain(file.read(root_len), compression)
        db = sqlite3.connect(output)
        try:
            db.executescript("create table metadata (name text, value text);"
                             "create table tiles (zoom_level integer, tile_column integer, tile_row integer, tile_data blob);"
                             "create unique index tile_index on tiles (zoom_level, tile_column, tile_row);")
            info = {"name": str(meta.get("name", "OneMind map")), "format": _FORMATS.get(kind, "pbf"),
                    "minzoom": str(minz), "maxzoom": str(maxz), "bounds": f"{west},{south},{east},{north}",
                    "type": "baselayer", "version": "1"}
            if tile_comp == 1 and kind == 1:
                info["format"] = "pbf"
            if "json" in meta and isinstance(meta["json"], str):
                info["json"] = meta["json"]
            elif "vector_layers" in meta:
                info["json"] = json.dumps({"vector_layers": meta["vector_layers"]})
            db.executemany("insert into metadata values (?, ?)", info.items())
            count = 0
            for z, x, y, data in _tiles(file, head, root):
                db.execute("insert or replace into tiles values (?, ?, ?, ?)", (z, x, (1 << z) - 1 - y, data))
                count += 1
            db.commit()
        finally:
            db.close()
    if count == 0:
        raise ValueError("the PMTiles pack has no tiles")
    return count


def build(archive: Path, pack_id: str, region: str, sha256: str, output: Path, work: Path) -> None:
    """Convert archive to MBTiles in work, then write the data package zip to output."""
    mbtiles = work / f"{pack_id}.mbtiles"
    to_mbtiles(archive, mbtiles)
    with zipfile.ZipFile(output, "x", zipfile.ZIP_STORED, allowZip64=True) as package:
        package.writestr("MANIFEST/manifest.xml", manifest(pack_id, region, sha256))
        package.write(mbtiles, f"{pack_id}/{pack_id}.mbtiles")
