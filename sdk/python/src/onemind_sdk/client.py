# SPDX-License-Identifier: Apache-2.0
"""The synchronous client. `onemind_sdk.aio.Client` is the same surface with `await`."""

from __future__ import annotations

import re
import ssl
import time
import warnings
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx

from . import _core as core
from ._gen.models import Action, AuditRecord, AuditVerify, CatalogApp, Instance, Node
from .errors import AmbiguousResult, NetworkError, OneMindError, Unauthenticated


class Client:
    """A OneMind gateway client. The token is sent only in the Authorization header and is never
    part of repr(), errors or logs."""

    def __init__(self, base_url: str, token: str = "", *, timeout: float = core.DEFAULT_TIMEOUT_S, retries: int = 3,
                 principal: str | None = None, transport: httpx.BaseTransport | None = None,
                 refresh: Callable[[], str | None] | None = None, sleep: Callable[[float], None] = time.sleep,
                 trace: Callable[[str, str, int, float], None] | None = None,
                 verify: ssl.SSLContext | bool = True):
        self.base_url = core.normalize_hub_url(base_url)
        self._token = token
        self._attempts = max(1, retries)
        self._principal = principal
        self._refresh = refresh
        self._sleep = sleep
        self._trace = trace
        self._offset = timedelta(0)
        self._expiry = core.ExpiryMemo()
        self._warned = False
        self._http = httpx.Client(base_url=self.base_url, timeout=timeout, transport=transport, verify=verify,
                                  headers={"User-Agent": f"onemind-sdk-python/{core.VERSION}", "OneMind-Errors": "2"})
        self.instance = _Instance(self)
        self.nodes = _Nodes(self)
        self.apps = _Apps(self)
        self.actions = _Actions(self)
        self.audit = _Audit(self)
        self.events = _Events(self)

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None, **kw: Any) -> Client:
        hub, token = core.from_env(env)
        ca = core.ca_context(env)  # ONEMIND_GATEWAY_CA: trust the box CA (verification stays on)
        if ca is not None:
            kw.setdefault("verify", ca)
        return cls(hub, token, **kw)

    def __repr__(self) -> str:
        return f"OneMind(hub={self.base_url}, principal={self._principal or '?'})"

    def __enter__(self) -> Client:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def close(self) -> None:
        self._http.close()

    def hub_now(self) -> datetime:
        return datetime.now(UTC) + self._offset

    def healthz(self) -> bool:
        return bool((self.call(core.Req("GET", "/healthz", retry=True)) or {}).get("ok"))

    # ---- transport ---------------------------------------------------------------------------
    def _headers(self) -> dict[str, str]:
        h = {"Accept": "application/json"}
        if self._token:
            h["Authorization"] = f"Bearer {self._token}"
        return h

    def _check(self) -> None:
        msg = core.plain_http_warning(self.base_url)
        if msg and not self._warned:
            self._warned = True
            warnings.warn(f"onemind: {msg}", stacklevel=3)

    def _once(self, r: core.Req) -> tuple[Any, httpx.Headers]:
        start = time.monotonic()
        try:
            resp = self._http.request(r.method, r.path, json=r.body, headers={**self._headers(), **r.headers})
        except httpx.HTTPError as exc:
            if self._trace:
                self._trace(r.method, r.path.split("?")[0], 0, time.monotonic() - start)
            raise core.network_error(exc, self._token) from None
        if self._trace:
            self._trace(r.method, r.path.split("?")[0], resp.status_code, time.monotonic() - start)
        off = core.hub_offset(resp)
        if off is not None:
            self._offset = off
        return core.parse(resp), resp.headers

    def request(self, r: core.Req) -> tuple[Any, httpx.Headers]:
        self._check()
        attempts = self._attempts if r.retry else 1
        refreshed, last = False, None
        i = 0
        while i < attempts:
            if i:
                self._sleep(core.backoff(i, getattr(last, "retry_after_s", None)))
            try:
                return self._once(r)
            except OneMindError as e:
                last = e
                if isinstance(e, Unauthenticated) and not refreshed and self._refresh:
                    refreshed = True
                    new = self._refresh()
                    if new:
                        self._token = new
                        continue
                if not (isinstance(e, NetworkError) or e.status in core.RETRY_STATUSES):
                    raise
            i += 1
        assert last is not None
        raise last

    def call(self, r: core.Req) -> Any:
        return self.request(r)[0]


class _Ns:
    def __init__(self, c: Client):
        self.c = c


class _Instance(_Ns):
    def get(self) -> Instance:
        return Instance.model_validate(self.c.call(core.Req("GET", "/v1/instance", retry=True)))


class _Nodes(_Ns):
    def list(self) -> list[Node]:
        return [Node.model_validate(n) for n in self.c.call(core.Req("GET", "/v1/nodes", retry=True))]

    def get(self, node_id: str) -> Node:
        return Node.model_validate(self.c.call(core.Req("GET", f"/v1/nodes/{core.pid(node_id)}", retry=True)))


class _Apps(_Ns):
    def list(self) -> list[CatalogApp]:
        return [CatalogApp.model_validate(a) for a in self.c.call(core.Req("GET", "/v1/apps", retry=True))]


class _Actions(_Ns):
    def request(self, type: str, app_id: str, *, expires_in: timedelta | None = None,
                idempotency_key: str | None = None) -> Action:
        """actions.create: files the action in awaiting_approval; retried with one idempotency key."""
        self.c.instance.get()  # learn the hub clock first
        r = core.action_request(type, app_id, self.c.hub_now(), expires_in, idempotency_key, self.c._expiry)
        return Action.model_validate(self.c.call(r))

    def list(self, state: str | None = None, limit: int | None = None) -> list[Action]:
        """actions.list: ONE page, the newest 100 (the hub pages this list). Not every action: use list_all,
        or pass state="awaiting_approval" when you only need what waits."""
        return self.list_page(state=state, limit=limit)[0]

    def list_page(self, state: str | None = None, limit: int | None = None,
                  cursor: str | None = None) -> tuple[list[Action], str | None]:
        """One page, newest first, and the cursor of the next page (None at the end)."""
        q = {k: str(v) for k, v in (("state", state), ("limit", limit), ("cursor", cursor)) if v}
        path = "/v1/actions" + (f"?{urlencode(q)}" if q else "")
        body, headers = self.c.request(core.Req("GET", path, retry=True))
        m = re.search(r'<([^>]+)>\s*;\s*rel="?next"?', headers.get("link", ""))
        nxt = parse_qs(urlsplit(m.group(1)).query).get("cursor", [None])[0] if m else None
        return [Action.model_validate(a) for a in body], nxt

    def list_all(self, state: str | None = None, limit: int | None = None, max: int | None = None) -> list[Action]:
        """Every action matching `state` (follows the cursors), newest first; stops at `max` when given."""
        out: list[Action] = []
        cursor = None
        while True:
            page, cursor = self.list_page(state=state, limit=limit, cursor=cursor)
            out += page
            if max is not None and len(out) >= max:
                return out[:max]
            if cursor is None:
                return out

    def get(self, action_id: str) -> Action:
        return Action.model_validate(self.c.call(core.Req("GET", f"/v1/actions/{core.pid(action_id)}", retry=True)))

    def approve(self, action_id: str, plan_sha256: str | None = None) -> Action:
        """plan_sha256: the plan the approver was shown (Action.plan_sha256). The gateway refuses an
        approval of an action that has a plan without it (409 plan_unchecked)."""
        return self._decide(action_id, "approve", {"plan_sha256": plan_sha256} if plan_sha256 else None)

    def deny(self, action_id: str) -> Action:
        return self._decide(action_id, "deny")

    def _decide(self, action_id: str, verb: str, body: dict | None = None) -> Action:
        try:
            return Action.model_validate(self.c.call(core.Req("POST", f"/v1/actions/{core.pid(action_id)}/{verb}", body)))
        except OneMindError as e:
            if e.status and e.status < 500:
                raise
        try:
            got = self.get(action_id)
        except OneMindError:
            raise AmbiguousResult(f"{verb} may or may not have been applied; check the action") from None
        if got.state != "awaiting_approval" and self.c._principal and got.decided_by and got.decided_by.id == self.c._principal:
            return got
        raise AmbiguousResult(f"{verb} may or may not have been applied; the action is now {got.state}", got)

    def wait(self, action_id: str, *, every: float = 2.0, timeout: float | None = None,
             on_change: Callable[[Action], None] | None = None) -> Action:
        deadline = None if timeout is None else time.monotonic() + timeout
        last = ""
        while True:
            a = self.get(action_id)
            if a.state != last:
                last = a.state
                if on_change:
                    on_change(a)
            if a.state in core.TERMINAL or (deadline is not None and time.monotonic() >= deadline):
                return a
            self.c._sleep(every)


class _Audit(_Ns):
    def list(self, **q: Any) -> tuple[list[AuditRecord], bool]:
        """audit.events.list; the bool is True when more records follow (Link rel=next)."""
        body, headers = self.c.request(core.Req("GET", core.audit_query(**q), retry=True))
        return [AuditRecord.model_validate(x) for x in body], 'rel="next"' in headers.get("link", "")

    def get(self, seq: int) -> AuditRecord:
        return AuditRecord.model_validate(self.c.call(core.Req("GET", f"/v1/audit/events/{int(seq)}", retry=True)))

    def verify(self) -> AuditVerify:
        return AuditVerify.model_validate(self.c.call(core.Req("GET", "/v1/audit/verify", retry=True)))


class _Events(_Ns):
    def subscribe(self, types: list[str] | None = None, since_id: str | None = None,
                  silence_s: float = 45.0) -> Iterator[dict]:
        """Yield onemind.event/v1 dicts forever, reconnecting with backoff and Last-Event-ID.
        A 401/403/404 raises (404: this hub has no event stream yet; poll instead)."""
        last, delay = since_id or "", 1.0
        params = {"types": ",".join(types)} if types else None
        while True:
            self.c._check()
            headers = {**self.c._headers(), "Accept": "text/event-stream"}
            if last:
                headers["Last-Event-ID"] = last
            parser = core.SseParser()
            try:
                with self.c._http.stream("GET", "/v1/events", params=params, headers=headers,
                                         timeout=httpx.Timeout(10.0, read=silence_s)) as resp:
                    if resp.status_code != 200:
                        resp.read()
                        core.parse(resp)
                    delay = 1.0
                    for text in resp.iter_text():
                        for id_, ev in parser.feed(text):
                            if id_:
                                last = id_
                            yield ev
            except httpx.HTTPError:
                pass
            except OneMindError as e:
                if 400 <= e.status < 500 and e.status != 429:
                    raise
            if parser.retry_ms:
                delay = parser.retry_ms / 1000
            self.c._sleep(delay / 2 + core.random.uniform(0, delay / 2))
            delay = min(30.0, delay * 2)
