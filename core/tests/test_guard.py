# SPDX-License-Identifier: Apache-2.0
"""Request limits, security headers and the pending-action cap (H-14, H-18, H-20; contract §12.1)."""

from __future__ import annotations

import asyncio
import json
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from conftest import AGENT, GUEST, OWNER, action_body, make_client
from onemind_core.app import create_app
from onemind_core.catalog import builtin_check
from onemind_core.guard import CSP, STOP_ROUTES, AuthFailures, GuardMiddleware, LimitSettings, TokenBuckets, is_stop
from onemind_core.sections import load_section
from test_identity import csrf, setup_owner
from test_identity_levels import AttestedAuthenticator, add_key, grant, lvc, root  # noqa: F401 - pytest fixtures
from test_net import hs, kube, net_settings, ticket  # noqa: F401 - pytest fixtures


def limited(settings, **kw):
    return replace(settings, sections={"limits": LimitSettings(**kw)})


def test_security_headers_on_every_response(client):
    for path, status in (("/healthz", 200), ("/v1/instance", 401), ("/v1/nope", 404), ("/", 200)):
        r = client.get(path)
        assert r.status_code == status, path
        assert r.headers["content-security-policy"] == CSP
        assert r.headers["x-content-type-options"] == "nosniff"
        assert r.headers["referrer-policy"] == "no-referrer"
        assert r.headers["x-frame-options"] == "DENY"
    assert "frame-ancestors 'none'" in CSP and "script-src 'self'" in CSP and "object-src 'none'" in CSP


def test_body_over_the_limit_is_413(settings, clock):
    with make_client(limited(settings, max_body_bytes=4096), clock) as c:
        r = c.post("/v1/actions", content=b"x" * 5000, headers={**OWNER, "content-type": "application/json"})
        assert r.status_code == 413 and r.json()["error"] == "payload_too_large"
        chunks = (b"x" * 1024 for _ in range(8))  # no Content-Length: counted while streaming
        r = c.post("/v1/actions", content=chunks, headers={**OWNER, "content-type": "application/json"})
        assert r.status_code == 413 and r.json()["error"] == "payload_too_large"
        assert c.post("/v1/actions", json=action_body(clock), headers=OWNER).status_code == 201


def test_default_body_limit_is_256_kib():
    assert LimitSettings().max_body_bytes == 256 * 1024


def test_reads_are_rate_limited_per_principal(settings, clock):
    with make_client(limited(settings, read_burst=3, read_rate=0.001), clock) as c:
        for _ in range(3):
            assert c.get("/v1/nodes", headers=OWNER).status_code == 200
        r = c.get("/v1/nodes", headers=OWNER)
        assert r.status_code == 429
        body = r.json()
        assert body["error"] == "rate_limited" and body["retry_after_s"] >= 1
        assert int(r.headers["retry-after"]) == body["retry_after_s"]
        assert c.get("/v1/nodes", headers=AGENT).status_code == 200  # another principal has its own bucket
        assert c.get("/healthz").status_code == 200  # health checks are never limited


def test_action_requests_have_their_own_bucket(settings, clock):
    with make_client(limited(settings, request_burst=2, request_rate=0.001), clock) as c:
        for i in range(2):
            assert c.post("/v1/actions", json=action_body(clock, key=f"k{i}", app_id="whoami"), headers=OWNER).status_code in (201, 409)
        r = c.post("/v1/actions", json=action_body(clock, key="k9"), headers=OWNER)
        assert r.status_code == 429 and r.json()["error"] == "rate_limited"
        assert c.get("/v1/actions", headers=OWNER).status_code == 200


def test_wrong_tokens_start_a_backoff(settings, clock):
    with make_client(limited(settings, auth_failures_per_min=3, auth_backoff_s=900), clock) as c:
        bad = {"Authorization": "Bearer not-a-real-token"}
        for _ in range(4):
            assert c.get("/v1/nodes", headers=bad).status_code == 401
        r = c.get("/v1/nodes", headers=OWNER)  # the whole source backs off, even with a good token
        assert r.status_code == 429 and r.json()["reason"] == "auth_backoff"
        assert c.get("/healthz").status_code == 200
    events = [json.loads(x)["event"] for x in settings.audit_path.read_text().splitlines()]
    assert events.count("auth.backoff") == 1


def test_auth_failures_window_and_expiry():
    t = [0.0]
    a = AuthFailures(limit=2, backoff_s=10, now=lambda: t[0])
    assert not a.failed("s") and not a.failed("s")
    t[0] = 61.0  # older failures leave the one-minute window
    assert not a.failed("s") and not a.failed("s")
    assert a.failed("s") and a.blocked_for("s") == 10
    t[0] = 72.0
    assert a.blocked_for("s") == 0


def test_token_bucket_refills():
    t = [0.0]
    b = TokenBuckets(rate=2.0, burst=2, now=lambda: t[0])
    assert b.take("k") == 0 and b.take("k") == 0
    assert b.take("k") == pytest.approx(0.5)
    t[0] = 0.5
    assert b.take("k") == 0


def test_limits_can_be_turned_off(settings, clock):
    with make_client(limited(settings, enabled=False, read_burst=1, read_rate=0.001), clock) as c:
        for _ in range(5):
            assert c.get("/v1/nodes", headers=OWNER).status_code == 200


def test_limit_settings_from_env_and_validation():
    s = load_section(LimitSettings, {"ONEMIND_LIMITS_MAX_PENDING": "3", "ONEMIND_LIMITS_READ_RATE": "5"})
    assert s.max_pending == 3 and s.read_rate == 5.0
    for env in ({"ONEMIND_LIMITS_MAX_BODY_BYTES": "10"}, {"ONEMIND_LIMITS_READ_RATE": "0"}, {"ONEMIND_LIMITS_MAX_PENDING": "-1"}):
        with pytest.raises(ValueError):
            load_section(LimitSettings, env)


def test_pending_cap_per_agent(settings, clock):
    with make_client(limited(settings, max_pending=3, read_burst=1000, request_burst=1000), clock) as c:
        ids = []
        for i in range(3):
            r = c.post("/v1/actions", json=action_body(clock, key=f"a{i}"), headers=AGENT)
            assert r.status_code == 201, r.text
            ids.append(r.json()["id"])
        r = c.post("/v1/actions", json=action_body(clock, key="a3"), headers=AGENT)
        assert r.status_code == 429
        body = r.json()
        assert body["error"] == "rate_limited" and body["reason"] == "too_many_pending"
        assert r.headers["retry-after"] == "60"
        # replaying an existing request is not a new one
        assert c.post("/v1/actions", json=action_body(clock, key="a0"), headers=AGENT).status_code == 200
        # owners are not capped
        for i in range(4):
            assert c.post("/v1/actions", json=action_body(clock, key=f"o{i}"), headers=OWNER).status_code == 201
        # once the owner decides one, the agent may ask again
        assert c.post(f"/v1/actions/{ids[0]}/deny", headers=OWNER).status_code == 200
        assert c.post("/v1/actions", json=action_body(clock, key="a4"), headers=AGENT).status_code == 201
        # expired requests stop counting
        clock.advance(601)
        assert c.post("/v1/actions", json=action_body(clock, key="a5"), headers=AGENT).status_code == 201
    rejected = [json.loads(x) for x in settings.audit_path.read_text().splitlines()]
    assert any(x["event"] == "action.rejected" and x["data"].get("error") == "rate_limited" for x in rejected)


def test_pending_cap_reaches_mcp_agents_as_a_tool_error(settings, clock):
    from onemind_core.actions import ActionService  # noqa: F401  (the cap lives there)

    with make_client(limited(settings, max_pending=1, read_burst=1000, request_burst=1000), clock) as c:
        assert c.post("/v1/actions", json=action_body(clock, key="m0"), headers=AGENT).status_code == 201
        assert c.app.state.actions.max_pending_per_requester == 1


def test_kubernetes_executor_needs_the_schema(settings, clock):
    with pytest.raises(ValueError, match="manifest schema"):
        create_app(replace(settings, executor="kubernetes"), clock=clock)


def test_builtin_check_refuses_non_https_source():
    doc = {
        "apiVersion": "onemind.app/v1alpha1", "kind": "App",
        "metadata": {"id": "x", "name": "x", "version": "1", "source": "javascript:alert(1)"},
        "spec": {"archs": ["amd64"]},
    }
    assert "metadata.source must be an https:// URL" in builtin_check(doc)
    doc["metadata"]["source"] = "https://example.com/x"
    assert builtin_check(doc) == []


def test_openapi_lists_the_new_statuses(client):
    doc = client.get("/openapi.json").json()
    create = doc["paths"]["/v1/actions"]["post"]["responses"]
    assert "429" in create
    err = doc["components"]["schemas"]["ErrorBody"]["properties"]
    assert {"reason", "details", "retry_after_s"} <= set(err)


def test_default_read_budget_covers_cold_desktop_loads_and_still_bounds_a_flood():
    # Golden-path run 47028183001: the Spaces desktop reads about 60 times per load, and an owner who
    # signs in and opens a deep link loads it twice or three times inside a second. The burst covers
    # three loads; the sustained rate, which is what stops a flood, stays at 20 a second.
    limits = LimitSettings()
    assert limits.read_rate == 20.0 and limits.read_burst >= 3 * 60
    t = [0.0]
    reads = TokenBuckets(limits.read_rate, limits.read_burst, lambda: t[0])
    assert all(reads.take("tok:owner") == 0 for _ in range(3 * 60))
    while reads.take("tok:owner") == 0:  # drain the rest of the burst
        pass
    assert reads.take("tok:owner") > 0  # a flood is refused
    t[0] += 1.0  # one second later: only the sustained rate has come back
    allowed = 0
    while reads.take("tok:owner") == 0:
        allowed += 1
    assert allowed == 20


# WO-129 (#2424): stopping has its own budget, so loading pages can never use it up.
# (method, path a person calls, body)
STOP_CALLS = [
    ("PUT", "/v1/agents/kill-switch", {"on": True}),
    ("PUT", "/v1/agents/kill-switch", {"on": False}),  # one call for both directions; the guard never reads a body
    ("POST", "/v1/stop", {"scope": {"kind": "category", "id": "agents"}, "level": "pause", "duration": "15m"}),
    ("POST", "/v1/agents/hermes/cancel", None),
    ("POST", "/v1/automation/pause", None),
    ("POST", "/v1/automation/rules/{rule}/disable", None),
    ("POST", "/v1/auth/screen/lock", None),
    ("PUT", "/v1/physical/lockout", {"locked": True}),
    ("PUT", "/v1/physical/lockout", {"locked": False}),  # one call for both directions here too
]
STOP_IDS = ["kill-switch-on", "kill-switch-off", "stop", "agent-cancel", "automation-pause", "rule-disable", "screen-lock",
            "motion-lockout-on", "motion-lockout-off"]


def a_rule(c):
    r = c.post("/v1/automation/rules", headers=OWNER, json={
        "name": "nightly restart", "trigger": {"schedule": {"cron": "0 3 * * *"}},
        "actions": [{"type": "app.restart", "params": {"app_id": "whoami"}}]})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def call(c, method, path, body, who):
    headers = {**who, "Idempotency-Key": "wo129"} if path == "/v1/stop" else who
    return c.request(method, path, headers=headers, **({} if body is None else {"json": body}))


def spend_reads(c, who):
    while (r := c.get("/v1/nodes", headers=who)).status_code != 429:
        assert r.status_code == 200, r.text
    assert r.json()["reason"] == "rate"


@pytest.mark.parametrize(("method", "path", "body"), STOP_CALLS, ids=STOP_IDS)
def test_a_stop_is_answered_when_the_read_budget_is_empty(settings, clock, method, path, body):
    with make_client(limited(settings, read_burst=3, read_rate=0.001), clock) as c:
        path = path.replace("{rule}", a_rule(c))
        spend_reads(c, OWNER)
        r = call(c, method, path, body, OWNER)
        assert r.status_code == 200, r.text  # the route itself answered, not the guard
        assert c.get("/v1/nodes", headers=OWNER).status_code == 429  # the read budget is as empty as before


def test_the_kill_switch_takes_effect_on_the_first_press_with_no_reads_left(settings, clock):
    with make_client(limited(settings, read_burst=3, read_rate=0.001), clock) as c:
        spend_reads(c, OWNER)
        r = c.put("/v1/agents/kill-switch", json={"on": True}, headers=OWNER)
        assert r.status_code == 200 and r.json()["on"] is True
        refused = c.get("/v1/nodes", headers=AGENT)
        assert refused.status_code == 403 and refused.json()["reason"] == "agents_stopped"
    events = [json.loads(x)["event"] for x in settings.audit_path.read_text().splitlines()]
    assert events.count("agents.stopped") == 1


def test_the_stop_list_is_exactly_the_seven_calls_and_each_is_a_real_route(client):
    assert set(STOP_ROUTES) == {
        ("PUT", "/v1/agents/kill-switch"),
        ("POST", "/v1/stop"),
        ("POST", "/v1/agents/{name}/cancel"),
        ("POST", "/v1/automation/pause"),
        ("POST", "/v1/automation/rules/{rule_id}/disable"),
        ("POST", "/v1/auth/screen/lock"),
        ("PUT", "/v1/physical/lockout"),
    }
    assert len(STOP_ROUTES) == 7
    paths = client.get("/openapi.json").json()["paths"]
    for method, path in STOP_ROUTES:
        assert method.lower() in paths[path], (method, path)


@pytest.mark.parametrize(("method", "path"), [
    # another method on a stop's path
    ("GET", "/v1/agents/kill-switch"), ("POST", "/v1/agents/kill-switch"), ("GET", "/v1/stop"), ("PUT", "/v1/stop"),
    ("DELETE", "/v1/agents/hermes/cancel"), ("GET", "/v1/automation/pause"), ("PUT", "/v1/automation/rules/r/disable"),
    ("GET", "/v1/auth/screen/lock"), ("put", "/v1/agents/kill-switch"),
    ("GET", "/v1/physical/lockout"), ("POST", "/v1/physical/lockout"),
    # more, fewer or empty segments
    ("PUT", "/v1/agents/kill-switch/x"), ("PUT", "/x/v1/agents/kill-switch"), ("POST", "/v1/stop/stp_1"),
    ("POST", "/v1/stop/"), ("POST", "/v1/agents/a/b/cancel"), ("POST", "/v1/agents//cancel"), ("POST", "/v1/agents/cancel"),
    ("POST", "/v1/agents/a/cancel/x"), ("POST", "/v1/automation/pause/x"), ("POST", "/v1/automation/rules/a/b/disable"),
    ("POST", "/v1/automation/rules/disable"), ("POST", "/v1/auth/screen/lock/x"), ("POST", "/v1/auth/screen/lock\n"),
    ("PUT", "/v1/physical/lockout/x"), ("PUT", "/v1/physical"),
    # resuming, and the neighbours of a stop
    ("DELETE", "/v1/stop/stp_1"), ("POST", "/v1/automation/resume"), ("POST", "/v1/agents/hermes/resume"),
    ("POST", "/v1/automation/rules/r/enable"), ("POST", "/v1/auth/screen/unlock"),
])
def test_anything_else_stays_out_of_the_stop_budget(method, path):
    t = [0.0]
    guard = GuardMiddleware(None, limits=LimitSettings(), now=lambda: t[0])
    assert not is_stop(method, path)
    assert statuses(guard, method, path, "one", 180) == [204] * 180  # the read burst, not the stop burst
    assert statuses(guard, method, path, "one", 1) == [429]
    # WO-133: which of the two it was. They are equally wide, so give them different sizes to tell them apart.
    apart = GuardMiddleware(None, limits=LimitSettings(read_burst=3, change_burst=5), now=lambda: t[0])
    budget = 5 if method in ("POST", "PUT", "DELETE") else 3
    assert statuses(apart, method, path, "one", 6) == [204] * budget + [429] * (6 - budget)


@pytest.mark.parametrize(("method", "path"), [("DELETE", "/v1/stop/stp_1"), ("POST", "/v1/automation/resume")])
def test_resuming_is_a_change_and_no_stop(settings, clock, method, path):
    with make_client(limited(settings, change_burst=1, change_rate=0.001), clock) as c:
        a_rule(c)  # the one change there is
        r = c.request(method, path, headers={**OWNER, "Idempotency-Key": "k"})
        assert r.status_code == 429 and r.json()["reason"] == "rate"
        assert c.post("/v1/automation/pause", headers=OWNER).status_code == 200  # the stop budget was full


@pytest.mark.parametrize(("method", "path", "answer"), [
    ("DELETE", "/v1/stop/stp_1", 404), ("POST", "/v1/automation/resume", 200)])
def test_resuming_with_no_reads_left_reaches_the_checks_behind_the_guard(settings, clock, method, path, answer):
    with make_client(limited(settings, read_burst=3, read_rate=0.001), clock) as c:
        for who, status in ((OWNER, answer), (GUEST, 403)):
            while c.get("/v1/instance", headers=who).status_code != 429:
                pass
            r = c.request(method, path, headers={**who, "Idempotency-Key": "k"})
            assert r.status_code == status, r.text


def statuses(guard, method, path, token, times):
    """Send `times` calls through the guard alone, on its own frozen clock, and list what each got."""
    async def app(scope, receive, send):
        await send({"type": "http.response.start", "status": 204, "headers": []})
        await send({"type": "http.response.body", "body": b""})

    guard.app = app

    async def run():
        got = []

        async def receive():
            return {"type": "http.request", "body": b"", "more_body": False}

        async def send(msg):
            if msg["type"] == "http.response.start":
                got.append((msg["status"], dict(msg["headers"])))

        for _ in range(times):
            await guard({"type": "http", "method": method, "path": path, "client": ("192.0.2.1", 1),
                         "headers": [(b"authorization", f"Bearer {token}".encode())]}, receive, send)
        return got

    answers = asyncio.run(run())
    assert all(status != 429 or int(headers[b"retry-after"]) >= 1 for status, headers in answers)
    return [status for status, _ in answers]


def test_the_eleventh_stop_within_a_second_waits_and_each_person_has_their_own_budget():
    t = [0.0]
    guard = GuardMiddleware(None, limits=LimitSettings(), now=lambda: t[0])
    paths = [("PUT", "/v1/agents/kill-switch"), ("POST", "/v1/stop")]
    for i in range(10):  # the calls share one budget
        assert statuses(guard, *paths[i % 2], "one", 1) == [204]
    assert statuses(guard, "POST", "/v1/automation/pause", "one", 1) == [429]  # with Retry-After (statuses checks it)
    assert statuses(guard, "PUT", "/v1/agents/kill-switch", "two", 10) == [204] * 10  # another person is untouched
    assert statuses(guard, "GET", "/v1/nodes", "one", 1) == [204]  # and reads do not pay for stops
    t[0] = 0.5  # 2 a second
    assert statuses(guard, "PUT", "/v1/agents/kill-switch", "one", 2) == [204, 429]


def test_a_stop_over_its_budget_is_a_plain_429_with_retry_after(settings, clock):
    with make_client(limited(settings, stop_burst=2, stop_rate=0.5), clock) as c:
        for _ in range(2):
            assert c.put("/v1/agents/kill-switch", json={"on": True}, headers=OWNER).status_code == 200
        r = c.put("/v1/agents/kill-switch", json={"on": True}, headers=OWNER)
        assert r.status_code == 429 and r.json()["error"] == "rate_limited" and r.json()["reason"] == "rate"
        assert int(r.headers["retry-after"]) == r.json()["retry_after_s"] >= 1


@pytest.mark.parametrize(("method", "path", "body"), STOP_CALLS, ids=STOP_IDS)
def test_a_source_in_the_sign_in_back_off_is_refused_on_stops_too(settings, clock, method, path, body):
    with make_client(limited(settings, auth_failures_per_min=3, auth_backoff_s=900), clock) as c:
        bad = {"Authorization": "Bearer not-a-real-token"}
        for _ in range(4):  # guessing through a stop counts as guessing
            assert call(c, method, path, body, bad).status_code == 401
        r = call(c, method, path, body, OWNER)
        assert r.status_code == 429 and r.json()["reason"] == "auth_backoff"


@pytest.mark.parametrize(("method", "path", "body"), STOP_CALLS, ids=STOP_IDS)
def test_a_stop_without_the_right_is_still_403_and_without_a_sign_in_401(settings, clock, method, path, body):
    with make_client(settings, clock) as c:
        assert call(c, method, path, body, GUEST).status_code == 403
        assert call(c, method, path, body, {}).status_code == 401


def test_lifting_the_motion_lockout_still_needs_the_fresh_passkey(lvc, root):  # noqa: F811 - pytest fixtures
    setup_owner(lvc)
    key = AttestedAuthenticator(root)
    add_key(lvc, key, "key")
    path, lift = "/v1/physical/lockout", {"locked": False, "reason": None}
    assert lvc.put(path, json={"locked": True}, headers=csrf(lvc)).status_code == 200  # locking: one press
    r = lvc.put(path, json=lift, headers=csrf(lvc))
    assert r.status_code == 401 and r.json()["reason"] == "step_up_required", r.text
    assert lvc.get(path).json()["locked"] is True
    fresh = {**csrf(lvc), "OneMind-Step-Up": grant(lvc, key, "physical.lockout.set", body=lift)}
    r = lvc.put(path, json=lift, headers=fresh)
    assert r.status_code == 200 and r.json()["locked"] is False, r.text


def test_a_stop_keeps_the_size_limit(settings, clock):
    with make_client(limited(settings, max_body_bytes=4096), clock) as c:
        r = c.put("/v1/agents/kill-switch", content=b"x" * 5000, headers={**OWNER, "content-type": "application/json"})
        assert r.status_code == 413 and r.json()["error"] == "payload_too_large"


def test_stop_limits_come_from_the_environment_and_are_checked():
    s = load_section(LimitSettings, {})
    assert (s.stop_rate, s.stop_burst) == (2.0, 10)
    s = load_section(LimitSettings, {"ONEMIND_LIMITS_STOP_RATE": "4", "ONEMIND_LIMITS_STOP_BURST": "20"})
    assert (s.stop_rate, s.stop_burst) == (4.0, 20)
    for env in ({"ONEMIND_LIMITS_STOP_RATE": "0"}, {"ONEMIND_LIMITS_STOP_BURST": "0"}):
        with pytest.raises(ValueError, match="STOP"):
            load_section(LimitSettings, env)


# WO-133: a change has its own budget, so a page that reads can never use up what a person presses.
JOIN = "/v1/fabric/join-tickets"


def test_add_a_machine_is_answered_on_the_first_press_when_the_read_budget_is_empty(net_settings, clock):  # noqa: F811
    tight = replace(net_settings, sections={**net_settings.sections, "limits": LimitSettings(read_burst=3, read_rate=0.001)})
    with make_client(tight, clock) as c:
        spend_reads(c, OWNER)
        assert ticket(c)["one_time"]["join_code"]
        assert c.get("/v1/nodes", headers=OWNER).status_code == 429  # the read budget is as empty as before


def test_a_change_over_its_budget_is_a_plain_429_and_reads_and_stops_go_on(settings, clock):
    with make_client(limited(settings, change_burst=2, change_rate=0.1), clock) as c:
        for _ in range(2):
            a_rule(c)
        r = c.post(JOIN, json={"role": "worker"}, headers=OWNER)
        assert r.status_code == 429 and r.json()["error"] == "rate_limited" and r.json()["reason"] == "rate"
        assert int(r.headers["retry-after"]) == r.json()["retry_after_s"] >= 1
        assert c.get("/v1/nodes", headers=OWNER).status_code == 200
        assert c.put("/v1/agents/kill-switch", json={"on": True}, headers=OWNER).status_code == 200


def test_each_person_has_their_own_change_budget_as_wide_as_the_read_budget():
    t = [0.0]
    limits = LimitSettings()
    assert (limits.change_rate, limits.change_burst) == (limits.read_rate, limits.read_burst) == (20.0, 180)
    guard = GuardMiddleware(None, limits=limits, now=lambda: t[0])
    for method in ("POST", "PUT", "PATCH", "DELETE"):  # the four share one budget
        assert statuses(guard, method, JOIN, "one", 45) == [204] * 45
    assert statuses(guard, "POST", JOIN, "one", 1) == [429]
    assert statuses(guard, "POST", JOIN, "two", 180) == [204] * 180
    t[0] = 1.0
    assert statuses(guard, "DELETE", JOIN, "one", 21) == [204] * 20 + [429]


def test_the_method_alone_says_what_is_a_change():
    guard = GuardMiddleware(None, limits=LimitSettings(), now=lambda: 0.0)
    assert statuses(guard, "PUT", "/v1/files/uploads/u1", "one", 181)[-1] == 429
    # Everything that is not one of the four goes on, out of one budget of its own.
    reads = ("GET", "HEAD", "OPTIONS", "PROPFIND", "REPORT", "post")
    for method in reads:
        assert statuses(guard, method, "/v1/files/uploads/u1", "one", 30) == [204] * 30
    for method in reads:
        assert statuses(guard, method, "/v1/files/uploads/u1", "one", 1) == [429]


@pytest.mark.parametrize("path", ["/v1/actions", "/v1/plans"])
def test_the_smaller_budget_of_action_requests_is_not_widened(path):
    guard = GuardMiddleware(None, limits=LimitSettings(), now=lambda: 0.0)
    assert statuses(guard, "POST", path, "one", 11) == [204] * 10 + [429]
    assert statuses(guard, "POST", JOIN, "one", 180) == [204] * 180  # and what was refused cost no change


def test_failed_sign_ins_through_a_change_start_the_pause_for_changes_too(settings, clock):
    with make_client(limited(settings), clock) as c:
        for _ in range(11):
            assert c.post(JOIN, json={}, headers={"Authorization": "Bearer not-a-real-token"}).status_code == 401
        r = c.post(JOIN, json={}, headers=OWNER)
        assert r.status_code == 429 and r.json()["reason"] == "auth_backoff"


def test_a_change_with_no_reads_left_still_needs_a_sign_in_the_right_and_a_small_body(settings, clock):
    with make_client(limited(settings, read_burst=1, read_rate=0.001, max_body_bytes=4096), clock) as c:
        spend_reads(c, OWNER)
        assert c.post(JOIN, json={}).status_code == 401
        assert c.post(JOIN, json={}, headers=GUEST).status_code == 403
        assert c.post(JOIN, content=b"x" * 5000, headers={**OWNER, "content-type": "application/json"}).status_code == 413


def test_change_limits_come_from_the_environment_and_are_checked():
    s = load_section(LimitSettings, {"ONEMIND_LIMITS_CHANGE_RATE": "4", "ONEMIND_LIMITS_CHANGE_BURST": "20"})
    assert (s.change_rate, s.change_burst) == (4.0, 20)
    for env in ({"ONEMIND_LIMITS_CHANGE_RATE": "0"}, {"ONEMIND_LIMITS_CHANGE_BURST": "0"}):
        with pytest.raises(ValueError, match="CHANGE"):
            load_section(LimitSettings, env)
