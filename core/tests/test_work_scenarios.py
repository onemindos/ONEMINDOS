# SPDX-License-Identifier: Apache-2.0
"""Work scenarios ported from the closed first Work-engine draft (#798) onto the engine on main (#1662).

Each test keeps the intent of the scenario it came from. Where main's engine is built differently
(project-scoped task routes, a required Idempotency-Key, people-only writers, `repeat` instead of an
RRULE) the test says why and asserts main's contract with the same strength.

Static principals: owner and adult (people), guest, hermes (an AI agent with no delegation).
"""
from __future__ import annotations

import json
import time
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event

from conftest import ADULT, AGENT, GUEST, OWNER
from onemind_core.app import create_app
from onemind_core.auth import Principal
from onemind_core.work import parse
from test_identity import PASSWORD, csrf, idc, setup_owner  # noqa: F401 (pytest fixture)

W = "/v1/work"
OWNER_P = Principal("owner", "person", "owner")
ADULT_P = Principal("adult", "person", "adult")


def audit_lines(client) -> list[dict]:
    path = client.app.state.gateway.settings.audit_path
    return [json.loads(x) for x in path.read_text().splitlines()]


def key(name: str, who=OWNER) -> dict:
    return {**who, "Idempotency-Key": name}


def project(c, name="Home", ai="none", members=(), who=OWNER) -> str:
    r = c.post(f"{W}/projects", json={"name": name, "ai_access": ai}, headers=key("p-" + name, who))
    assert r.status_code == 201, r.text
    pid = r.json()["id"]
    for person in members:  # the static test people are not identity users, so add them through the service
        c.app.state.work.add_member(OWNER_P, pid, person)
    return pid


_n = iter(range(10_000))


def task(c, pid, who=OWNER, **kw) -> dict:
    r = c.post(f"{W}/capture", json={"title": "Do it", "project_id": pid, **kw}, headers=key(f"t{next(_n)}", who))
    assert r.status_code == 201, r.text
    return r.json()


def path(t: dict) -> str:
    return f"{W}/projects/{t['project_id']}/tasks/{t['id']}"


def patch(c, t, rev, who=OWNER, **kw):
    return c.patch(path(t), json=kw, headers={**who, "If-Match": f'"{rev}"'})


def iso(moment: datetime) -> str:
    return moment.isoformat().replace("+00:00", "Z")


# ---- optimistic concurrency ----------------------------------------------------------------------
def test_stale_revision_is_409_and_nothing_changes(client):
    t = task(client, project(client))
    ok = patch(client, t, t["revision"], title="First")
    assert ok.status_code == 200 and ok.json()["revision"] == t["revision"] + 1
    stale = patch(client, t, t["revision"], title="Second")
    assert stale.status_code == 409 and stale.json()["error"] == "stale_precondition"
    assert client.get(path(t), headers=OWNER).json()["title"] == "First"
    # A delete on the old revision is refused the same way and removes nothing.
    assert client.delete(path(t), headers={**OWNER, "If-Match": f'"{t["revision"]}"'}).status_code == 409
    assert client.get(path(t), headers=OWNER).status_code == 200
    # Main requires the If-Match header at the schema (a missing header is a 422, not the draft's 428);
    # what matters is the same: no revision, no write.
    missing = client.patch(path(t), json={"title": "x"}, headers=OWNER)
    assert missing.status_code in (422, 428)
    assert client.get(path(t), headers=OWNER).json()["title"] == "First"


def test_two_writers_with_the_same_revision_are_serialised(client):
    """A writer takes the project's write lock (a guarded UPDATE, which SQLite and PostgreSQL both honour)
    before it reads the task's revision, so a second writer holding the same revision is refused."""
    t = task(client, project(client))
    statements: list[str] = []
    engine = client.app.state.work.db.engine

    def spy(conn, cursor, statement, *a):
        statements.append(" ".join(statement.split()).lower())

    event.listen(engine, "before_cursor_execute", spy)
    try:
        assert patch(client, t, 1, priority=2).status_code == 200
        assert patch(client, t, 1, priority=3).status_code == 409
    finally:
        event.remove(engine, "before_cursor_execute", spy)
    # In each write, the project lock (UPDATE work_projects ...) precedes the read of the task row.
    lock = [i for i, s in enumerate(statements) if s.startswith("update work_projects")]
    reads = [i for i, s in enumerate(statements) if s.startswith("select") and "from work_tasks" in s]
    assert len(lock) >= 2, statements
    for start in lock:
        assert any(r > start for r in reads), statements
    final = client.get(path(t), headers=OWNER).json()
    assert (final["priority"], final["revision"]) == (2, 2)


def test_dependency_cycles_are_refused(client):
    pid = project(client)
    a, b, c = (task(client, pid, title=x) for x in "abc")
    # a needs b, b needs c
    assert patch(client, a, 1, dependencies=[b["id"]]).status_code == 200
    assert patch(client, b, 1, dependencies=[c["id"]]).status_code == 200
    # c needing a closes the loop; a needing itself is the shortest loop
    loop = patch(client, c, 1, dependencies=[a["id"]])
    assert loop.status_code == 409 and loop.json()["reason"] == "dependency_cycle"
    own = patch(client, a, 2, dependencies=[a["id"]])
    assert own.status_code == 409 and own.json()["reason"] == "dependency_cycle"
    # the refused writes changed nothing: no new revision, edges as they were
    assert client.get(path(c), headers=OWNER).json()["dependencies"] == []
    assert client.get(path(a), headers=OWNER).json()["dependencies"] == [b["id"]]
    assert client.get(path(a), headers=OWNER).json()["revision"] == 2
    # an unknown task id is not a dependency
    assert patch(client, c, 1, dependencies=["tsk_nope"]).status_code == 404


def test_a_task_that_waits_on_an_open_task_cannot_be_completed(client):
    """The draft refused to complete a task while something it waits on was open. Main stored the edge but
    never enforced it at completion; #1662 fixes that in replace_task (409 blocked_by_dependency)."""
    pid = project(client)
    a, b = task(client, pid, title="a"), task(client, pid, title="b")
    assert patch(client, a, 1, dependencies=[b["id"]]).status_code == 200
    blocked = patch(client, a, 2, status="done")
    assert blocked.status_code == 409 and blocked.json()["reason"] == "blocked_by_dependency"
    assert client.get(path(a), headers=OWNER).json()["status"] == "todo"
    assert patch(client, b, 1, status="done").status_code == 200  # finishing the blocker frees it
    assert patch(client, a, 2, status="done").json()["status"] == "done"
    # a repeating task is held back the same way, and clearing the edge frees it too
    c = task(client, pid, title="c", due_at=iso(datetime.now(UTC) + timedelta(days=1)), repeat={"every": "day"})
    d = task(client, pid, title="d")
    assert patch(client, c, 1, dependencies=[d["id"]]).status_code == 200
    assert patch(client, c, 2, status="done").status_code == 409
    assert patch(client, c, 2, status="done", dependencies=[]).status_code == 200


# ---- who may see and change what -------------------------------------------------------------------
def test_a_non_member_gets_404_and_a_guest_403(client):
    pid = project(client)
    t = task(client, pid)
    comments = path(t) + "/comments"
    stamp = {**ADULT, "If-Match": '"1"', "Idempotency-Key": "x"}
    attempts = (
        ("get", f"{W}/projects/{pid}", None), ("get", path(t), None), ("get", comments, None),
        ("post", comments, {"body": "hi"}), ("patch", f"{W}/projects/{pid}", {"name": "x"}),
        ("patch", path(t), {"title": "x"}), ("delete", path(t), None), ("get", path(t) + "/activity", None),
        ("get", f"{W}/projects/{pid}/members", None), ("get", f"{W}/projects/{pid}/sections", None),
    )
    for method, url, body in attempts:
        r = getattr(client, method)(url, headers=stamp, **({"json": body} if body else {}))
        assert r.status_code == 404, (method, url, r.status_code)
    assert client.delete(f"{W}/projects/{pid}", headers=ADULT).status_code == 404
    assert client.get(f"{W}/projects", headers=ADULT).json() == []
    assert client.post(f"{W}/capture", json={"title": "x", "project_id": pid}, headers=key("nm", ADULT)).status_code == 404
    assert client.get(f"{W}/tasks", headers=ADULT).json() == []
    assert client.get(f"{W}/tasks?project_id={pid}", headers=ADULT).status_code == 404
    for url in ("/projects", "/tasks", "/tasks?view=today", "/tasks?view=inbox", f"/projects/{pid}"):
        assert client.get(W + url, headers=GUEST).status_code == 403, url
    assert client.post(f"{W}/capture", json={"title": "x"}, headers=key("g", GUEST)).status_code == 403
    # nothing the adult tried changed the task
    assert client.get(path(t), headers=OWNER).json() == t
    # once added, the adult sees it, but a member is not the creator
    client.app.state.work.add_member(OWNER_P, pid, ADULT_P)
    assert client.get(path(t), headers=ADULT).status_code == 200
    assert client.delete(f"{W}/projects/{pid}", headers=ADULT).status_code == 403


# ---- idempotent capture ------------------------------------------------------------------------------
def test_capture_with_an_idempotency_key_makes_one_task(client, clock):
    pid = project(client, "Home")
    text = "Pay rent tomorrow #Home @bills p1"
    h = key("phone-1")
    first = client.post(f"{W}/quick-add", json={"text": text, "tz": "UTC"}, headers=h)
    again = client.post(f"{W}/quick-add", json={"text": text, "tz": "UTC"}, headers=h)
    assert (first.status_code, again.status_code) == (201, 200)
    assert first.json()["id"] == again.json()["id"]
    t = first.json()
    assert (t["title"], t["priority"], t["labels"], t["project_id"]) == ("Pay rent", 1, ["bills"], pid)
    due = datetime.fromisoformat(t["due_at"].replace("Z", "+00:00"))
    assert due == datetime.combine((clock.now + timedelta(days=1)).date(), datetime.max.time().replace(microsecond=0), tzinfo=UTC)
    assert len(client.get(f"{W}/tasks", headers=OWNER).json()) == 1
    other = client.post(f"{W}/quick-add", json={"text": "Something else"}, headers=h)
    assert other.status_code == 409 and other.json()["reason"] == "idempotency_mismatch"
    # The same holds for structured capture.
    body = {"title": "Plain", "project_id": pid}
    one = client.post(f"{W}/capture", json=body, headers=key("c1"))
    two = client.post(f"{W}/capture", json=body, headers=key("c1"))
    assert (one.status_code, two.status_code, one.json()["id"] == two.json()["id"]) == (201, 200, True)
    assert client.post(f"{W}/capture", json={**body, "title": "Changed"}, headers=key("c1")).status_code == 409
    # Main requires a key on every create (the draft made one task per call without it), so a retry can
    # never double-file: no key is a 422 and creates nothing.
    assert client.post(f"{W}/capture", json=body, headers=OWNER).status_code == 422
    assert client.post(f"{W}/quick-add", json={"text": "Buy milk"}, headers=OWNER).status_code == 422
    assert len(client.get(f"{W}/tasks", headers=OWNER).json()) == 2
    # no #project lands in the Inbox; an unknown project is refused and creates nothing
    client.post(f"{W}/quick-add", json={"text": "Buy milk"}, headers=key("m1"))
    client.post(f"{W}/quick-add", json={"text": "Buy eggs"}, headers=key("m2"))
    assert sorted(x["title"] for x in client.get(f"{W}/tasks?view=inbox", headers=OWNER).json()) == ["Buy eggs", "Buy milk"]
    before = len(client.get(f"{W}/tasks", headers=OWNER).json())
    assert client.post(f"{W}/quick-add", json={"text": "x #Nowhere"}, headers=key("n1")).status_code == 422
    assert len(client.get(f"{W}/tasks", headers=OWNER).json()) == before


# ---- the event, audit and activity trail ------------------------------------------------------------
def test_every_write_leaves_an_event_an_audit_row_and_activity(client):
    pid = project(client, members=[ADULT_P])
    t = task(client, pid, assignee={"id": "adult"}, title="Quiet title")
    patch(client, t, 1, title="Renamed", priority=2)
    client.post(path(t) + "/comments", json={"body": "secret words"}, headers=key("cm"))
    patch(client, t, 2, status="done")
    client.delete(path(t), headers={**OWNER, "If-Match": '"3"'})
    rows = [r for r in audit_lines(client) if r["event"].startswith("work.")]
    names = [r["event"] for r in rows]
    for want in ("work.project_created", "work.task_created", "work.task.assigned", "work.task_updated",
                 "work.task_completed", "work.task_deleted"):
        assert want in names, names
    assert all(r["principal"]["kind"] == "person" and r["principal"]["id"] == "owner" for r in rows)
    text = json.dumps(rows)
    assert "secret words" not in text and "Renamed" not in text and "Quiet title" not in text  # ids, never typed text
    for r in rows:
        payload = r["data"]["payload"]
        assert set(payload) <= {"task_id", "project_id", "person_id"} | {"data"}, payload
    updated = next(r for r in rows if r["event"] == "work.task_updated")
    assert updated["data"]["payload"] == {"task_id": t["id"], "project_id": pid}


def test_activity_lists_what_happened(client):
    t = task(client, project(client))
    patch(client, t, 1, priority=1, title="Renamed")
    patch(client, t, 2, status="done")
    patch(client, t, 3, status="todo")
    got = client.get(path(t) + "/activity", headers=OWNER)
    assert got.status_code == 200
    assert [(a["kind"], a["fields"], a["actor_id"]) for a in got.json()] == [
        ("reopened", [], "owner"), ("completed", [], "owner"), ("updated", ["priority", "title"], "owner"),
        ("created", [], "owner")]
    assert "Renamed" not in got.text  # field names, never what people typed
    assert client.get(path(t) + "/activity", headers=GUEST).status_code == 403


# ---- AI agents ---------------------------------------------------------------------------------------
def agent_bearer(c, scopes) -> dict:
    token = c.post("/v1/tokens", headers=csrf(c), json={
        "name": "work agent", "principal": {"kind": "agent", "id": "agent:work"}, "scopes": scopes})
    assert token.status_code == 201, token.text
    return {"Authorization": "Bearer " + token.json()["one_time"]["token"]}


def owner_project(c, name, ai) -> str:
    r = c.post(f"{W}/projects", json={"name": name, "ai_access": ai}, headers={**csrf(c), "Idempotency-Key": "p-" + name})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def owner_task(c, pid, title="Do it") -> dict:
    r = c.post(f"{W}/capture", json={"title": title, "project_id": pid}, headers={**csrf(c), "Idempotency-Key": "t-" + title})
    assert r.status_code == 201, r.text
    return r.json()


def test_an_agent_sees_only_what_ai_access_lets_it(idc):
    setup_owner(idc)
    owner = csrf(idc)
    pid = owner_project(idc, "Shared", "none")
    t = owner_task(idc, pid)
    bearer = agent_bearer(idc, ["work:read"])
    # none: the agent cannot see the project, its tasks or even that it exists
    assert idc.get(path(t), headers=bearer).status_code == 404
    assert idc.get(f"{W}/tasks?project_id={pid}", headers=bearer).status_code == 404
    assert idc.get(f"{W}/tasks", headers=bearer).json() == []
    # read: it can look, not change
    assert idc.patch(f"{W}/projects/{pid}", json={"ai_access": "read"}, headers=owner).status_code == 200
    assert idc.get(path(t), headers=bearer).status_code == 200
    assert [x["id"] for x in idc.get(f"{W}/tasks", headers=bearer).json()] == [t["id"]]
    assert idc.post(f"{W}/capture", json={"title": "x", "project_id": pid}, headers={**bearer, "Idempotency-Key": "a1"}).status_code == 403
    assert idc.patch(path(t), json={"title": "x"}, headers={**bearer, "If-Match": '"1"'}).status_code == 403
    assert idc.post(path(t) + "/comments", json={"body": "hi"}, headers={**bearer, "Idempotency-Key": "a2"}).status_code == 403
    # work: main still never lets an agent write (writers are household people; "AI never actuates without
    # human approval"), so this level lets it read exactly as `read` does and no more.
    assert idc.patch(f"{W}/projects/{pid}", json={"ai_access": "work"}, headers=owner).status_code == 200
    assert idc.get(path(t), headers=bearer).status_code == 200
    assert idc.post(f"{W}/capture", json={"title": "x", "project_id": pid}, headers={**bearer, "Idempotency-Key": "a3"}).status_code == 403
    assert idc.patch(path(t), json={"title": "x"}, headers={**bearer, "If-Match": '"1"'}).status_code == 403
    # back to none: gone at once
    assert idc.patch(f"{W}/projects/{pid}", json={"ai_access": "none"}, headers=owner).status_code == 200
    assert idc.get(path(t), headers=bearer).status_code == 404
    assert idc.get(f"{W}/tasks", headers=bearer).json() == []
    assert idc.get(path(t), headers=owner).json()["title"] == "Do it"  # nothing was changed


def test_an_agent_never_creates_projects_or_deletes_or_decides_access(idc):
    setup_owner(idc)
    pid = owner_project(idc, "Open", "work")
    t = owner_task(idc, pid)
    # a token cannot even be minted for an agent with the write scope
    minted = idc.post("/v1/tokens", headers=csrf(idc), json={
        "name": "w", "principal": {"kind": "agent", "id": "agent:w"}, "scopes": ["work:read", "work:write"]})
    assert minted.status_code == 403, minted.text
    for bearer in (agent_bearer(idc, ["work:read"]), AGENT):
        h = {**bearer, "Idempotency-Key": "z" + str(len(bearer))}
        assert idc.post(f"{W}/projects", json={"name": "Mine"}, headers=h).status_code == 403
        assert idc.delete(path(t), headers={**bearer, "If-Match": '"1"'}).status_code == 403
        assert idc.delete(f"{W}/projects/{pid}", headers=bearer).status_code == 403
        assert idc.patch(f"{W}/projects/{pid}", json={"ai_access": "work"}, headers=bearer).status_code == 403
        assert idc.put(f"{W}/projects/{pid}/members/hermes", headers=bearer).status_code == 403
        assert idc.post(f"{W}/capture", json={"title": "no project"}, headers=h).status_code == 403  # the Inbox is people's
    assert idc.get(path(t), headers=csrf(idc)).status_code == 200  # nothing was removed
    # an agent's own bearer with no delegation by a person reads nothing either
    assert idc.get(f"{W}/tasks", headers=AGENT).status_code == 403
    # project lists, members and history are a person's view; a delegated agent reads tasks only
    reader = agent_bearer(idc, ["work:read"])
    for url in (f"{W}/projects", f"{W}/projects/{pid}", f"{W}/projects/{pid}/members", path(t) + "/activity"):
        assert idc.get(url, headers=reader).status_code == 403, url
    assert idc.get(f"{W}/tasks?view=inbox", headers=reader).json() == []


def test_agents_and_machines_are_never_assignees(client):
    """The draft let a project with ai_access work assign tasks to an agent or machine. In main the assignee is
    a person who is a member (PersonAssignee), so no ai_access level can hand work to an AI; AI only reads."""
    quiet = project(client, "Quiet", ai="none")
    busy = project(client, "Busy", ai="work", members=[ADULT_P])
    for pid in (quiet, busy):
        for who in ({"kind": "agent", "id": "hermes"}, {"kind": "machine", "id": "lab-1"}):
            r = client.post(f"{W}/capture", json={"title": "x", "project_id": pid, "assignee": who}, headers=key(f"a{next(_n)}"))
            assert r.status_code == 422, (pid, who, r.text)
        # a bare id means a person: an agent's or machine's id is not a member
        for ident in ("hermes", "lab-1", "ghost"):
            r = client.post(f"{W}/capture", json={"title": "x", "project_id": pid, "assignee": {"id": ident}}, headers=key(f"b{next(_n)}"))
            assert r.status_code == 404, (pid, ident, r.text)
    inbox = client.post(f"{W}/capture", json={"title": "x", "assignee": {"kind": "machine", "id": "lab-1"}}, headers=key("ib"))
    assert inbox.status_code == 422
    ok = task(client, busy, assignee={"id": "adult"})
    assert ok["assignee"] == {"kind": "person", "id": "adult"}
    # lowering ai_access leaves a person's assignment alone; an update cannot hand it to an agent either
    assert client.patch(f"{W}/projects/{busy}", json={"ai_access": "read"}, headers=OWNER).status_code == 200
    assert client.get(path(ok), headers=OWNER).json()["assignee"]["id"] == "adult"
    refused = patch(client, ok, 1, assignee={"kind": "agent", "id": "hermes"})
    assert refused.status_code == 422
    assert client.get(path(ok), headers=OWNER).json()["revision"] == 1


def test_a_task_cannot_carry_anything_that_acts_outside_the_work_tables(client):
    """Main's task has a closed set of fields (extra="forbid"), so a webhook, command or action cannot ride on
    one. The draft's attachment `asset_ref` and `fields` do not exist in main, so they are refused the same way."""
    pid = project(client)
    bad = [
        {"webhook": "https://example.invalid/hook"}, {"run": "reboot"}, {"action": {"type": "app.install"}},
        {"fields": {"url": ["a"]}}, {"asset_ref": "https://example.invalid/x"}, {"asset_ref": "files:../etc/passwd"},
        {"asset_ref": "file:///etc/passwd"}, {"callback": "x"}, {"rrule": "FREQ=SECONDLY"},
        {"labels": ["x" * 65]}, {"labels": [""]}, {"title": "x" * 161}, {"priority": 9}, {"status": "running"},
        {"repeat": {"every": "second"}}, {"repeat": {"every": "day", "interval": 0}},
        {"repeat": {"every": "day", "run": "reboot"}}, {"repeat": {"every": "day", "tz": "Not/AZone"}},
        {"assignee": {"id": "adult", "kind": "agent"}},
    ]
    for extra in bad:
        r = client.post(f"{W}/capture", json={"title": "x", "project_id": pid, **extra}, headers=key(f"bad{next(_n)}"))
        assert r.status_code == 422, (extra, r.status_code, r.text)
    t = task(client, pid)
    for extra in ({"callback": "x"}, {"webhook": "https://example.invalid/hook"}, {"repeat": {"every": "second"}}):
        assert patch(client, t, 1, **extra).status_code == 422
    assert client.get(path(t), headers=OWNER).json()["revision"] == 1
    assert client.get(f"{W}/tasks", headers=OWNER).json() == [t]


def test_a_repeat_without_a_due_date_never_moves_anything(client):
    """The draft refused a repeat with no due date. Main stores it but it has no effect: completing the task just
    completes it, because there is no date to move (replace_task moves only a task that has a due_at)."""
    t = task(client, project(client), repeat={"every": "day"})
    done = patch(client, t, 1, status="done").json()
    assert (done["status"], done["due_at"]) == ("done", None)


# ---- quick add, recurrence, views -------------------------------------------------------------------
NOW = datetime(2026, 11, 11, 22, 0, tzinfo=UTC)  # a Wednesday


def test_quick_add_tokens():
    p = parse.parse_quick_add("Call dad every week at 5pm #Family @phone @love p2 +ana", NOW)
    assert (p["title"], p["project"], p["labels"], p["priority"], p["assignee"]) == (
        "Call dad", "Family", ["phone", "love"], 2, "ana")
    assert p["repeat"] == {"every": "week", "interval": 1}
    assert p["due_at"] == datetime(2026, 11, 12, 17, 0, tzinfo=UTC) and not p["due_all_day"]  # 22:00 UTC is past 17:00, so tomorrow
    assert parse.parse_quick_add("x in 3 days", NOW)["due_at"] == datetime(2026, 11, 14, 23, 59, 59, tzinfo=UTC)
    assert parse.parse_quick_add("x next friday", NOW)["due_at"].date().isoformat() == "2026-11-13"
    assert parse.parse_quick_add("x 2026-12-01 17:30", NOW)["due_at"] == datetime(2026, 12, 1, 17, 30, tzinfo=UTC)
    assert parse.parse_quick_add("x every 2 weeks", NOW)["repeat"] == {"every": "week", "interval": 2}
    assert parse.parse_quick_add("x every weekday", NOW)["repeat"]["every"] == "weekday"
    plain = parse.parse_quick_add("Buy 2 apples", NOW)
    assert plain["title"] == "Buy 2 apples" and plain["due_at"] is None
    # "today" is the caller's today: 22:00 UTC is already Thursday in Tokyo
    assert parse.parse_quick_add("x today", NOW, "Asia/Tokyo")["due_at"] == datetime(2026, 11, 12, 14, 59, 59, tzinfo=UTC)
    for bad in ("", "#Home @x p1", "x 2026-13-45", "x at 13pm"):
        with pytest.raises(ValueError):
            parse.parse_quick_add(bad, NOW)
    with pytest.raises(ValueError):
        parse.parse_quick_add("x", NOW, "Not/AZone")


def test_parse_previews_without_creating(client):
    pid = project(client, "Home")
    r = client.post(f"{W}/parse", json={"text": "Mow lawn saturday #Home p3"}, headers=OWNER)
    assert r.status_code == 200 and r.json()["project_id"] == pid and r.json()["priority"] == 3
    assert r.json()["project_found"] is True
    assert client.get(f"{W}/tasks", headers=OWNER).json() == []
    assert client.post(f"{W}/parse", json={"text": "Mow lawn"}, headers=GUEST).status_code == 403
    assert client.post(f"{W}/parse", json={"text": "x", "tz": "Not/AZone"}, headers=OWNER).status_code == 422


def test_a_repeating_task_moves_to_its_next_date_when_done(client, clock):
    pid = project(client)
    due = clock.now + timedelta(hours=2)
    t = task(client, pid, due_at=iso(due), repeat={"every": "day", "interval": 1})
    done = patch(client, t, 1, status="done").json()
    assert done["status"] == "todo" and done["revision"] == 2
    assert datetime.fromisoformat(done["due_at"].replace("Z", "+00:00")) == due + timedelta(days=1)
    kinds = [a["kind"] for a in client.get(path(t) + "/activity", headers=OWNER).json()]
    assert kinds[0] == "completed"
    assert parse.next_due(datetime(2026, 1, 31, 9, tzinfo=UTC), {"every": "month", "interval": 1}, datetime(2026, 1, 1, tzinfo=UTC)).date().isoformat() == "2026-02-28"


def test_today_upcoming_and_inbox(client, clock):
    pid = project(client, members=[ADULT_P])
    soon, late, week = (iso(clock.now + d) for d in (timedelta(hours=1), -timedelta(days=2), timedelta(days=3)))
    tonight = task(client, pid, title="today", due_at=soon)
    old = task(client, pid, title="old", due_at=late)
    task(client, pid, title="later", due_at=week)
    task(client, pid, title="undated")
    today = {x["title"] for x in client.get(f"{W}/tasks?view=today", headers=OWNER).json()}
    # main's Today is everything due by the end of today, overdue included, in a project you belong to
    assert today == {"today", "old"}
    assert [x["title"] for x in client.get(f"{W}/tasks?view=upcoming", headers=OWNER).json()] == ["later"]
    assert {x["title"] for x in client.get(f"{W}/tasks?view=today", headers=ADULT).json()} == today  # shared project
    patch(client, old, 1, status="done")
    assert {x["id"] for x in client.get(f"{W}/tasks?view=today", headers=OWNER).json()} == {tonight["id"]}
    r = client.post(f"{W}/capture", json={"title": "inbox one"}, headers=key("inb"))
    assert r.status_code == 201
    assert [x["title"] for x in client.get(f"{W}/tasks?view=inbox", headers=OWNER).json()] == ["inbox one"]
    assert client.get(f"{W}/tasks?view=inbox", headers=ADULT).json() == []  # the Inbox is private
    assert client.get(f"{W}/tasks?view=today&tz=Not/AZone", headers=OWNER).status_code == 422


# ---- reminders reach only the assignee --------------------------------------------------------------
def inbox_titles(c, who) -> list[str]:
    r = c.get("/v1/notifications", headers=who)
    assert r.status_code == 200, r.text
    return [i["title"] for i in r.json()]


@contextmanager
def box(settings, clock, executor):
    """One run of the gateway on the same database. The reminder sweep runs when it starts, so a new run at a
    later clock is the next sweep (the loop itself sleeps in real time)."""
    app = create_app(settings, clock=clock, executor=executor)
    with TestClient(app) as c:
        yield c


def settle(c, who, title, tries=60) -> list[str]:
    """The startup sweep runs in a worker thread; wait for its notices to land."""
    for _ in range(tries):
        got = inbox_titles(c, who)
        if title in got:
            return got
        time.sleep(0.05)
    return inbox_titles(c, who)


def test_assigned_due_soon_and_overdue_reach_only_the_assignee(settings, clock, executor):
    with box(settings, clock, executor) as c:
        pid = project(c, members=[ADULT_P])
        t = task(c, pid, title="Fix the gate", assignee={"id": "adult"})
        assert "Assigned to you: Fix the gate" in inbox_titles(c, ADULT)
        assert not any("Fix the gate" in x for x in inbox_titles(c, OWNER))
        task(c, pid, title="Self task", assignee={"id": "owner"})
        assert not any("Self task" in x for x in inbox_titles(c, OWNER))  # you are not told about your own doing
        due = clock.now + timedelta(hours=5)
        assert patch(c, t, 1, due_at=iso(due)).status_code == 200
    with box(settings, clock, executor) as c:  # next sweep: due within a day
        assert "Due soon: Fix the gate" in settle(c, ADULT, "Due soon: Fix the gate")
        assert c.app.state.work.sweep() == []  # once per due date
    clock.advance(6 * 3600)
    with box(settings, clock, executor) as c:  # next sweep: late
        assert "Overdue: Fix the gate" in settle(c, ADULT, "Overdue: Fix the gate")
        assert c.app.state.work.sweep() == []
        assert not any("Fix the gate" in x for x in inbox_titles(c, OWNER))
        assert not any("Self task" in x for x in inbox_titles(c, OWNER))


def test_titles_never_reach_the_household_audit_log(settings, clock, executor):
    """An adult who is not a member can read every audit line; assigned and reminder lines carry ids only."""
    with box(settings, clock, executor) as c:
        pid = project(c)  # the adult is not a member
        t = task(c, pid, title="See lawyer", assignee={"id": "owner"}, due_at=iso(clock.now + timedelta(hours=5)))
        assert c.get(path(t), headers=ADULT).status_code == 404
    with box(settings, clock, executor) as c:
        settle(c, OWNER, "Due soon: See lawyer")
    clock.advance(6 * 3600)
    with box(settings, clock, executor) as c:
        settle(c, OWNER, "Overdue: See lawyer")
        r = c.get("/v1/audit/events?event=work.*&limit=200", headers=ADULT)
        assert r.status_code == 200, r.text
        assert "work.task.due_soon" in r.text and "work.task.overdue" in r.text
        assert "See lawyer" not in r.text
        assert "Overdue: See lawyer" in inbox_titles(c, OWNER)  # the assignee still reads the title in their inbox
