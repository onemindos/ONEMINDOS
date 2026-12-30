# SPDX-License-Identifier: Apache-2.0
"""Exercise consent and atomic targeting with a persistent, test-only workload.

The real gateway handles the HTTP requests and action ledger in process. The
fixture implements the missing provider constraint in SQLite. It starts no
process, connects to no bus, and makes no claim about Kubernetes or systemd.
"""

import sqlite3
from contextlib import closing, contextmanager
from typing import Literal

import pytest
from pydantic import BaseModel, ConfigDict

from conftest import ADULT, OWNER_BOUND, action_body, make_client, owner_approve
from onemind_core.actions import FeatureAction
from onemind_core.errors import ApiError
from onemind_core.executors import ExecResult

ACTION = "test.optional_workload"
INITIAL = ("isolated-machine-a", "inert-instance", 1, 0, "synthetic")
STALE = "The fixture target, revision or current state changed."


class FixtureParams(BaseModel):
    model_config = ConfigDict(extra="forbid")
    machine: str
    workload: Literal["inert-instance"]
    revision: int
    running: bool


class FixtureWorkload:
    def __init__(self, path):
        self.path = path
        with self.connect() as db:
            db.execute("CREATE TABLE workload (machine TEXT, uid TEXT PRIMARY KEY, revision INTEGER, "
                       "running INTEGER, data TEXT)")
            db.execute("INSERT INTO workload VALUES (?, ?, ?, ?, ?)", INITIAL)

    @contextmanager
    def connect(self):
        with closing(sqlite3.connect(self.path, autocommit=False)) as db, db:
            yield db

    def read(self):
        with self.connect() as db:
            return db.execute("SELECT machine, uid, revision, running, data FROM workload").fetchone()

    def matches(self, params):
        machine, uid, revision, running, _ = self.read()
        return (machine, uid, revision, running) == (
            params["machine"], params["workload"], params["revision"], not params["running"],
        )

    def register(self, client, before_execute=None):
        def check_request(params, _principal):
            if not self.matches(params):
                raise ApiError(409, "stale_precondition", STALE)

        def run(action, finish):
            if before_execute is not None:
                before_execute()
            p = action.params
            with self.connect() as db:
                row = db.execute(
                    "UPDATE workload SET running = ?, revision = revision + 1 "
                    "WHERE machine = ? AND uid = ? AND revision = ? AND running = ? "
                    "RETURNING machine, uid, revision, running",
                    (p["running"], p["machine"], p["workload"], p["revision"], not p["running"]),
                ).fetchone()
            if row is None:
                finish(ExecResult("failed", STALE))
                return
            finish(ExecResult("succeeded", "Fixture state committed", steps=[{
                "machine": row[0], "workload": row[1], "revision": row[2], "running": bool(row[3]),
            }]))

        client.app.state.actions.register_type(ACTION, FeatureAction(
            "write", run, params_model=FixtureParams, bind_plan=True, check_request=check_request,
            check=lambda action: None if self.matches(action.params) else STALE,
        ))


@pytest.fixture
def workload(tmp_path):
    return FixtureWorkload(tmp_path / "inert.sqlite3")


def request(client, clock, key, *, running=True, machine=INITIAL[0], revision=1, headers=OWNER_BOUND):
    body = action_body(clock, type_=ACTION, key=key)
    body["params"] = {"machine": machine, "workload": INITIAL[1], "revision": revision, "running": running}
    return client.post("/v1/actions", json=body, headers=headers)


def filed(response):
    assert response.status_code == 201, response.text
    action = response.json()
    assert action["state"] == "awaiting_approval"
    assert action["plan"]["params"] == action["params"]
    return action


def test_test_registration_is_absent_in_ordinary_gateway(client, clock, executor, workload):
    rejected = request(client, clock, "unregistered")
    assert rejected.status_code == 422
    assert "unknown action type" in rejected.json()["message"]
    assert workload.read() == INITIAL
    assert executor.calls == []


def test_fixture_cycle_preserves_data_and_stays_stopped_after_gateway_reopen(settings, clock, workload):
    with make_client(settings, clock) as client:
        workload.register(client)
        assert request(client, clock, "wrong", machine="isolated-machine-b").status_code == 409
        assert request(client, clock, "adult", headers=ADULT).status_code == 403
        cancelled = filed(request(client, clock, "cancel"))
        assert client.post(f"/v1/actions/{cancelled['id']}/deny", headers=OWNER_BOUND).json()["state"] == "cancelled"
        assert owner_approve(client, cancelled["id"]).status_code == 409
        start = filed(request(client, clock, "start"))
        replay = request(client, clock, "start")
        assert replay.status_code == 200 and replay.json()["id"] == start["id"]
        assert workload.read() == INITIAL
        assert owner_approve(client, start["id"], headers=ADULT).status_code == 403
        assert owner_approve(client, start["id"]).json()["result"]["steps"] == [{
            "machine": INITIAL[0], "workload": INITIAL[1], "revision": 2, "running": True,
        }]
        assert owner_approve(client, start["id"]).status_code == 409
        assert workload.read()[2:4] == (2, 1)
        with workload.connect() as db:
            db.execute("UPDATE workload SET data = ?", ("written while running",))
        stop = filed(request(client, clock, "stop", running=False, revision=2))
        assert owner_approve(client, stop["id"], plan_sha256=start["plan_sha256"]).status_code == 409
        assert workload.read()[2:] == (2, 1, "written while running")
        assert owner_approve(client, stop["id"]).json()["state"] == "succeeded"
    with make_client(settings, clock) as reopened:
        assert workload.read()[2:] == (3, 0, "written while running")
        assert request(reopened, clock, "restart").status_code == 422
        assert workload.read()[2:] == (3, 0, "written while running")


def test_owner_stop_holds_overlapping_fixture_requests(client, clock, workload):
    workload.register(client)
    first = filed(request(client, clock, "first"))
    second = filed(request(client, clock, "second"))
    hold = client.post("/v1/stop", headers={**OWNER_BOUND, "Idempotency-Key": "hold"}, json={
        "scope": {"kind": "everything"}, "level": "pause", "duration": "15m",
    })
    assert hold.status_code == 200, hold.text
    assert owner_approve(client, first["id"]).json()["reason"] == "stop_active"
    assert workload.read() == INITIAL
    clock.advance(901)
    # The original proposals expire in 600 seconds. Two fresh proposals still share one revision.
    first = filed(request(client, clock, "after-hold-first"))
    second = filed(request(client, clock, "after-hold-second"))
    assert owner_approve(client, first["id"]).json()["state"] == "succeeded"
    assert owner_approve(client, second["id"]).status_code == 409
    assert workload.read() == (INITIAL[0], INITIAL[1], 2, 1, INITIAL[4])


@pytest.mark.parametrize("change", ["machine", "revision", "away_and_back"])
@pytest.mark.parametrize("phase", ["before_approval", "at_execute"])
def test_fixture_consent_refuses_target_drift_and_read_act_race(client, clock, workload, change, phase):
    def drift():
        with workload.connect() as db:
            if change == "machine":
                db.execute("UPDATE workload SET machine = ?", ("isolated-machine-b",))
            elif change == "away_and_back":
                db.execute("UPDATE workload SET machine = ?, revision = revision + 1", ("isolated-machine-b",))
                db.execute("UPDATE workload SET machine = ?, revision = revision + 1", (INITIAL[0],))
            else:
                db.execute("UPDATE workload SET revision = revision + 1")

    workload.register(client, before_execute=drift if phase == "at_execute" else None)
    action = filed(request(client, clock, "start"))
    if phase == "before_approval":
        drift()
    approval = owner_approve(client, action["id"])
    if phase == "before_approval":
        assert approval.status_code == 409
        assert client.get(f"/v1/actions/{action['id']}", headers=OWNER_BOUND).json()["state"] == "awaiting_approval"
    else:
        assert approval.status_code == 200
        assert approval.json()["state"] == "failed"
        assert approval.json()["result"]["message"] == STALE
    assert workload.read()[3:] == (0, "synthetic")
