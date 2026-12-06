# SPDX-License-Identifier: Apache-2.0
import base64
import hmac
from uuid import uuid4

from conftest import AGENT, OWNER, make_client
from onemind_core.builtin_apps.calls import CallSettings
from test_builtin_apps import mcp
from test_identity import csrf, enrol, idc, setup_owner  # noqa: F401 (pytest fixture)

PATH = "/v1/calls"
OFFER = "v=0\r\na=candidate:1 1 udp 10 192.0.2.1 49160 typ relay\r\n"
ANSWER = OFFER.replace("49160", "49161")


def write(client, action, key=None, **body):
    return client.post(PATH, json={"action": action, **body},
                       headers={**csrf(client), "Idempotency-Key": key or str(uuid4())})


def setup_relay(idc, tmp_path):
    secret = "a" * 64
    path = tmp_path / "turn"
    path.write_text(secret + "\n", encoding="ascii")
    idc.app.state.calls.settings = CallSettings("relay.example.test", path)
    return secret


def test_calls_session_acl_lifecycle_and_ephemeral_turn(idc, tmp_path, clock):
    setup_owner(idc, username="owner")
    callee = enrol(idc, "adult", "callee")
    stranger = enrol(idc, "adult", "stranger")
    child = enrol(idc, "child", "child")
    secret = setup_relay(idc, tmp_path)

    seen = []
    idc.app.state.gateway.events.subscribe("calls.changed", seen.append)
    assert child.get(PATH).status_code == 403
    assert idc.get(PATH, headers=OWNER).status_code == 403  # a static token is not a participant
    contacts = {p["name"]: p["id"] for p in idc.get(PATH).json()["people"]}
    assert set(contacts) == {"Callee", "Stranger"}
    assert idc.get(PATH + "?summary=true").json() == {"configured": True, "people": [], "call": None}
    out = mcp(idc, AGENT, "tools/call", name="get_calls_status", arguments={})
    assert out["structuredContent"] == {"configured": True}
    key = str(uuid4())
    d = write(idc, "dial", key, to=contacts["Callee"], mode="video")
    assert d.status_code == 200, d.text
    assert d.headers["Cache-Control"] == "no-store"
    call = d.json()["call"]
    call_id = call["id"]
    assert write(idc, "dial", key, to=contacts["Callee"], mode="video").json()["call"]["id"] == call_id
    assert write(stranger, "dial", to=contacts["Callee"], mode="voice").status_code == 409
    assert callee.get(PATH).json()["call"] is None  # no invitation with unfinished media

    ice = call["ice"]
    assert ice["credential"] == base64.b64encode(
        hmac.digest(secret.encode(), ice["username"].encode(), "sha1")).decode()
    assert ice["urls"] == ["turn:relay.example.test:3479?transport=udp", "turn:relay.example.test:3479?transport=tcp"]
    clock.advance(10)
    assert idc.get(PATH).json()["call"]["ice"] == ice

    assert write(idc, "offer", id=call_id, sdp=OFFER.replace("typ relay", "typ host")).status_code == 422
    r = write(idc, "offer", id=call_id, sdp=OFFER)
    assert r.status_code == 200, r.text
    assert stranger.get(PATH).json()["call"] is None
    assert write(stranger, "answer", id=call_id, sdp=ANSWER).status_code == 404
    assert write(idc, "answer", id=call_id, sdp=ANSWER).status_code == 403
    incoming = callee.get(PATH).json()["call"]
    assert incoming["offer"] == OFFER and incoming["mode"] == "video" and incoming["outgoing"] is False
    assert incoming["ice"]["credential"] != ice["credential"]
    assert write(callee, "answer", id=call_id, sdp=ANSWER).status_code == 200
    assert idc.get(PATH).json()["call"]["answer"] == ANSWER

    clock.advance(35)
    assert idc.get(PATH).json()["call"]["id"] == call_id
    clock.advance(11)
    assert idc.get(PATH).json()["call"] is None  # one participant stopped polling
    calls_events = [event for event in seen if event["type"] == "calls.changed"]
    assert len(calls_events) == 3
    assert all(event["data"] == {} and event["actor_id"] == "gateway" for event in calls_events)


def test_calls_status_and_media_policy_are_explicit(idc, settings, clock, tmp_path):
    setup_owner(idc, username="owner")
    r = idc.get(PATH)
    assert r.json() == {"configured": False, "people": [], "call": None}
    assert write(idc, "dial", to="unknown", mode="voice").status_code == 503

    dist = tmp_path / "dashboard"
    dist.mkdir()
    (dist / "index.html").write_text("<!doctype html><title>OneMind</title>", encoding="utf-8")
    with make_client(settings, clock, dashboard_dist=dist) as client:
        assert "camera=()" in client.get("/apps/calls").headers["Permissions-Policy"]
        live_policy = client.get("/apps/calls/live").headers["Permissions-Policy"]
        assert "camera=(self)" in live_policy and "microphone=(self)" in live_policy
        assert "geolocation=()" in live_policy
        assert "camera=()" in client.get("/apps/calls/live/other").headers["Permissions-Policy"]


def test_turn_credential_is_the_coturn_rest_api_password():
    # coturn's use-auth-secret: password = base64(HMAC-SHA1(static-auth-secret, username)); a fixed vector, computed
    # independently with the standard library, so a change to either side of the formula fails here.
    from onemind_core.builtin_apps.calls import turn_credential, turn_username
    from datetime import UTC, datetime
    from uuid import UUID
    secret = "c0" * 32
    user = turn_username(datetime(2026, 12, 6, 12, 0, tzinfo=UTC), UUID(int=1), "dialer")
    assert user == "1796558400:00000000-0000-0000-0000-000000000001:dialer"
    want = base64.b64encode(hmac.new(secret.encode(), user.encode(), "sha1").digest()).decode()
    assert turn_credential(secret, user) == want
    assert turn_credential("f" * 64, user) != want


def test_relay_host_follows_the_connection_and_refuses_junk():
    from onemind_core.builtin_apps.calls import relay_host
    assert relay_host("", "box.local") == "box.local"
    assert relay_host("", "192.0.2.20") == "192.0.2.20"
    assert relay_host("", "fd7a:115c:a1e0::1") == "[fd7a:115c:a1e0::1]"
    assert relay_host("relay.example.test", "box.local") == "relay.example.test"   # the setting wins
    for bad in ("", None, "bad host", "a/b", "-x", "x" * 300, "evil?transport=tcp"):
        assert relay_host("", bad) is None


def test_credential_expiry_covers_the_longest_call_and_no_more(idc, tmp_path, clock):
    from onemind_core.builtin_apps.calls import CALL_TTL, INVITATION_TTL
    setup_owner(idc, username="owner")
    callee = enrol(idc, "adult", "callee")
    setup_relay(idc, tmp_path)
    contacts = {p["name"]: p["id"] for p in idc.get(PATH).json()["people"]}
    start = clock()
    ice = write(idc, "dial", to=contacts["Callee"], mode="voice").json()["call"]["ice"]
    expiry, call_id, side = ice["username"].split(":")
    assert side == "dialer" and int(expiry) == int((start + INVITATION_TTL + CALL_TTL).timestamp())
    assert callee.get(PATH).json()["call"] is None


def test_turn_urls_use_the_connection_host_and_the_relay_port(idc, tmp_path, clock):
    from onemind_core.builtin_apps.calls import CallSettings
    setup_owner(idc, username="owner")
    enrol(idc, "adult", "callee")
    secret_file = tmp_path / "turn"
    secret_file.write_text("b" * 64 + "\n", encoding="ascii")
    idc.app.state.calls.settings = CallSettings("", secret_file, 3479)   # the image: no host set
    contacts = {p["name"]: p["id"] for p in idc.get(PATH).json()["people"]}
    call = write(idc, "dial", to=contacts["Callee"], mode="voice").json()["call"]
    assert call["ice"]["urls"] == ["turn:testserver:3479?transport=udp", "turn:testserver:3479?transport=tcp"]
    # A broken setting is "not configured", never a URL built from it.
    idc.app.state.calls.settings = CallSettings("bad host", secret_file, 3479)
    assert idc.get(PATH).json()["configured"] is False


def test_a_damaged_secret_file_means_not_configured(idc, tmp_path):
    from onemind_core.builtin_apps.calls import CallSettings
    setup_owner(idc, username="owner")
    bad = tmp_path / "turn"
    for text in ("", "short\n", "g" * 64 + "\n"):
        bad.write_text(text, encoding="ascii")
        idc.app.state.calls.settings = CallSettings("", bad, 3479)
        assert idc.get(PATH).json()["configured"] is False
    idc.app.state.calls.settings = CallSettings("", tmp_path / "missing", 3479)
    assert idc.get(PATH).json()["configured"] is False
