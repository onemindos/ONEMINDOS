# SPDX-License-Identifier: Apache-2.0
"""#186 E2 broker: a host grant is pending until an owner approves it, and revocation removes it."""

from __future__ import annotations

import pytest

from conftest import ADULT, AGENT, GUEST, OWNER, OWNER_BOUND, ScriptedExecutor, action_body, make_client, owner_approve
from onemind_core.automation import registry
from onemind_core.executors import ExecResult
from onemind_core.hostgrants.kinds import NO_HOST, HostAllowance

PATH = "/v1/host-grants"


def body(clock, key="g1", **over):
    out = {"app_id": "uptime-kuma", "kind": "device", "device_class": "usb-serial", "path": "/dev/ttyACM0",
           "reason": "Z-Wave stick", "idempotency_key": key, "expires_at": action_body(clock)["expires_at"]}
    out.update(over)
    return {k: v for k, v in out.items() if v is not None}


def approve(client, action_id, headers=OWNER_BOUND):
    return owner_approve(client, action_id, headers=headers)



def test_a_grant_waits_for_the_owner_and_then_allows_exactly_that_node(client, clock):
    broker = client.app.state.host_grants
    r = client.post(PATH + "/requests", json=body(clock), headers=OWNER)
    assert r.status_code == 202, r.text
    action = r.json()
    assert action["type"] == "host.grant" and action["state"] == "awaiting_approval"
    assert action["params"] == {"app_id": "uptime-kuma", "kind": "device", "device_class": "usb-serial",
                                "path": "/dev/ttyACM0", "reason": "Z-Wave stick"}
    assert broker.allowance("uptime-kuma") == NO_HOST
    assert approve(client, action["id"]).json()["state"] == "succeeded"
    assert broker.allowance("uptime-kuma") == HostAllowance(frozenset({"/dev/ttyACM0"}))
    assert broker.allowance("whoami") == NO_HOST  # another app gets nothing from it
    [grant] = client.get(PATH, headers=OWNER).json()["grants"]
    assert grant["approved_by"] and grant["action_id"] == action["id"]
    assert client.get(PATH, params={"app_id": "whoami"}, headers=OWNER).json() == {"grants": []}


@pytest.mark.parametrize("headers", [AGENT, ADULT, GUEST])
def test_only_an_owner_approves_reads_or_revokes(client, clock, headers):
    filed = client.post(PATH + "/requests", json=body(clock), headers=OWNER).json()
    assert approve(client, filed["id"], headers).status_code == 403
    assert client.get(PATH, headers=headers).status_code == 403
    approve(client, filed["id"])
    gid = client.get(PATH, headers=OWNER).json()["grants"][0]["id"]
    assert client.post(f"{PATH}/{gid}/revoke", headers=headers).status_code == 403
    assert client.app.state.host_grants.allowance("uptime-kuma").device_paths == {"/dev/ttyACM0"}


def test_people_who_are_not_owners_cannot_file_and_nobody_unauthenticated_can(client, clock):
    assert client.post(PATH + "/requests", json=body(clock), headers=GUEST).status_code == 403
    assert client.post(PATH + "/requests", json=body(clock), headers={}).status_code == 401
    assert client.post(PATH + "/requests", json=body(clock, key="a"), headers=AGENT).status_code == 202


@pytest.mark.parametrize("over", [
    {"path": "/dev/sda"}, {"device_class": None}, {"kind": "privileged"}, {"kind": "host-network"},
    {"kind": "gpu", "device_class": None, "path": "/dev/dri"}, {"reason": "  "}, {"extra": True},
    {"path": "/dev/serial/by-id/../../sda"},
])
def test_a_request_names_exactly_one_allowed_thing(client, clock, over):
    r = client.post(PATH + "/requests", json=body(clock, **over), headers=OWNER)
    assert r.status_code == 422, r.text


def test_unknown_app_community_tier_and_duplicates_are_refused(client, clock):
    assert client.post(PATH + "/requests", json=body(clock, app_id="no-such-app"), headers=OWNER).status_code == 404
    community = client.post(PATH + "/requests", json=body(clock, app_id="vault-like"), headers=OWNER)
    assert community.status_code == 409 and "Z-21" in community.json()["message"]
    first = client.post(PATH + "/requests", json=body(clock), headers=OWNER)
    replay = client.post(PATH + "/requests", json=body(clock), headers=OWNER)
    assert first.json()["id"] == replay.json()["id"]
    approve(client, first.json()["id"])
    assert client.post(PATH + "/requests", json=body(clock, key="g2"), headers=OWNER).status_code == 409


def test_revocation_is_final_for_requests_filed_before_it(client, clock):
    early = client.post(PATH + "/requests", json=body(clock, key="early"), headers=AGENT).json()
    first = client.post(PATH + "/requests", json=body(clock, key="first"), headers=OWNER).json()
    approve(client, first["id"])
    gid = client.get(PATH, headers=OWNER).json()["grants"][0]["id"]
    clock.advance(1)
    assert client.post(f"{PATH}/{gid}/revoke", headers=OWNER).json()["active"] is False
    assert client.app.state.host_grants.allowance("uptime-kuma") == NO_HOST
    stale = approve(client, early["id"])
    assert stale.status_code == 409 and stale.json()["error"] == "stale_precondition"
    clock.advance(1)
    again = client.post(PATH + "/requests", json=body(clock, key="again"), headers=OWNER).json()
    assert approve(client, again["id"]).json()["state"] == "succeeded"


def test_no_standing_approval_or_unapproved_run_activates_a_grant(client, clock):
    assert registry.policy_may_cover("host.grant", {}) is not None
    broker = client.app.state.host_grants
    filed = client.post(PATH + "/requests", json=body(clock), headers=AGENT).json()
    results = []
    broker.activate(broker.gw.repo.get(filed["id"]), results.append)  # still awaiting approval
    assert results[0].outcome == "failed" and broker.allowance("uptime-kuma") == NO_HOST


def test_revoking_an_unknown_grant_is_404(client):
    assert client.post(f"{PATH}/hg_unknown/revoke", headers=OWNER).status_code == 404


# ---- a revocation takes effect on the running app (endpoint audit, QUALITY-m-z #3) ------------------
def _install(client, clock, key="inst"):
    r = client.post("/v1/actions", json=action_body(clock, key=key), headers=OWNER)
    assert r.status_code == 201, r.text
    ok = client.post(f"/v1/actions/{r.json()['id']}/approve", headers=OWNER)
    assert ok.json()["state"] == "succeeded", ok.text


def _lifecycle(client, clock, type_, key):
    return client.post("/v1/actions", json=action_body(clock, type_=type_, key=key), headers=OWNER)


def _grant(client, clock, key="g1"):
    filed = client.post(PATH + "/requests", json=body(clock, key=key), headers=OWNER).json()
    assert approve(client, filed["id"]).json()["state"] == "succeeded"
    return client.get(PATH, headers=OWNER).json()["grants"][0]["id"]


def _status(client, app_id="uptime-kuma"):
    state = client.app.state.host_grants.gw.actions.repo.get_app_state(app_id)
    return state.status if state else None


def _audit(settings, event):
    import json
    return [json.loads(x) for x in settings.audit_path.read_text().splitlines() if f'"{event}"' in x]


def test_revoking_redeploys_the_running_app_without_the_grant(client, clock, executor, settings):
    _install(client, clock)
    gid = _grant(client, clock)
    executor.calls.clear()
    clock.advance(1)
    r = client.post(f"{PATH}/{gid}/revoke", headers=OWNER)
    assert r.status_code == 200, r.text
    assert r.json()["active"] is False and r.json()["enforcement"] == "redeployed"
    assert r.json()["enforced_at"] is not None
    assert executor.calls == [("app.update", "uptime-kuma")]  # re-rendered under the reduced allowance
    assert _status(client) == "installed"
    [event] = _audit(settings, "hostgrant.enforced")
    assert event["data"] == {"id": gid, "app_id": "uptime-kuma", "how": "redeployed", "message": "scripted succeeded"}


class _NeedsTheGrant(ScriptedExecutor):
    """The re-render is refused: the app's manifests ask for the device it no longer has."""

    def run(self, action_type, app, agent=None, ctx=None):
        self.calls.append((action_type, app.id))
        if action_type == "app.update" and self.refuse:
            return ExecResult("failed", "the install sandbox refused the render", violations=[{"rule": "F-04"}])
        return ExecResult("succeeded", f"scripted {action_type}")


def test_an_app_that_cannot_run_without_the_grant_is_stopped(settings, clock):
    ex = _NeedsTheGrant()
    ex.refuse = False
    with make_client(settings, clock, ex) as c:
        _install(c, clock)
        gid = _grant(c, clock)
        ex.calls.clear()
        ex.refuse = True
        clock.advance(1)
        r = c.post(f"{PATH}/{gid}/revoke", headers=OWNER)
        assert r.status_code == 200 and r.json()["enforcement"] == "stopped", r.text
        assert ex.calls == [("app.update", "uptime-kuma"), ("app.stop", "uptime-kuma")]
        assert _status(c) == "stopped"
        assert [e["data"]["how"] for e in _audit(settings, "hostgrant.enforced")] == ["stopped"]
        # Starting it again would scale up the old render that still names the device: refused.
        start = _lifecycle(c, clock, "app.start", "st")
        assert start.status_code == 409 and start.json()["reason"] == "host_grant_revoked", start.text


def test_a_stopped_app_never_starts_on_the_render_that_had_the_grant(client, clock, executor):
    _install(client, clock)
    gid = _grant(client, clock)
    stop = _lifecycle(client, clock, "app.stop", "s")
    assert client.post(f"/v1/actions/{stop.json()['id']}/approve", headers=OWNER).json()["state"] == "succeeded"
    executor.calls.clear()
    clock.advance(1)
    r = client.post(f"{PATH}/{gid}/revoke", headers=OWNER)
    assert r.json()["enforcement"] == "due" and r.json()["enforced_at"] is None
    assert executor.calls == []  # nothing runs; nothing is started just to re-render it
    for type_ in ("app.start", "app.restart"):
        refused = _lifecycle(client, clock, type_, type_)
        assert refused.status_code == 409, refused.text
    # Removing it (data kept) ends the old render; a fresh install renders without the grant.
    rm = _lifecycle(client, clock, "app.remove", "rm")
    assert client.post(f"/v1/actions/{rm.json()['id']}/approve", headers=OWNER).json()["state"] == "succeeded"
    assert client.get(PATH, headers=OWNER).json()["grants"][0]["enforced_at"] is not None


def test_revoking_a_grant_of_an_app_that_is_not_installed_runs_nothing(client, clock, executor):
    gid = _grant(client, clock)
    executor.calls.clear()
    clock.advance(1)
    r = client.post(f"{PATH}/{gid}/revoke", headers=OWNER)
    assert r.json()["enforcement"] == "not_running" and executor.calls == []
