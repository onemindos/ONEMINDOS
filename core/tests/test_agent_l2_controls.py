# SPDX-License-Identifier: Apache-2.0
"""#1322 review (D-028, D-029): what gives an agent or the automation engine more power needs the owner's
body-bound L2 step-up, and what an agent identity was granted ends with that identity.

- Per-agent Resume, a budget raise and registering or replacing an agent's NATS key, and automation
  Resume, are refused on an owner token alone and with an L1 key, and accepted with a proven (L2) key.
- A standing approval is bound to the maintenance window it was reviewed with and to the agent identity
  it names: outside its window, after its window is edited, or for a new identity, it approves nothing.
- Retiring an agent identity revokes its NATS user and reports whether the broker confirmed the cutoff.
"""

from __future__ import annotations

import pytest
from conftest import AGENT, OWNER, action_body
from test_agents_nats import KEY_PATH, PUB_A, PUB_B, accounts
from test_automation import install, policy
from test_identity import SoftAuthenticator, audit_events, csrf, setup_owner
from test_identity_levels import (  # noqa: F401
    AttestedAuthenticator,
    add_key,
    grant_from,
    lvc,
    root,
    step_up_of,
)
from test_net import hs, kube, nc, net_settings  # noqa: F401 (pytest fixtures)

from onemind_core.natsconf import new_user_key

PID = "agent:l2-fixture"


@pytest.fixture
def household(lvc, root):  # noqa: F811
    """An owner signed in with a phone (L1) and a proven key (L2): the grace is over."""
    setup_owner(lvc)
    phone, bio = SoftAuthenticator(), AttestedAuthenticator(root)
    add_key(lvc, phone, "phone")
    add_key(lvc, bio, "bio")
    return lvc, phone, bio


def needs_l2(c, method: str, path: str, body: dict | None, phone, bio):
    """Refused on the owner's token alone and on an L1 key; accepted once with a body-bound L2 grant."""
    def send(headers: dict):
        return c.request(method, path, json=body, headers=headers)

    r = send(OWNER)  # the owner's API token alone: no person proved anything
    assert r.status_code == 401 and r.json()["reason"] == "step_up_required", r.text
    r = send(csrf(c))  # the owner's fresh L1 sign-in is not enough
    step = step_up_of(r)
    assert step["required_level"] == "L2", step
    # The phone (L1) is not even offered, and its assertion is refused.
    opts = c.post("/v1/auth/step-up/options", json={k: step[k] for k in ("op", "target", "body")}, headers=csrf(c))
    assert opts.status_code == 200, opts.text
    refused = c.post("/v1/auth/step-up", json={"credential": phone.assert_(opts.json()["publicKey"]["challenge"])},
                     headers=csrf(c))
    assert refused.status_code == 401, refused.text
    g = grant_from(c, bio, step)
    ok = send({**csrf(c), "OneMind-Step-Up": g})
    assert ok.status_code == 200, ok.text
    return step, g, ok.json()


def test_agent_resume_budget_raise_and_nats_key_need_l2(household):
    c, phone, bio = household
    # Tightening stays immediate (L0): cancel and a lower budget.
    assert c.post(f"/v1/agents/{PID}/cancel", json={}, headers=csrf(c)).status_code == 200
    assert c.put(f"/v1/agents/{PID}/budget", json={"budget_per_day": 50}, headers=csrf(c)).json()["budget_per_day"] == 50

    step, g, out = needs_l2(c, "POST", f"/v1/agents/{PID}/resume", None, phone, bio)
    assert step["op"] == "agents.resume" and step["target"] == PID and out["cancelled"] is False
    # A grant is single use, and resuming an agent that runs asks for nothing.
    assert c.post(f"/v1/agents/{PID}/resume", headers={**csrf(c), "OneMind-Step-Up": g}).status_code == 200

    step, g, out = needs_l2(c, "PUT", f"/v1/agents/{PID}/budget", {"budget_per_day": 900}, phone, bio)
    assert (step["op"], step["body"], out["budget_per_day"]) == ("agents.budget.set", {"budget_per_day": 900}, 900)
    r = c.put(f"/v1/agents/{PID}/budget", json={"budget_per_day": 901}, headers={**csrf(c), "OneMind-Step-Up": g})
    assert r.status_code == 401  # bound to the body it was made for

    nkey = new_user_key()[1]
    step, _, out = needs_l2(c, "PUT", f"/v1/agents/{PID}/nats-key", {"nkey": nkey}, phone, bio)
    assert step["op"] == "agents.nats_key.set" and out["nkey"] == nkey
    # Sending the saved key again only retries the broker write: nothing new to approve.
    assert c.put(f"/v1/agents/{PID}/nats-key", json={"nkey": nkey}, headers=csrf(c)).status_code == 200
    # Removing it stays immediate.
    assert c.delete(f"/v1/agents/{PID}/nats-key", headers=csrf(c)).json()["nkey"] is None

    # The audit records how the owner proved each one.
    proofs = {e["event"]: e["data"].get("approval") for e in audit_events(c.app.state.gateway.settings)
              if e["event"] in ("agent.resumed", "agent.budget_set", "agent.nats_key_set")}
    assert proofs == {"agent.resumed": "passkey:L2", "agent.budget_set": "passkey:L2", "agent.nats_key_set": "passkey:L2"}


def test_a_lobby_approval_needs_the_same_l2_as_the_key_route(household):
    """Approving a waiting key registers it (agents.nats_key.set): the lobby is not a way around the L2 step-up."""
    c, phone, bio = household
    from onemind_core.agent_lobby import pairing_code

    lobby = c.app.state.agent_lobby
    lobby.enabled = True  # the auth callout's switch (routers/net.py); no broker is needed for the approval itself
    nkey = new_user_key()[1]
    assert lobby.admit(nkey) is not None
    body = {"pairing_code": pairing_code(nkey), "name": PID}
    step, _, out = needs_l2(c, "POST", "/v1/agents/lobby/approve", body, phone, bio)
    assert (step["op"], step["target"], step["body"]) == ("agents.nats_key.set", PID, body)
    assert out["nkey"] == nkey and out["id"] == PID
    assert lobby.view()["candidates"] == []
    approvals = [e["data"].get("approval") for e in audit_events(c.app.state.gateway.settings)
                 if e["event"] == "agent.nats_key_set"]
    assert approvals == ["passkey:L2"]


def test_automation_resume_needs_l2_and_pause_stays_immediate(household):
    c, phone, bio = household
    assert c.post("/v1/automation/pause", json={"reason": "away"}, headers=csrf(c)).json()["paused"] is True
    step, _, out = needs_l2(c, "POST", "/v1/automation/resume", {"reason": "back"}, phone, bio)
    assert step["op"] == "automation.resume" and out["paused"] is False


@pytest.mark.parametrize("who", [AGENT, {"Authorization": "Bearer dev-adult-token-change-me"}])
def test_non_owners_get_403_not_a_step_up(household, who):
    c, _, _ = household
    for method, path, body in [("POST", f"/v1/agents/{PID}/resume", None),
                               ("PUT", f"/v1/agents/{PID}/budget", {"budget_per_day": 900}),
                               ("PUT", f"/v1/agents/{PID}/nats-key", {"nkey": PUB_A}),
                               ("POST", "/v1/automation/resume", {})]:
        assert c.request(method, path, json=body, headers=who).status_code == 403, path


def restart(client, clock, key: str) -> dict:
    r = client.post("/v1/actions", json=action_body(clock, "whoami", "app.restart", key=key), headers=AGENT)
    assert r.status_code in (201, 202), r.text
    return r.json()


@pytest.mark.rules_may_fire
def test_a_standing_approval_outside_its_window_or_for_another_identity_is_refused(client, clock):
    install(client, clock)
    nightly = policy(client, clock, requested_by=("agent:hermes",), window_id="win_nightly").json()
    r = restart(client, clock, "outside")  # 22:00 UTC; the reviewed window is 02:00-05:00
    assert r["state"] == "awaiting_approval" and r["decided_by"] is None
    client.post(f"/v1/actions/{r['id']}/deny", headers=OWNER)
    # Widening the window (an L1 change) does not widen the rule reviewed with it: the rule pauses.
    wide = {"name": "nightly", "tz": "UTC", "ranges": [{"start": "00:00", "end": "23:59"}]}
    assert client.put("/v1/windows/win_nightly", headers=OWNER, json=wide).json()["open_now"] is True
    r = restart(client, clock, "widened")
    assert r["state"] == "awaiting_approval" and r["decided_by"] is None
    client.post(f"/v1/actions/{r['id']}/deny", headers=OWNER)
    assert client.delete(f"/v1/approval-policies/{nightly['id']}", headers=OWNER).status_code == 204

    # The same name held by a new identity: cancelling hermes ends the identity the rule was made for.
    pol = policy(client, clock, requested_by=("agent:hermes",)).json()
    assert restart(client, clock, "before")["decided_by"]["id"] == f"policy:{pol['id']}@1"
    assert client.put("/v1/agents/hermes/budget", json={"budget_per_day": 900}, headers=OWNER).status_code == 200
    assert client.post("/v1/agents/hermes/cancel", json={}, headers=OWNER).status_code == 200
    (listed,) = client.get("/v1/approval-policies", headers=OWNER).json()
    assert (listed["state"], listed["revision"]) == ("paused", 2)
    # The raise was approved for the identity that ended: it does not carry over.
    assert client.get("/v1/agents/hermes", headers=OWNER).json()["budget_per_day"] == 200
    assert client.post("/v1/agents/hermes/resume", headers=OWNER).json()["cancelled"] is False
    r = restart(client, clock, "after")
    assert r["state"] == "awaiting_approval" and r["decided_by"] is None
    # The owner reviews the rule again (approvals.policies.confirm, L2 once set up): it covers the new identity.
    assert client.post(f"/v1/approval-policies/{pol['id']}/confirm", headers=OWNER).status_code == 200
    assert restart(client, clock, "confirmed")["decided_by"]["id"] == f"policy:{pol['id']}@3"


@pytest.mark.rules_may_fire
def test_revoking_an_agent_token_pauses_rules_naming_it(client, clock):
    token = client.post("/v1/tokens", headers=OWNER, json={"name": "helper", "principal": {"kind": "agent", "id": PID},
                                                          "scopes": ["nodes:read"]})
    assert token.status_code == 201, token.text
    pol = policy(client, clock, requested_by=(PID,)).json()
    assert client.delete(f"/v1/tokens/{token.json()['id']}", headers=OWNER).status_code == 204
    listed = {p["id"]: p for p in client.get("/v1/approval-policies", headers=OWNER).json()}
    assert listed[pol["id"]]["state"] == "paused"


@pytest.mark.rules_may_fire
def test_removing_an_app_ends_its_agent_identity(client, clock):
    from test_agent_principals import APP, run_action

    app_agent = f"agent:{APP}"
    assert run_action(client, clock)["state"] == "succeeded"
    pol = policy(client, clock, requested_by=(app_agent,)).json()
    assert client.put(f"/v1/agents/{app_agent}/budget", json={"budget_per_day": 900}, headers=OWNER).status_code == 200
    assert run_action(client, clock, type_="app.remove", key="rm")["state"] == "succeeded"
    listed = {p["id"]: p for p in client.get("/v1/approval-policies", headers=OWNER).json()}
    assert listed[pol["id"]]["state"] == "paused"
    assert client.get(f"/v1/agents/{app_agent}", headers=OWNER).json()["budget_per_day"] == 200


def broker(nc, confirmed: bool) -> list[set]:  # noqa: F811
    """The real accounts write; only the live broker's readback (no nats-server here) is stood in for."""
    stop, seen = nc.app.state.stop, []

    def confirm(keys: set[str]) -> bool:
        stop.reconcile_bus()
        seen.append(set(keys))
        return confirmed

    stop.confirm_agent_disconnect = confirm
    return seen


@pytest.mark.parametrize("confirmed", [True, False])
def test_retiring_an_agent_revokes_its_nats_user_and_reports_the_cutoff(nc, confirmed):  # noqa: F811
    seen = broker(nc, confirmed)
    assert nc.put(KEY_PATH, json={"nkey": PUB_A}, headers=OWNER).status_code == 200
    r = nc.post("/v1/agents/agent:aaa/cancel", json={}, headers=OWNER)
    assert r.status_code == 200, r.text
    assert r.json()["nats_disconnect_confirmed"] is confirmed and seen == [{PUB_A}]
    assert PUB_A not in accounts(nc)
    key = nc.get(KEY_PATH, headers=OWNER).json()
    assert key["nkey"] is None and key["disconnect_confirmed"] is confirmed
    # A static id never had a NATS user: nothing to confirm.
    assert nc.post("/v1/agents/hermes/cancel", json={}, headers=OWNER).json()["nats_disconnect_confirmed"] is None


def test_an_agent_token_revocation_also_revokes_its_nats_user(nc):  # noqa: F811
    seen = broker(nc, True)
    token = nc.post("/v1/tokens", headers=OWNER, json={"name": "aaa", "principal": {"kind": "agent", "id": "agent:aaa"},
                                                      "scopes": ["nodes:read"]})
    assert token.status_code == 201, token.text
    assert nc.put(KEY_PATH, json={"nkey": PUB_B}, headers=OWNER).status_code == 200
    assert nc.delete(f"/v1/tokens/{token.json()['id']}", headers=OWNER).status_code == 204
    assert PUB_B not in accounts(nc) and seen == [{PUB_B}]
    key = nc.get(KEY_PATH, headers=OWNER).json()
    assert key["nkey"] is None and key["disconnect_confirmed"] is True
