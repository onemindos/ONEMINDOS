# SPDX-License-Identifier: Apache-2.0
"""kit.install (appstore/kitinstall.py): every app of a kit under one approval, from real kit files, the real
catalogue and the real action service. Plan composition, the re-check at approval, the undo after a partial
failure and the fingerprint over every member."""

from __future__ import annotations

import json
from datetime import timedelta

import pytest
import yaml

from conftest import ADULT, AGENT, GUEST, OWNER_BOUND, action_body, make_client, owner_approve, write_scan
from onemind_core.executors import ExecResult, NoopExecutor

FIRST, SECOND = "uptime-kuma", "whoami"


class PerApp(NoopExecutor):
    """Runs like the no-op executor, except the steps named in `fail` ((type, app id) -> outcome)."""

    def __init__(self, fail=None):
        super().__init__()
        self.fail = dict(fail or {})
        self.calls: list[tuple[str, str]] = []

    def run(self, action_type, app, agent=None, ctx=None):
        self.calls.append((action_type, app.id))
        if (action_type, app.id) in self.fail:
            return ExecResult(self.fail[(action_type, app.id)], f"scripted {self.fail[(action_type, app.id)]}")
        return super().run(action_type, app, agent, ctx)


def put_kit(settings, apps=(FIRST, SECOND), kit_id="home-kit"):
    d = settings.apps_dir / "_bundles" / kit_id
    d.mkdir(parents=True, exist_ok=True)
    (d / "bundle.json").write_text(json.dumps({"id": kit_id, "name": "Home kit", "description": "d",
                                               "apps": [{"id": a, "why": f"for {a}"} for a in apps]}))


@pytest.fixture
def kit_client(settings, clock):
    def make(executor=None):
        c = make_client(settings, clock, executor or PerApp())
        c.__enter__()
        c.app.state.actions.spawn = lambda fn: fn()  # the kit runs on a worker thread on a box
        made.append(c)
        return c

    made: list = []
    yield make
    for c in made:
        c.__exit__(None, None, None)


def file_kit(c, kit_id="home-kit", who=OWNER_BOUND, **body):
    return c.post(f"/v1/kits/{kit_id}/install", headers=who, json=body or None)


def status(c, app_id):
    return c.get(f"/v1/apps/{app_id}", headers=OWNER_BOUND).json()["status"]


def audit(settings):
    return [json.loads(x) for x in settings.audit_path.read_text().splitlines()]


# ---- plan composition -----------------------------------------------------------------------------------------


def test_the_plan_lists_every_app_with_its_own_plan_and_risk(settings, kit_client):
    put_kit(settings)
    c = kit_client()
    r = file_kit(c)
    assert r.status_code == 202, r.text
    a = r.json()
    assert (a["type"], a["state"], a["risk"]) == ("kit.install", "awaiting_approval", "sensitive")
    plan = a["plan"]
    assert [m["app_id"] for m in plan["apps"]] == [FIRST, SECOND]
    for m in plan["apps"]:
        single = c.get(f"/v1/apps/{m['app_id']}/plan", headers=OWNER_BOUND).json()
        assert m["action"] == "install" and m["plan_sha256"] == single["plan_sha256"]
        assert m["images"] == single["plan"]["images"] and m["risk"]["level"] in ("green", "amber")
        assert m["licence_class"] == "L1" and isinstance(m["ports"], list) and isinstance(m["volumes"], list)
    assert plan["summary"].startswith("Install 2 apps from Home kit") and a["plan_sha256"].startswith("sha256:")
    assert any("removed again" in w for w in plan["warnings"])
    # every non-green risk of every member is on the card
    for m in plan["apps"]:
        if m["risk"]["level"] != "green":
            assert {(x["app_id"], x["text"]) for x in plan["risks"] if x["app_id"] == m["app_id"]} == {
                (m["app_id"], t) for t in m["risk"]["reasons"]}
    assert status(c, FIRST) == status(c, SECOND) == "not_installed"  # filing installs nothing


def test_an_installed_member_is_listed_and_left_alone(settings, kit_client, clock):
    put_kit(settings)
    c = kit_client()
    single = c.post("/v1/actions", json=action_body(clock, app_id=FIRST), headers=OWNER_BOUND).json()
    assert owner_approve(c, single["id"]).json()["state"] == "succeeded"
    plan = file_kit(c).json()["plan"]
    assert [(m["app_id"], m["action"]) for m in plan["apps"]] == [(FIRST, "already_installed"), (SECOND, "install")]


def test_unknown_kit_stray_app_and_member_outside_the_catalogue(settings, kit_client):
    put_kit(settings, apps=(FIRST, "no-such-app"))
    c = kit_client()
    assert file_kit(c, kit_id="nope").status_code == 404
    assert file_kit(c, apps=["whoami"]).status_code == 422
    r = file_kit(c)
    assert r.status_code == 409 and r.json()["reason"] == "kit_member_refused"
    assert "no-such-app" in r.json()["message"] and "Nothing was filed" in r.json()["message"]
    ok = file_kit(c, apps=[FIRST])  # a subset of the kit's apps
    assert ok.status_code == 202 and [m["app_id"] for m in ok.json()["plan"]["apps"]] == [FIRST]


def test_a_licence_that_is_not_green_is_installed_on_its_own(settings, kit_client):
    path = settings.apps_dir / SECOND / "onemind.app.yaml"
    doc = yaml.safe_load(path.read_text())
    doc["metadata"]["licenceClass"] = "unknown"
    path.write_text(yaml.safe_dump(doc))
    put_kit(settings)
    r = file_kit(kit_client())
    assert r.status_code == 409 and r.json()["reason"] == "kit_member_refused"
    assert "Whoami" in r.json()["message"] and "on its own" in r.json()["message"]


# ---- who --------------------------------------------------------------------------------------------------------


def test_agents_request_but_never_approve_and_adults_cannot_ask(settings, kit_client):
    put_kit(settings)
    c = kit_client()
    for who in (ADULT, GUEST):
        assert file_kit(c, who=who).status_code == 403
    a = file_kit(c, who=AGENT)
    assert a.status_code == 202, a.text
    r = c.post(f"/v1/actions/{a.json()['id']}/approve", headers=AGENT, json={"plan_sha256": a.json()["plan_sha256"]})
    assert r.status_code == 403
    assert status(c, FIRST) == "not_installed"


def test_no_standing_approval_covers_a_kit():
    from onemind_core.automation import registry

    assert registry.policy_may_cover("app.install") is not None  # no member is ever covered on its own ...
    assert registry.policy_may_cover("kit.install") is not None  # ... so neither is the kit


# ---- approval and execution ---------------------------------------------------------------------------------------


def test_one_approval_installs_every_app_in_order(settings, kit_client):
    put_kit(settings)
    ex = PerApp()
    c = kit_client(ex)
    a = file_kit(c).json()
    r = owner_approve(c, a["id"])
    assert r.status_code == 200, r.text
    done = c.get(f"/v1/actions/{a['id']}", headers=OWNER_BOUND).json()
    assert done["state"] == "succeeded", done
    assert ex.calls == [("app.install", FIRST), ("app.install", SECOND)]
    assert status(c, FIRST) == status(c, SECOND) == "installed"
    steps = done["result"]["steps"]
    assert [(s["app_id"], s["step"], s["outcome"]) for s in steps] == [
        (FIRST, "install", "succeeded"), (SECOND, "install", "succeeded")]
    approved = [e for e in audit(settings)
                if e.get("event") == "action.approved" and e.get("data", {}).get("kit_action") == a["id"]]
    assert {e["data"]["approved_via"] for e in approved} == {"kit.install"} and len(approved) == 2


def test_partial_failure_removes_what_the_kit_installed(settings, kit_client):
    put_kit(settings)
    ex = PerApp(fail={("app.install", SECOND): "failed"})
    c = kit_client(ex)
    a = file_kit(c).json()
    assert owner_approve(c, a["id"]).status_code == 200
    done = c.get(f"/v1/actions/{a['id']}", headers=OWNER_BOUND).json()
    assert done["state"] == "failed"
    assert ex.calls == [("app.install", FIRST), ("app.install", SECOND), ("app.remove", FIRST)]
    msg = done["result"]["message"]
    assert "Whoami failed" in msg and "Uptime Kuma was removed again" in msg and "Nothing from this kit is left" in msg
    assert status(c, FIRST) == "not_installed" and status(c, SECOND) != "installed"
    assert [(s["app_id"], s["step"], s["outcome"]) for s in done["result"]["steps"]] == [
        (FIRST, "install", "succeeded"), (SECOND, "install", "failed"), (FIRST, "remove", "succeeded")]


def test_an_undo_that_fails_is_reported_not_hidden(settings, kit_client):
    put_kit(settings)
    ex = PerApp(fail={("app.install", SECOND): "failed", ("app.remove", FIRST): "failed"})
    c = kit_client(ex)
    a = file_kit(c).json()
    owner_approve(c, a["id"])
    done = c.get(f"/v1/actions/{a['id']}", headers=OWNER_BOUND).json()
    assert done["state"] == "failed"
    assert "Could not remove Uptime Kuma again" in done["result"]["message"]
    assert "Nothing from this kit is left" not in done["result"]["message"]


def test_a_member_whose_scan_went_stale_fails_the_whole_kit_at_approval(settings, kit_client, clock):
    put_kit(settings)
    ex = PerApp()
    c = kit_client(ex)
    a = file_kit(c).json()
    write_scan(settings.apps_dir / SECOND, clock.now - timedelta(days=30))  # after the request, before approval
    r = owner_approve(c, a["id"])
    assert r.status_code == 409 and r.json()["reason"] == "kit_member_refused", r.text
    assert "Whoami" in r.json()["message"] and "Nothing was installed" in r.json()["message"]
    assert ex.calls == [] and status(c, FIRST) == "not_installed"
    assert c.get(f"/v1/actions/{a['id']}", headers=OWNER_BOUND).json()["state"] == "awaiting_approval"


def test_a_member_blocked_after_the_request_fails_the_whole_kit(settings, kit_client):
    put_kit(settings)
    ex = PerApp()
    c = kit_client(ex)
    a = file_kit(c).json()
    path = settings.apps_dir / FIRST / "onemind.app.yaml"
    doc = yaml.safe_load(path.read_text())
    doc["metadata"]["tier"] = "blocked"
    path.write_text(yaml.safe_dump(doc))
    r = owner_approve(c, a["id"])
    assert r.status_code == 409 and "tier blocked" in r.json()["message"]
    assert ex.calls == []


def test_a_changed_member_changes_the_fingerprint_and_asks_again(settings, kit_client):
    put_kit(settings)
    ex = PerApp()
    c = kit_client(ex)
    first = file_kit(c, idempotency_key="one").json()
    path = settings.apps_dir / SECOND / "onemind.app.yaml"
    doc = yaml.safe_load(path.read_text())
    doc["metadata"]["version"] = "9.9.9"
    path.write_text(yaml.safe_dump(doc))
    r = owner_approve(c, first["id"])
    assert r.status_code == 409 and r.json()["reason"] == "plan_changed", r.text
    assert "Whoami changed since the request" in r.json()["message"] and ex.calls == []
    again = file_kit(c, idempotency_key="two").json()
    assert again["plan_sha256"] != first["plan_sha256"]  # the fingerprint covers every member
    stale = c.post(f"/v1/actions/{again['id']}/approve", headers=OWNER_BOUND, json={"plan_sha256": first["plan_sha256"]})
    assert stale.status_code == 409 and stale.json()["reason"] == "plan_changed"
    assert owner_approve(c, again["id"]).status_code == 200
    assert ex.calls == [("app.install", FIRST), ("app.install", SECOND)]
