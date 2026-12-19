# SPDX-License-Identifier: Apache-2.0
"""onemind-sdk unit tests against httpx.MockTransport (no gateway needed)."""

from __future__ import annotations

import asyncio
import json
import ssl
from datetime import UTC, datetime, timedelta
from email.utils import format_datetime

import httpx
import pytest

from onemind_sdk import (
    AmbiguousResult, Client, Expired, NetworkError, NotFound, OneMindError, UnexpectedResponse,
)
from onemind_sdk import _core as core
from onemind_sdk import aio
from onemind_sdk._core import SseParser

TOKEN = "test-token-0123456789abcdef"


def make(handler, **kw):
    return Client("http://localhost:8080/", TOKEN, transport=httpx.MockTransport(handler), sleep=lambda s: None, **kw)


def action(state, decided_by=None):
    return {"id": "a1", "type": "app.install", "params": {"app_id": "x"}, "state": state, "idempotency_key": "k",
            "requested_by": {"id": "hermes", "kind": "agent", "role": "agent"}, "created_at": "t", "updated_at": "t",
            "expires_at": "t", "decided_by": {"id": decided_by, "kind": "person", "role": "owner"} if decided_by else None,
            "decided_at": None, "result": None, "version": 2}


def test_get_retries_and_typed_errors():
    n = {"nodes": 0}

    def h(req: httpx.Request):
        assert req.headers["authorization"] == f"Bearer {TOKEN}"
        assert req.headers["OneMind-Errors"] == "2"
        p = req.url.path
        if p == "/v1/nodes":
            n["nodes"] += 1
            if n["nodes"] < 3:
                return httpx.Response(503)
            return httpx.Response(200, json=[{"node_id": "a", "status": "online", "last_seen": "t", "future": 1}])
        if p == "/v1/nodes/x":
            return httpx.Response(404, json={"error": "not_found", "message": "no such node"})
        if p == "/v1/instance":
            return httpx.Response(200, text="<html>")
        return httpx.Response(418, json={"error": "brand_new", "message": "newer"})

    om = make(h)
    nodes = om.nodes.list()
    assert n["nodes"] == 3 and nodes[0].node_id == "a" and nodes[0].model_extra == {"future": 1}
    with pytest.raises(NotFound) as e:
        om.nodes.get("x")
    assert str(e.value) == "HTTP 404 not_found: no such node"
    with pytest.raises(UnexpectedResponse):
        om.instance.get()
    with pytest.raises(OneMindError) as e:
        om.apps.list()
    assert e.value.code == "brand_new"


def test_token_never_in_repr_or_errors():
    def h(req):
        raise httpx.ConnectError(f"refused {TOKEN}")

    om = make(h, retries=1)
    assert TOKEN not in repr(om) and repr(om) == "OneMind(hub=http://localhost:8080, principal=?)"
    with pytest.raises(NetworkError) as e:
        om.healthz()
    assert TOKEN not in str(e.value)


def test_plain_http_warns_once():
    om = Client("hub.example:8080", transport=httpx.MockTransport(lambda r: httpx.Response(200, json={"ok": True})))
    with pytest.warns(UserWarning, match="plain http"):
        om.healthz()
    om.healthz()  # no second warning (pytest would not fail on it, but the flag is set)
    assert om._warned


def test_request_reuses_key_and_uses_hub_clock():
    keys = []
    ahead = format_datetime(datetime.now(UTC) + timedelta(hours=1), usegmt=True)

    def h(req):
        if req.url.path == "/v1/instance":
            return httpx.Response(200, json={"name": "x", "version": "0", "hub_node_id": None}, headers={"date": ahead})
        b = json.loads(req.content)
        keys.append(b["idempotency_key"])
        if len(keys) == 1:
            return httpx.Response(502)
        exp = datetime.fromisoformat(b["expires_at"].replace("Z", "+00:00"))
        assert exp - datetime.now(UTC) > timedelta(hours=24, minutes=50)
        return httpx.Response(201, json=action("awaiting_approval"))

    a = make(h).actions.request("app.install", "ntfy")
    assert a.state == "awaiting_approval" and len(keys) == 2 and keys[0] == keys[1]


def test_request_reuses_expires_at_for_one_key_across_seconds():
    # The hub's clock (Date header) moves 5 s per answer, so a recomputed expires_at would differ.
    tick = {"n": 0}
    bodies = []

    def h(req):
        tick["n"] += 1
        date = format_datetime(datetime.now(UTC) + timedelta(seconds=5 * tick["n"]), usegmt=True)
        if req.url.path == "/v1/instance":
            return httpx.Response(200, json={"name": "x", "version": "0", "hub_node_id": None}, headers={"date": date})
        bodies.append(json.loads(req.content))
        return httpx.Response(201, json=action("awaiting_approval"), headers={"date": date})

    for client in (make(h),):
        client.actions.request("app.install", "ntfy", idempotency_key="k1")
        client.actions.request("app.install", "ntfy", idempotency_key="k1")
        client.actions.request("app.install", "ntfy", idempotency_key="k2")
        client.actions.request("app.install", "ntfy")
        client.actions.request("app.install", "ntfy")
    assert bodies[0]["expires_at"] == bodies[1]["expires_at"]
    assert bodies[2]["expires_at"] != bodies[0]["expires_at"]  # another key gets its own
    assert bodies[3]["idempotency_key"] != bodies[4]["idempotency_key"]  # no key: fresh uuid each call


def test_expiry_memo_is_bounded_and_drops_expired():
    memo = core.ExpiryMemo()
    now = datetime(2030, 1, 1, tzinfo=UTC)
    for i in range(core.ExpiryMemo.MAX + 10):
        memo.get(f"k{i}", now, timedelta(hours=1))
    assert len(memo._by_key) == core.ExpiryMemo.MAX
    later = now + timedelta(hours=2)
    first = memo.get("fresh", later, timedelta(hours=1))
    assert list(memo._by_key) == ["fresh"] and first == "2030-01-01T03:00:00Z"


@pytest.mark.parametrize("principal,decided,ok", [("owner", "owner", True), ("owner", "other", False), (None, "owner", False)])
def test_approve_read_back(principal, decided, ok):
    posts = []

    def h(req):
        if req.method == "POST":
            posts.append(1)
            return httpx.Response(502)
        return httpx.Response(200, json=action("succeeded", decided))

    om = make(h, principal=principal)
    if ok:
        assert om.actions.approve("a1").state == "succeeded"
    else:
        with pytest.raises(AmbiguousResult) as e:
            om.actions.approve("a1")
        assert e.value.action.state == "succeeded"
    assert len(posts) == 1
    with pytest.raises(Expired):
        make(lambda r: httpx.Response(409, json={"error": "expired", "message": "late"})).actions.deny("a1")


def test_wait_and_audit_paging():
    states = iter(["awaiting_approval", "accepted", "succeeded"])

    def h(req):
        if req.url.path.startswith("/v1/audit"):
            assert req.url.params["event"] == "action.*"
            rec = {"seq": 1, "ts": "t", "event": "x", "principal": None, "action_id": None, "data": {},
                   "prev_hash": "0" * 64, "hash": "1" * 64}
            return httpx.Response(200, json=[rec], headers={"link": '</v1/audit/events?after_seq=1>; rel="next"'})
        return httpx.Response(200, json=action(next(states), "owner"))

    om = make(h)
    seen = []
    assert om.actions.wait("a1", on_change=lambda a: seen.append(a.state)).state == "succeeded"
    assert seen == ["awaiting_approval", "accepted", "succeeded"]
    recs, more = om.audit.list(event="action.*", limit=1)
    assert recs[0].seq == 1 and more


def test_sse_parser():
    p = SseParser()
    out = list(p.feed("retry: 3000\n\n: keepalive\n\nid: 7\nevent: action.requested\ndata: {\"id\":\"7\""))
    assert out == [] and p.retry_ms == 3000
    out = list(p.feed(",\"type\":\"action.requested\"}\r\n\r\n"))
    assert out == [("7", {"id": "7", "type": "action.requested"})]


def test_subscribe_resumes_with_last_event_id():
    seen_last = []

    def h(req):
        assert req.headers["OneMind-Errors"] == "2"
        seen_last.append(req.headers.get("last-event-id"))
        if len(seen_last) == 1:
            body = "id: 7\nevent: action.requested\ndata: {\"id\":\"7\",\"type\":\"action.requested\"}\n\n"
        else:
            body = "id: 8\nevent: action.state_changed\ndata: {\"id\":\"8\",\"type\":\"action.state_changed\"}\n\n"
        return httpx.Response(200, text=body, headers={"content-type": "text/event-stream"})

    it = make(h).events.subscribe(types=["action.*"])
    assert [next(it)["id"], next(it)["id"]] == ["7", "8"]
    assert seen_last == [None, "7"]
    with pytest.raises(NotFound):
        next(make(lambda r: httpx.Response(404, json={"error": "not_found", "message": "x"})).events.subscribe())


def test_async_client_same_surface():
    async def scenario():
        async def h(req):
            assert req.headers["OneMind-Errors"] == "2"
            if req.method == "POST":
                return httpx.Response(502)
            return httpx.Response(200, json=action("succeeded", "owner"))

        async def nosleep(s):
            return None

        async with aio.Client("http://localhost", TOKEN, transport=httpx.MockTransport(h), sleep=nosleep,
                              principal="owner") as om:
            a = await om.actions.approve("a1")
            got = await om.actions.get("a1")
            return a.state, got.decided_by.id

    assert asyncio.run(scenario()) == ("succeeded", "owner")


def test_from_env():
    om = Client.from_env({"ONEMIND_GATEWAY_URL": "http://gw:8080", "ONEMIND_AGENT_TOKEN": "t"})
    assert om.base_url == "http://gw:8080"
    with pytest.raises(ValueError):
        Client.from_env({})


# Public test-only self-signed certificate (no key exists in the repo). Test data, not a real CA.
TEST_CA_PEM = """-----BEGIN CERTIFICATE-----
MIIBsDCCAVegAwIBAgIUW1p8/IuLSmMLunNfoZGeOfaMyRwwCgYIKoZIzj0EAwIw
LTErMCkGA1UEAwwib25lbWluZC1zZGstdGVzdC1jYS10ZXN0LWRhdGEtb25seTAg
Fw0yNjExMTQwOTU2NDlaGA8yMTI2MTAyMTA5NTY0OVowLTErMCkGA1UEAwwib25l
bWluZC1zZGstdGVzdC1jYS10ZXN0LWRhdGEtb25seTBZMBMGByqGSM49AgEGCCqG
SM49AwEHA0IABBR7Nw23HEAKiNnsJVRg/D0WNULQP7aPP0R3RdZSk5lxZF+dbEeQ
iOtsaq4vu36tf2A8y00PhEB5euvihoDhJmOjUzBRMB0GA1UdDgQWBBQhp6YlW0MA
RVxRCjPKDul4tEDz3TAfBgNVHSMEGDAWgBQhp6YlW0MARVxRCjPKDul4tEDz3TAP
BgNVHRMBAf8EBTADAQH/MAoGCCqGSM49BAMCA0cAMEQCIAEWH4iA/rH/Gqcn+rPc
5wp6GL4e3l6YcmbPI9FI3WwdAiACBs6xrrO3hPetAw4NgjmGdeiQbwUXLp/acA1c
4rfO6Q==
-----END CERTIFICATE-----
"""


def test_from_env_trusts_the_gateway_ca_only():
    env = {"ONEMIND_GATEWAY_URL": "https://192.0.2.10:8443", "ONEMIND_AGENT_TOKEN": "t",
           "ONEMIND_GATEWAY_CA": TEST_CA_PEM}
    ctx = core.ca_context(env)
    assert ctx.verify_mode == ssl.CERT_REQUIRED and ctx.check_hostname
    assert [dict(x[0] for x in c["subject"])["commonName"] for c in ctx.get_ca_certs()] == [
        "onemind-sdk-test-ca-test-data-only"]  # that CA and no system roots
    om = Client.from_env(env)
    assert om.base_url == "https://192.0.2.10:8443"
    om.close()
    assert core.ca_context({"ONEMIND_GATEWAY_URL": "https://x"}) is None  # unset: system roots as before
    assert core.ca_context({"ONEMIND_GATEWAY_CA": "  "}) is None


def test_from_env_rejects_a_malformed_gateway_ca():
    with pytest.raises(ValueError, match="ONEMIND_GATEWAY_CA"):
        Client.from_env({"ONEMIND_GATEWAY_URL": "https://gw:8443", "ONEMIND_GATEWAY_CA": "garbage"})


def test_from_env_ca_reaches_the_async_client():
    env = {"ONEMIND_GATEWAY_URL": "https://192.0.2.10:8443", "ONEMIND_GATEWAY_CA": TEST_CA_PEM}

    async def scenario():
        om = aio.Client.from_env(env)
        await om._http.aclose()

    asyncio.run(scenario())


def _paged(req: httpx.Request):
    q = dict(req.url.params)
    rows = {"": ["a1", "a2"], "c1": ["a3", "a4"], "c2": ["a5"]}[q.get("cursor", "")]
    link = {"": "c1", "c1": "c2"}.get(q.get("cursor", ""))
    h = {"Link": f'</v1/actions?limit=2&state={q["state"]}&cursor={link}>; rel="next"'} if link else {}
    assert q.get("state") == "awaiting_approval"
    return httpx.Response(200, json=[{**action("awaiting_approval"), "id": i} for i in rows], headers=h)


def test_actions_list_all_follows_link_cursors_and_passes_the_state():
    om = make(_paged)
    assert [a.id for a in om.actions.list(state="awaiting_approval")] == ["a1", "a2"]  # one page only
    page, nxt = om.actions.list_page(state="awaiting_approval", limit=2)
    assert len(page) == 2 and nxt == "c1"
    assert [a.id for a in om.actions.list_all(state="awaiting_approval", limit=2)] == ["a1", "a2", "a3", "a4", "a5"]
    assert [a.id for a in om.actions.list_all(state="awaiting_approval", limit=2, max=3)] == ["a1", "a2", "a3"]


def test_actions_list_all_async():
    async def go():
        async with aio.Client("http://localhost", TOKEN, transport=httpx.MockTransport(_paged)) as om:
            return [a.id for a in await om.actions.list_all(state="awaiting_approval", limit=2)]

    assert asyncio.run(go()) == ["a1", "a2", "a3", "a4", "a5"]
