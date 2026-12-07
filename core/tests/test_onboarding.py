# SPDX-License-Identifier: Apache-2.0
"""Step 5 saves software preferences, never host settings or backup jobs."""
import json
from dataclasses import replace
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from conftest import ADULT, OWNER
from onemind_core.app import create_app
import yaml
from onemind_core.auth import Principal
from onemind_core.backups.settings import BackupsSettings
from onemind_core.backups.store import DestinationRow
from onemind_core.ledger import iso, make_engine

PATH = "/v1/onboarding/settings"
STATE = "/v1/onboarding/state"
BODY = {"box_name": "home-hub", "time_zone": "Europe/London", "backup_choice": "later"}
WEEK_S = 7 * 24 * 60 * 60


def test_config_export_uses_live_settings(client):
    assert client.put(PATH, headers=OWNER, json=BODY).status_code == 200
    result = client.get("/v1/config/export", headers=OWNER)
    assert result.status_code == 200
    assert result.headers["cache-control"] == "no-store"
    assert yaml.safe_load(result.json()["yaml"])["box"] == {
        "box_name": BODY["box_name"], "time_zone": BODY["time_zone"],
    }


def test_owner_save_is_durable_and_audited(client, settings, clock):
    before = client.get(PATH, headers=OWNER)
    assert before.status_code == 200
    assert before.json()["saved"] is False
    saved = client.put(PATH, headers=OWNER, json=BODY)
    assert saved.status_code == 200
    expected = {**BODY, "backup_destination_id": None, "saved": True}
    # Saving never changes the box clock by itself; with no host service here nothing could be filed, and it says so.
    request = saved.json().pop("time_zone_request")
    assert request["state"] == "not_filed" and request["action_id"] is None and "old time zone" in request["message"]
    assert {k: v for k, v in saved.json().items() if k != "time_zone_request"} == expected
    assert saved.headers["cache-control"] == "no-store"
    with TestClient(create_app(settings, clock=clock)) as restarted:
        read = restarted.get(PATH, headers=OWNER)
        assert read.json() == expected
        assert read.headers["cache-control"] == "no-store"
        assert restarted.get("/v1/instance", headers=OWNER).json()["name"] == "home-hub"
    records = [json.loads(line) for line in settings.audit_path.read_text().splitlines()]
    event = next(e for e in records if e["event"] == "onboarding.settings.saved")
    assert event["principal"]["role"] == "owner"
    assert event["data"] == BODY | {"backup_destination_id": None}


@pytest.mark.parametrize("patch", [
    {"box_name": "-bad"}, {"box_name": "UPPER"}, {"box_name": "a" * 64},
    {"box_name": ""}, {"time_zone": "../../etc/passwd"}, {"time_zone": "+03:00"},
    {"time_zone": "Mars/Olympus"}, {"backup_choice": "unknown"},
    {"backup_destination_id": "dst_0123456789abcdef"},
    {"backup_choice": "usb", "backup_destination_id": "dst_0123456789abcdef"},
    {"credentials": {"password": "must-not-be-audited"}},
])
def test_invalid_save_is_atomic(client, settings, patch):
    assert client.put(PATH, headers=OWNER, json=BODY).status_code == 200
    before = client.get(PATH, headers=OWNER).json()
    audit = settings.audit_path.read_text()
    assert client.put(PATH, headers=OWNER, json=BODY | patch).status_code == 422
    assert client.get(PATH, headers=OWNER).json() == before
    assert settings.audit_path.read_text() == audit


@pytest.mark.parametrize("choice", ["usb", "peer", "s3"])
def test_destination_intention_cannot_finish_the_step(client, choice):
    state = client.get(STATE, headers=OWNER).json()
    assert state["backup"] == {"state": "required", "next_reminder_at": None}
    assert not state["complete"]
    rejected = client.put(PATH, headers=OWNER, json=BODY | {"backup_choice": choice})
    assert rejected.status_code == 422 and rejected.json()["reason"] == "backup_destination_required"
    assert not client.get(PATH, headers=OWNER).json()["saved"]


@pytest.mark.parametrize("kind,choice", [("usb", "usb"), ("box", "peer"), ("s3", "s3")])
def test_binds_actual_backup_service_destination_without_jobs(client, clock, kind, choice):
    svc = client.app.state.backups
    dest = "dst_0123456789abcdef"
    svc.repo.add_destination(DestinationRow(id=dest, kind=kind, label="Existing test destination",
        is_primary=True, append_only=True, config={}, created_at=clock.now))
    listed = client.get("/v1/backups/destinations", headers=OWNER).json()
    assert listed[0]["id"] == dest
    body = BODY | {"backup_choice": choice, "backup_destination_id": listed[0]["id"]}
    saved = client.put(PATH, headers=OWNER, json=body).json()
    assert saved.pop("time_zone_request")["state"] == "not_filed"  # no host service in this test box
    assert saved == body | {"saved": True}
    before = client.get(PATH, headers=OWNER).json()
    assert client.put(PATH, headers=OWNER, json=body | {"backup_choice": "later"}).status_code == 422
    wrong = "s3" if choice != "s3" else "usb"
    assert client.put(PATH, headers=OWNER, json=body | {"backup_choice": wrong}).status_code == 422
    assert client.get(PATH, headers=OWNER).json() == before
    assert svc.repo.runs() == []
    assert svc.repo.kit() is None
    assert svc.destinations() == listed
    state = client.get(STATE, headers=OWNER).json()
    assert state["backup"] == {"state": "configured", "next_reminder_at": None}
    assert not state["complete"], "a configured destination still requires a confirmed kit"
    svc.repo.remove_destination(dest)
    state = client.get(STATE, headers=OWNER).json()
    assert state["complete"] and state["backup"]["state"] == "removed"


@pytest.mark.parametrize("kind,role", [("person", "adult"), ("person", "guest"),
    ("person", "child"), ("agent", "agent"), ("agent", "owner"), ("plugin", "owner")])
def test_nonowners_cannot_read_or_save_even_with_other_person_id(client, settings, kind, role):
    assert client.put(PATH, headers=OWNER, json=BODY).status_code == 200
    before = client.get(PATH, headers=OWNER).json()
    dependency = client.app.state.gateway.principal
    client.app.dependency_overrides[dependency] = lambda: Principal("other-person", kind, role)
    for method in ("GET", "PUT"):
        assert client.request(method, PATH, json=BODY).status_code == 403
    client.app.dependency_overrides.pop(dependency)
    assert client.get(PATH, headers=OWNER).json() == before
    events = [json.loads(x) for x in settings.audit_path.read_text().splitlines()]
    assert sum(e["event"] == "authz.denied" for e in events) == 2


def test_unauthenticated_is_refused(client):
    for method in ("GET", "PUT"):
        assert client.request(method, PATH, json=BODY).status_code == 401


def test_real_scoped_owner_token_cannot_read_or_save(settings, clock):
    from test_identity import LOCAL_PEER, csrf, id_settings, setup_owner
    with TestClient(create_app(id_settings(settings), clock=clock), client=LOCAL_PEER) as c:
        setup_owner(c)
        token = c.post("/v1/tokens", headers=csrf(c), json={"name": "reader",
            "scopes": ["instance:read"]}).json()["one_time"]["token"]
        h = {"Authorization": "Bearer " + token}
        assert c.get("/v1/instance", headers=h).status_code == 200
        for method in ("GET", "PUT"):
            assert c.request(method, PATH, headers=h, json=BODY).status_code == 403
        assert c.get(PATH, headers=OWNER).json()["saved"] is False


def with_backups(settings):
    # The reminder is independent of hourly restic jobs.
    return replace(settings, sections={**settings.sections, "backups": BackupsSettings(enabled=True, schedule=False)})


def reminders(client, headers=OWNER):
    response = client.get("/v1/notifications", params={"topic": "backups"}, headers=headers)
    assert response.status_code == 200, response.text
    return [n for n in response.json() if n["title"] == "Choose a backup destination"]


def test_skip_reminds_weekly_across_restart_without_resetting_on_save(settings, clock, executor):
    settings = with_backups(settings)
    with TestClient(create_app(settings, clock=clock, executor=executor)) as client:
        assert client.put(PATH, headers=OWNER, json=BODY).status_code == 200
        due = iso(clock.now + timedelta(days=7))
        state = client.get(STATE, headers=OWNER).json()
        assert state["complete"]
        assert state["backup"] == {"state": "skipped", "next_reminder_at": due}
        clock.advance(WEEK_S - 1)
        assert client.put(PATH, headers=OWNER, json=BODY | {"box_name": "renamed"}).status_code == 200
        assert client.get(STATE, headers=OWNER).json()["backup"]["next_reminder_at"] == due
        assert not client.app.state.onboarding.remind_about_backup(client.app.state.notify, clock())
        assert reminders(client) == []

    clock.advance(1)
    with TestClient(create_app(settings, clock=clock, executor=executor)) as restarted:
        [first] = reminders(restarted)
        assert first["link"] == "/backups"
        assert reminders(restarted, ADULT) == []
        assert restarted.get(STATE, headers=OWNER).json()["backup"]["next_reminder_at"] == iso(clock.now + timedelta(days=7))
        app = restarted.app.state
        assert not app.onboarding.remind_about_backup(app.notify, clock())
        clock.advance(WEEK_S)
        assert app.onboarding.remind_about_backup(app.notify, clock())
        assert len({r["id"] for r in reminders(restarted)}) == 2


def test_reminder_failure_leaves_inbox_and_schedule_unchanged(settings, clock, executor, monkeypatch):
    with TestClient(create_app(with_backups(settings), clock=clock, executor=executor)) as client:
        assert client.put(PATH, headers=OWNER, json=BODY).status_code == 200
        app = client.app.state
        due = client.get(STATE, headers=OWNER).json()["backup"]["next_reminder_at"]
        clock.advance(WEEK_S)
        write = app.notify.repo.add_notifications

        def fail_before_commit(pending, advance):
            def fail(session):
                advance(session)
                raise RuntimeError("interrupted inbox write")
            write(pending, fail)

        with monkeypatch.context() as patch:
            patch.setattr(app.notify.repo, "add_notifications", fail_before_commit)
            with pytest.raises(RuntimeError, match="interrupted inbox write"):
                app.onboarding.remind_about_backup(app.notify, clock())
        assert reminders(client) == []
        assert client.get(STATE, headers=OWNER).json()["backup"]["next_reminder_at"] == due
        assert app.onboarding.remind_about_backup(app.notify, clock())
        assert len(reminders(client)) == 1


def test_upgrade_keeps_an_existing_skip_and_initializes_its_schedule(settings, clock, executor, tmp_path):
    db_url = f"sqlite:///{tmp_path / 'onboarding-v1.db'}"
    engine = make_engine(db_url)
    try:
        with engine.begin() as conn:
            conn.execute(text("CREATE TABLE schema_versions (feature VARCHAR(40) PRIMARY KEY, "
                              "version INTEGER NOT NULL, updated_at DATETIME NOT NULL)"))
            conn.execute(text("INSERT INTO schema_versions VALUES ('onboarding', 1, CURRENT_TIMESTAMP)"))
            conn.execute(text("CREATE TABLE onboarding_settings (id VARCHAR(8) PRIMARY KEY, box_name VARCHAR(63) NOT NULL, "
                              "time_zone VARCHAR(128) NOT NULL, backup_choice VARCHAR(8) NOT NULL, backup_destination_id VARCHAR(40))"))
            conn.execute(text("INSERT INTO onboarding_settings VALUES ('box', 'home-hub', 'Europe/London', 'later', NULL)"))
    finally:
        engine.dispose()
    old = replace(with_backups(settings), db_url=db_url)
    with TestClient(create_app(old, clock=clock, executor=executor)) as client:
        assert client.get(PATH, headers=OWNER).json() == BODY | {"backup_destination_id": None, "saved": True}
        state = client.get(STATE, headers=OWNER).json()
        assert state["complete"]
        assert state["backup"] == {"state": "skipped", "next_reminder_at": iso(clock.now + timedelta(days=7))}
        assert reminders(client) == []
