# SPDX-License-Identifier: Apache-2.0
"""The gateway's recent log lines and errors, kept in memory for problem reports.

One handler on the root logger keeps the last `LINES` records the gateway emits and, separately, the last `ERRORS`
warnings and errors (with the first lines of their traceback), so a burst of ordinary lines never pushes the error
that matters out. Each line is redacted as it is captured (redact.py), cut to 1000 characters, and the access log
(uvicorn.access: every request path) is left out. The ring is process-wide and installed once, however many apps a
test builds; nothing is written to disk until the owner files a report."""

from __future__ import annotations

import logging
import threading
from collections import deque
from datetime import UTC, datetime

from .redact import redact_text

LINES = 200
ERRORS = 50
MAX_CHARS = 1000
TRACE_LINES = 12
_SKIP = ("uvicorn.access",)


class RingHandler(logging.Handler):
    def __init__(self, lines: int = LINES, errors: int = ERRORS):
        super().__init__(level=logging.INFO)
        self._lines: deque[dict] = deque(maxlen=lines)
        self._errors: deque[dict] = deque(maxlen=errors)
        self._ring_lock = threading.Lock()

    def emit(self, record: logging.LogRecord) -> None:
        if record.name.startswith(_SKIP):
            return
        try:
            text = record.getMessage()
            if record.exc_info and record.levelno >= logging.WARNING:
                trace = logging.Formatter().formatException(record.exc_info).splitlines()
                text += "\n" + "\n".join(trace[-TRACE_LINES:])
            entry = {"at": datetime.fromtimestamp(record.created, UTC).isoformat().replace("+00:00", "Z"),
                     "level": record.levelname, "logger": record.name[:80],
                     "message": redact_text(text)[:MAX_CHARS]}
        except Exception:  # noqa: BLE001 - a log handler never raises into the code that logged
            return
        with self._ring_lock:
            self._lines.append(entry)
            if record.levelno >= logging.WARNING:
                self._errors.append(entry)

    def snapshot(self) -> tuple[list[dict], list[dict]]:
        with self._ring_lock:
            return list(self._lines), list(self._errors)

    def clear(self) -> None:
        with self._ring_lock:
            self._lines.clear()
            self._errors.clear()


_installed: RingHandler | None = None
_install_lock = threading.Lock()


def install() -> RingHandler:
    """The process's ring, attached to the root logger the first time."""
    global _installed
    with _install_lock:
        if _installed is None:
            _installed = RingHandler()
            logging.getLogger().addHandler(_installed)
        return _installed
