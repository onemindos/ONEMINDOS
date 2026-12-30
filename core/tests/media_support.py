# SPDX-License-Identifier: Apache-2.0
"""Fixtures for the thumbnail and photo-details tests (task I21): a real JPEG, JPEGs with an EXIF location, a
small MP4, and a fake of the media sandbox's socket (the tools themselves run in onemind-media@.service)."""

from __future__ import annotations

import base64
import json
import os
import shutil
import socket
import struct
import tempfile
import threading
from pathlib import Path

# A 32x32 baseline JPEG made with macOS sips, with its own EXIF removed.
PLAIN_JPEG = base64.b64decode(
    "/9j/4AAQSkZJRgABAQAASABIAAD/7QA4UGhvdG9zaG9wIDMuMAA4QklNBAQAAAAAAAA4QklNBCUAAAAAABDUHYzZjwCyBOmACZjs"
    "+EJ+/8AAEQgAIAAgAwEiAAIRAQMRAf/EAB8AAAEFAQEBAQEBAAAAAAAAAAABAgMEBQYHCAkKC//EALUQAAIBAwMCBAMFBQQEAAAB"
    "fQECAwAEEQUSITFBBhNRYQcicRQygZGhCCNCscEVUtHwJDNicoIJChYXGBkaJSYnKCkqNDU2Nzg5OkNERUZHSElKU1RVVldYWVpj"
    "ZGVmZ2hpanN0dXZ3eHl6g4SFhoeIiYqSk5SVlpeYmZqio6Slpqeoqaqys7S1tre4ubrCw8TFxsfIycrS09TV1tfY2drh4uPk5ebn"
    "6Onq8fLz9PX29/j5+v/EAB8BAAMBAQEBAQEBAQEAAAAAAAABAgMEBQYHCAkKC//EALURAAIBAgQEAwQHBQQEAAECdwABAgMRBAUh"
    "MQYSQVEHYXETIjKBCBRCkaGxwQkjM1LwFWJy0QoWJDThJfEXGBkaJicoKSo1Njc4OTpDREVGR0hJSlNUVVZXWFlaY2RlZmdoaWpz"
    "dHV2d3h5eoKDhIWGh4iJipKTlJWWl5iZmqKjpKWmp6ipqrKztLW2t7i5usLDxMXGx8jJytLT1NXW19jZ2uLj5OXm5+jp6vLz9PX2"
    "9/j5+v/bAEMACQkJCQkJEAkJEBYQEBAWHhYWFhYeJh4eHh4eJi4mJiYmJiYuLi4uLi4uLjc3Nzc3N0BAQEBASEhISEhISEhISP/b"
    "AEMBCwwMEhESHxERH0szKjNLS0tLS0tLS0tLS0tLS0tLS0tLS0tLS0tLS0tLS0tLS0tLS0tLS0tLS0tLS0tLS0tLS//dAAQAAv/a"
    "AAwDAQACEQMRAD8A8witvatGK29q0Yrb2rRitvavZqYgzweKM6K29q0Yrb2rRitvatGK29q8+piD6/B4o//QpxW3tWjFbe1aEVt7"
    "VoxW3tWNTEHymDxRnxW3tWjFbe1aEVt7VoxWvtXn1MQfX4PFH//Z"
)
GPS_LAT, GPS_LON = (40, 42, 46), (74, 0, 22)   # 40 42' 46" N, 74 0' 22" W = 40.7128, -74.006


def _rationals(dms: tuple[int, int, int]) -> bytes:
    return b"".join(struct.pack(">II", v, 1) for v in dms)


def exif_gps_app1() -> bytes:
    """An APP1 segment with a real GPS IFD (big-endian TIFF): the location 40.7128 N, 74.006 W."""
    tiff = b"MM\x00*" + struct.pack(">I", 8)
    tiff += struct.pack(">H", 1) + struct.pack(">HHII", 0x8825, 4, 1, 26) + struct.pack(">I", 0)       # IFD0 -> GPS IFD
    gps = struct.pack(">H", 4)
    gps += struct.pack(">HHI", 1, 2, 2) + b"N\x00\x00\x00" + struct.pack(">HHII", 2, 5, 3, 80)
    gps += struct.pack(">HHI", 3, 2, 2) + b"W\x00\x00\x00" + struct.pack(">HHII", 4, 5, 3, 104) + struct.pack(">I", 0)
    payload = b"Exif\x00\x00" + tiff + gps + _rationals(GPS_LAT) + _rationals(GPS_LON)
    return b"\xff\xe1" + struct.pack(">H", len(payload) + 2) + payload


def jpeg_with_gps() -> bytes:
    return PLAIN_JPEG[:2] + exif_gps_app1() + PLAIN_JPEG[2:]


def mp4() -> bytes:
    """ftyp and a moov with one mvhd (timescale 1000, 2 seconds): enough for mediainfo to name the format."""
    def box(kind: bytes, body: bytes) -> bytes:
        return struct.pack(">I", 8 + len(body)) + kind + body
    mvhd = struct.pack(">BxxxIIII", 0, 0, 0, 1000, 2000) + struct.pack(">IH", 0x10000, 0x100) + b"\x00" * 10
    mvhd += struct.pack(">9I", 0x10000, 0, 0, 0, 0x10000, 0, 0, 0, 0x40000000) + b"\x00" * 24 + struct.pack(">I", 2)
    return box(b"ftyp", b"isom\x00\x00\x02\x00isomiso2mp41") + box(b"moov", box(b"mvhd", mvhd))


MEDIAINFO = {"media": {"@ref": "x", "track": [
    {"@type": "General", "Format": "MPEG-4", "Duration": "2.000"},
    {"@type": "Video", "Format": "AVC", "Width": "640", "Height": "480", "FrameRate": "15.000", "Duration": "2.000"},
    {"@type": "Audio", "Format": "AAC"}]}}


class FakeMedia:
    """Speaks the media socket's protocol in place of onemind-media@.service and the tools. It follows the same
    rules: a header line, the file's bytes, then OK plus the result or ERR. `strip` cuts the first APP1 segment,
    `exif` reports a location when the real GPS rationals are in the bytes. `fail` lists verbs that answer ERR."""

    def __init__(self):
        self.dir = tempfile.mkdtemp(prefix="om-media-", dir="/tmp")   # a unix socket path must stay short
        self.path = Path(self.dir) / "media.sock"
        self.requests: list[tuple[str, int]] = []
        self.fail: set[str] = set()
        self.smaller_copy_answers: list[bytes | None] = []
        self.server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.server.bind(str(self.path))
        self.server.listen(8)
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self):
        while True:
            try:
                conn, _ = self.server.accept()
            except OSError:
                return
            if self.smaller_copy_answers and self.smaller_copy_answers[0] is None:
                self.smaller_copy_answers.pop(0)
                conn.close()
                continue
            threading.Thread(target=self._handle, args=(conn,), daemon=True).start()

    def _handle(self, conn):
        with conn:
            raw = b""
            while block := conn.recv(65536):
                raw += block
            header, _, body = raw.partition(b"\n")
            verb = header.decode().split()[0]
            self.requests.append((header.decode(), len(body)))
            if verb in self.fail:
                conn.sendall(b"ERR\n")
            elif verb == "smaller-copy" and self.smaller_copy_answers:
                conn.sendall(self.smaller_copy_answers.pop(0))
            elif verb == "thumb":
                conn.sendall(b"OK\n\xff\xd8\xff\xe0FAKE" + header)
            elif verb == "exif":
                gps = {"GPSLatitude": 40.7128, "GPSLongitude": -74.006} if _rationals(GPS_LAT) in body else {}
                conn.sendall(b"OK\n" + json.dumps([{"SourceFile": "in", "Make": "Fairphone", "Model": "FP5",
                                                    "DateTimeOriginal": "2024:05:01 12:30:00", "ImageWidth": 32, **gps}]).encode())
            elif verb == "media":
                conn.sendall(b"OK\n" + json.dumps(MEDIAINFO).encode())
            elif verb == "strip":
                n = struct.unpack(">H", body[4:6])[0] if body[2:4] == b"\xff\xe1" else -2
                conn.sendall(b"OK\n" + body[:2] + body[4 + n:] if n >= 0 else b"OK\n" + body)

    def stop(self):
        self.server.close()
        shutil.rmtree(self.dir, ignore_errors=True)
