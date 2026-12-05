# SPDX-License-Identifier: Apache-2.0
"""F-25 / G-8 open keys: a remembered rule pins every parameter of the approved request.

Before this, the matcher checked only the parameters a rule named, so a rule remembered from a request with
no parameters (or with every parameter unticked) matched a request with ANY parameters. Now a rule made by
"Approve and remember" is closed: `allow.open` lists the parameters the owner unticked, and a request matches
only if every parameter it carries is pinned or open. Each test below fails on the old matcher.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import create_engine, text
from test_automation import auto_settings, client, iso  # noqa: F401  (fixtures)

from conftest import OWNER
from onemind_core.automation import store as astore
from onemind_core.automation.policies import Allow, PolicyBody, PolicyService, closed_keys_ok
from onemind_core.permissions import remember as rm

HERMES = {"id": "hermes", "kind": "agent"}
NOW = datetime(2026, 12, 5, tzinfo=UTC)


def remembered(client, clock, params: dict, choice: rm.RememberChoice | None = None, pid="pol_r") -> dict:
    """Store the rule approve-and-remember builds for an app.restart request with `params`."""
    action = {"id": "act_1", "type": "app.restart", "params": params, "requested_by": HERMES}
    rule = rm.narrowest_rule(action, choice or rm.RememberChoice(), clock.now)
    body = PolicyBody.model_validate(rule)
    client.app.state.automation.policies.validate(body)
    repo = client.app.state.automation.repo
    repo.add_policy(id=pid, created_by={"id": "owner"}, created_at=clock.now, created_from="act_1",
                    **PolicyService._columns(body))
    return rule


def verdict(client, clock, params: dict):
    return client.app.state.automation.policies.evaluate("app.restart", params, HERMES, clock.now, paused=False)


def test_pinned_value_matches_and_another_value_or_an_extra_parameter_is_refused(client, clock):
    rule = remembered(client, clock, {"app_id": "whoami"})
    assert rule["allow"]["params"] == {"app_id": {"const": "whoami"}} and rule["allow"]["open"] == []
    assert verdict(client, clock, {"app_id": "whoami"}).outcome == "auto_approved"
    assert verdict(client, clock, {"app_id": "other"}).outcome == "needs_approval"
    extra = verdict(client, clock, {"app_id": "whoami", "delete_data": False})
    assert extra.outcome == "needs_approval" and extra.reason == "parameter_not_pinned"


def test_a_rule_from_a_parameterless_request_matches_only_parameterless_requests(client, clock):
    rule = remembered(client, clock, {})
    assert rule["allow"]["params"] == {} and rule["allow"]["open"] == []
    assert rm.summary(rule).startswith("agent:hermes may app.restart with no parameters,")
    assert verdict(client, clock, {}).outcome == "auto_approved"
    assert verdict(client, clock, {"app_id": "anything"}).outcome == "needs_approval"  # matched before F-25


def test_an_open_key_matches_any_value_but_nothing_else_opens(client, clock):
    rule = remembered(client, clock, {"app_id": "whoami", "reason": "nightly"}, rm.RememberChoice(open=["reason"]))
    assert rule["allow"] == {"types": ["app.restart"], "requested_by": ["agent:hermes"],
                             "params": {"app_id": {"const": "whoami"}}, "open": ["reason"]}
    assert "for app_id = whoami, any reason and no other details" in rm.summary(rule)
    assert verdict(client, clock, {"app_id": "whoami", "reason": "anything else"}).outcome == "auto_approved"
    assert verdict(client, clock, {"app_id": "whoami"}).outcome == "auto_approved"  # open: present or not
    assert verdict(client, clock, {"app_id": "other", "reason": "nightly"}).outcome == "needs_approval"
    assert verdict(client, clock, {"app_id": "whoami", "reason": "x", "force": True}).outcome == "needs_approval"


def test_every_parameter_unticked_still_refuses_a_new_parameter(client, clock):
    rule = remembered(client, clock, {"app_id": "whoami"}, rm.RememberChoice(open=["app_id"]))
    assert rule["allow"]["params"] == {} and rule["allow"]["open"] == ["app_id"]
    assert verdict(client, clock, {"app_id": "anything"}).outcome == "auto_approved"
    assert verdict(client, clock, {"app_id": "anything", "delete_data": False}).outcome == "needs_approval"


def test_the_deprecated_unpin_name_builds_the_same_rule_as_open():
    action = {"id": "a", "type": "app.restart", "params": {"app_id": "x", "reason": "y"}, "requested_by": HERMES}
    assert rm.narrowest_rule(action, rm.RememberChoice(unpin=["reason"]), NOW) == \
        rm.narrowest_rule(action, rm.RememberChoice(open=["reason"]), NOW)
    with pytest.raises(ValueError, match="open names parameters this request does not have"):
        rm.narrowest_rule(action, rm.RememberChoice(open=["nope"]), NOW)


def test_the_phone_key_refuses_a_rule_with_an_open_key_or_without_open_keys():
    action = {"id": "a", "type": "os.update.check", "params": {"app_id": "x"}, "requested_by": HERMES}
    rule = rm.narrowest_rule(action, rm.RememberChoice(), NOW)
    assert rm.phone_key_refusal(rule, action) is None
    for allow in ({**rule["allow"], "open": ["other"]}, {k: v for k, v in rule["allow"].items() if k != "open"}):
        assert rm.phone_key_refusal({**rule, "allow": allow}, action) is not None, allow


@pytest.mark.rules_may_fire
def test_open_keys_are_checked_when_a_rule_is_made(client, clock):
    base = {"types": ["app.restart"], "requested_by": ["automation:update-policy"],
            "params": {"app_id": {"const": "whoami"}}}
    for bad in (["app_id"], ["reason", "reason"], ["Bad-Name"]):
        body = {"allow": {**base, "open": bad}, "limits": {"per_day": 3}, "expires_at": iso(clock.now + timedelta(days=30))}
        assert client.post("/v1/approval-policies", json=body, headers=OWNER).status_code == 422, bad
    body = {"allow": {**base, "open": []}, "limits": {"per_day": 3}, "expires_at": iso(clock.now + timedelta(days=30))}
    r = client.post("/v1/approval-policies", json=body, headers=OWNER)
    assert r.status_code == 201, r.text
    assert r.json()["allow"]["open"] == []
    # a rule written without open keys keeps its old shape (no "open": null stored or shown)
    del body["allow"]["open"]
    r = client.post("/v1/approval-policies", json=body, headers=OWNER)
    assert r.status_code == 201 and "open" not in r.json()["allow"]


def _body(**allow) -> PolicyBody:
    return PolicyBody.model_validate({"allow": {"types": ["app.restart"], "requested_by": ["agent:hermes"], **allow},
                                      "limits": {"per_day": 3}, "expires_at": "2027-01-01T00:00:00Z"})


@pytest.mark.parametrize("old, new, direction", [
    ({"params": {}, "open": []}, {"params": {"app_id": {"const": "x"}}, "open": []}, "widen"),  # pinned key let in
    ({"params": {}, "open": []}, {"params": {}, "open": ["app_id"]}, "widen"),
    ({"params": {}, "open": ["app_id"]}, {"params": {}, "open": []}, "narrow"),
    ({"params": {}, "open": []}, {"params": {}}, "widen"),  # dropping open keys reopens every parameter
    ({"params": {}}, {"params": {}, "open": []}, "narrow"),  # closing a hand-written rule
    ({"params": {}, "open": ["app_id"]}, {"params": {"app_id": {"const": "x"}}, "open": []}, "narrow"),
])
def test_editing_open_keys_is_classified_safely(old, new, direction):
    assert PolicyService.classify(_body(**old), _body(**new))[0] == direction


def test_closed_keys_ok_reads_a_rule_without_open_as_before():
    assert closed_keys_ok({"params": {}}, {"anything": 1})
    assert not closed_keys_ok({"params": {}, "open": []}, {"anything": 1})
    assert Allow(types=["t"], requested_by=["agent:a"]).dump() == {"types": ["t"], "requested_by": ["agent:a"], "params": {}}


def test_migration_closes_legacy_remembered_rules_and_leaves_hand_written_ones(client, clock):
    eng = create_engine("sqlite://")
    with eng.begin() as c:
        c.execute(text("CREATE TABLE automation_policies (id VARCHAR(40), revision INT, allow JSON, created_from VARCHAR(64))"))
        rows = {"remembered_bare": ('{"types": ["app.restart"], "requested_by": ["agent:hermes"], "params": {}}', "act_1"),
                "remembered_pinned": ('{"types": ["app.restart"], "requested_by": ["agent:hermes"], '
                                      '"params": {"app_id": {"const": "whoami"}}}', "act_2"),
                "already_open": ('{"types": ["app.restart"], "requested_by": ["agent:hermes"], "params": {}, '
                                 '"open": ["app_id"]}', "act_3"),
                "hand_written": ('{"types": ["app.restart"], "requested_by": ["agent:hermes"], "params": {}}', None)}
        for pid, (allow, made_from) in rows.items():
            c.execute(text("INSERT INTO automation_policies VALUES (:i, 1, :a, :f)"), {"i": pid, "a": allow, "f": made_from})
        astore._automation_v4(c)
        import json
        out = {pid: (json.loads(a) if isinstance(a, str) else a, rev)
               for pid, a, rev in c.execute(text("SELECT id, allow, revision FROM automation_policies")).all()}
    assert out["remembered_bare"][0]["open"] == [] and out["remembered_bare"][1] == 2
    assert out["remembered_pinned"][0] == {"types": ["app.restart"], "requested_by": ["agent:hermes"],
                                           "params": {"app_id": {"const": "whoami"}}, "open": []}
    assert out["already_open"] == ({"types": ["app.restart"], "requested_by": ["agent:hermes"], "params": {},
                                    "open": ["app_id"]}, 1)
    assert "open" not in out["hand_written"][0] and out["hand_written"][1] == 1

    # and the closed legacy rule now covers only parameterless requests through the live matcher
    repo = client.app.state.automation.repo
    repo.add_policy(id="pol_legacy", name=None, per_day=5, window_id=None, expires_at=clock.now + timedelta(days=5),
                    allow=out["remembered_bare"][0], created_by={"id": "owner"}, created_at=clock.now,
                    created_from="act_1")
    assert verdict(client, clock, {}).outcome == "auto_approved"
    assert verdict(client, clock, {"app_id": "whoami"}).outcome == "needs_approval"
