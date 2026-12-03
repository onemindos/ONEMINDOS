# SPDX-License-Identifier: Apache-2.0
"""Market 3.0 task 11: app.move between machines (unit level; the real two-machine drill is UNVERIFIED).

Done when: the data checksum must match before anything is switched, any failure leaves the app where it was,
the old copy is kept 7 days and then removed, and the request is an owner-approved action (sensitive, L2).
"""
from __future__ import annotations

from datetime import timedelta
from types import SimpleNamespace

import pytest
from conftest import OWNER
from test_backups import bk, iso, notes_app  # noqa: F401 - fixtures
from test_cpufit import ingest

from onemind_core.backups.move import KEEP_OLD_DAYS, BackupRef, MoveError


class Machines:
    """A recording stand-in for the machine side, with one switch per way a step can fail."""

    def __init__(self, fail: str | None = None, target_sum: str = "c0ffee"):
        self.fail, self.target_sum, self.calls = fail, target_sum, []

    def _do(self, name, *a):
        self.calls.append((name, *a))
        if self.fail == name:
            raise MoveError(f"{name} broke")

    def backup(self, app_id, node_id):
        self._do("backup", app_id, node_id)
        return BackupRef("snap1", "c0ffee")

    def restore(self, app_id, node_id, ref):
        self._do("restore", app_id, node_id)
        return self.target_sum

    def discard_restored(self, app_id, node_id):
        self._do("discard_restored", app_id, node_id)

    def switch(self, app_id, a, b):
        self._do("switch", app_id, a, b)

    def revert(self, app_id, a, b):
        self._do("revert", app_id, a, b)

    def discard_old(self, app_id, node_id):
        self._do("discard_old", app_id, node_id)


def act(to="pi5", app="notes"):
    return SimpleNamespace(id="act-move-1", params={"app_id": app, "to_node_id": to})


@pytest.fixture
def two(client, bk):  # noqa: F811
    """notes on the hub; a second machine online."""
    ingest(client, node_id="hub1", role="hub", hostname="hub1")
    ingest(client, node_id="pi5", role="node", hostname="Pi-Garage", arch="arm64")
    return bk


def names(m):
    return [c[0] for c in m.calls]


def test_a_matching_checksum_moves_the_app_and_registers_the_new_machine(two, client):
    m = two.moves.ports = Machines()
    r = two.moves.run(act())
    assert r.outcome == "succeeded"
    assert names(m) == ["backup", "restore", "switch"]
    assert two.nodes.where() == {"notes": "pi5"}
    row = two.repo.active_move("notes")
    assert row is None  # finished
    (mv,) = [x for x in two.repo.moves_due(two.gw.clock() + timedelta(days=KEEP_OLD_DAYS + 1))]
    assert (mv.from_node, mv.to_node, mv.state, mv.checksum) == ("hub1", "pi5", "done", "c0ffee")
    assert mv.keep_until - mv.finished_at == timedelta(days=KEEP_OLD_DAYS)


def test_a_checksum_that_differs_stops_before_the_switch_and_cleans_the_target(two):
    m = two.moves.ports = Machines(target_sum="bad")
    r = two.moves.run(act())
    assert r.outcome == "failed" and "checksum" in r.message
    assert names(m) == ["backup", "restore", "discard_restored"]  # never switched
    assert two.nodes.where() == {}  # still on the hub


@pytest.mark.parametrize("fail,expected", [
    ("backup", ["backup"]),
    ("restore", ["backup", "restore", "discard_restored"]),
    ("switch", ["backup", "restore", "switch", "revert", "discard_restored"]),
])
def test_any_failure_leaves_the_app_where_it_was(two, fail, expected):
    m = two.moves.ports = Machines(fail=fail)
    r = two.moves.run(act())
    assert r.outcome == "failed"
    assert names(m) == expected
    assert two.nodes.where() == {}
    (mv,) = [x for x in two.repo.moves_due(two.gw.clock())] or [None]  # a failed move is never "due"
    assert mv is None and two.repo.active_move("notes") is None


def test_a_failed_revert_is_reported_as_unknown_not_as_clean(two):
    class M(Machines):
        def revert(self, *a):
            raise MoveError("no route to the old machine")
    two.moves.ports = M(fail="switch")
    r = two.moves.run(act())
    assert r.outcome == "outcome_unknown" and "putting the app back" in r.message


def test_a_failure_recording_the_new_machine_reverts_the_switch(two, monkeypatch):
    m = two.moves.ports = Machines()
    monkeypatch.setattr(two.nodes, "register", lambda *a: (_ for _ in ()).throw(RuntimeError("db down")))
    r = two.moves.run(act())
    assert r.outcome == "failed" and "revert" in names(m) and two.nodes.where() == {}


def test_the_old_copy_is_removed_only_after_seven_days(two, clock):
    m = two.moves.ports = Machines()
    two.moves.run(act())
    assert two.moves.sweep() == 0 and "discard_old" not in names(m)
    clock.now += timedelta(days=KEEP_OLD_DAYS, seconds=1)
    assert two.moves.sweep() == 1 and m.calls[-1] == ("discard_old", "notes", "hub1")
    assert two.moves.sweep() == 0  # once only


def test_a_failing_cleanup_is_retried(two, clock):
    m = two.moves.ports = Machines()
    two.moves.run(act())
    clock.now += timedelta(days=KEEP_OLD_DAYS + 1)
    m.fail = "discard_old"
    assert two.moves.sweep() == 0
    m.fail = None
    assert two.moves.sweep() == 1


def test_the_request_is_refused_until_the_machines_can_do_it(two, client, clock):
    r = client.post("/v1/actions", headers={**OWNER, "Idempotency-Key": "mv-1"}, json=_body("mv-1", clock.now))
    assert r.status_code == 503 and "move_unavailable" in r.text


@pytest.mark.parametrize("to,why", [("hub1", "already runs"), ("ghost", "has not reported")])
def test_a_bad_target_is_refused_at_request_time(two, client, clock, to, why):
    two.moves.ports = Machines()
    r = client.post("/v1/actions", headers={**OWNER, "Idempotency-Key": "mv-2"}, json=_body("mv-2", clock.now, to))
    assert r.status_code == 409 and why in r.text


def test_an_owner_files_it_and_it_waits_for_approval(two, client, clock):
    m = two.moves.ports = Machines()
    r = client.post("/v1/actions", headers={**OWNER, "Idempotency-Key": "mv-3"}, json=_body("mv-3", clock.now))
    assert r.status_code == 201, r.text
    assert r.json()["state"] == "awaiting_approval" and r.json()["risk"] == "sensitive"
    assert m.calls == []  # nothing moves before approval


def _body(key, when, to="pi5"):
    return {"type": "app.move", "params": {"app_id": "notes", "to_node_id": to}, "idempotency_key": key,
            "expires_at": iso(when + timedelta(days=1))}
