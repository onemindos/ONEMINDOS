# SPDX-License-Identifier: Apache-2.0
"""PDF body text for the Files search provider (I7): poppler's pdftotext through the shared sandbox.

Measured on Debian 13: a word that was only inside a PDF body was found through FTS5 with the network
cut, 35 ms per one-page PDF. Only the first PAGES pages are read and the text is cut at TEXT_MAX, so one
huge file cannot slow the index or fill the cache.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from functools import partial

from .. import sandbox

log = logging.getLogger("onemind.search")

PAGES = 100
TEXT_MAX = 200_000          # characters kept per PDF
PDF_MAX_BYTES = 25 * 1024 * 1024
Extractor = Callable[[bytes], "str | None"]


def pdftotext_argv() -> list[str]:
    # "-" "-": read the PDF from stdin, write text to stdout; -nopgbrk drops form feeds; -l caps the pages.
    return ["pdftotext", "-q", "-nopgbrk", "-l", str(PAGES), "-", "-"]


def extract(data: bytes, *, prefix: list[str] | None = None, seconds: int = sandbox.DEFAULT_SECONDS) -> str | None:
    """The PDF's text, or None when it cannot be read (malformed, too slow, too big). Never raises."""
    if len(data) > PDF_MAX_BYTES or not data.startswith(b"%PDF-"):
        return None
    try:
        out = sandbox.run_sandboxed(pdftotext_argv(), data, seconds=seconds, prefix=prefix)
    except sandbox.SandboxError as exc:
        log.info("search: pdftotext gave up (%s); the file is indexed by name only", exc)
        return None
    return " ".join(out.decode("utf-8", "replace").split())[:TEXT_MAX]


def default_extractor(*, seconds: int = sandbox.DEFAULT_SECONDS) -> Extractor | None:
    """The sandboxed extractor, or None where systemd-run or pdftotext is missing (never run unsandboxed)."""
    return partial(extract, seconds=seconds) if sandbox.available("pdftotext") else None
