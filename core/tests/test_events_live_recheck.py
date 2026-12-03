# SPDX-License-Identifier: Apache-2.0
"""G-01 and G-07 (rv4 review): GET /v1/events re-checks its caller while it is open, and a stream slot
is given back on every exit path.

A signed-out session, a disabled person, a revoked token and the agent kill switch each end an open
stream with `stream.reset` {reason: credential_revoked}. The starlette TestClient returns a streamed
response only once the app has finished it, so a request that returns at all proves the stream ended.
"""

from __future__ import annotations

import asyncio
import json
import threading
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from starlette.requests import ClientDisconnect

from conftest import AGENT, OWNER
from onemind_core.app import create_app
from onemind_core.audit import AuditLog
from onemind_core.auth import Principal
from onemind_core.eventstream import EventStream
from onemind_core.routers.events import SlotStreamingResponse
from test_identity import LOCAL_PEER, csrf, enrol, id_settings, new_session_client, setup_owner

OWNER_P = Principal("owner", "person", "owner")
WAIT_S = 20  # generous: an ended stream returns in well under a second


def now() -> datetime:
    return datetime.now(UTC)


async def never() -> bool:
    return False


def records(body: str) -> list[dict]:
    return [json.loads(line[6:]) for line in body.splitlines() if line.startswith("data: ")]


class Streaming:
    """GET /v1/events on a thread; .body is set when the gateway ends the stream."""

    def __init__(self, c: TestClient, url: str, headers: dict | None = None):
        self.body: str | None = None
        self.status: int | None = None

        def run() -> None:
            r = c.get(url, headers=headers or {})
            self.status, self.body = r.status_code, r.text

        self.thread = threading.Thread(target=run, daemon=True)
        self.thread.start()

    def ended(self) -> list[dict]:
        self.thread.join(WAIT_S)
        assert not self.thread.is_alive(), "the stream outlived the credential"
        assert self.status == 200
        return records(self.body or "")


def wait_open(c: TestClient, count: int = 1) -> None:
    """Until the stream has attached to the audit pump (no sleep-based guess)."""
    pump = c.app.state.event_facts.pump
    for _ in range(400):
        if len(pump.subscribers()) >= count:
            return
        threading.Event().wait(0.01)
    raise AssertionError("the stream never opened")


def assert_revoked(evs: list[dict]) -> None:
    assert evs and evs[-1]["type"] == "stream.reset" and evs[-1]["data"] == {"reason": "credential_revoked"}, evs


# ---------------------------------------------------------------- over the route
@pytest.fixture
def idc(settings, clock, executor):
    with TestClient(create_app(id_settings(settings), clock=clock, executor=executor), client=LOCAL_PEER) as c:
        yield c


def test_the_agent_kill_switch_ends_an_open_agent_stream_at_once(client):
    agent = Streaming(client, "/v1/events?types=action.*", AGENT)
    wait_open(client)
    r = client.put("/v1/agents/kill-switch", json={"on": True, "reason": "test"}, headers=OWNER)
    assert r.status_code == 200, r.text
    assert_revoked(agent.ended())
    assert client.get("/v1/events", headers=AGENT).status_code == 403  # and it cannot open a new one


def test_signing_out_ends_that_sessions_stream(idc):
    setup_owner(idc)
    stream = Streaming(idc, "/v1/events?types=audit.*")
    wait_open(idc)
    assert idc.post("/v1/auth/logout", headers=csrf(idc)).status_code == 204
    assert_revoked(stream.ended())


def test_disabling_a_person_ends_their_stream(idc):
    setup_owner(idc)
    adult = enrol(idc, "adult", "ana")
    uid = adult.get("/v1/me").json()["principal"]["id"]
    stream = Streaming(adult, "/v1/events?types=node.status")
    wait_open(idc)
    assert idc.post(f"/v1/users/{uid}/disable", headers=csrf(idc)).json()["disabled"] is True
    assert_revoked(stream.ended())


def test_revoking_a_token_ends_its_stream(idc):
    setup_owner(idc)
    r = idc.post("/v1/tokens", json={"name": "watcher"}, headers=csrf(idc))
    assert r.status_code == 201, r.text
    secret, tid = r.json()["one_time"]["token"], r.json()["id"]
    stream = Streaming(new_session_client(idc), "/v1/events?types=node.status", {"Authorization": f"Bearer {secret}"})
    wait_open(idc)
    assert idc.delete(f"/v1/tokens/{tid}", headers=csrf(idc)).status_code == 204
    assert_revoked(stream.ended())


# ---------------------------------------------------------------- the stream itself
def make(tmp_path):
    log = AuditLog(tmp_path / "audit.jsonl", now)
    log.append("gateway.started")
    es = EventStream(log.path, lambda: [], lambda _id: set(), now)
    log.listeners.append(es.pump.kick)
    return log, es


def test_the_timer_recheck_ends_a_quiet_stream(tmp_path):
    """No fact needed: a token-file edit or an expired session is found on the next timer check."""
    _, es = make(tmp_path)
    valid = {"now": True}

    async def scenario():
        gen = es.stream(OWNER_P, "audit.*", None, never, keepalive_s=60, poll_s=0.05,
                        still_valid=lambda: valid["now"], recheck_s=0.1)
        await gen.__anext__()                                   # retry: the stream is open
        valid["now"] = False
        return [json.loads(c.decode().split("data: ", 1)[1]) async for c in gen if b"data: " in c]

    evs = asyncio.run(asyncio.wait_for(scenario(), WAIT_S))
    assert_revoked(evs)
    assert es.pump.subscribers() == []


def test_a_revoking_fact_is_checked_before_anything_after_it_is_sent(tmp_path):
    log, es = make(tmp_path)
    valid = {"now": True}
    calls = []

    def still_valid() -> bool:
        calls.append(1)
        return valid["now"]

    async def scenario():
        gen = es.stream(OWNER_P, "audit.*", None, never, keepalive_s=60, still_valid=still_valid, recheck_s=60)
        await gen.__anext__()
        log.append("test.tick")
        first = json.loads((await gen.__anext__()).decode().split("data: ", 1)[1])
        assert first["data"]["event"] == "test.tick" and calls == []   # the 60 s timer has not fired
        log.append("user.updated")                                     # checked at once; still valid
        second = json.loads((await gen.__anext__()).decode().split("data: ", 1)[1])
        assert second["data"]["event"] == "user.updated" and calls == [1]
        valid["now"] = False
        log.append("auth.session.revoked")
        log.append("test.after")
        rest = [json.loads(c.decode().split("data: ", 1)[1]) async for c in gen if b"data: " in c]
        return rest

    rest = asyncio.run(asyncio.wait_for(scenario(), WAIT_S))
    assert len(calls) == 2
    assert [e["type"] for e in rest] == ["stream.reset"]       # neither the revoking line nor the next
    assert_revoked(rest)


def test_a_check_that_raises_ends_the_stream(tmp_path):
    _, es = make(tmp_path)

    def broken() -> bool:
        raise RuntimeError("identity store unavailable")

    async def scenario():
        gen = es.stream(OWNER_P, "audit.*", None, never, keepalive_s=60, poll_s=0.05,
                        still_valid=broken, recheck_s=0.05)
        return [c async for c in gen]

    chunks = asyncio.run(asyncio.wait_for(scenario(), WAIT_S))
    assert b"credential_revoked" in chunks[-1]


# ---------------------------------------------------------------- G-07: the slot comes back
def test_the_slot_is_given_back_when_the_client_is_gone_before_the_first_read():
    started, released = [], []

    async def body():
        started.append(1)
        yield b"retry: 3000\n\n"

    async def scenario():
        resp = SlotStreamingResponse(body(), release=lambda: released.append(1), media_type="text/event-stream")

        async def receive():
            return {"type": "http.disconnect"}

        async def send(message):
            raise OSError("client gone")                       # before the body is ever iterated

        scope = {"type": "http", "asgi": {"spec_version": "2.4"}, "method": "GET", "path": "/v1/events"}
        with pytest.raises((OSError, ClientDisconnect)):  # starlette reports the OSError as a disconnect
            await resp(scope, receive, send)
        resp.release()                                          # a second release is a no-op

    asyncio.run(scenario())
    assert started == [] and released == [1]


def test_the_slot_is_given_back_once_after_a_normal_end():
    released = []

    async def body():
        yield b"retry: 3000\n\n"

    async def scenario():
        resp = SlotStreamingResponse(body(), release=lambda: released.append(1), media_type="text/event-stream")
        sent = []

        async def receive():
            await asyncio.sleep(10)
            return {"type": "http.disconnect"}

        async def send(message):
            sent.append(message)

        await resp({"type": "http", "asgi": {"spec_version": "2.4"}, "method": "GET", "path": "/"}, receive, send)
        return sent

    sent = asyncio.run(scenario())
    assert sent[-1] == {"type": "http.response.body", "body": b"", "more_body": False}
    assert released == [1]
