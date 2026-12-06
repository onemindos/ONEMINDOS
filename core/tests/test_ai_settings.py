# SPDX-License-Identifier: Apache-2.0
"""Settings > AI (#33, #34): the provider key in the box secret store, Legacy on that key, and the built-in AI's rule.

Every key here is a fixture string, never a real key. Each test fails without the change: before it there was no
/v1/ai, Legacy chat needed an on-box model, and no rule could let a tainted agent start an app.
"""

from __future__ import annotations

import asyncio
import json
from collections import OrderedDict
from copy import deepcopy
from datetime import timedelta

import httpx
import pytest

from conftest import ADULT, AGENT, OWNER, make_client
from onemind_core.appsecrets.crypto import seal_values
from onemind_core.legacy.aikey import NAMESPACE
from onemind_core.legacy.model import LegacySettings, ModelError
from onemind_core.legacy.provider import Anthropic, plain_error
from onemind_core.permissions.floor import floor_items
from test_app_lifecycle import run

KEY = "fixture-key-for-tests-only-wxyz"  # not a real key: 31 printable characters
OTHER = "second-fixture-key-for-tests-9876"
AI = "/v1/ai"


def sealed(client, value=KEY, provider="anthropic"):
    public = client.get("/v1/secrets/public-key", headers=OWNER).json()
    return seal_values(public, f"{NAMESPACE}/{provider}", {"provider": {"api_key": value}})


def change(client, idem, **body):
    body = {"provider": "anthropic", "expected_version": client.get(AI, headers=OWNER).json()["version"], **body}
    return client.post(AI + "/settings", headers={**OWNER, "Idempotency-Key": idem}, json=body)


def save(client, idem="save", value=KEY, **body):
    r = change(client, idem, key="set", sealed=sealed(client, value), model="claude-opus-5-5", chat_enabled=True, **body)
    assert r.status_code == 202, r.text
    ok = client.post(f"/v1/actions/{r.json()['id']}/approve", headers=OWNER)
    assert ok.status_code == 200 and ok.json()["state"] == "succeeded", ok.text
    return r.json()


def sse(*events) -> bytes:
    return b"".join(b"event: " + e["type"].encode() + b"\ndata: " + json.dumps(e).encode() + b"\n\n" for e in events)


def text_answer(*parts) -> bytes:
    events = [{"type": "message_start", "message": {"id": "msg_fixture"}},
              {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}}]
    events += [{"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": p}} for p in parts]
    events += [{"type": "content_block_stop", "index": 0},
               {"type": "message_delta", "delta": {"stop_reason": "end_turn"}}, {"type": "message_stop"}]
    return sse(*events)


class Provider:
    """A stand-in for the provider's HTTPS API: records each request and answers from a script."""

    def __init__(self, replies):
        self.replies, self.requests = list(replies), []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    def transport(self):
        return httpx.MockTransport(self)


@pytest.fixture
def ai(settings, clock, executor):
    with make_client(settings, clock, executor) as c:
        yield c


def test_the_key_is_stored_encrypted_never_returned_and_changed_only_by_an_owner_approval(ai, settings):
    empty = ai.get(AI, headers=OWNER)
    assert empty.status_code == 200 and empty.headers["Cache-Control"] == "no-store"
    view = empty.json()
    assert view["key_set"] is False and view["chat"]["state"] == "not_set_up" and view["version"] == 0
    assert [p["id"] for p in view["providers"]] == ["anthropic"]
    for who in (ADULT, AGENT):
        assert ai.get(AI, headers=who).status_code == 403
    assert ai.get(AI).status_code == 401

    filed = change(ai, "first", key="set", sealed=sealed(ai), model="claude-opus-5-5", chat_enabled=True)
    assert filed.status_code == 202, filed.text
    assert KEY not in filed.text and filed.json()["params"]["key_last4"] == "wxyz"
    assert ai.get(AI, headers=OWNER).json()["key_set"] is False  # nothing changes before the approval
    assert ai.get(AI, headers=OWNER).json()["pending_action_id"] == filed.json()["id"]
    assert ai.post(f"/v1/actions/{filed.json()['id']}/approve", headers=AGENT).status_code == 403
    ok = ai.post(f"/v1/actions/{filed.json()['id']}/approve", headers=OWNER)
    assert ok.status_code == 200 and ok.json()["state"] == "succeeded", ok.text

    after = ai.get(AI, headers=OWNER)
    body = after.json()
    assert KEY not in after.text
    assert (body["key_set"], body["key_last4"], body["model"], body["chat_enabled"]) == (True, "wxyz", "claude-opus-5-5", True)
    assert body["chat"]["state"] == "ready" and body["version"] == 1
    rows = ai.app.state.app_secrets.repo.current(NAMESPACE)
    assert KEY.encode() not in rows[("anthropic", "api_key")].ciphertext
    assert ai.app.state.ai_settings.api_key("anthropic") == KEY
    assert KEY not in settings.audit_path.read_text()

    # stale and wrong requests are refused; the version guards a concurrent change
    stale = ai.post(AI + "/settings", headers={**OWNER, "Idempotency-Key": "stale"},
                    json={"provider": "anthropic", "expected_version": 0, "model": "claude-opus-5-5"})
    assert stale.status_code == 409
    assert change(ai, "nokey", key="clear", chat_enabled=True, model="claude-opus-5-5").status_code == 422
    assert change(ai, "bad", key="set", sealed=sealed(ai, "short")).status_code == 422
    assert change(ai, "other-provider", provider="elsewhere").status_code == 422
    wrong_box = sealed(ai, KEY, provider="other")
    assert change(ai, "wrong-context", key="set", sealed=wrong_box).json()["reason"] == "bad_sealed"
    for who in (ADULT, AGENT):
        r = ai.post(AI + "/settings", headers={**who, "Idempotency-Key": "x"},
                    json={"provider": "anthropic", "expected_version": 1})
        assert r.status_code == 403

    # turning chat off keeps the key; clearing removes it; a denied change discards the staged key
    denied = change(ai, "deny-me", key="set", sealed=sealed(ai, OTHER))
    assert ai.app.state.app_secrets.repo.staged(denied.json()["id"])
    assert ai.post(f"/v1/actions/{denied.json()['id']}/deny", headers=OWNER).status_code == 200
    assert not ai.app.state.app_secrets.repo.staged(denied.json()["id"])
    assert ai.app.state.ai_settings.api_key("anthropic") == KEY
    off = change(ai, "off", key="clear", model="claude-opus-5-5", chat_enabled=False)
    assert ai.post(f"/v1/actions/{off.json()['id']}/approve", headers=OWNER).json()["state"] == "succeeded"
    gone = ai.get(AI, headers=OWNER).json()
    assert (gone["key_set"], gone["key_last4"], gone["chat"]["state"]) == (False, None, "not_set_up")
    assert ai.app.state.ai_settings.api_key("anthropic") is None


def test_testing_a_key_says_connected_or_why_not_in_plain_words(ai):
    provider = Provider([
        httpx.Response(200, json={"data": [{"id": "claude-opus-5-5", "display_name": "Claude Opus 5.5"},
                                           {"id": "claude-haiku-5-5", "display_name": "Claude Haiku 5.5"}]}),
        httpx.Response(401, json={"type": "error", "error": {"type": "authentication_error", "message": "invalid x-api-key"}}),
        httpx.ConnectError("no route"),
    ])
    ai.app.state.ai_test_transport = provider.transport()
    headers = {**OWNER, "Idempotency-Key": "t"}
    ok = ai.post(AI + "/test", headers=headers, json={"provider": "anthropic", "sealed": sealed(ai)})
    assert ok.status_code == 200, ok.text
    assert ok.json()["ok"] is True and ok.json()["message"] == "Connected: claude-opus-5-5"
    assert [m["id"] for m in ok.json()["models"]] == ["claude-opus-5-5", "claude-haiku-5-5"]
    sent = provider.requests[0]
    assert sent.url == "https://api.anthropic.com/v1/models?limit=100" and sent.headers["x-api-key"] == KEY
    assert KEY not in ok.text
    bad = ai.post(AI + "/test", headers=headers, json={"provider": "anthropic", "sealed": sealed(ai)}).json()
    assert bad == {"ok": False, "message": "The AI provider refused the key. Check the key in Settings > AI.", "models": []}
    offline = ai.post(AI + "/test", headers=headers, json={"provider": "anthropic", "sealed": sealed(ai)}).json()
    assert offline["ok"] is False and "needs the internet" in offline["message"]
    none = ai.post(AI + "/test", headers=headers, json={"provider": "anthropic"}).json()
    assert none["ok"] is False and "No key" in none["message"]  # nothing stored, nothing sent
    assert len(provider.requests) == 3
    assert ai.post(AI + "/test", headers={**ADULT, "Idempotency-Key": "t"}, json={"provider": "anthropic"}).status_code == 403


@pytest.mark.parametrize(("status", "kind", "message", "words"), [
    (401, "authentication_error", "", "refused the key"),
    (400, "invalid_request_error", "Your credit balance is too low to access the Anthropic API.", "no credit"),
    (402, "billing_error", "", "no credit"),
    (429, "rate_limit_error", "", "limiting requests"),
    (529, "overloaded_error", "", "busy"),
])
def test_provider_errors_become_plain_sentences(status, kind, message, words):
    assert words in plain_error(status, kind, message)


def test_legacy_chat_streams_from_the_stored_key_and_says_plainly_when_it_cannot(ai, settings):
    assert ai.post("/v1/legacy/turns", headers={**OWNER, "Idempotency-Key": "before"},
                   json={"prompt": "Hello"}).status_code == 503  # no key, no on-box model
    save(ai)
    provider = Provider([
        httpx.Response(200, content=text_answer("Two ", "approvals wait."), headers={"content-type": "text/event-stream"}),
        httpx.Response(400, json={"type": "error", "error": {"type": "invalid_request_error",
                                                             "message": "Your credit balance is too low"}}),
        httpx.ConnectError("offline"),
    ])
    ai.app.state.legacy_model.transport = provider.transport()

    def turn(idem):
        r = ai.post("/v1/legacy/turns", headers={**OWNER, "Idempotency-Key": idem}, json={"prompt": "What needs me?"})
        assert r.status_code == 200, r.text
        return [json.loads(line) for line in r.iter_lines()]

    reply = turn("one")
    assert [e["type"] for e in reply] == ["sources", "text", "text", "done"]
    assert "".join(e["text"] for e in reply if e["type"] == "text") == "Two approvals wait."
    sent = json.loads(provider.requests[0].content)
    assert provider.requests[0].headers["x-api-key"] == KEY
    assert sent["model"] == "claude-opus-5-5" and sent["stream"] is True
    assert sent["system"].startswith("You are Legacy") and sent["messages"][-1]["content"][-1]["text"] == "What needs me?"
    credit = turn("two")
    assert credit[-1] == {"type": "error", "error": "legacy_unavailable",
                          "message": "The AI account has no credit left. Add credit with the provider, then try again."}
    offline = turn("three")
    assert offline[-1]["error"] == "legacy_unavailable" and "needs the internet" in offline[-1]["message"]
    assert KEY not in settings.audit_path.read_text()


def test_a_tool_call_round_trip_sends_the_providers_own_blocks_back():
    events = [{"type": "message_start", "message": {"id": "m"}},
              {"type": "content_block_start", "index": 0, "content_block": {"type": "thinking", "thinking": "", "signature": ""}},
              {"type": "content_block_delta", "index": 0, "delta": {"type": "thinking_delta", "thinking": "plan"}},
              {"type": "content_block_delta", "index": 0, "delta": {"type": "signature_delta", "signature": "sig"}},
              {"type": "content_block_stop", "index": 0},
              {"type": "content_block_start", "index": 1, "content_block": {"type": "tool_use", "id": "toolu_x", "name": "request_action", "input": {}}},
              {"type": "content_block_delta", "index": 1, "delta": {"type": "input_json_delta", "partial_json": "{\"type\": \"app.start\","}},
              {"type": "content_block_delta", "index": 1, "delta": {"type": "input_json_delta", "partial_json": " \"app_id\": \"demo\"}"}},
              {"type": "content_block_stop", "index": 1},
              {"type": "message_delta", "delta": {"stop_reason": "tool_use"}}, {"type": "message_stop"}]
    provider = Provider([httpx.Response(200, content=sse(*events))])
    memory = OrderedDict()
    model = Anthropic(KEY, "claude-opus-5-5", transport=provider.transport(), memory=memory)
    tools = [{"type": "function", "function": {"name": "request_action", "description": "d",
                                               "parameters": {"type": "object", "properties": {}}}}]

    async def collect():
        return [f async for f in model.stream([{"role": "system", "content": "s"}, {"role": "user", "content": "go"}], tools)]

    frames = asyncio.run(collect())
    call = {"function": {"name": "request_action", "arguments": {"type": "app.start", "app_id": "demo"}}}
    assert frames == [{"content": "", "tool_calls": [call]}]
    first = json.loads(provider.requests[0].content)
    assert first["tools"] == [{"name": "request_action", "description": "d", "input_schema": {"type": "object", "properties": {}}}]
    body = model.request([{"role": "user", "content": "go"}, {"role": "assistant", "content": "", "tool_calls": [deepcopy(call)]},
                          {"role": "tool", "tool_name": "request_action", "content": "{\"state\": \"succeeded\"}"}], [])
    assert body["messages"][1] == {"role": "assistant", "content": [
        {"type": "thinking", "thinking": "plan", "signature": "sig"},
        {"type": "tool_use", "id": "toolu_x", "name": "request_action", "input": {"type": "app.start", "app_id": "demo"}}]}
    assert body["messages"][2]["content"][0]["tool_use_id"] == "toolu_x"
    with pytest.raises(ModelError):
        model.request([{"role": "tool", "content": "orphan"}], [])


def test_the_floor_opens_for_an_accepted_app_start_only():
    assert floor_items(action_type="app.start", kind="agent", risk="write", exposed=True) == ("exposed",)
    assert floor_items(action_type="app.start", kind="agent", risk="write", exposed=True, accepted=True) == ()
    assert floor_items(action_type="app.start", kind="agent", risk="write", tainted=True, accepted=True) == ()
    assert floor_items(action_type="app.restart", kind="agent", risk="write", tainted=True, accepted=True) == ("tainted",)
    assert floor_items(action_type="app.install", kind="agent", risk="sensitive", exposed=True, accepted=True) == ("exposed",)


@pytest.mark.rules_may_fire
def test_accepting_the_injection_risk_is_fenced(ai, clock):
    later = (clock.now + timedelta(days=30)).isoformat()

    def make(types=("app.start",), who=("agent:legacy",), **kw):
        body = {"allow": {"types": list(types), "requested_by": list(who), "params": {}}, "limits": {"per_day": 5},
                "expires_at": later, "accept_injection_risk": True, **kw}
        return ai.post("/v1/approval-policies", headers=OWNER, json=body)

    assert make(types=["app.restart"]).status_code == 422  # only the acceptable types
    assert make(who=["person:someone"]).status_code == 422  # agents and plugins only
    r = make()
    assert r.status_code == 409 and r.json()["reason"] == "needs_proven_key", r.text  # D-028: a proven key (L2)
    ai.app.state.automation.policies.proven_key = lambda _via: True
    assert make(expires_at=None, forever=True, lapse_unused_days=None).status_code == 422  # never Forever
    assert make().status_code == 201


@pytest.mark.rules_may_fire
def test_the_built_in_ai_rule_lets_legacy_start_apps_and_files_everything_else(settings, clock, executor):
    sections = {**settings.sections, "legacy": LegacySettings(model="fake-model")}
    with make_client(settings, clock, executor, sections=sections) as c:
        from test_legacy_runtime import FakeModel

        model = FakeModel()
        c.app.state.legacy.model = model
        run(c, clock, "app.install", "install", app_id="whoami")
        run(c, clock, "app.stop", "stop", app_id="whoami")

        def ask(idem, type_):
            model.frames = [[{"tool_calls": [{"function": {"name": "request_action", "arguments": {
                "type": type_, "app_id": "whoami", "reason": "The owner asked."}}}]}], [{"content": "Done."}]]
            r = c.post("/v1/legacy/turns", headers={**OWNER, "Idempotency-Key": idem},
                       json={"prompt": "Start whoami", "allow_action_request": True})
            assert r.status_code == 200, r.text
            return next(json.loads(x) for x in r.iter_lines() if json.loads(x)["type"] == "approval")

        rule = c.get(AI, headers=OWNER).json()["rule"]
        assert rule["on"] is False and rule["state"] == "off" and len(rule["text"]) == 3
        # Without the rule, Legacy's request waits for a person even in Auto mode (it read outside text)
        assert ask("before", "app.start")["state"] == "awaiting_approval"
        pending = [a for a in c.get("/v1/actions?state=awaiting_approval", headers=OWNER).json()]
        for a in pending:
            c.post(f"/v1/actions/{a['id']}/deny", headers=OWNER)

        # A plain owner token is not a proven key: nothing is made
        r = c.put(AI + "/rules", headers={**OWNER, "Idempotency-Key": "r"}, json={"app_start": True})
        assert r.status_code == 409 and r.json()["reason"] == "needs_proven_key", r.text
        assert c.get(AI, headers=OWNER).json()["rule"]["on"] is False
        c.app.state.automation.policies.proven_key = lambda _via: True  # as an L2 step-up answer would
        on = c.put(AI + "/rules", headers={**OWNER, "Idempotency-Key": "r"}, json={"app_start": True})
        assert on.status_code == 200 and on.json()["on"] is True and on.json()["mode"] == "auto", on.text
        rules = c.get("/v1/approval-policies", headers=OWNER).json()
        mine = [p for p in rules if p["id"] == on.json()["policy_id"]]
        assert mine and mine[0]["accept_injection_risk"] is True and mine[0]["allow"]["types"] == ["app.start"]

        started = ask("after", "app.start")
        assert started["state"] in ("succeeded", "accepted", "dispatched"), started
        assert ("app.start", "whoami") in executor.calls
        # Everything else Legacy files still waits for a person
        assert ask("restart", "app.restart")["state"] == "awaiting_approval"
        assert ask("remove", "app.remove")["state"] == "awaiting_approval"
        for who in (ADULT, AGENT):
            assert c.put(AI + "/rules", headers={**who, "Idempotency-Key": "r"}, json={"app_start": False}).status_code == 403

        off = c.put(AI + "/rules", headers={**OWNER, "Idempotency-Key": "r"}, json={"app_start": False})  # tightening: no step-up
        assert off.status_code == 200 and off.json()["on"] is False and off.json()["mode"] == "ask"
        run(c, clock, "app.stop", "stop2", app_id="whoami")
        assert ask("off", "app.start")["state"] == "awaiting_approval"
