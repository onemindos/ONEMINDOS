# SPDX-License-Identifier: Apache-2.0
"""WO-04: a repeated request is matched by who sent it (kind and id), not by the id alone.

The gap 6 test of the permission proof covers the feature path. These cover the other places that match a stored
request to a new one, and that a true repeat still gets its stored request back.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta

import pytest

from conftest import AGENT, OWNER, action_body, make_client
from onemind_core.actions import ActionRequest
from onemind_core.auth import Principal
from onemind_core.errors import ApiError
from onemind_core.notify.service import NotifySettings
from permission_proof_kit import no_network, recorder  # noqa: F401
from test_automation import auto_settings, client, install  # noqa: F401
from test_notify import open_alerts, publish

AGENT_HERMES = Principal("hermes", "agent", "agent")
PERSON_HERMES = Principal("hermes", "person", "owner")
OWNER_P, OWNER2_P = Principal("owner", "person", "owner"), Principal("owner2", "person", "owner")
HERMES_OWNER_TOKEN = "test-only-person-hermes"
HERMES_OWNER = {**OWNER, "Authorization": f"Bearer {HERMES_OWNER_TOKEN}"}


def test_the_comparison_needs_both_kind_and_id():
    from onemind_core.ledger import same_requester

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


def _lose_the_race(monkeypatch, repo) -> None:
    """The first look finds nothing; by the time the row is written, someone else has used the key."""
    real, looks = repo.get_by_idempotency_key, []

    def look(key):
        looks.append(key)
        return None if len(looks) == 1 else real(key)

    monkeypatch.setattr(repo, "get_by_idempotency_key", look)


def test_a_secret_settings_request_that_loses_the_race_is_matched_too(client, clock, monkeypatch):
    """Before, the loser of a race got the winner's stored request back without any comparison."""
    install(client, clock)
    acts, params, soon = client.app.state.actions, {"app_id": "whoami"}, clock.now + timedelta(minutes=10)
    first, _ = acts.request_configure(OWNER_P, params, "wo-04-race", soon)
    with monkeypatch.context() as m:
        _lose_the_race(m, acts.repo)
        with pytest.raises(ApiError) as e:
            acts.request_configure(OWNER2_P, params, "wo-04-race", soon)
        assert e.value.error == "conflict"
    with monkeypatch.context() as m:  # two equal taps: the default expiry differs by a moment, the request is the same
        _lose_the_race(m, acts.repo)
        again, created = acts.request_configure(OWNER_P, params, "wo-04-race", soon + timedelta(milliseconds=5))
    assert not created and again["id"] == first["id"]


@pytest.fixture
def shared_id_client(settings, clock, executor, tmp_path):
    """A box whose token file names an agent and an owner with the same id, `hermes`."""
    tokens = tmp_path / "tokens.yaml"
    tokens.write_text(settings.tokens_file.read_text()
                      + f'  "{HERMES_OWNER_TOKEN}":\n    {{id: hermes, kind: person, role: owner}}\n')
    s = replace(settings, sections={**settings.sections, "notify": NotifySettings(worker=False, dir=tmp_path / "keys")})
    with make_client(s, clock, executor, tokens_file=tokens) as c:
        yield c


def test_an_alert_fix_asked_for_by_an_agent_is_not_handed_to_a_person_with_its_id(shared_id_client, clock):
    c = shared_id_client
    a = c.post("/v1/actions", headers=OWNER, json=action_body(clock)).json()
    assert c.post(f"/v1/actions/{a['id']}/approve", headers=OWNER).json()["state"] == "succeeded"
    publish(c, "app", "scan_blocked", {"app_id": "uptime-kuma"}, "critical")
    alert = next(x for x in open_alerts(c) if x["type"] == "app.scan_blocked")

    def fix(headers) -> dict:
        r = c.post(f"/v1/alerts/{alert['id']}/fix", headers=headers)
        assert r.status_code == 202, r.text
        return r.json()

    agents, persons = fix(AGENT), fix(HERMES_OWNER)
    assert agents["id"] != persons["id"]
    kinds = {x["id"]: x["requested_by"]["kind"] for x in c.get("/v1/actions", headers=OWNER).json()}
    assert (kinds[agents["id"]], kinds[persons["id"]]) == ("agent", "person")
    assert fix(AGENT)["id"] == agents["id"] and fix(HERMES_OWNER)["id"] == persons["id"]  # each repeat finds its own
