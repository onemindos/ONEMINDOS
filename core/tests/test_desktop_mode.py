# SPDX-License-Identifier: Apache-2.0
from datetime import datetime, timedelta

from fastapi.testclient import TestClient

from conftest import ADULT, AGENT, GUEST, OWNER, make_client
from onemind_core.app import create_app
from test_identity import LOCAL_PEER, SoftAuthenticator, csrf, id_settings, register_passkey, setup_owner, stepped

PATH = "/v1/instance/mode"


def set_mode(c, mode, headers=OWNER):
    return c.put(PATH, json={"mode": mode}, headers=headers)


def test_modes_are_persisted_and_omni_restores_the_previous_mode(settings, clock):
    # Omni needs a claimed hub and the owner's step-up (#1409: the setup token cannot activate it), so
    # the owner claims the box and confirms each activation with a passkey.
    claimed, key = id_settings(settings), SoftAuthenticator()

    def omni(c):
        return stepped(c, "PUT", PATH, key, json={"mode": "omni"})

    with TestClient(create_app(claimed, clock=clock), client=LOCAL_PEER) as c:
        setup_owner(c)
        register_passkey(c, key)
        owner = csrf(c)
        assert c.get(PATH, headers=GUEST).json()["mode"] == "calm"
        assert set_mode(c, "night", owner).json()["mode"] == "night"
        received = []
        c.app.state.gateway.events.subscribe("system.mode", received.append)
        active = omni(c).json()
        expires = datetime.fromisoformat(active["expires_at"])
        assert expires == clock() + timedelta(minutes=30)
        assert active["mode"] == "omni" and active["previous_mode"] == "night"
        clock.advance(60)
        assert omni(c).json()["expires_at"] == active["expires_at"]
        assert len(received) == 1
    with TestClient(create_app(claimed, clock=clock), client=LOCAL_PEER) as c:
        assert c.get(PATH, headers=ADULT).json()["mode"] == "omni"
        clock.advance(1740)
        state = c.get(PATH, headers=OWNER).json()
        assert state["mode"] == "night" and state["expires_at"] is None
        options = c.post("/v1/auth/login/options").json()
        signed_in = c.post("/v1/auth/login", json={"passkey": key.assert_(options["publicKey"]["challenge"])})
        assert signed_in.status_code == 200, signed_in.text
        owner = csrf(c)
        assert omni(c).json()["previous_mode"] == "night"
        assert set_mode(c, "end-omni", owner).json()["mode"] == "night"
        assert set_mode(c, "end-omni", owner).json()["mode"] == "night"


def test_the_setup_token_cannot_activate_omni_before_the_hub_is_claimed(settings, clock):
    with make_client(settings, clock) as c:
        assert set_mode(c, "night").json()["mode"] == "night"
        refused = set_mode(c, "omni")
        assert (refused.status_code, refused.json()["reason"]) == (401, "step_up_required")
        assert c.get(PATH, headers=OWNER).json()["mode"] == "night"


def test_modes_refuse_invalid_requests_and_non_owner_writes(client):
    assert client.get(PATH).status_code == 401
    assert client.get(PATH, headers=AGENT).status_code == 403
    for headers in (AGENT, ADULT, GUEST):
        assert set_mode(client, "away", headers).status_code == 403
    for mode in ("turbo", False, None, 1):
        assert set_mode(client, mode).status_code == 422
    assert client.get(PATH, headers=OWNER).json()["mode"] == "calm"


def test_omni_requires_body_bound_step_up_on_a_claimed_hub(settings, clock):
    with TestClient(create_app(id_settings(settings), clock=clock), client=LOCAL_PEER) as home:
        setup_owner(home)
        owner = csrf(home)
        assert set_mode(home, "focus", owner).status_code == 200
        response = set_mode(home, "omni", owner)
        assert (response.status_code, response.json()["reason"]) == (401, "step_up_required")
        step = response.json()["details"][0]["step_up"]
        assert step["op"] == "instance.mode.set" and step["body"] == {"mode": "omni"}
        assert home.get(PATH, headers=owner).json()["mode"] == "focus"
        register_passkey(home, SoftAuthenticator())
        response = stepped(home, "PUT", PATH, json={"mode": "omni"})
        assert response.status_code == 200 and response.json()["mode"] == "omni", response.text
        assert set_mode(home, "end-omni", owner).json()["mode"] == "focus"
