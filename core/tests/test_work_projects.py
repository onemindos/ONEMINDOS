# SPDX-License-Identifier: Apache-2.0
"""Work project management, the task activity log and the quick-add preview (part 2 of the #798 port)."""
import json
import pytest
from datetime import timedelta

from conftest import ADULT, AGENT, GUEST, OWNER
from onemind_core.auth import Principal
from onemind_core.errors import ApiError
from onemind_core.work.service import PersonAssignee, ProjectFields, SectionFields, TaskFields
from test_geo import SITE


def _project(client, name="Home", **extra):
    made = client.post("/v1/work/projects", json={"name": name, **extra}, headers={**OWNER, "Idempotency-Key": "p-" + name})
    assert made.status_code == 201, made.text
    return made.json()


def test_project_list_get_rename_and_delete_with_its_tasks(client):
    home = _project(client)
    task = client.post("/v1/work/capture", json={"title": "Fix tap", "project_id": home["id"]},
                       headers={**OWNER, "Idempotency-Key": "t1"}).json()
    assert [p["name"] for p in client.get("/v1/work/projects", headers=OWNER).json()] == ["Home"]
    assert client.get(f"/v1/work/projects/{home['id']}", headers=OWNER).json()["name"] == "Home"
    renamed = client.patch(f"/v1/work/projects/{home['id']}", json={"name": "House", "ai_access": "read"}, headers=OWNER)
    assert renamed.status_code == 200 and (renamed.json()["name"], renamed.json()["ai_access"]) == ("House", "read")
    assert client.patch(f"/v1/work/projects/{home['id']}", json={"name": ""}, headers=OWNER).status_code == 422
    assert client.patch(f"/v1/work/projects/{home['id']}", json={"name": "x"}, headers=GUEST).status_code == 403
    assert client.delete(f"/v1/work/projects/{home['id']}", headers=OWNER).status_code == 204
    assert client.get(f"/v1/work/projects/{home['id']}", headers=OWNER).status_code == 404
    assert client.get(f"/v1/work/projects/{home['id']}/tasks/{task['id']}", headers=OWNER).status_code == 404
    assert client.delete(f"/v1/work/projects/{home['id']}", headers=OWNER).status_code == 404


def test_project_place_requires_a_real_site_and_changes_emit_only_ids(client):
    events = []
    client.app.state.events.publish = lambda subject, body: events.append((subject, json.loads(body)))
    headers = {**OWNER, "Idempotency-Key": "place-project"}
    projects = "/v1/work/projects"
    proposed = {"name": "Site repair", "place_id": SITE["id"]}
    unknown = client.post(projects, json=proposed, headers=headers)
    assert unknown.status_code == 422 and unknown.json()["reason"] == "bad_place"
    assert client.post("/v1/sites", json=SITE, headers=OWNER).status_code == 201
    first = client.post(projects, json=proposed, headers=headers)
    assert first.status_code == 201
    item = first.json()
    assert item["place_id"] == SITE["id"]
    assert client.post(projects, json=proposed, headers=headers).json() == item
    path = f"{projects}/{item['id']}"
    assert client.get(path, headers=OWNER).json() == item
    assert client.patch(path, json={"place_id": "missing"}, headers=OWNER).status_code == 422
    assert client.patch(path, json={"place_id": None}, headers=GUEST).status_code == 403
    cleared = client.patch(path, json={"place_id": None}, headers=OWNER)
    assert cleared.status_code == 200 and cleared.json()["place_id"] is None
    assert client.delete(path, headers=OWNER).status_code == 204
    assert [(subject, body["data"]) for subject, body in events if subject.startswith("onemind.event.work.project_")] == [
        (f"onemind.event.work.project_{change}", {"project_id": item["id"]})
        for change in ("created", "updated", "deleted")
    ]


def test_the_inbox_cannot_be_renamed_or_deleted(client):
    inbox = client.post("/v1/work/capture", json={"title": "Loose"}, headers={**OWNER, "Idempotency-Key": "i"}).json()
    path = f"/v1/work/projects/{inbox['project_id']}"
    assert client.patch(path, json={"name": "Mine"}, headers=OWNER).status_code == 409
    assert client.delete(path, headers=OWNER).status_code == 409


def test_only_the_creator_changes_a_project_and_removing_a_member_unassigns_their_tasks(client):
    service = client.app.state.work
    owner, ana = Principal("p-owner", "person", "owner"), Principal("p-ana", "person", "adult")
    project = service.create_project(owner, ProjectFields(name="Team"))
    service.add_member(owner, project.id, ana)
    assigned = service.create_task(owner, project.id, TaskFields(title="Dishes", assignee={"id": ana.id}))
    assert service.members(ana, project.id) == ["p-ana", "p-owner"]
    from onemind_core.errors import ApiError
    import pytest
    for call in (lambda: service.remove_member(ana, project.id, owner.id), lambda: service.delete_project(ana, project.id)):
        with pytest.raises(ApiError) as failure:
            call()
        assert failure.value.status == 403
    with pytest.raises(ApiError) as failure:
        service.remove_member(owner, project.id, owner.id)
    assert failure.value.status == 409
    service.remove_member(owner, project.id, ana.id)
    after = service.get_task(owner, project.id, assigned.id)
    assert after.assignee is None and after.revision == assigned.revision + 1
    assert service.activity(owner, project.id, assigned.id)[0].fields == ("assignee",)
    with pytest.raises(ApiError):
        service.get_project(ana, project.id)


def test_member_routes_refuse_unknown_people(client):
    home = _project(client)
    assert client.put(f"/v1/work/projects/{home['id']}/members/nobody", headers=OWNER).status_code == 404
    assert client.get(f"/v1/work/projects/{home['id']}/members", headers=OWNER).status_code == 200
    assert client.put(f"/v1/work/projects/{home['id']}/members/nobody", headers=AGENT).status_code == 403
    assert client.get("/v1/work/projects", headers=AGENT).status_code == 403
    assert client.get(f"/v1/work/projects/{home['id']}/members", headers=AGENT).status_code == 403


def test_activity_records_field_names_not_values_and_vanishes_with_the_task(client):
    task = client.post("/v1/work/capture", json={"title": "Secret plan"}, headers={**OWNER, "Idempotency-Key": "a"}).json()
    path = f"/v1/work/projects/{task['project_id']}/tasks/{task['id']}"
    client.patch(path, json={"title": "Renamed", "priority": 1}, headers={**OWNER, "If-Match": "1"})
    client.patch(path, json={"status": "done"}, headers={**OWNER, "If-Match": "2"})
    client.patch(path, json={"status": "todo"}, headers={**OWNER, "If-Match": "3"})
    log = client.get(path + "/activity", headers=OWNER)
    assert log.status_code == 200, log.text
    got = [(row["kind"], row["fields"]) for row in log.json()]
    assert got == [("reopened", []), ("completed", []), ("updated", ["priority", "title"]), ("created", [])]
    assert "Secret plan" not in log.text and "Renamed" not in log.text
    assert client.get(path + "/activity", headers=GUEST).status_code == 403
    client.delete(path, headers={**OWNER, "If-Match": "4"})
    assert client.get(path + "/activity", headers=OWNER).status_code == 404


def test_parse_previews_without_creating_anything(client):
    _project(client)
    seen = client.post("/v1/work/parse", json={"text": "Pay rent tomorrow #home @bills p1", "tz": "UTC"}, headers=OWNER)
    assert seen.status_code == 200, seen.text
    body = seen.json()
    assert (body["title"], body["labels"], body["priority"], body["project_found"]) == ("Pay rent", ["bills"], 1, True)
    assert body["project_id"] is not None and body["due_at"] is not None
    assert client.post("/v1/work/parse", json={"text": "x #nowhere"}, headers=OWNER).json()["project_found"] is False
    assert client.post("/v1/work/parse", json={"text": "#home"}, headers=OWNER).status_code == 422
    assert client.post("/v1/work/parse", json={"text": "x"}, headers=GUEST).status_code == 403
    assert client.get("/v1/work/tasks", headers=OWNER).json() == []


def test_comments_replay_by_key_belong_to_their_author_and_follow_task_visibility(client):
    task = client.post("/v1/work/capture", json={"title": "Plan"}, headers={**OWNER, "Idempotency-Key": "c0"}).json()
    base = f"/v1/work/projects/{task['project_id']}/tasks/{task['id']}/comments"
    key = {**OWNER, "Idempotency-Key": "c1"}
    first = client.post(base, json={"body": "Call the plumber"}, headers=key)
    assert first.status_code == 201, first.text
    assert client.post(base, json={"body": "Call the plumber"}, headers=key).json()["id"] == first.json()["id"]
    assert client.post(base, json={"body": "Different"}, headers=key).status_code == 409
    assert client.post(base, json={"body": ""}, headers={**OWNER, "Idempotency-Key": "c2"}).status_code == 422
    assert [c["body"] for c in client.get(base, headers=OWNER).json()] == ["Call the plumber"]
    assert client.get(base, headers=AGENT).status_code == 403
    assert client.delete(f"{base}/missing", headers=OWNER).status_code == 404
    assert client.delete(f"{base}/{first.json()['id']}", headers=OWNER).status_code == 204
    assert client.get(base, headers=OWNER).json() == []


def test_sections_group_tasks_and_deleting_one_keeps_its_tasks(client):
    home = _project(client)
    sections = f"/v1/work/projects/{home['id']}/sections"
    made = client.post(sections, json={"name": "This week"}, headers={**OWNER, "Idempotency-Key": "s1"})
    assert made.status_code == 201, made.text
    assert client.post(sections, json={"name": "This week"}, headers={**OWNER, "Idempotency-Key": "s1"}).json() == made.json()
    later = client.post(sections, json={"name": "Later"}, headers={**OWNER, "Idempotency-Key": "s2"}).json()
    assert [(s["name"], s["position"]) for s in client.get(sections, headers=OWNER).json()] == [("This week", 0), ("Later", 1)]
    task = client.post("/v1/work/capture", json={"title": "Fix tap", "project_id": home["id"], "section_id": later["id"]},
                       headers={**OWNER, "Idempotency-Key": "t"}).json()
    assert task["section_id"] == later["id"]
    other = _project(client, "Work")
    foreign = client.post("/v1/work/capture", json={"title": "x", "project_id": other["id"], "section_id": later["id"]},
                          headers={**OWNER, "Idempotency-Key": "t2"})
    assert foreign.status_code == 422
    assert client.patch(f"{sections}/{later['id']}", json={"name": "Someday"}, headers=OWNER).json()["name"] == "Someday"
    assert client.delete(f"{sections}/{later['id']}", headers=OWNER).status_code == 204
    after = client.get(f"/v1/work/projects/{home['id']}/tasks/{task['id']}", headers=OWNER).json()
    assert after["section_id"] is None
    assert client.delete(f"{sections}/{later['id']}", headers=OWNER).status_code == 404


def test_completing_a_repeating_task_moves_it_to_the_next_occurrence(client, clock):
    body = {"title": "Water plants", "due_at": "2026-11-25T09:00:00Z", "repeat": {"every": "week"}}
    task = client.post("/v1/work/capture", json=body, headers={**OWNER, "Idempotency-Key": "r1"}).json()
    path = f"/v1/work/projects/{task['project_id']}/tasks/{task['id']}"
    done = client.patch(path, json={"status": "done"}, headers={**OWNER, "If-Match": "1"})
    assert done.status_code == 200, done.text
    got = done.json()
    assert got["status"] == "todo" and got["due_at"].startswith("2026-12-02T09:00:00") and got["repeat"] == {
        "every": "week", "interval": 1, "tz": None}
    log = client.get(path + "/activity", headers=OWNER).json()
    assert [row["kind"] for row in log] == ["completed", "created"] and log[0]["fields"] == ["due_at"]
    stop = client.patch(path, json={"repeat": None}, headers={**OWNER, "If-Match": "2"})
    assert stop.status_code == 200 and stop.json()["repeat"] is None


def test_quick_add_reads_repeat_rules():
    from datetime import UTC, datetime
    from onemind_core.work.parse import next_due, parse_quick_add
    now = datetime(2026, 11, 25, 15, 0, tzinfo=UTC)
    got = parse_quick_add("Water plants every 2 weeks #Home", now)
    assert got["repeat"] == {"every": "week", "interval": 2} and got["title"] == "Water plants"
    assert got["due_at"].date().isoformat() == "2026-11-25"
    assert parse_quick_add("Standup every weekday", now)["repeat"] == {"every": "weekday", "interval": 1}
    friday = datetime(2026, 11, 27, 9, 0, tzinfo=UTC)
    assert next_due(friday, {"every": "weekday", "interval": 1}, now).date().isoformat() == "2026-11-30"
    jan31 = datetime(2027, 1, 31, 9, 0, tzinfo=UTC)
    assert next_due(jan31, {"every": "month", "interval": 1}, now).date().isoformat() == "2027-02-28"
    assert next_due(datetime(2026, 1, 1, 9, 0, tzinfo=UTC), {"every": "day", "interval": 1}, now).date().isoformat() == "2026-11-26"


def _shared_project(client):
    home = _project(client, "Shared")
    client.app.state.work.add_member(Principal("owner", "person", "owner"), home["id"], Principal("adult", "person", "adult"))
    return home["id"]


def test_sweep_reminds_the_assignee_once_per_due_date(client, clock):
    due = (clock() + timedelta(hours=3)).isoformat().replace("+00:00", "Z")
    body = {"title": "Pay the bill", "assignee": {"id": "adult"}, "due_at": due, "project_id": _shared_project(client)}
    task = client.post("/v1/work/capture", json=body, headers={**OWNER, "Idempotency-Key": "w1"}).json()
    client.post("/v1/work/capture", json={"title": "No owner of this", "due_at": due},
                headers={**OWNER, "Idempotency-Key": "w2"})
    work = client.app.state.work
    first = work.sweep()
    assert [(n, who, t) for n, who, _, t, _ in first] == [("task.due_soon", "adult", task["id"])]
    assert work.sweep() == []
    clock.advance(4 * 3600)
    assert [n for n, *_ in work.sweep()] == ["task.overdue"]
    assert work.sweep() == []
    path = f"/v1/work/projects/{task['project_id']}/tasks/{task['id']}"
    client.patch(path, json={"status": "done"}, headers={**OWNER, "If-Match": "1"})
    clock.advance(86400)
    assert work.sweep() == []


def test_assigning_a_task_tells_only_the_assignee_with_the_title_added_at_render_time(client):
    body = {"title": "Mow the lawn", "assignee": {"id": "adult"}, "project_id": _shared_project(client)}
    task = client.post("/v1/work/capture", json=body, headers={**OWNER, "Idempotency-Key": "n1"}).json()
    assert task["assignee"]["id"] == "adult"
    items = client.get("/v1/notifications", headers=ADULT).json()
    assert [i["title"] for i in items] == ["Assigned to you: Mow the lawn"]
    assert client.get("/v1/notifications", headers=OWNER).json() == []
    audit = client.app.state.gateway.settings.audit_path.read_text()
    assert "Mow the lawn" not in audit

@pytest.mark.parametrize("role", ["child", "teen"])
def test_a_child_or_teen_cannot_change_sections(client, role):
    service = client.app.state.work
    owner, kid = Principal("p-owner", "person", "owner"), Principal("p-kid", "person", role)
    project = service.create_project(owner, ProjectFields(name="Family"))
    service.add_member(owner, project.id, kid)
    section = service.create_section(owner, project.id, SectionFields(name="Chores"), "s1")
    for call in (lambda: service.create_section(kid, project.id, SectionFields(name="Mine"), "s2"),
                 lambda: service.rename_section(kid, project.id, section.id, SectionFields(name="x")),
                 lambda: service.delete_section(kid, project.id, section.id)):
        with pytest.raises(ApiError) as failure:
            call()
        assert failure.value.status == 403
    assert [s.name for s in service.sections(kid, project.id)] == ["Chores"]


def test_repeat_days_are_counted_in_the_rule_zone():
    from datetime import UTC, datetime
    from zoneinfo import ZoneInfo
    from onemind_core.work.parse import next_due, parse_quick_add
    ny = ZoneInfo("America/New_York")
    now = datetime(2026, 11, 25, 15, 0, tzinfo=UTC)
    parsed = parse_quick_add("standup every weekday 2026-11-26", now, "America/New_York")
    assert parsed["repeat"] == {"every": "weekday", "interval": 1, "tz": "America/New_York"}
    thursday = parsed["due_at"]
    assert thursday.astimezone(ny).isoformat() == "2026-11-26T23:59:59-05:00"
    friday = next_due(thursday, parsed["repeat"], now)
    assert friday.astimezone(ny).isoformat() == "2026-11-27T23:59:59-05:00"
    monday = next_due(friday, parsed["repeat"], now)
    assert monday.astimezone(ny).isoformat() == "2026-11-30T23:59:59-05:00"
    # Across the spring DST change the local time of day holds and no day is skipped.
    daily = parse_quick_add("water every day 2027-03-13", now, "America/New_York")
    sat = daily["due_at"]
    sun = next_due(sat, daily["repeat"], now)
    assert sun.astimezone(ny).isoformat() == "2027-03-14T23:59:59-04:00"
    assert next_due(sun, daily["repeat"], now).astimezone(ny).isoformat() == "2027-03-15T23:59:59-04:00"
    # A rule with no zone still counts in UTC, and an unknown zone is refused.
    assert next_due(datetime(2026, 11, 27, 9, 0, tzinfo=UTC), {"every": "weekday"}, now).date().isoformat() == "2026-11-30"
    with pytest.raises(ValueError):
        next_due(sat, {"every": "day", "tz": "Mars/Base"}, now)

def test_a_member_can_leave_a_project_but_not_remove_others(client):
    import pytest
    from onemind_core.errors import ApiError
    service = client.app.state.work
    owner, ana, bo = (Principal("p-owner", "person", "owner"), Principal("p-ana", "person", "adult"),
                      Principal("p-bo", "person", "adult"))
    project = service.create_project(owner, ProjectFields(name="Team"))
    service.add_member(owner, project.id, ana)
    service.add_member(owner, project.id, bo)
    with pytest.raises(ApiError) as failure:
        service.remove_member(ana, project.id, bo.id)
    assert failure.value.status == 403
    service.remove_member(ana, project.id, ana.id)
    assert service.members(owner, project.id) == ["p-bo", "p-owner"]
    with pytest.raises(ApiError) as failure:
        service.get_project(ana, project.id)
    assert failure.value.status == 404


def test_deleting_a_project_removes_its_idempotency_receipts(client):
    from sqlalchemy import select
    from onemind_core.work.db import WorkCreateRow
    service = client.app.state.work
    made = _project(client)
    client.post("/v1/work/capture", json={"title": "x", "project_id": made["id"]}, headers={**OWNER, "Idempotency-Key": "rc1"})
    assert client.delete(f"/v1/work/projects/{made['id']}", headers=OWNER).status_code == 204
    with service.db.session() as session:
        assert not session.scalars(select(WorkCreateRow).where(WorkCreateRow.project_id == made["id"])).all()


def test_a_task_cannot_be_assigned_to_a_child_who_could_not_open_it(client):
    work = client.app.state.work
    project_id = _shared_project(client)
    work.person_role = lambda person_id: "child" if person_id == "adult" else None
    body = {"title": "Tidy room", "assignee": {"id": "adult"}, "project_id": project_id}
    refused = client.post("/v1/work/capture", json=body, headers={**OWNER, "Idempotency-Key": "c1"})
    assert refused.status_code == 422 and "assignee_cannot_see" in refused.text
    assert client.get("/v1/notifications", headers=ADULT).json() == []
    work.person_role = lambda person_id: "adult"
    assert client.post("/v1/work/capture", json=body, headers={**OWNER, "Idempotency-Key": "c2"}).status_code == 201



def test_today_and_upcoming_end_at_midnight_in_the_callers_zone(client, clock):
    clock.advance(3 * 3600)  # 01:00 UTC on the 12th, still the evening of the 11th in New York
    body = {"title": "Tomorrow morning", "due_at": "2026-11-12T15:00:00Z"}
    client.post("/v1/work/capture", json=body, headers={**OWNER, "Idempotency-Key": "z1"})

    def titles(view, tz=None):
        query = f"?view={view}" + (f"&tz={tz}" if tz else "")
        return [t["title"] for t in client.get("/v1/work/tasks" + query, headers=OWNER).json()]

    assert titles("today") == ["Tomorrow morning"] and titles("upcoming") == []  # UTC by default
    assert titles("today", "America/New_York") == [] and titles("upcoming", "America/New_York") == ["Tomorrow morning"]
    assert client.get("/v1/work/tasks?view=today&tz=Mars/Base", headers=OWNER).status_code == 422

@pytest.mark.parametrize("role", ["child", "teen"])
def test_an_adult_can_edit_a_task_a_child_assigned_to_themselves(client, role):
    service = client.app.state.work
    service.person_role = lambda person_id: role if person_id == "p-kid" else "adult"
    owner, kid = Principal("p-owner", "person", "owner"), Principal("p-kid", "person", role)
    project = service.create_project(owner, ProjectFields(name="Family"))
    service.add_member(owner, project.id, kid)
    task = service.create_task(kid, project.id, TaskFields(title="Tidy", assignee=PersonAssignee(id="p-kid")))
    done = service.replace_task(owner, project.id, task.id, expected_revision=task.revision,
                                fields=TaskFields(title="Tidy", status="done", assignee=PersonAssignee(id="p-kid")))
    assert done.status == "done" and done.assignee == PersonAssignee(id="p-kid")
    other = service.create_task(owner, project.id, TaskFields(title="Dishes"))
    with pytest.raises(ApiError) as failure:
        service.replace_task(owner, project.id, other.id, expected_revision=other.revision,
                             fields=TaskFields(title="Dishes", assignee=PersonAssignee(id="p-kid")))
    assert failure.value.status == 422


def test_a_monthly_repeat_clamps_to_a_short_month_and_returns_to_its_day():
    from datetime import UTC, datetime
    from onemind_core.work.parse import next_due
    now = datetime(2026, 1, 1, tzinfo=UTC)
    rule = {"every": "month", "interval": 1, "anchor_day": 31}
    due = datetime(2026, 1, 31, 9, 0, tzinfo=UTC)
    seen = []
    for _ in range(6):
        due = next_due(due, rule, now)
        seen.append(due.date().isoformat())
    assert seen == ["2026-02-28", "2026-03-31", "2026-04-30", "2026-05-31", "2026-06-30", "2026-07-31"]
    # leap February, and a 30th that is clamped only in February
    assert next_due(datetime(2028, 1, 31, 9, tzinfo=UTC), rule, now).date().isoformat() == "2028-02-29"
    assert next_due(datetime(2026, 1, 30, 9, tzinfo=UTC), {**rule, "anchor_day": 30}, now).date().isoformat() == "2026-02-28"
    assert next_due(datetime(2026, 2, 28, 9, tzinfo=UTC), {**rule, "anchor_day": 30}, now).date().isoformat() == "2026-03-30"
    # every 2 months and every year keep the anchor too; without one the due date's own day is used
    assert next_due(datetime(2026, 12, 31, 9, tzinfo=UTC), {**rule, "interval": 2}, now).date().isoformat() == "2027-02-28"
    assert next_due(datetime(2027, 2, 28, 9, tzinfo=UTC), {**rule, "interval": 2}, now).date().isoformat() == "2027-04-30"
    leap = {"every": "year", "interval": 1, "anchor_day": 29}
    assert next_due(datetime(2027, 2, 28, 9, tzinfo=UTC), leap, now).date().isoformat() == "2028-02-29"  # back on the 29th in a leap year
    assert next_due(datetime(2028, 2, 29, 9, tzinfo=UTC), leap, now).date().isoformat() == "2029-02-28"
    assert next_due(datetime(2026, 1, 31, 9, tzinfo=UTC), {"every": "month", "interval": 1}, now).date().isoformat() == "2026-02-28"


def test_a_repeating_task_due_on_the_31st_comes_back_to_the_31st(client, clock):
    from datetime import UTC, datetime
    body = {"title": "Pay rent", "due_at": "2026-01-31T09:00:00Z", "repeat": {"every": "month"}}
    task = client.post("/v1/work/capture", json=body, headers={**OWNER, "Idempotency-Key": "m31"}).json()
    path = f"/v1/work/projects/{task['project_id']}/tasks/{task['id']}"
    got, revision = [], 1
    for i in range(4):
        clock.now = datetime(2026, 1 + i, 20, tzinfo=UTC)  # each completion happens a few days before the due date
        done = client.patch(path, json={"status": "done"}, headers={**OWNER, "If-Match": str(revision)})
        assert done.status_code == 200, done.text
        got.append(done.json()["due_at"][:10])
        assert "anchor_day" not in done.json()["repeat"]  # internal, never in the public rule
        revision = done.json()["revision"]
    assert got == ["2026-02-28", "2026-03-31", "2026-04-30", "2026-05-31"]


def test_moving_the_due_date_or_editing_the_rule_starts_a_new_anchor(client, clock):
    from datetime import UTC, datetime
    clock.now = datetime(2026, 1, 20, tzinfo=UTC)
    body = {"title": "Pay rent", "due_at": "2026-01-31T09:00:00Z", "repeat": {"every": "month"}}
    task = client.post("/v1/work/capture", json=body, headers={**OWNER, "Idempotency-Key": "m31b"}).json()
    path = f"/v1/work/projects/{task['project_id']}/tasks/{task['id']}"
    first = client.patch(path, json={"status": "done"}, headers={**OWNER, "If-Match": "1"}).json()
    assert first["due_at"][:10] == "2026-02-28"
    # the person moves the due date to the 15th: the next occurrences follow the 15th, not the old 31st
    moved = client.patch(path, json={"due_at": "2026-03-15T09:00:00Z"}, headers={**OWNER, "If-Match": str(first["revision"])}).json()
    nxt = client.patch(path, json={"status": "done"}, headers={**OWNER, "If-Match": str(moved["revision"])}).json()
    assert nxt["due_at"][:10] == "2026-04-15"


def test_a_repeat_rules_zone_can_be_changed_through_the_task_patch(client):
    body = {"title": "Standup", "due_at": "2026-11-26T04:59:59Z", "repeat": {"every": "weekday", "tz": "America/New_York"}}
    task = client.post("/v1/work/capture", json=body, headers={**OWNER, "Idempotency-Key": "z1"}).json()
    path = f"/v1/work/projects/{task['project_id']}/tasks/{task['id']}"
    rule = {"every": "weekday", "interval": 1, "tz": "Europe/Paris"}
    changed = client.patch(path, json={"repeat": rule}, headers={**OWNER, "If-Match": "1"})
    assert changed.status_code == 200 and changed.json()["repeat"] == rule and changed.json()["due_at"].startswith("2026-11-26T04:59:59")
    log = client.get(path + "/activity", headers=OWNER).json()
    assert log[0]["fields"] == ["repeat"]
    bad = client.patch(path, json={"repeat": {**rule, "tz": "Mars/Base"}}, headers={**OWNER, "If-Match": "2"})
    assert bad.status_code == 422
    cleared = client.patch(path, json={"repeat": {"every": "weekday", "interval": 1}}, headers={**OWNER, "If-Match": "2"})
    assert cleared.status_code == 200 and cleared.json()["repeat"]["tz"] is None
    # with the zone cleared the rule counts in UTC again
    done = client.patch(path, json={"status": "done"}, headers={**OWNER, "If-Match": "3"}).json()
    assert done["due_at"].startswith("2026-11-27T04:59:59")  # UTC rule: next weekday, same UTC time
