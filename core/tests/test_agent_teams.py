# SPDX-License-Identifier: Apache-2.0
"""MH-17: agent teams. Controller, ceiling, members as subsets, member budgets, owner re-approval of hires."""

import json

from conftest import ADULT, AGENT, OWNER, action_body

TEAMS = "/v1/agents/teams"
CEILING = ["apps:read", "nodes:read"]


def team(client, name="ops", controller="hermes", scopes=CEILING, headers=OWNER):
    return client.put(f"{TEAMS}/{name}", json={"controller": controller, "scopes": scopes}, headers=headers)


def hire(client, clock, member="agent:worker", scopes=("nodes:read",), budget=5, session="s1", key="h1",
         headers=OWNER, name="ops"):
    params = {"team": name, "member": member, "scopes": list(scopes), "budget_per_day": budget}
    if session:
        params["session"] = session
    return client.post("/v1/actions", headers=headers,
                       json={**action_body(clock, type_="agent.team.hire", key=key), "params": params})


def approved(client, clock, **kw):
    r = hire(client, clock, **kw)
    assert r.status_code == 201, r.text
    done = client.post(f"/v1/actions/{r.json()['id']}/approve", headers=OWNER)
    assert done.status_code == 200 and done.json()["state"] == "succeeded", done.text
    return done.json()


def audit(settings):
    return [json.loads(line) for line in settings.audit_path.read_text().splitlines()]


def test_empty_until_the_owner_makes_a_team(client):
    assert client.get(TEAMS, headers=OWNER).json() == {"teams": []}
    assert client.get(TEAMS, headers=ADULT).status_code == 403
    assert client.get(TEAMS, headers=AGENT).status_code == 403
    assert team(client, headers=AGENT).status_code == 403
    assert team(client, headers=ADULT).status_code == 403


def test_ceiling_refuses_scopes_an_agent_can_never_hold(client):
    assert team(client, scopes=["users:admin"]).status_code == 422
    assert team(client, name="Bad Name").status_code == 422


def test_hire_waits_for_the_owner_then_joins_grouped_by_session(client, clock, settings):
    assert team(client).status_code == 200
    r = hire(client, clock)
    assert r.status_code == 201 and r.json()["state"] == "awaiting_approval"
    view = client.get(TEAMS, headers=OWNER).json()["teams"][0]
    assert view["members"] == [] and view["pending_hires"][0]["member"] == "agent:worker"
    approved_action = client.post(f"/v1/actions/{r.json()['id']}/approve", headers=OWNER)
    assert approved_action.json()["state"] == "succeeded"
    approved(client, clock, member="agent:other", scopes=("apps:read",), session=None, key="h2")
    view = client.get(TEAMS, headers=OWNER).json()["teams"][0]
    assert view["controller"] == "hermes" and view["pending_hires"] == []
    assert sorted(m["id"] for m in view["members"]) == ["agent:other", "agent:worker"]
    assert view["sessions"] == [{"session": "s1", "members": ["agent:worker"]},
                                {"session": None, "members": ["agent:other"]}]
    assert any(line["event"] == "agent.team.hired" for line in audit(settings))


def test_the_controller_may_propose_but_never_approve(client, clock):
    team(client)
    r = hire(client, clock, headers=AGENT)  # hermes leads the team
    assert r.status_code == 201 and r.json()["state"] == "awaiting_approval"
    assert client.post(f"/v1/actions/{r.json()['id']}/approve", headers=AGENT).status_code == 403
    assert client.get(TEAMS, headers=OWNER).json()["teams"][0]["members"] == []
    team(client, name="other", controller="agent:boss")
    assert hire(client, clock, headers=AGENT, name="other", key="h9").status_code == 403


def test_member_scopes_must_stay_inside_the_ceiling(client, clock):
    team(client)
    r = hire(client, clock, scopes=("nodes:read", "alerts:read"))
    assert r.status_code == 403 and r.json()["reason"] == "exceeds_team_ceiling"
    assert hire(client, clock, member="hermes", key="self").status_code == 409  # a controller is not its own member


def test_lowering_the_ceiling_narrows_members_and_raising_does_not_widen_them(client, clock):
    team(client)
    approved(client, clock, scopes=("apps:read", "nodes:read"))
    narrowed = team(client, scopes=["nodes:read"]).json()
    assert narrowed["members"][0]["scopes"] == ["nodes:read"]
    wider = team(client, scopes=CEILING).json()
    assert wider["members"][0]["scopes"] == ["nodes:read"]


def test_a_hire_is_checked_again_at_approval(client, clock):
    team(client)
    r = hire(client, clock, scopes=("apps:read",))
    team(client, scopes=["nodes:read"])  # the ceiling shrank while the hire waited
    done = client.post(f"/v1/actions/{r.json()['id']}/approve", headers=OWNER)
    assert done.status_code == 409, done.text
    assert client.get(TEAMS, headers=OWNER).json()["teams"][0]["members"] == []


def test_one_team_per_agent_and_one_team_per_controller(client, clock):
    team(client)
    approved(client, clock)
    assert team(client, name="two", controller="agent:boss").status_code == 200
    assert hire(client, clock, name="two", key="dup").status_code == 409
    assert team(client, name="three", controller="hermes").status_code == 409


def test_member_budget_is_enforced_and_owner_adjustable(client, clock, settings):
    team(client, controller="agent:lead")
    approved(client, clock, member="hermes", budget=0)
    r = client.post("/v1/actions", headers=AGENT, json=action_body(clock, key="a1"))
    assert r.status_code == 429 and r.json()["reason"] == "team_member_budget"
    assert client.put(f"{TEAMS}/ops/members/hermes/budget", json={"budget_per_day": 3}, headers=AGENT).status_code == 403
    out = client.put(f"{TEAMS}/ops/members/hermes/budget", json={"budget_per_day": 3}, headers=OWNER)
    assert out.status_code == 200 and out.json()["members"][0]["budget_per_day"] == 3
    assert client.post("/v1/actions", headers=AGENT, json=action_body(clock, key="a2")).status_code != 429
    assert client.put(f"{TEAMS}/ops/members/nobody/budget", json={"budget_per_day": 1}, headers=OWNER).status_code == 404
    assert any(line["event"] == "agent.team.budget_set" for line in audit(settings))


def test_remove_member_and_delete_team(client, clock):
    team(client)
    approved(client, clock)
    pending = hire(client, clock, member="agent:late", key="late").json()["id"]
    gone = client.delete(f"{TEAMS}/ops/members/agent:worker", headers=OWNER)
    assert gone.status_code == 200 and gone.json()["members"] == []
    assert client.delete(f"{TEAMS}/ops/members/agent:worker", headers=OWNER).status_code == 404
    assert client.delete(f"{TEAMS}/ops", headers=ADULT).status_code == 403
    assert client.delete(f"{TEAMS}/ops", headers=OWNER).json() == {"name": "ops", "deleted": True}
    assert client.get(f"/v1/actions/{pending}", headers=OWNER).json()["state"] == "cancelled"
    assert client.get(TEAMS, headers=OWNER).json() == {"teams": []}
