# SPDX-License-Identifier: Apache-2.0
"""WO-03: an owner's "never" also covers changing an app's secret settings, through the web route.

The gap 5 test of the permission proof checks the action service. These go through POST /v1/apps/{id}/secrets,
where a refused change must also leave no secret value waiting on the box.
"""

from __future__ import annotations

import pytest

from conftest import OWNER
from onemind_core.auth import Principal
from test_secrets import APP, CRED, INTERNAL, NEW_KEY, audit_lines, everything_the_gateway_wrote, installed, sealed_for, stored

SECOND_OWNER = Principal("owner2", "person", "owner")


def _deny(client, principal="person:owner", action_type=None, tier=None) -> str:
    return client.app.state.permissions.denies.add(SECOND_OWNER, "owner2", principal, action_type, tier, "test")["id"]


def _change(client):
    body = {"sealed": sealed_for(client, {CRED: {"PROVIDER_API_KEY": NEW_KEY}}), "generate": [f"{INTERNAL}/SESSION_SECRET"]}
    return client.post(f"/v1/apps/{APP}/secrets", json=body, headers=OWNER)


def _configures(client) -> list[dict]:
    return [a for a in client.get("/v1/actions", headers=OWNER).json() if a["type"] == "app.configure"]


@pytest.mark.parametrize("deny", ({"tier": "T1"}, {"action_type": "app.configure"}), ids=("tier", "type"))
def test_a_denied_change_is_refused_written_down_and_leaves_nothing_behind(client, clock, settings, deny):
    installed(client, clock)
    deny_id = _deny(client, **deny)
    r = _change(client)
    assert (r.status_code, r.json()["error"], r.json()["reason"]) == (403, "permission_denied", "denied_by_rule")
    line = audit_lines(settings)[-1]
    assert line["event"] == "authz.denied"
    assert {k: line["data"][k] for k in ("attempted", "reason", "step", "deny_id")} == {
        "attempted": "request app.configure", "reason": "denied_by_rule", "step": 3, "deny_id": deny_id}
    assert _configures(client) == []
    assert stored(client)[1] == []  # no secret value waits on the box
    assert NEW_KEY not in everything_the_gateway_wrote(client, settings)


def test_without_a_matching_deny_the_change_waits_for_an_owner_as_before(client, clock):
    installed(client, clock)
    _deny(client, principal="person:someone-else", tier="T1")
    _deny(client, action_type="app.restart")
    r = _change(client)
    assert r.status_code == 202 and r.json()["state"] == "awaiting_approval", r.text
    assert len(stored(client)[1]) == 2
    done = client.post(f"/v1/actions/{r.json()['id']}/approve", headers=OWNER)
    assert done.status_code == 200 and done.json()["state"] == "succeeded", done.text


def test_a_change_already_waiting_can_still_be_read_back_after_a_deny(client, clock):
    """The same order as every other request: a repeat returns the stored request, and only a new one is judged."""
    installed(client, clock)
    body = {"generate": [f"{INTERNAL}/SESSION_SECRET"]}
    headers = {**OWNER, "Idempotency-Key": "wo-03-repeat"}
    first = client.post(f"/v1/apps/{APP}/secrets", json=body, headers=headers)
    assert first.status_code == 202, first.text
    _deny(client, tier="T1")
    again = client.post(f"/v1/apps/{APP}/secrets", json=body, headers=headers)
    assert again.status_code == 200 and again.json()["id"] == first.json()["id"]
    assert _change(client).status_code == 403
