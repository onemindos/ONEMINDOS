# SPDX-License-Identifier: Apache-2.0
"""Preview metadata without running a media parser: type from the name and magic bytes, image
size from fixed header fields, and a text excerpt. Thumbnails are FILES-3 (sandboxed vips and
FFmpeg, docs/umbrel2/files-backups.md §4.6), not this module."""

from __future__ import annotations

import mimetypes
import struct
from pathlib import PurePosixPath
from typing import Literal

from pydantic import BaseModel

# Types a browser may show inline from a download URL. Everything else is sent as an
# attachment. SVG and HTML are never inline: they can run script.
INLINE_SAFE = frozenset({
    "image/png", "image/jpeg", "image/gif", "image/webp", "image/avif", "image/bmp",
    "application/pdf", "text/plain", "audio/mpeg", "audio/ogg", "audio/wav", "audio/flac",
    "audio/mp4", "audio/opus", "video/mp4", "video/webm", "video/quicktime",
})
TEXT_TYPES = frozenset({"application/json", "application/xml", "application/yaml", "application/x-yaml",
                        "application/toml", "application/javascript", "image/svg+xml"})

_SUFFIXES = {
    **dict.fromkeys((".txt", ".log", ".md", ".markdown", ".csv", ".ts", ".py", ".sh", ".yaml",
                     ".yml", ".html", ".htm", ".svg", ".js", ".css", ".xml", ".json", ".toml"), "text/plain"),
    ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif",
    ".webp": "image/webp", ".avif": "image/avif", ".bmp": "image/bmp",
    ".heic": "image/heic", ".heif": "image/heif", ".tif": "image/tiff", ".tiff": "image/tiff",
    ".pdf": "application/pdf", ".zip": "application/zip", ".gz": "application/gzip",
    ".mp3": "audio/mpeg", ".ogg": "audio/ogg", ".oga": "audio/ogg", ".opus": "audio/opus",
    ".wav": "audio/wav", ".m4a": "audio/mp4", ".flac": "audio/flac", ".mp4": "video/mp4",
    ".webm": "video/webm", ".mov": "video/quicktime",
}
_UNKNOWN = "application/octet-stream"
MIME_HEADER_BYTES = 4096
_HEIC_BRANDS = frozenset({b"heic", b"heix", b"hevc", b"hevx", b"mif1", b"msf1"})
_AVIF_BRANDS = frozenset({b"avif", b"avis"})


class ImageDimensions(BaseModel):
    width: int
    height: int


class TextExcerpt(BaseModel):
    excerpt: str
    truncated: bool


class Preview(BaseModel):
    root: str
    path: str
    name: str
    mime: str
    kind: str
    size: int
    inline_safe: bool
    open_mode: Literal["picture", "video", "sound", "pdf", "markdown", "text", "none"]
    image: ImageDimensions | None = None
    text: TextExcerpt | None = None


def legacy_mime(name: str) -> str:
    """The existing name-only MIME for stat and WebDAV clients."""
    guessed, _ = mimetypes.guess_type(name, strict=False)
    return guessed or _UNKNOWN


_MAGIC = (
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"GIF87a", "image/gif"),
    (b"GIF89a", "image/gif"),
    (b"%PDF-", "application/pdf"),
    (b"PK\x03\x04", "application/zip"),
    (b"\x1f\x8b", "application/gzip"),
)


def _image_container(head: bytes) -> str | None:
    if len(head) < 12 or head[4:8] != b"ftyp":
        return None
    end = min(int.from_bytes(head[:4], "big"), len(head))
    brands = {head[8:12]} | {head[pos:pos + 4] for pos in range(16, end - 3, 4)}
    if brands & _AVIF_BRANDS:
        return "image/avif"
    if brands & _HEIC_BRANDS:
        return "image/heic"
    return None


def guess_mime(name: str, head: bytes | None = None) -> str:
    declared = _SUFFIXES.get(PurePosixPath(name).suffix.lower(), _UNKNOWN)
    if head is None:
        return declared
    head = head[:MIME_HEADER_BYTES]
    container = _image_container(head)
    if container == "image/heic":
        return container
    if declared == "text/plain":
        return declared
    if head.lstrip().removeprefix(b"\xef\xbb\xbf").lstrip().startswith(b"<"):
        return _UNKNOWN
    for magic, mime in _MAGIC:
        if head.startswith(magic):
            return mime
    if head.startswith(b"RIFF"):
        return {b"WEBP": "image/webp", b"WAVE": "audio/wav"}.get(head[8:12], _UNKNOWN)
    if head[4:8] == b"ftyp":
        if container is not None:
            return container
        if declared in ("audio/mp4", "video/mp4", "video/quicktime", "image/heic", "image/heif"):
            return declared
    # Treat unknown or mismatched image bytes as downloads. The sandbox remains the
    # viewer for recognized camera formats that the browser cannot render directly.
    if declared.startswith("image/"):
        if declared == "image/bmp" and head.startswith(b"BM"):
            return declared
        if declared == "image/tiff" and head.startswith((b"II*\0", b"MM\0*")):
            return declared
        return _UNKNOWN
    return declared


def kind_of_mime(mime: str) -> str:
    if mime.startswith("image/"):
        return "image"
    if mime.startswith("video/"):
        return "video"
    if mime.startswith("audio/"):
        return "audio"
    if mime == "application/pdf":
        return "pdf"
    if mime.startswith("text/") or mime in TEXT_TYPES:
        return "text"
    return "other"


def image_size(head: bytes) -> tuple[int, int] | None:
    """(width, height) from PNG, GIF, WebP or JPEG headers; None if unknown or malformed."""
    try:
        if head.startswith(b"\x89PNG\r\n\x1a\n") and head[12:16] == b"IHDR":
            return struct.unpack(">II", head[16:24])
        if head[:6] in (b"GIF87a", b"GIF89a"):
            return struct.unpack("<HH", head[6:10])
        if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
            chunk = head[12:16]
            if chunk == b"VP8X":
                w = int.from_bytes(head[24:27], "little") + 1
                h = int.from_bytes(head[27:30], "little") + 1
                return w, h
            if chunk == b"VP8L" and head[20] == 0x2F:
                bits = int.from_bytes(head[21:25], "little")
                return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
            if chunk == b"VP8 " and head[23:26] == b"\x9d\x01\x2a":
                w, h = struct.unpack("<HH", head[26:30])
                return w & 0x3FFF, h & 0x3FFF
        if head.startswith(b"\xff\xd8"):
            i = 2
            while i + 9 < len(head):
                if head[i] != 0xFF:
                    return None
                marker = head[i + 1]
                if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
                    i += 2
                    continue
                (seg_len,) = struct.unpack(">H", head[i + 2:i + 4])
                if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
                    h, w = struct.unpack(">HH", head[i + 5:i + 9])
                    return w, h
                if seg_len < 2:
                    return None
                i += 2 + seg_len
    except (struct.error, IndexError):
        return None
    return None


def describe(name: str, head: bytes, size: int, text_limit: int) -> dict:
    mime = guess_mime(name, head)
    kind = kind_of_mime(mime)
    mode = {"image": "picture", "audio": "sound", "video": "video", "pdf": "pdf", "text": "text"}.get(kind, "none")
    if kind == "text" and PurePosixPath(name).suffix.lower() in (".md", ".markdown"):
        mode = "markdown"
    out: dict = {"mime": mime, "kind": kind, "size": size, "inline_safe": mime in INLINE_SAFE, "open_mode": mode}
    if kind == "image":
        dims = image_size(head)
        out["image"] = {"width": dims[0], "height": dims[1]} if dims else None
    if kind == "text" or (kind == "other" and b"\x00" not in head[:8192] and size <= text_limit and head):
        excerpt = head[:text_limit]
        try:
            text = excerpt.decode("utf-8")
        except UnicodeDecodeError as exc:
            # A multi-byte character cut at the limit is fine; anything else is not text.
            if exc.start < len(excerpt) - 3:
                return out
            text = excerpt[: exc.start].decode("utf-8")
        if kind == "other":
            out.update(kind="text", open_mode="text")
        out["text"] = {"excerpt": text, "truncated": size > len(excerpt)}
    return out
