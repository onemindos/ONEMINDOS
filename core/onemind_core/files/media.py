# SPDX-License-Identifier: Apache-2.0
"""Thumbnails and photo details (task I21): libvips, mediainfo and exiftool run in a sandbox, never in the gateway.

The gateway sends a file's bytes to /run/onemind/media.sock (onemind-media.socket). Each connection runs
onemind-media@.service: no network, no /data, a private /tmp, memory and time limits. The gateway cannot use
`systemd-run` for this (it runs as an unprivileged user and the image has no polkit), so the limits live in the unit
file and the gateway only picks a verb. Nothing here parses an image, a video or EXIF itself except the tools' JSON.

The tools are in the image (os/rootfs/packages). Without the socket every call raises MediaUnavailable (the routes answer
503): there is no unsandboxed fallback.
"""

from __future__ import annotations

import os
import re
import socket
import tempfile
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import IO, Iterator

from .errors import FilesError

MAX_INPUT = 128 * 1024 * 1024      # must match ONEMIND_MEDIA_MAX_BYTES in onemind-media-run
MAX_JSON = 1024 * 1024
MAX_THUMB = 4 * 1024 * 1024
SMALL_COPY_MAX_INPUT = 16 * 1024 * 1024
SMALL_COPY_EDGE = 1280
TIMEOUT_S = 40.0
THUMB_MIN, THUMB_MAX = 64, 2048
CHUNK = 1024 * 1024
# JPEG keeps its EXIF and XMP in the header, so a head scan tells whether location could be inside.
LOCATION_MARKERS = (b"Exif\x00\x00", b"http://ns.adobe.com/xap/1.0/")
LOCATION_SCAN = 256 * 1024
THUMB_EXT = frozenset({".jpg", ".jpeg", ".png", ".gif", ".webp", ".tif", ".tiff", ".heic", ".heif", ".avif", ".bmp"})
VIDEO_EXT = frozenset({".mp4", ".m4v", ".mov", ".webm", ".mkv", ".avi", ".mp3", ".m4a", ".flac", ".wav", ".ogg"})


class MediaUnavailable(Exception):
    """The sandbox is not running (no socket, refused, timed out)."""


class MediaRefused(Exception):
    """The sandbox could not read this file as the kind of media asked for."""


def ext(name: str) -> str:
    return os.path.splitext(name.lower())[1]


def can_thumbnail(name: str) -> bool:
    return ext(name) in THUMB_EXT


def kind(name: str) -> str:
    e = ext(name)
    return "image" if e in THUMB_EXT else "video" if e in VIDEO_EXT else "other"


def _num(v) -> float | None:
    try:
        n = float(v)
    except (TypeError, ValueError):
        return None
    return n if n == n and abs(n) != float("inf") else None


_DATE = re.compile(r"^(\d{4}):(\d\d):(\d\d)[ T](\d\d):(\d\d):(\d\d)")
_OFFSET = re.compile(r"^[+-]\d\d:\d\d$")


def _taken(tags: dict) -> str | None:
    for key in ("DateTimeOriginal", "CreateDate"):
        m = _DATE.match(str(tags.get(key) or ""))
        if m:
            try:
                when = datetime(*(int(g) for g in m.groups()))
            except ValueError:
                continue
            if when.year < 1970:
                continue
            offset = str(tags.get("OffsetTimeOriginal") or "")
            return when.isoformat() + (offset if _OFFSET.match(offset) else "")
    return None


def parse_exif(data: object) -> dict:
    """exiftool -j -n output (a one-item list) as {taken_at, camera, width, height, orientation, gps}.

    taken_at is the camera's own clock (with its UTC offset when the file has one). gps is None when the file has no
    location, or only the 0,0 point cameras write when they have no fix."""
    tags = data[0] if isinstance(data, list) and data and isinstance(data[0], dict) else {}
    lat, lon = _num(tags.get("GPSLatitude")), _num(tags.get("GPSLongitude"))
    gps = None
    if lat is not None and lon is not None and -90 <= lat <= 90 and -180 <= lon <= 180 and (lat, lon) != (0.0, 0.0):
        gps = {"lat": lat, "lon": lon, "alt": _num(tags.get("GPSAltitude"))}
    cam = {k: str(tags[t])[:80] for k, t in (("make", "Make"), ("model", "Model"), ("lens", "LensModel")) if tags.get(t)}
    dim = {k: int(n) for k in ("width", "height") if (n := _num(tags.get("Image" + k.title()))) is not None and 0 < n < 10**6}
    orient = _num(tags.get("Orientation"))
    return {"taken_at": _taken(tags), "camera": cam or None, **dim, "orientation": int(orient) if orient in range(1, 9) else None,
            "gps": gps}


def parse_media(data: object) -> dict:
    """mediainfo --Output=JSON as {format, duration_s, width, height, fps, video_codec, audio_codec}."""
    tracks = data.get("media", {}).get("track", []) if isinstance(data, dict) and isinstance(data.get("media"), dict) else []
    by = {}
    for t in tracks if isinstance(tracks, list) else []:
        if isinstance(t, dict) and isinstance(t.get("@type"), str):
            by.setdefault(t["@type"], t)
    general, video, audio = by.get("General", {}), by.get("Video", {}), by.get("Audio", {})
    duration = _num(general.get("Duration")) or _num(video.get("Duration")) or _num(audio.get("Duration"))
    out = {"format": str(general["Format"])[:40] if general.get("Format") else None,
           "duration_s": round(duration, 3) if duration is not None and duration >= 0 else None,
           "width": None, "height": None, "fps": None, "video_codec": None, "audio_codec": None}
    for k, src in (("width", "Width"), ("height", "Height")):
        n = _num(video.get(src))
        out[k] = int(n) if n is not None and 0 < n < 10**6 else None
    out["fps"] = _num(video.get("FrameRate"))
    out["video_codec"] = str(video["Format"])[:40] if video.get("Format") else None
    out["audio_codec"] = str(audio["Format"])[:40] if audio.get("Format") else None
    return out


def _json(raw: bytes) -> object:
    import json
    try:
        return json.loads(raw)
    except ValueError:
        raise MediaRefused("the tool's answer was not readable") from None


class MediaTools:
    """Client for the media socket. Stateless: tests replace the methods, or point `socket_path` at a fake server."""

    def __init__(self, socket_path: Path):
        self.socket_path = Path(socket_path)

    def run(self, header: str, fd: int | None, size: int, *, max_out: int, data: bytes | None = None) -> IO[bytes]:
        """Send `header` and the file (read from `fd`, or `data`), return the answer's bytes in a temporary file."""
        if size > MAX_INPUT:
            raise MediaRefused("this file is too big to read here")
        out = tempfile.TemporaryFile()
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
                s.settimeout(TIMEOUT_S)
                try:
                    s.connect(str(self.socket_path))
                    s.sendall(header.encode() + b"\n")
                    pos = 0
                    while pos < size:
                        block = os.pread(fd, min(CHUNK, size - pos), pos) if data is None else data[pos:pos + CHUNK]
                        if not block:
                            break
                        s.sendall(block)
                        pos += len(block)
                except (BrokenPipeError, ConnectionResetError):
                    pass  # the job answered early (ERR); read what it said
                except OSError as exc:
                    raise MediaUnavailable(f"the media sandbox is not running: {exc.strerror or exc}") from None
                try:
                    s.shutdown(socket.SHUT_WR)
                except OSError:
                    pass
                total = 0
                reset = False
                try:
                    while block := s.recv(CHUNK):
                        total += len(block)
                        if total > max_out + 3:
                            raise MediaRefused("the answer was too big")
                        out.write(block)
                except TimeoutError:
                    raise MediaUnavailable("the media sandbox took too long") from None
                except ConnectionResetError:
                    reset = True
            out.seek(0)
            status = out.read(3)
            if header == "smaller-copy" and (not status or reset):
                if status == b"ERR" and total == 4 and out.read(1) == b"\n":
                    raise MediaRefused("this file could not be read as media")
                raise MediaUnavailable("the image service closed before completing its response")
            if status != b"OK\n":
                raise MediaRefused("this file could not be read as media")
            rest = tempfile.TemporaryFile()
            while block := out.read(CHUNK):
                rest.write(block)
            rest.seek(0)
            return rest
        finally:
            out.close()

    def _bytes(self, header: str, fd: int, size: int, max_out: int) -> bytes:
        with self.run(header, fd, size, max_out=max_out) as f:
            return f.read()

    def thumbnail(self, fd: int, size: int, px: int = 256) -> bytes:
        if not THUMB_MIN <= px <= THUMB_MAX:
            raise MediaRefused("thumbnail size out of range")
        jpeg = self._bytes(f"thumb {px}", fd, size, MAX_THUMB)
        if not jpeg.startswith(b"\xff\xd8\xff"):
            raise MediaRefused("the thumbnail was not a JPEG")
        return jpeg

    def smaller_copy(self, fd: int, size: int) -> bytes:
        if not 0 < size <= SMALL_COPY_MAX_INPUT:
            raise MediaRefused("this image exceeds the copy size limit")
        jpeg = self._bytes("smaller-copy", fd, size, MAX_THUMB)
        if not (jpeg.startswith(b"\xff\xd8\xff") and jpeg.endswith(b"\xff\xd9")):
            raise MediaRefused("the copy was not a complete JPEG")
        return jpeg

    def exif(self, fd: int, size: int) -> dict:
        return parse_exif(_json(self._bytes("exif", fd, size, MAX_JSON)))

    def media(self, fd: int, size: int) -> dict:
        return parse_media(_json(self._bytes("media", fd, size, MAX_JSON)))

    def details(self, fd: int, size: int, name: str) -> dict:
        """What the file is: {kind, exif, media}. A photo gets exif, a video or sound gets media, anything else neither."""
        k = kind(name)
        return {"kind": k, "exif": self.exif(fd, size) if k == "image" else None,
                "media": self.media(fd, size) if k == "video" else None}

    @contextmanager
    def location_free(self, fd: int, st: os.stat_result, name: str) -> Iterator[tuple[int, os.stat_result, str]]:
        """(fd, stat, name) of the file as it may leave the house: a JPEG that can hold a location is served from a
        copy with GPS removed, after checking the copy has none. If that cannot be done the share fails (it never
        serves the original), and a JPEG with no EXIF or XMP header is served as is."""
        head = os.pread(fd, LOCATION_SCAN, 0) if ext(name) in (".jpg", ".jpeg") else b""
        if not any(m in head for m in LOCATION_MARKERS):
            yield fd, st, name
            return
        try:
            with self.run("strip", fd, st.st_size, max_out=MAX_INPUT) as clean:
                size = os.fstat(clean.fileno()).st_size
                if parse_exif(_json(self._bytes("exif", clean.fileno(), size, MAX_JSON)))["gps"] is not None:
                    raise MediaRefused("location was still in the copy")
                yield clean.fileno(), os.fstat(clean.fileno()), name
        except (MediaUnavailable, MediaRefused):
            raise FilesError(503, "unavailable", "this photo has a location that could not be removed, so it is not shared",
                             reason="location_not_removed") from None


def refusal(exc: Exception) -> tuple[int, str, str]:
    """(status, error code, plain sentence) for a media failure, shared by the Files and Photos routes."""
    if isinstance(exc, MediaUnavailable):
        return 503, "unavailable", "thumbnails and photo details are not running on this box"
    return 422, "conflict", "this file could not be read as a photo or video"
