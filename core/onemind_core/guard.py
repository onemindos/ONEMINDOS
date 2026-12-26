# SPDX-License-Identifier: Apache-2.0
"""Request limits and security headers for every gateway response (H-18, H-20; contract §12.1).

One pure-ASGI middleware, added by routers/guard.py:
- **Body size:** a request body over `max_body_bytes` (256 KiB, §12.1) gets 413
  `payload_too_large`, whether it declares Content-Length or streams chunks (the server enforces
  a declared Content-Length, so a body cannot be longer than it says). Streamed bytes are counted as
  the route reads them; a body of unknown length that a route never reads is drained (counted and
  discarded, never buffered, 5 s at most) before the route's answer goes out, so over-cap is 413
  even when a precondition such as Tus-Resumable would have answered first. A route that declares
  no body (an action like /disable, /deny, /ack) is drained before it runs, so an over-cap body is
  refused with 413 and the route's change never happens; a 413 never hides a 2xx that already
  changed state. Routes that read the raw stream themselves carry @reads_body and are left alone.
- **Rate:** a token bucket per principal (the bearer token's hash) or, without a token, per
  source address. Reads 20/s burst 180; changes (POST, PUT, PATCH, DELETE) 20/s burst 180; action
  requests (`POST /v1/actions`, `/v1/plans`) 2/s burst 10; the calls that stop or lock something
  (STOP_ROUTES) 2/s burst 10. Over the limit: 429 `rate_limited` with Retry-After. Changes and
  stops have buckets of their own so that a page that reads too much can never use up what a
  person presses. It decides pace only: sign-in, role, step-up, the size limit and the audit
  record all still apply.
- **Wrong tokens:** more than `auth_failures_per_min` 401s from one source in a minute starts a
  15-minute back-off for that source (429, audited once as `auth.backoff`). /healthz stays open.
  Not counted, by marks only the server sets: a valid sign-in refused for its place or because
  the box's screen is locked (errors.ValidSignInRefused), and answers to the hub's own reads
  (legacy/context.py).
- **Headers:** Content-Security-Policy, nosniff, no-referrer, frame denial and friends on every
  response that does not set its own (the app proxy of CORE-NET sets the app's own headers).

The pending-action cap (§12.1, H-14) lives in actions.py; this module sets its value.
"""

from __future__ import annotations

import asyncio
import hashlib
import math
import re
import threading
import time
from collections import OrderedDict
from collections.abc import Callable, Iterable
from dataclasses import dataclass

from fastapi.routing import APIRoute
from starlette.routing import Match

from .errors import VALID_SIGN_IN_REFUSED_KEY, error_response
from .netpath import SCOPE_INNER_HOME_KEY
from .sections import config_section

# No media-src here: blob: media is allowed only on the two recorder documents (routers/static.py,
# gate review #1458). Every other page falls back to default-src 'self'. Calls use srcObject
# (a MediaStream), which CSP does not govern.
CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
    "font-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'; "
    "frame-ancestors 'none'; form-action 'self'"
)

def csp_with_frames(frame_src: tuple[str, ...], *, form_origin: str | None = None) -> str:
    """CSP plus a frame-src that admits only `frame_src` (the dashboard's browser windows, #692).

    Without frame-src, framing is same-origin. Only the dashboard lists configured browser and office
    origins. The optional form destination is the exact office origin for a WOPI token POST.
    """
    policy = CSP + (f" {form_origin}" if form_origin else "")
    return policy + "; frame-src " + " ".join(frame_src) if frame_src else policy


SECURITY_HEADERS: tuple[tuple[bytes, bytes], ...] = (
    (b"content-security-policy", CSP.encode()),
    (b"x-content-type-options", b"nosniff"),
    (b"referrer-policy", b"no-referrer"),
    (b"x-frame-options", b"DENY"),
    (b"cross-origin-opener-policy", b"same-origin"),
    (b"cross-origin-resource-policy", b"same-origin"),
    (b"permissions-policy", b"camera=(), microphone=(), geolocation=(), payment=(), usb=()"),
)
REQUEST_ROUTES = frozenset({("POST", "/v1/actions"), ("POST", "/v1/plans")})
# The calls that stop or lock something. Exactly these take from the stop bucket; `{name}` stands for one
# path segment, as in the route itself. Matched on method and path only, never on the body, so both
# directions of the kill switch and of the motion lockout (PUT /v1/physical/lockout) count here; lifting
# the lockout still needs its fresh passkey. Resuming the others (DELETE /v1/stop/{stop_id},
# POST /v1/automation/resume) is a change like any other.
STOP_ROUTES: tuple[tuple[str, str], ...] = (
    ("PUT", "/v1/agents/kill-switch"),
    ("POST", "/v1/stop"),
    ("POST", "/v1/agents/{name}/cancel"),
    ("POST", "/v1/automation/pause"),
    ("POST", "/v1/automation/rules/{rule_id}/disable"),
    ("POST", "/v1/auth/screen/lock"),
    ("PUT", "/v1/physical/lockout"),
)
OPEN_PATHS = frozenset({"/healthz"})
MAX_KEYS = 10_000
BODY_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
# What takes from the change bucket, by method alone. Every other method, WebDAV's included, is a read here.
CHANGE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
DRAIN_TIMEOUT_S = 5.0  # longest a response waits for an unread body of unknown length to finish


def _path_pattern(template: str) -> re.Pattern[str]:
    """A route path as a pattern: each `{parameter}` is exactly one non-empty path segment."""
    return re.compile("[^/]+".join(re.escape(part) for part in re.split(r"\{\w+\}", template)))


_STOP_PATTERNS = tuple((method, _path_pattern(template)) for method, template in STOP_ROUTES)


def is_stop(method: str, path: str) -> bool:
    """True for the calls in STOP_ROUTES, by method and whole path."""
    return any(method == m and pattern.fullmatch(path) for m, pattern in _STOP_PATTERNS)


def reads_body(fn):
    """Mark a route function that reads the raw request stream itself (request.stream(), .json()).

    The guard drains an unread body of unknown length before a route that declares no body runs.
    A route that reads the stream on its own must not be drained first, so it says so here;
    test_guard_streaming_limits.py fails when a route reads the stream without this mark.
    """
    fn.reads_body = True
    return fn


def declares_no_body(routes: Iterable, scope) -> bool:
    """True when the route that will serve `scope` takes no request body at all.

    Only an APIRoute with no declared body field that does not read the stream itself counts.
    Anything else (mounts, raw ASGI routes, no match) is unknown and treated as possibly reading.
    """
    for route in routes:
        match, _ = route.matches(scope)
        if match == Match.FULL:
            return (isinstance(route, APIRoute) and route.body_field is None
                    and not getattr(route.endpoint, "reads_body", False))
    return False  # no route matches (404/405: no route code runs, the response-time drain covers it)


@config_section("limits")
@dataclass(frozen=True)
class LimitSettings:
    enabled: bool = True                 # ONEMIND_LIMITS_ENABLED=0 turns rate limits off (not headers or body size)
    max_body_bytes: int = 256 * 1024     # ONEMIND_LIMITS_MAX_BODY_BYTES
    read_rate: float = 20.0              # ONEMIND_LIMITS_READ_RATE (per second)
    # 3 cold loads of the desktop (about 60 reads each, golden-path run 47028183001) before the person waits;
    # the sustained 20/s, the only thing that bounds a flood, is unchanged.
    read_burst: int = 180
    change_rate: float = 20.0            # every other POST, PUT, PATCH and DELETE, per second (as wide as reads)
    change_burst: int = 180
    request_rate: float = 2.0            # action requests per second
    request_burst: int = 10
    stop_rate: float = 2.0               # calls that stop or lock something (STOP_ROUTES), per second
    stop_burst: int = 10
    max_pending: int = 10                # awaiting_approval actions per non-owner requester (0 = no cap)
    auth_failures_per_min: int = 10
    auth_backoff_s: int = 900

    def validate(self) -> None:
        if self.max_body_bytes < 1024:
            raise ValueError("ONEMIND_LIMITS_MAX_BODY_BYTES must be at least 1024")
        for name in ("read_rate", "change_rate", "request_rate", "stop_rate"):
            if getattr(self, name) <= 0:
                raise ValueError(f"ONEMIND_LIMITS_{name.upper()} must be positive")
        for name in ("read_burst", "change_burst", "request_burst", "stop_burst", "auth_failures_per_min",
                     "auth_backoff_s"):
            if getattr(self, name) < 1:
                raise ValueError(f"ONEMIND_LIMITS_{name.upper()} must be at least 1")
        if self.max_pending < 0:
            raise ValueError("ONEMIND_LIMITS_MAX_PENDING must be 0 or more")


class TokenBuckets:
    """Token buckets keyed by string, bounded in size (oldest keys dropped first)."""

    def __init__(self, rate: float, burst: int, now: Callable[[], float]):
        self.rate, self.burst, self.now = rate, burst, now
        self._b: OrderedDict[str, tuple[float, float]] = OrderedDict()
        self._lock = threading.Lock()

    def take(self, key: str) -> float:
        """0 if allowed, else the seconds until a token is available."""
        with self._lock:
            t = self.now()
            tokens, last = self._b.pop(key, (float(self.burst), t))
            tokens = min(float(self.burst), tokens + (t - last) * self.rate)
            if tokens >= 1.0:
                self._b[key] = (tokens - 1.0, t)
                wait = 0.0
            else:
                self._b[key] = (tokens, t)
                wait = (1.0 - tokens) / self.rate
            while len(self._b) > MAX_KEYS:
                self._b.popitem(last=False)
            return wait


class AuthFailures:
    """401s per source per minute; over the limit the source backs off for a while."""

    def __init__(self, limit: int, backoff_s: int, now: Callable[[], float]):
        self.limit, self.backoff_s, self.now = limit, backoff_s, now
        self._fails: OrderedDict[str, list[float]] = OrderedDict()
        self._blocked: dict[str, float] = {}
        self._lock = threading.Lock()

    def blocked_for(self, source: str) -> float:
        with self._lock:
            until = self._blocked.get(source)
            if until is None:
                return 0.0
            left = until - self.now()
            if left <= 0:
                del self._blocked[source]
                return 0.0
            return left

    def failed(self, source: str) -> bool:
        """Record a 401. True when this one starts a back-off."""
        with self._lock:
            t = self.now()
            recent = [x for x in self._fails.pop(source, []) if t - x < 60.0] + [t]
            self._fails[source] = recent
            while len(self._fails) > MAX_KEYS:
                self._fails.popitem(last=False)
            if len(recent) > self.limit and source not in self._blocked:
                self._blocked[source] = t + self.backoff_s
                self._fails.pop(source, None)
                return True
            return False


class GuardMiddleware:
    def __init__(
        self, app, *, limits: LimitSettings, on_backoff: Callable[[str], None] | None = None,
        now: Callable[[], float] = time.monotonic, routes: Callable[[], Iterable] | None = None,
    ):
        self.app = app
        self.routes = routes  # the router's routes, to tell a route that takes no body from one that does
        self.limits = limits
        self.on_backoff = on_backoff
        self.reads = TokenBuckets(limits.read_rate, limits.read_burst, now)
        self.changes = TokenBuckets(limits.change_rate, limits.change_burst, now)
        self.requests = TokenBuckets(limits.request_rate, limits.request_burst, now)
        self.stops = TokenBuckets(limits.stop_rate, limits.stop_burst, now)
        self.auth = AuthFailures(limits.auth_failures_per_min, limits.auth_backoff_s, now)

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        send = _with_headers(send)
        path, method = scope.get("path", ""), scope.get("method", "GET")
        source = (scope.get("client") or ("unknown", 0))[0]
        if self.limits.enabled and path not in OPEN_PATHS:
            left = self.auth.blocked_for(source)
            if left > 0:
                return await _reject(scope, receive, send, 429, "rate_limited",
                                     "too many failed sign-ins from this address", "auth_backoff", left)
            key = _principal_key(scope) or f"ip:{source}"
            if (method, path) in REQUEST_ROUTES:
                buckets = self.requests
            elif is_stop(method, path):
                buckets = self.stops
            elif method in CHANGE_METHODS:
                buckets = self.changes
            else:
                buckets = self.reads
            wait = buckets.take(key)
            if wait > 0:
                return await _reject(scope, receive, send, 429, "rate_limited", "too many requests", "rate", wait)

        limit = self.limits.max_body_bytes
        declared = _content_length(scope)
        if declared is not None and declared > limit:
            return await _reject(scope, receive, send, 413, "payload_too_large",
                                 f"request body is over {limit} bytes", None, None)
        consumed, exceeded, finished, touched = 0, False, False, False

        async def pull():
            """One request message from the server, counted against the cap."""
            nonlocal consumed, exceeded, finished
            msg = await receive()
            if msg["type"] == "http.request":
                consumed += len(msg.get("body", b""))
                if not msg.get("more_body", False):
                    finished = True
                if consumed > limit:
                    exceeded = True
                    raise _BodyTooLarge
            else:
                finished = True
            return msg

        async def limited_receive():
            nonlocal touched
            touched = True
            if exceeded:
                raise _BodyTooLarge
            return await pull()

        # A body of unknown length (chunked, or HTTP/2 without Content-Length) that the route
        # never reads (the route's own read, with its deadline, runs first) cannot be sized without reading it. Before such a route answers, drain the
        # rest, counting and discarding (never buffering), so an over-cap body is a 413 even when
        # a precondition (Tus-Resumable, auth, validation) would have answered first (H-20).
        drain_unread = declared is None and method in BODY_METHODS

        async def drain() -> None:
            try:
                async with asyncio.timeout(DRAIN_TIMEOUT_S):
                    while not finished:
                        await pull()
            except (_BodyTooLarge, TimeoutError):
                pass  # overflow is recorded in `exceeded`; a stalled client just gets the route's answer

        if drain_unread and self.routes is not None and declares_no_body(self.routes(), scope):
            # The route takes no body, so nothing else will ever read it: settle its size now,
            # before the route can change anything (an unread over-cap body must not leave a 2xx
            # hidden behind a 413). Over the cap: refuse, the route never runs.
            await drain()
            if exceeded:
                return await _reject(scope, receive, send, 413, "payload_too_large",
                                     f"request body is over {limit} bytes", None, None)
            drain_unread = False  # settled (or the client stalled: the route answers, nothing is hidden)

        status: dict[str, int] = {}

        async def tracking_send(msg):
            # A parser or route cleanup may translate the receive exception into a
            # 400/409. Keep the guard's 413 authoritative, without buffering a response.
            if exceeded:
                return
            if msg["type"] == "http.response.start":
                if drain_unread and not touched and not finished:
                    await drain()
                    if exceeded:
                        return
                status["code"] = msg["status"]
            await send(msg)

        try:
            # Read only when the route asks: its read deadline and disconnect handling
            # must surround receive(), not wait behind an eager middleware buffer.
            await self.app(scope, limited_receive, tracking_send)
        except (_BodyTooLarge, ExceptionGroup) as exc:
            # AnyIO receive task groups may wrap the private signal. Handle only
            # groups made entirely of overflow signals, never independent failures
            # (including wrappers whose cause/context happens to be overflow).
            if (not exceeded or "code" in status
                    or isinstance(exc, ExceptionGroup) and exc.split(_BodyTooLarge)[1] is not None):
                raise
        if exceeded:
            if "code" in status:
                # A streaming response already started: never send a second start.
                raise _BodyTooLarge
            return await _reject(scope, receive, send, 413, "payload_too_large",
                                 f"request body is over {limit} bytes", None, None)
        # Two 401s are no failed guess (WO-130): a valid sign-in in the wrong place or behind the lock, and an answer
        # to one of the hub's own reads, whose real request is counted by itself. Both marks are set by the server.
        counts = SCOPE_INNER_HOME_KEY not in scope and not scope.get(VALID_SIGN_IN_REFUSED_KEY)
        if status.get("code") == 401 and counts and self.limits.enabled and self.auth.failed(source):
            if self.on_backoff is not None:
                self.on_backoff(source)


def _with_headers(send):
    async def wrapped(msg):
        if msg["type"] == "http.response.start":
            headers = list(msg.get("headers") or [])
            present = {k.lower() for k, _ in headers}
            headers.extend((k, v) for k, v in SECURITY_HEADERS if k not in present)
            msg = {**msg, "headers": headers}
        await send(msg)

    return wrapped


async def _reject(scope, receive, send, status, error, message, reason, wait):
    retry = max(1, math.ceil(wait)) if wait is not None else None
    resp = error_response(status, error, message, reason=reason, retry_after_s=retry)
    await resp(scope, receive, send)


class _BodyTooLarge(Exception):
    """Internal receive signal; parsers may catch it, so the guard also tracks overflow."""


def _content_length(scope) -> int | None:
    for k, v in scope.get("headers") or []:
        if k == b"content-length":
            try:
                return int(v)
            except ValueError:
                return None
    return None


def _principal_key(scope) -> str | None:
    for k, v in scope.get("headers") or []:
        if k == b"authorization":
            scheme, _, token = v.decode("latin-1").partition(" ")
            if scheme.lower() == "bearer" and token.strip():
                return "tok:" + hashlib.sha256(token.strip().encode()).hexdigest()[:32]
    return None
