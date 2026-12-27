# SPDX-License-Identifier: Apache-2.0
"""WO-04: a repeated request is matched by who sent it (kind and id), not by the id alone.

The gap 6 test of the permission proof covers the feature path. These cover every other place that matches a stored
request to a new one and that both an agent and a person can reach, and that a true repeat still gets its own back.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta

import pytest

from conftest import AGENT, OWNER, action_body
from files_support import fc, files_root, files_settings, mkdir  # noqa: F401
from onemind_core.actions import ActionRequest
from onemind_core.auth import Principal
from onemind_core.errors import ApiError
from onemind_core.ledger import same_requester
from permission_proof_kit import no_network, recorder  # noqa: F401
from test_agentbrowser import BASE as BROWSER, ab, echo_port  # noqa: F401
from test_automation import auto_settings, client, install  # noqa: F401
from test_notify import nclient, open_alerts, publish  # noqa: F401

AGENT_HERMES = Principal("hermes", "agent", "agent")
PERSON_HERMES = Principal("hermes", "person", "owner")
OWNER_P, OWNER2_P = Principal("owner", "person", "owner"), Principal("owner2", "person", "owner")
HERMES_OWNER_TOKEN = "test-only-person-hermes"
HERMES_OWNER = {**OWNER, "Authorization": f"Bearer {HERMES_OWNER_TOKEN}"}


@pytest.fixture
def settings(settings, tmp_path):
    """Every box in this file has a token file that names an agent and an owner with the same id, `hermes`."""
    tokens = tmp_path / "tokens.yaml"
    tokens.write_text(settings.tokens_file.read_text()
                      + f'  "{HERMES_OWNER_TOKEN}":\n    {{id: hermes, kind: person, role: owner}}\n')
    return replace(settings, tokens_file=tokens)


def lose_the_race(monkeypatch, repo, look: str) -> None:
    """The first look finds nothing; by the time the row is written, someone else has used the key."""
    real, looks = getattr(repo, look), []

    def misses_once(*args):
        looks.append(args)
        return None if len(looks) == 1 else real(*args)

    monkeypatch.setattr(repo, look, misses_once)


def test_the_comparison_needs_both_kind_and_id():
    stored = {"id": "hermes", "kind": "agent"}
    assert same_requester(stored, AGENT_HERMES)
    assert same_requester({**stored, "role": "agent"}, AGENT_HERMES)  # rows filed with the role as well
    assert not same_requester(stored, PERSON_HERMES)
    assert not same_requester(stored, Principal("other", "agent", "agent"))
    for damaged in ({"id": "hermes"}, {"id": "hermes", "kind": None}, {}):
        assert not same_requester(damaged, AGENT_HERMES) and not same_requester(damaged, PERSON_HERMES)


def test_an_app_request_repeated_by_another_kind_is_a_conflict_and_a_true_repeat_is_not(client, clock):
    install(client, clock)
    acts = client.app.state.actions
    req = ActionRequest(**action_body(clock, "whoami", type_="app.restart", key="wo-04-app"))
    first, created = acts.create(AGENT_HERMES, req)
    again, repeated = acts.create(AGENT_HERMES, req)
    assert created and not repeated and again["id"] == first["id"]
    with pytest.raises(ApiError) as e:
        acts.create(PERSON_HERMES, req)
    assert (e.value.status, e.value.error) == (409, "conflict")


def test_a_secret_settings_request_that_loses_the_race_is_matched_too(client, clock, monkeypatch):
    """Before, the loser of a race got the winner's stored request back without any comparison."""
    install(client, clock)
    acts, params, soon = client.app.state.actions, {"app_id": "whoami"}, clock.now + timedelta(minutes=10)
    first, _ = acts.request_configure(OWNER_P, params, "wo-04-race", soon)
    with monkeypatch.context() as m:
        lose_the_race(m, acts.repo, "get_by_idempotency_key")
        with pytest.raises(ApiError) as e:
            acts.request_configure(OWNER2_P, params, "wo-04-race", soon)
        assert e.value.error == "conflict"
    with monkeypatch.context() as m:  # two equal taps: the default expiry differs by a moment, the request is the same
        lose_the_race(m, acts.repo, "get_by_idempotency_key")
        again, created = acts.request_configure(OWNER_P, params, "wo-04-race", soon + timedelta(milliseconds=5))
    assert not created and again["id"] == first["id"]


@pytest.mark.parametrize("race", [False, True], ids=["repeat", "lost race"])
def test_a_files_request_by_an_agent_is_not_handed_to_a_person_with_its_id(fc, monkeypatch, race):
    """Files keeps its own requests, outside the action ledger. Agents and owners both use this route."""
    mkdir(fc, OWNER, "shared", "/Media")
    body = {"subject": {"kind": "agent", "id": "hermes"}, "root": "shared", "path": "/Media", "access": "r"}

    def ask(headers):
        with monkeypatch.context() as m:
            if race:
                lose_the_race(m, fc.app.state.files_service.repo, "request_by_key")
            return fc.post("/v1/files/grants", headers={**headers, "Idempotency-Key": "wo-04-files"}, json=body)

    first = fc.post("/v1/files/grants", headers={**AGENT, "Idempotency-Key": "wo-04-files"}, json=body)
    assert first.status_code == 202, first.text
    refused = ask(HERMES_OWNER)
    assert (refused.status_code, refused.json()["reason"]) == (409, "idempotency_mismatch"), refused.text
    again = ask(AGENT)
    assert again.json()["id"] == first.json()["id"] and again.headers["onemind-idempotent-replay"] == "true"


def test_an_alert_fix_asked_for_by_an_agent_is_not_handed_to_a_person_with_its_id(nclient, clock):
    a = nclient.post("/v1/actions", headers=OWNER, json=action_body(clock)).json()
    assert nclient.post(f"/v1/actions/{a['id']}/approve", headers=OWNER).json()["state"] == "succeeded"
    publish(nclient, "app", "scan_blocked", {"app_id": "uptime-kuma"}, "critical")
    alert = next(x for x in open_alerts(nclient) if x["type"] == "app.scan_blocked")

    def fix(headers) -> str:
        r = nclient.post(f"/v1/alerts/{alert['id']}/fix", headers=headers)
        assert r.status_code == 202, r.text
        return r.json()["id"]

    agents, persons = fix(AGENT), fix(HERMES_OWNER)
    kinds = {x["id"]: x["requested_by"]["kind"] for x in nclient.get("/v1/actions", headers=OWNER).json()}
    assert agents != persons and (kinds[agents], kinds[persons]) == ("agent", "person")
    assert (fix(AGENT), fix(HERMES_OWNER)) == (agents, persons)  # each repeat finds its own


def test_an_agent_browser_session_is_not_handed_to_a_person_with_the_agents_id(ab):
    def start(headers) -> str:
        r = ab["c"].post(f"{BROWSER}/sessions", json={}, headers={**headers, "Idempotency-Key": "wo-04-start"})
        assert r.status_code == 201, r.text
        return r.json()["id"]

    agents, persons = start(AGENT), start(HERMES_OWNER)
    assert agents != persons
    assert (start(AGENT), start(HERMES_OWNER)) == (agents, persons)  # each repeat finds its own
