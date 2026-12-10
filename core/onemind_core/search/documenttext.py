# SPDX-License-Identifier: Apache-2.0
"""Bounded body text for plain text and Word documents."""

from __future__ import annotations

import sys
from functools import partial

from .. import sandbox
from .pdftext import Extractor, TEXT_MAX

PLAIN_MAX_BYTES = TEXT_MAX * 4  # at most four bytes per UTF-8 character
DOCX_MAX_BYTES = 8 * 1024 * 1024

# Debian's Python already ships ZIP and XML readers. Run them in the same systemd sandbox as
# pdftotext. Word may split a word across formatting runs, so join runs without a separator.
_DOCX = """
import io
import sys
import xml.etree.ElementTree as xml
import zipfile

body = 'word/document.xml'
with zipfile.ZipFile(io.BytesIO(sys.stdin.buffer.read())) as package:
    if package.getinfo(body).file_size > 4 * 1024 * 1024:
        sys.exit(0)
    with package.open(body) as part:
        tree = xml.parse(part)
ns = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
paragraphs = []
for p in tree.iter(ns + 'p'):
    paragraphs.append(''.join(
        node.text or '' if node.tag == ns + 't' else ' '
        for node in p.iter() if node.tag in (ns + 't', ns + 'tab', ns + 'br', ns + 'cr')
    ))
print(' '.join(' '.join(paragraphs).split())[:int(sys.argv[1])])
"""


def plain(data: bytes) -> str:
    return " ".join(data.decode("utf-8-sig", "ignore").replace("\x00", " ").split())[:TEXT_MAX]


def docx(data: bytes, *, prefix: list[str] | None = None, seconds: int = sandbox.DEFAULT_SECONDS) -> str | None:
    if len(data) > DOCX_MAX_BYTES or not data.startswith(b"PK\x03\x04"):
        return None
    try:
        out = sandbox.run_sandboxed([sys.executable, "-I", "-c", _DOCX, str(TEXT_MAX)], data,
                                    prefix=prefix, seconds=seconds)
    except sandbox.SandboxError:
        return None
    return out.decode("utf-8").rstrip("\n")


def docx_extractor(*, seconds: int = sandbox.DEFAULT_SECONDS) -> Extractor | None:
    return partial(docx, seconds=seconds) if sandbox.available(sys.executable) else None
