# SPDX-License-Identifier: Apache-2.0
"""Cut a region pack from any planet PMTiles source with `pmtiles extract` (go-pmtiles, BSD-3).

The source is the owner's choice (ONEMIND_MAP_PLANET_SOURCE): a local file (a USB stick or disk, no network at
all) or an HTTPS URL of any host. No provider is named in code. Pure helpers live here; the approved action that
uses them is in map_packs.py.
"""
from __future__ import annotations

import hashlib
import math
import shutil
import subprocess
from collections.abc import Sequence
from pathlib import Path
from urllib.parse import urlsplit

MAX_ZOOM = 15
OUTPUT_TAIL = 400


def parse_bbox(value: str | Sequence[float]) -> tuple[float, float, float, float]:
    """Return (west, south, east, north) in degrees, or raise ValueError. No antimeridian crossing:
    cut two boxes and add both, because `pmtiles extract` takes one west<east box."""
    parts = value.split(",") if isinstance(value, str) else list(value)
    if len(parts) != 4:
        raise ValueError("a bounding box is west,south,east,north")
    try:
        west, south, east, north = (float(p) for p in parts)
    except (TypeError, ValueError):
        raise ValueError("a bounding box is four numbers") from None
    if not all(math.isfinite(n) for n in (west, south, east, north)):
        raise ValueError("a bounding box is four finite numbers")
    if not (-180 <= west < east <= 180):
        raise ValueError("west must be less than east, both within -180 and 180 (split a box that crosses the antimeridian)")
    if not (-90 <= south < north <= 90):
        raise ValueError("south must be less than north, both within -90 and 90")
    return west, south, east, north


def bbox_arg(bbox: Sequence[float]) -> str:
    return ",".join(f"{n:.6f}".rstrip("0").rstrip(".") for n in bbox)


def bbox_pack_id(bbox: Sequence[float]) -> str:
    """A stable, valid pack id for a custom box: the same box always gives the same id."""
    return "bbox-" + hashlib.sha256(bbox_arg(bbox).encode()).hexdigest()[:10]


def source_kind(source: str) -> str:
    return "remote" if source.startswith(("https://", "http://")) else "local"


def check_source(source: str | None) -> str:
    """The configured planet source, or ValueError. A URL must be HTTPS without credentials; a path must be a file."""
    if not source:
        raise ValueError("no planet source is configured")
    if source_kind(source) == "remote":
        url = urlsplit(source)
        if (url.scheme != "https" or not url.hostname or url.username is not None or url.fragment
                or any(ord(c) <= 32 or ord(c) >= 127 for c in source)):
            raise ValueError("a remote planet source must be an HTTPS URL without credentials")
        return source
    path = Path(source)
    if path.is_symlink() or not path.is_file():
        raise ValueError("the local planet source is not a file")
    return source


def file_sha256(path: Path, chunk: int = 1024 * 1024) -> tuple[str, int]:
    digest, size = hashlib.sha256(), 0
    with path.open("rb") as file:
        while block := file.read(chunk):
            digest.update(block)
            size += len(block)
    return digest.hexdigest(), size


def _run(argv: list[str], timeout: float) -> None:
    # No shell, no inherited environment, no stdin. The tool prints progress on stderr; keep only its tail.
    try:
        done = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout,
                              env={"PATH": "/usr/local/bin:/usr/bin:/bin"}, check=False)
    except subprocess.TimeoutExpired:
        raise ValueError("pmtiles did not finish in time") from None
    if done.returncode != 0:
        tail = done.stderr.decode("utf-8", "replace").strip()[-OUTPUT_TAIL:]
        raise ValueError(f"pmtiles {argv[1]} failed: {tail}")


def extract(binary: str, source: str, output: Path, bbox: Sequence[float], maxzoom: int, timeout: float) -> None:
    """Cut the box out of the source into output, then run `pmtiles verify` on the result."""
    exe = shutil.which(binary)
    if exe is None:
        raise ValueError("the pmtiles tool is not installed on this box")
    _run([exe, "extract", source, str(output), f"--bbox={bbox_arg(bbox)}", f"--maxzoom={maxzoom}"], timeout)
    _run([exe, "verify", str(output)], timeout)
