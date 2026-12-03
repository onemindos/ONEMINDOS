# SPDX-License-Identifier: Apache-2.0
"""Market 3.0 task 4: the risk level of an app (MARKET-3.md section 4.4), row by row, and the Red row (L2).

Every row of the table is one test here: the scan record is a real scan.json on disk, read by the
real catalog and the real route. A CVE alone never blocks; Red installs only behind the setting.
"""

import json
from dataclasses import replace
from datetime import timedelta

import pytest
from conftest import AGENT, OWNER, ScriptedExecutor, action_body, plan_body, write_scan
from fastapi.testclient import TestClient
from test_identity import LOCAL_PEER, PASSWORD, enable_bearer_totp, setup_bearer_owner

from onemind_core.app import create_app
from onemind_core.appstore.sources import SourceAppEntry
from onemind_core.identity.crypto import totp_code
from onemind_core.risk import RiskSettings, assess
from onemind_core.scan import ScanRecord

APP = "uptime-kuma"
SIG = {"signatures": "daily-1", "infected": 0}


def image(critical_fixable=0, critical=None, high=0, high_fixable=-1, secrets=0, infected=0):
    return {"ref": "x", "trivy": {"critical_fixable": critical_fixable,
                                  "critical": critical_fixable if critical is None else critical,
                                  "high": high, **({} if high_fixable == -1 else {"high_fixable": high_fixable})},
            "secrets": secrets, "clamav": {**SIG, "infected": infected}}


def put(settings, clock, *, tier="verified", result="pass", images=None, smoke="pass", licence="L1", age=timedelta(hours=1),
        scan=True):
    d = settings.apps_dir / APP
    yml = d / "onemind.app.yaml"
    text = yml.read_text()
    text = "\n".join(line for line in text.splitlines() if not line.strip().startswith(("tier:", "licenceClass:")))
    extra = (f"  tier: {tier}\n" if tier else "") + f"  licenceClass: {licence}\n"
    yml.write_text(text.replace("metadata:\n", "metadata:\n" + extra, 1) + "\n")
    if not scan:
        write_scan(d, None)
        return
    write_scan(d, clock.now - age, result=result)
    doc = json.loads((d / "scan.json").read_text())
    doc.update(images=[image()] if images is None else images, smoke=smoke)
    (d / "scan.json").write_text(json.dumps(doc))


def card(client, app_id=APP):
    r = client.get(f"/v1/apps/{app_id}/risk", headers=OWNER)
    assert r.status_code == 200, r.text
    return r.json()


def codes(c):
    return [x["code"] for x in c["reasons"]]


# ---- Green ----------------------------------------------------------------------------------------
def test_green_is_a_clean_verified_app_with_one_tap_and_a_standing_rule(client, settings, clock):
    put(settings, clock)
    c = card(client)
    assert (c["level"], c["approval"], c["approvable"], c["standing_rule_allowed"]) == ("green", "L1", True, True)
    assert codes(c) == ["clean"] and c["fix"] is None and c["red_enabled"] is False
    assert "signature" in c["unchecked"]  # what the box cannot check yet is said, not guessed


# ---- Amber ----------------------------------------------------------------------------------------
@pytest.mark.parametrize("kwargs,code", [
    ({"tier": None}, "publisher_unverified"),
    ({"tier": "community"}, "publisher_unverified"),
    ({"images": [image(high=3, high_fixable=2)]}, "high_fixable"),
    ({"images": [image(high=3)]}, "high_unknown"),
    ({"images": [{**image(critical=2), "trivy": {"critical_fixable": 0, "critical": 2, "high": 0, "high_fixable": 0}}]},
     "critical_unfixed"),
    ({"licence": "unknown"}, "licence_review"),
])
def test_amber_rows(client, settings, clock, kwargs, code):
    put(settings, clock, **kwargs)
    c = card(client)
    assert c["level"] == "amber" and code in codes(c)
    assert (c["approval"], c["approvable"], c["standing_rule_allowed"]) == ("L1", True, False)


def test_amber_when_the_scan_gave_no_malware_result(client, settings, clock):
    put(settings, clock, images=[{"ref": "x", "trivy": {"critical_fixable": 0, "critical": 0}, "secrets": 0}])
    assert "malware_unknown" in codes(card(client)) and card(client)["level"] == "amber"


def test_amber_for_a_community_source_app(settings, clock):
    put(settings, clock)
    entry = next(a for a in [__import__("onemind_core.catalog", fromlist=["Catalog"]).Catalog(settings.apps_dir).get(APP)])
    rec = ScanRecord(scanned_at=clock.now, result="pass", malware=0, findings={"critical_fixable": 0, "critical": 0, "high": 0,
                                                                             "high_fixable": 0, "secrets": 0, "other_fail": False})
    own = SourceAppEntry(id=entry.id, dir=entry.dir, manifest=entry.manifest, source={}, scan_record=rec)
    out = assess(own, clock.now, False)
    assert out["level"] == "amber" and "own_source" in [r["code"] for r in out["reasons"]]
    assert out["standing_rule_allowed"] is False


# ---- Red ------------------------------------------------------------------------------------------
def red_scan(settings, clock, **kw):
    put(settings, clock, result="fail", images=[image(critical_fixable=2)], **kw)


def test_red_is_a_fixable_critical_and_shows_the_count_and_is_off_by_default(client, settings, clock):
    red_scan(settings, clock)
    c = card(client)
    assert c["level"] == "red" and c["approval"] == "L2" and c["standing_rule_allowed"] is False
    assert "2 CRITICAL vulnerabilities" in c["reasons"][0]["text"]
    assert c["approvable"] is False and c["red_enabled"] is False and "red_off" in codes(c) and c["fix"]


def test_a_cve_alone_never_blocks(client, settings, clock):
    for imgs in ([image(critical_fixable=9, critical=12, high=40, high_fixable=30)], [image(high=50, high_fixable=50)]):
        put(settings, clock, result="fail" if imgs[0]["trivy"]["critical_fixable"] else "pass", images=imgs)
        assert card(client)["level"] in ("red", "amber")


def test_red_is_refused_at_approval_while_the_setting_is_off(client, settings, clock):
    red_scan(settings, clock)
    aid = client.post("/v1/actions", json=action_body(clock), headers=OWNER).json()["id"]
    r = client.post(f"/v1/actions/{aid}/approve", headers=OWNER)
    assert r.status_code == 409 and "failed its last scan" in r.json()["message"]


@pytest.fixture
def red_on(settings, clock):
    s = replace(settings, sections={**settings.sections, "risk": RiskSettings(allow_red=True)})
    ex = ScriptedExecutor()
    with TestClient(create_app(s, clock=clock, executor=ex)) as c:
        c.executor = ex
        yield c


def ask(c, clock, headers=OWNER, key="k1"):
    r = c.post("/v1/actions", json=action_body(clock, key=key), headers=headers)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_red_with_the_setting_on_needs_l2_and_then_installs(red_on, settings, clock):
    red_scan(settings, clock)
    c = card(red_on)
    assert c["level"] == "red" and c["approvable"] is True and c["red_enabled"] is True and "red_off" not in codes(c)
    aid = ask(red_on, clock)
    r = red_on.post(f"/v1/actions/{aid}/approve", headers=OWNER)  # no proof of presence: not enough
    assert r.status_code == 401 and r.json()["reason"] == "step_up_required" and "Red" in r.json()["message"]
    assert red_on.executor.calls == []
    # The real step-up: the owner's password and an authenticator code, bound to this action.
    home = TestClient(red_on.app, client=LOCAL_PEER)
    signed_in = setup_bearer_owner(home)
    secret = enable_bearer_totp(home, signed_in, clock)
    path = f"/v1/actions/{aid}/approve"
    opt = home.post(f"{path}-options", headers=signed_in, json={"method": "password+totp"})
    assert opt.status_code == 200, opt.text
    clock.advance(30)
    r = home.post(path, headers=signed_in, json={**plan_body(red_on, aid), "password_totp": {  # G-03: bound to the plan read
        "challenge": opt.json()["challenge"], "password": PASSWORD, "totp": totp_code(secret, int(clock.now.timestamp()) // 30)}})
    assert r.status_code == 200 and r.json()["state"] == "succeeded", r.text
    lines = [json.loads(x) for x in settings.audit_path.read_text().splitlines()]
    risk = next(x for x in lines if x["event"] == "app.risk_accepted")
    assert risk["data"]["critical_fixable"] == 2 and risk["data"]["level"] == "red"


def test_an_agent_may_ask_for_a_red_app_but_never_approve_it(red_on, settings, clock):
    red_scan(settings, clock)
    aid = ask(red_on, clock, headers=AGENT)
    r = red_on.post(f"/v1/actions/{aid}/approve", headers=AGENT)
    assert r.status_code == 403 and red_on.executor.calls == []


def test_the_setting_never_lifts_malware_or_a_secret(red_on, settings, clock):
    put(settings, clock, result="fail", images=[image(critical_fixable=2, secrets=1)])
    aid = ask(red_on, clock)
    r = red_on.post(f"/v1/actions/{aid}/approve", headers=OWNER)
    assert r.status_code == 409 and red_on.executor.calls == [] and card(red_on)["level"] == "blocked"


def test_setting_parses_and_defaults_off():
    assert RiskSettings.from_env({}).allow_red is False
    assert RiskSettings.from_env({"ONEMIND_RISK_ALLOW_RED": "1"}).allow_red is True
    with pytest.raises(ValueError):
        RiskSettings.from_env({"ONEMIND_RISK_ALLOW_RED": "maybe"})


# ---- Blocked --------------------------------------------------------------------------------------
@pytest.mark.parametrize("kwargs,code", [
    ({"images": [image(infected=1)]}, "malware"),
    ({"result": "fail", "images": [image(secrets=2)]}, "secret"),
    ({"result": "fail", "images": [image(critical_fixable=1)], "smoke": "fail"}, "scan_failed"),
    ({"result": "fail", "images": [image()]}, "scan_failed"),
    ({"licence": "blocked"}, "licence_never"),
    ({"tier": "blocked"}, "tier_blocked"),
    ({"scan": False}, "scan_missing"),
    ({"age": timedelta(days=8)}, "scan_stale"),
])
def test_blocked_rows(client, settings, clock, kwargs, code):
    put(settings, clock, **kwargs)
    c = card(client)
    assert c["level"] == "blocked" and code in codes(c)
    assert (c["approval"], c["approvable"], c["standing_rule_allowed"]) == (None, False, False)
    assert c["fix"]  # the card says what would fix it


def test_unknown_app_is_404(client):
    assert client.get("/v1/apps/nope/risk", headers=OWNER).status_code == 404
