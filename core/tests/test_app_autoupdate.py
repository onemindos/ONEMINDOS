# SPDX-License-Identifier: Apache-2.0
"""Update apps automatically from the OneMind catalogue (app pipeline step 4, appstore/autoupdate.py).

The switch makes one standing approval through the owner's step-up; only apps the catalogue marks `auto: true` are
covered; the update runs in the window with the release kept for rollback; the health watch (pods and the manifest's
health path) rolls a failed update back by itself; the owner gets one notice per update; agents cannot turn it on."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import pytest
import yaml

from conftest import ADULT, AGENT, OWNER, action_body, make_client
from onemind_core.appstore.autoupdate import APP_HEALTH, MARKET_WATCH, RULE_NAME, updates_of
from onemind_core.automation.policies import AUTO_UPDATE_RULE

APP = "uptime-kuma"
NIGHT = datetime(2026, 11, 12, 2, 30, tzinfo=UTC)  # inside win_nightly (02:00-05:00 UTC)
KEY = {"Idempotency-Key": "autoupdate-test"}


def manifest(settings, app_id=APP, *, version=None, auto=None, health=None, volumes=None, tier=None,
             released: datetime | None = None):
    path = settings.apps_dir / app_id / "onemind.app.yaml"
    doc = yaml.safe_load(path.read_text())
    if version is not None:
        doc["metadata"]["version"] = version
    if released is not None:
        doc["metadata"]["upstream"] = {"release": f"v{doc['metadata']['version']}",
                                       "released_at": released.isoformat().replace("+00:00", "Z")}
    if tier is not None:
        doc["metadata"]["tier"] = tier
    if auto is not None or health or volumes:
        updates = {"channel": "stable", "automerge": "none"}
        if auto is not None:
            updates["auto"] = auto
        if health:
            updates["health"] = {"path": health}
        if volumes:
            updates["dataVolumes"] = volumes
        doc["spec"]["updates"] = updates
    path.write_text(yaml.safe_dump(doc))


def install(c, clock, app_id=APP, key="inst"):
    r = c.post("/v1/actions", json=action_body(clock, app_id, key=key), headers=OWNER)
    assert r.status_code == 201, r.text
    ok = c.post(f"/v1/actions/{r.json()['id']}/approve", headers=OWNER)
    assert ok.json()["state"] == "succeeded", ok.text


def turn(c, on: bool, headers=OWNER):
    return c.put("/v1/update-policy/auto-update", json={"on": on}, headers={**headers, **KEY})


def audit(settings):
    return [json.loads(x) for x in settings.audit_path.read_text().splitlines()]


def events(settings, name):
    return [e for e in audit(settings) if e["event"] == name]


def actions(c, type_):
    return [a for a in c.get("/v1/actions", headers=OWNER).json() if a["type"] == type_]


class FakeMonitoring:
    def __init__(self):
        self.since = None

    def not_ready_since(self, app_id):
        return self.since


class Route:
    host, port = "web.app-uptime-kuma.svc", 3001


class FakeProxy:
    def route_for(self, app_id):
        return Route()


def ready_to_update(c, clock, settings, **extra):
    """Install the app, mark it auto, offer a patch released three days ago, and stand inside the window."""
    manifest(settings, auto=True, **extra)
    install(c, clock)
    clock.now = NIGHT
    manifest(settings, version="2.0.3", released=NIGHT - timedelta(days=3))


# ---- the switch ------------------------------------------------------------------------------------


def test_off_by_default_and_only_an_owner_may_turn_it_on(client, settings, clock):
    manifest(settings, auto=True)
    install(client, clock)
    r = client.get("/v1/update-policy/auto-update", headers=ADULT)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["on"] is False and body["policy_id"] is None and body["window"]["id"] == "win_nightly"
    assert {a["app_id"]: (a["eligible"], a["reason"]) for a in body["apps"]} == {APP: (True, None)}
    assert body["text"] and "rolled back" in " ".join(body["text"])
    for who in (AGENT, ADULT):
        assert turn(client, True, who).status_code == 403
    assert client.get("/v1/approval-policies", headers=OWNER).json() == []
    assert any(e["event"] == "authz.denied" for e in audit(settings))


def test_without_a_passkey_or_password_proof_nothing_is_loosened(client):
    # F-8 as amended by D-046: the rule is a loosening; a box with no owner proof refuses to make it.
    r = turn(client, True)
    assert r.status_code == 409 and r.json()["reason"] == "no_owner_passkey"


def test_turning_it_on_makes_one_visible_revocable_rule_and_moves_the_watchers_to_auto(settings, clock, monkeypatch):
    from onemind_core.routers import permissions

    monkeypatch.setattr(permissions, "owner_has_passkey", lambda app: True)  # household default stays Always ask
    with make_client(settings, clock) as c:
        r = turn(c, True)
        assert r.status_code == 200, r.text
        assert r.json()["on"] is True and r.json()["expires_at"]  # a static token is no proven key: 180 days
        rules = c.get("/v1/approval-policies", headers=OWNER).json()
        assert len(rules) == 1
        rule = rules[0]
        assert rule["name"] == RULE_NAME and rule["created_from"] == AUTO_UPDATE_RULE
        assert rule["allow"] == {"types": ["app.update", "app.rollback"], "requested_by": [MARKET_WATCH, APP_HEALTH],
                                 "params": {}, "open": ["app_id"]}
        assert rule["window_id"] == "win_nightly" and rule["lapse_unused_days"] is None
        modes = c.app.state.permissions.modes
        assert modes.effective(MARKET_WATCH) == "auto" and modes.effective(APP_HEALTH) == "auto"
        assert turn(c, True).json()["policy_id"] == rule["id"]  # on again: the same rule
        # Off: the rule is revoked (still listed in its history) and the watchers go back to Always ask.
        off = turn(c, False)
        assert off.status_code == 200 and off.json()["on"] is False
        assert c.get("/v1/approval-policies", headers=OWNER).json() == []  # no longer in force
        assert c.app.state.automation.repo.get_policy(rule["id"])["state"] == "revoked"  # its history stays
        assert modes.effective(MARKET_WATCH) == "ask" and modes.effective(APP_HEALTH) == "ask"
    assert [e["event"] for e in audit(settings) if e["event"].startswith("app.autoupdate.")] == \
        ["app.autoupdate.on", "app.autoupdate.off"]


def test_only_this_switch_can_make_the_marked_rule(client):
    # created_from is not a field of the create body: nobody can hand-write an auto-update rule through the API.
    body = {"allow": {"types": ["app.update"], "requested_by": [MARKET_WATCH]}, "limits": {"per_day": 1},
            "window_id": "win_nightly", "expires_at": "2026-12-01T00:00:00Z", "created_from": AUTO_UPDATE_RULE}
    assert client.post("/v1/approval-policies", json=body, headers=OWNER).status_code == 422


# ---- one update, start to end --------------------------------------------------------------------------


@pytest.mark.rules_may_fire
def test_an_auto_app_updates_in_the_window_and_a_healthy_update_is_told_once(settings, clock):
    with make_client(settings, clock) as c:
        ready_to_update(c, clock, settings)
        clock.now = NIGHT.replace(hour=12)  # outside the window: the watch waits instead of filing
        assert turn(c, True).status_code == 200
        out = c.post("/v1/market/updates/propose", headers=OWNER).json()
        assert out["filed"] == [] and out["skipped"] == [
            {"app_id": APP, "reason": "waits for automatic update (outside_window)"}]
        assert c.app.state.app_autoupdate.tick() is None
        clock.now = NIGHT
        out = c.app.state.app_autoupdate.tick()
        assert [f["app_id"] for f in out["filed"]] == [APP]
        upd = actions(c, "app.update")[0]
        assert upd["state"] == "succeeded" and upd["requested_by"]["id"] == MARKET_WATCH
        assert upd["approved_by"].startswith("policy:")
        svc = c.app.state.app_releases
        mon = FakeMonitoring()
        svc._monitoring = lambda: mon
        assert svc.check(APP) is None  # not yet the owner's 10 minutes
        clock.advance(11 * 60)
        assert svc.check(APP) == "confirmed"
        assert svc.check(APP) is None  # once per update
        assert not actions(c, "app.rollback")
        inbox = c.get("/v1/notifications", headers=OWNER).json()
    done = events(settings, "app.auto_updated")
    assert len(done) == 1 and done[0]["data"]["payload"]["to_version"] == "2.0.3"
    titles = [n["title"] for n in (inbox if isinstance(inbox, list) else inbox.get("items", []))]
    assert "Uptime Kuma updated to 2.0.3" in titles
    assert not [t for t in titles if t.startswith(("Done:", "Failed:", "Approved by your rule")) and "2.0.3" in t]


@pytest.mark.rules_may_fire
def test_an_update_that_fails_its_health_path_is_rolled_back_by_itself_and_said_why(settings, clock):
    with make_client(settings, clock) as c:
        ready_to_update(c, clock, settings, health="/alive")
        turn(c, True)
        c.app.state.app_autoupdate.tick()
        assert actions(c, "app.update")[0]["state"] == "succeeded"
        auto = c.app.state.app_autoupdate
        auto._proxy = lambda: FakeProxy()
        probed = []
        auto.http = lambda host, port, path: probed.append((host, port, path)) or 500
        svc = c.app.state.app_releases
        svc._monitoring = lambda: FakeMonitoring()  # the pods are ready; only the health path fails
        assert svc.check(APP) is None
        clock.advance(11 * 60)
        assert svc.check(APP) == "requested"
        assert probed[0] == (Route.host, Route.port, "/alive")
        rb = actions(c, "app.rollback")
        assert len(rb) == 1 and rb[0]["state"] == "succeeded" and rb[0]["requested_by"]["id"] == APP_HEALTH
        assert "restore_data" not in rb[0]["params"]  # code and settings only: the data stays
        rels = c.get(f"/v1/apps/{APP}/releases", headers=OWNER).json()["releases"]
        assert [r["version"] for r in rels if r["current"]] == ["2.0.2"]
    back = events(settings, "app.auto_update_rolled_back")
    assert len(back) == 1
    payload = back[0]["data"]["payload"]
    assert (payload["from_version"], payload["to_version"]) == ("2.0.3", "2.0.2")
    assert "/alive answered 500" in payload["why"]
    assert not events(settings, "app.rollback_suggested")  # no second alert for the same update


@pytest.mark.rules_may_fire
def test_pods_not_ready_also_roll_back_even_when_the_owner_setting_is_notify(settings, clock):
    with make_client(settings, clock) as c:
        ready_to_update(c, clock, settings)
        turn(c, True)
        c.app.state.app_autoupdate.tick()
        mon = FakeMonitoring()
        c.app.state.app_releases._monitoring = lambda: mon
        clock.advance(60)
        mon.since = clock.now
        clock.advance(11 * 60)
        assert c.get("/v1/update-policy", headers=OWNER).json()["after_update_unhealthy"] == "notify"
        assert c.app.state.app_releases.check(APP) == "requested"
        assert actions(c, "app.rollback")[0]["state"] == "succeeded"
    assert "pods were not ready" in events(settings, "app.auto_update_rolled_back")[0]["data"]["payload"]["why"]


# ---- what it never covers ---------------------------------------------------------------------------------


@pytest.mark.rules_may_fire
def test_an_app_without_auto_still_waits_for_the_owner(settings, clock):
    with make_client(settings, clock) as c:
        install(c, clock)  # no spec.updates.auto
        clock.now = NIGHT
        manifest(settings, version="2.0.3", released=NIGHT - timedelta(days=3))
        turn(c, True)
        assert c.get("/v1/update-policy/auto-update", headers=OWNER).json()["apps"][0]["reason"] == "not_marked_auto"
        assert c.app.state.app_autoupdate.tick() is None
        out = c.post("/v1/market/updates/propose", headers=OWNER).json()
        assert [f["state"] for f in out["filed"]] == ["awaiting_approval"]


@pytest.mark.rules_may_fire
def test_held_back_updates_wait_for_the_owner_and_a_cool_off_waits_to_be_filed(settings, clock):
    with make_client(settings, clock) as c:
        ready_to_update(c, clock, settings)
        turn(c, True)
        auto = c.app.state.app_autoupdate
        manifest(settings, version="3.0.0", released=NIGHT - timedelta(days=3))
        assert auto.update_problem(APP, clock.now) == "major_update"  # same major only (the owner's policy)
        manifest(settings, version="2.0.3", released=NIGHT - timedelta(hours=1))
        assert auto.update_problem(APP, clock.now) == "cool_off"
        out = c.post("/v1/market/updates/propose", headers=OWNER).json()
        assert out["filed"] == [] and "cool_off" in out["skipped"][0]["reason"]
        manifest(settings, version="2.0.3", released=NIGHT - timedelta(days=3), tier="blocked")
        assert auto.update_problem(APP, clock.now) == "tier_blocked"  # a blocked tier is never lifted


@pytest.mark.rules_may_fire
def test_declared_data_volumes_need_a_snapshot_first(settings, clock):
    with make_client(settings, clock) as c:
        ready_to_update(c, clock, settings, volumes=["data"])
        turn(c, True)
        # No backup agent in this gateway: no snapshot can be taken, so the rule does not cover it.
        assert c.app.state.app_autoupdate.update_problem(APP, clock.now) == "no_data_snapshot"
        out = c.app.state.app_autoupdate.tick()
        assert [f["state"] for f in out["filed"]] == ["awaiting_approval"]


@pytest.mark.rules_may_fire
def test_the_rule_covers_only_its_two_watchers_and_code_only_rollbacks_of_its_own_updates(settings, clock):
    with make_client(settings, clock) as c:
        ready_to_update(c, clock, settings)
        turn(c, True)
        auto = c.app.state.app_autoupdate
        agent = {"id": "agent:hermes", "kind": "agent"}
        assert auto.gate("app.update", {"app_id": APP}, agent, clock.now) == "not_the_catalogue_watch"
        assert auto.gate("app.update", {"app_id": APP}, {"id": MARKET_WATCH, "kind": "automation"}, clock.now) is None
        assert auto.gate("app.remove", {"app_id": APP}, {"id": MARKET_WATCH, "kind": "automation"}, clock.now) \
            == "not_an_app_update"
        health = {"id": APP_HEALTH, "kind": "automation"}
        assert auto.gate("app.rollback", {"app_id": APP, "restore_data": True}, health, clock.now) \
            == "rollback_not_code_only"
        # The running release was installed by the owner, not by the rule: its rollback is not covered.
        assert auto.gate("app.rollback", {"app_id": APP}, health, clock.now) == "not_an_automatic_update"
        # An owner-approved update is not an automatic one either.
        r = c.post("/v1/actions", json=action_body(clock, APP, type_="app.update", key="by-hand"), headers=OWNER)
        assert c.post(f"/v1/actions/{r.json()['id']}/approve", headers=OWNER).json()["state"] == "succeeded"
        assert auto.gate("app.rollback", {"app_id": APP}, health, clock.now) == "not_an_automatic_update"


@pytest.mark.rules_may_fire
def test_after_turning_it_off_updates_wait_for_the_owner_again(settings, clock):
    with make_client(settings, clock) as c:
        ready_to_update(c, clock, settings)
        turn(c, True)
        turn(c, False)
        out = c.post("/v1/market/updates/propose", headers=OWNER).json()
        assert [f["state"] for f in out["filed"]] == ["awaiting_approval"]


def test_catalogue_facts_come_from_the_signed_index_for_channel_apps(tmp_path, monkeypatch):
    from onemind_core.appstore import autoupdate

    class Entry:
        id = "vaultwarden"
        manifest = {"spec": {"updates": {"auto": True}}}  # a channel app's facts come from the index, not here

    assert updates_of(Entry, "image", None) == {"auto": True, "health": None, "dataVolumes": []}
    assert updates_of(Entry, None, None) is None  # not signed for this box
    release = tmp_path / "releases" / "2026.1"
    release.mkdir(parents=True)
    monkeypatch.setattr(autoupdate, "release_of", lambda _dir, _entry: release)
    (release / "index.json").write_text(json.dumps({"apps": {"vaultwarden": {"state": "listed", "updates": {
        "auto": True, "health": {"path": "/alive"}, "dataVolumes": ["vaultwarden-data"]}}}}))
    assert updates_of(Entry, "channel", tmp_path) == {"auto": True, "health": "/alive",
                                                      "dataVolumes": ["vaultwarden-data"]}
    (release / "index.json").write_text(json.dumps({"apps": {"vaultwarden": {"state": "listed"}}}))
    assert updates_of(Entry, "channel", tmp_path)["auto"] is False  # a release built before carries none: not auto


@pytest.mark.rules_may_fire
def test_an_ended_rule_shows_off_and_turning_it_on_again_renews_it(client, clock):
    first = turn(client, True).json()
    assert first["on"] is True
    clock.now += timedelta(days=181)  # past the 180 days a rule without a proven key lasts
    ended = client.get("/v1/update-policy/auto-update", headers=OWNER).json()
    assert ended["on"] is False and ended["state"] == "expired"
    again = turn(client, True).json()
    assert again["on"] is True and again["policy_id"] != first["policy_id"]
