# SPDX-License-Identifier: Apache-2.0
"""A live stream re-checks its caller (V-04; the same rule GET /v1/events follows, G-01).

A log or record stream can outlive the credential that opened it. caller_check() resolves the caller
again exactly as a new request would (signed out, disabled, revoked token, the agent kill switch and
every other principal guard); StreamGuard runs it on a timer beside a blocking reader and cuts that
reader off when the check fails, so a quiet stream ends too, not only the next line.
"""

from __future__ import annotations

import threading
from collections.abc import Callable

from fastapi import Request

from .auth import Principal
from .errors import ApiError
from .eventstream import RECHECK_S
from .identity import ctx_of

END_REVOKED = "event: end\ndata: credential_revoked\n\n"


def caller_check(request: Request, principal: Callable[[Request], Principal], p: Principal) -> Callable[[], bool]:
    """A blocking check (run it in a worker thread): the same caller with the same grant keeps the stream,
    any change or a refusal ends it. A reconnect is judged afresh."""
    ctx = ctx_of(request)

    def still_valid() -> bool:
        request.state.identity = None
        try:
            current = principal(request)
        except ApiError:
            return False
        live = ctx_of(request)
        return (current == p and current.scopes == p.scopes and (live is None) == (ctx is None)
                and (ctx is None or live.scopes == ctx.scopes))

    return still_valid


class StreamGuard:
    """Checks every interval_s on a daemon thread; on a failed (or failing) check it sets .revoked and
    calls the cutter given to attach(), which must make the blocked reader return."""

    def __init__(self, still_valid: Callable[[], bool], interval_s: float | None = None):
        self.still_valid = still_valid
        self.interval_s = RECHECK_S if interval_s is None else interval_s
        self.revoked = False
        self._cut: Callable[[], None] | None = None
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._thread = threading.Thread(target=self._run, daemon=True, name="stream-guard")

    def attach(self, cut: Callable[[], None]) -> None:
        with self._lock:
            self._cut = cut
            late = self.revoked
        if late:
            self._call(cut)

    def start(self) -> StreamGuard:
        self._thread.start()
        return self

    def stop(self) -> None:
        self._stop.set()

    def _call(self, cut: Callable[[], None]) -> None:
        try:
            cut()
        except Exception:  # cutting an already closed reader is fine
            pass

    def _run(self) -> None:
        while not self._stop.wait(self.interval_s):
            try:
                ok = self.still_valid()
            except Exception:  # fail closed: a check that cannot run does not keep the stream open
                ok = False
            if not ok:
                with self._lock:
                    self.revoked = True
                    cut = self._cut
                if cut is not None:
                    self._call(cut)
                return
