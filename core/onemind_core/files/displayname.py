# SPDX-License-Identifier: Apache-2.0
"""How a file's name is shown where somebody decides by it (WO-98): an Inbox line, a push, a message on the screen.

A name can lie in two ways. A hidden mark turns the reading direction, so `report<mark>fdp.exe` reads like a PDF: every
such mark is shown as "[mark]". And a very long name is cut at its end, where the ending that says what it is stands:
it is shortened in the middle instead. The real name stays in the record and in the audit log; this one is only shown."""

from __future__ import annotations

import unicodedata

MARK = "[mark]"
SIDE = 40  # characters kept at each side of a name that is too long
# Embeddings, overrides and isolates (Unicode's own classes for them), the three invisible direction marks, and the two
# separators that would push the rest of the name onto another line.
_TURNS = frozenset({"LRE", "RLE", "LRO", "RLO", "PDF", "LRI", "RLI", "FSI", "PDI"})
_MARKS = frozenset("\u061c\u200e\u200f\u2028\u2029")


def display_name(name: str) -> str:
    parts = [MARK if ch in _MARKS or unicodedata.bidirectional(ch) in _TURNS else ch for ch in name]
    if sum(map(len, parts)) <= 2 * SIDE + 1:
        return "".join(parts)
    return _side(parts) + "…" + _side(parts[::-1], back=True)


def _side(parts: list[str], back: bool = False) -> str:
    """As many whole parts as fit: a "[mark]" is never cut in two."""
    out: list[str] = []
    room = SIDE
    for part in parts:
        room -= len(part)
        if room < 0:
            break
        out.append(part)
    return "".join(out[::-1] if back else out)
