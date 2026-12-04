# SPDX-License-Identifier: Apache-2.0
"""Market 3.0 task 10: an app on a worker machine is backed up from that machine.

Done when (unit level; a real backup and restore drill on a worker is UNVERIFIED, see the change fragment):
installing an app on a worker registers it for node backup, the hub's own run leaves it out and the worker
gets one signed backup.run job naming only its apps, a failing bus is reported and not hidden, removal
unregisters it, and the app's backup card shows only what the machine itself reported.
"""
from __future__ import annotations

import base64
import json
from types import SimpleNamespace

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from conftest import OWNER
from onemind_core.backups.jobs import canonical
from test_backups import FakeAgent, FakeKube, add_usb, bk, notes_app  # noqa: F401 - fixtures
from test_cpufit import ingest


@pytest.fixture
def worker(client, bk, monkeypatch):  # noqa: F811
    """The notes app installed on the worker pi5; a recording bus."""
    bk.agent.key = Ed25519PrivateKey.generate()
    ingest(client, node_id="hub1", role="hub", hostname="hub1")
    ingest(client, node_id="pi5", role="node", hostname="Pi-Garage", arch="arm64")
    bus, sent = client.app.state.gateway.bus, []
    monkeypatch.setattr(type(bus), "connected", property(lambda _: True))
    monkeypatch.setattr(bus, "publish_threadsafe", lambda subject, data: sent.append((subject, json.loads(data))))
    install(bk, "pi5")
    return SimpleNamespace(sent=sent, bus=bus, monkeypatch=monkeypatch)


def install(bk, node_id, type_="app.install", outcome="succeeded"):
    a = SimpleNamespace(type=type_, id="act1", params={"app_id": "notes", **({"target_node": node_id} if node_id else {})})
    bk.nodes.after_dispatch(a, outcome)


def test_the_gateway_calls_the_registration_after_every_action(client, bk):  # noqa: F811
    assert bk.nodes.after_dispatch in client.app.state.gateway.actions.after_dispatch


def test_install_on_a_worker_registers_and_removal_or_a_move_to_the_hub_unregisters(client, bk, worker):  # noqa: F811
    assert bk.nodes.where() == {"notes": "pi5"}
    assert "backup.node_app.registered" in client.app.state.gateway.settings.audit_path.read_text()
    install(bk, None, "app.update")  # an update that names no machine changes nothing
    install(bk, "pi5", outcome="failed")
    assert bk.nodes.where() == {"notes": "pi5"}
    install(bk, "hub1", "app.update")
    assert bk.nodes.where() == {}
    install(bk, "pi5")
    install(bk, None, "app.remove")
    assert bk.nodes.where() == {}


def test_the_hub_run_leaves_the_worker_app_out_and_the_worker_gets_a_signed_job(client, bk, worker, settings):  # noqa: F811
    add_usb(client, bk)
    run = bk.run_backup("scheduled", "box", None, None)
    kind, params, _ = [j for j in bk.agent.jobs if j[0] == "backup.run"][-1]
    assert params["apps"] == [] and "app:notes" not in [u["unit"] for u in run["units"] if u["state"] == "succeeded"]
    [(subject, job)] = worker.sent
    assert subject == "onemind.node.pi5.job.backup.run" and job["kind"] == "backup.run"
    assert [a["id"] for a in job["params"]["apps"]] == ["notes"] and job["params"]["units"] == ["app:notes"]
    assert job["params"]["apps"][0]["volumes"][0]["namespace"] == "app-notes"  # volumes only, as the agent insists
    assert job["params"]["run_id"].endswith(".pi5")
    assert job["schema"] == "onemind.job/v2" and job["aud"] == "node:pi5"  # D-029: for that machine only
    bk.agent.key.public_key().verify(base64.b64decode(job.pop("sig")), canonical(job))
    assert {"unit": "app:notes", "node_id": "pi5", "state": "requested", "error": None} in run["units"]
    assert run["state"] == "succeeded"  # asked, with no claim that the machine finished
    assert "backup.node_job.sent" in settings.audit_path.read_text()
    assert bk.nodes.card("notes")["last_job_sent_at"] is not None


def test_a_run_scoped_to_the_worker_app_only_asks_that_machine(client, bk, worker):  # noqa: F811
    add_usb(client, bk)
    before = len([j for j in bk.agent.jobs if j[0] == "backup.run"])
    run = bk.run_backup("manual", {"app_id": "notes"}, None, None)
    assert len([j for j in bk.agent.jobs if j[0] == "backup.run"]) == before, "the hub agent is not asked for it"
    assert worker.sent[0][1]["params"]["units"] == ["app:notes"]
    assert run["state"] == "partial" and "pi5" in run["error"]


def test_a_bus_that_is_down_fails_the_unit_instead_of_pretending(client, bk, worker):  # noqa: F811
    worker.monkeypatch.setattr(type(worker.bus), "connected", property(lambda _: False))
    run = bk.run_backup("manual", {"app_id": "notes"}, None, None)
    assert worker.sent == [] and run["state"] == "failed" and "bus is not connected" in run["error"]


def test_a_failed_hook_keeps_the_app_out_of_the_job(client, bk, worker):  # noqa: F811
    bk.kube.fail_exec.add("sh")
    run = bk.run_backup("scheduled", "box", None, None)
    assert worker.sent == []
    assert any(u["unit"] == "app:notes" and u["state"] == "failed" for u in run["units"])


def beat(client, **backup):
    ingest(client, node_id="pi5", role="node", hostname="Pi-Garage", arch="arm64", **({"backup": backup} if backup else {}))


def test_the_card_shows_only_what_the_machine_reported(client, bk, worker):  # noqa: F811
    card = lambda: client.get("/v1/backups/apps/notes", headers=OWNER).json()  # noqa: E731
    c = card()
    assert (c["where"], c["node_id"], c["state"]) == ("machine", "pi5", "no_agent")
    assert "no backup agent" in c["reason"] and c["last_run_at"] is None
    beat(client, running=False, last_run_at=None, last_result="none")
    assert card()["state"] == "none"
    beat(client, running=False, last_run_at="2026-12-02T10:00:00Z", last_result="succeeded")
    c = card()
    assert (c["state"], c["last_run_at"], c["last_result"], c["hostname"]) == ("ok", "2026-12-02T10:00:00Z", "succeeded", "Pi-Garage")
    beat(client, running=False, last_run_at="2026-12-02T10:00:00Z", last_result="failed")
    assert card()["state"] == "failing"
    bk.nodes.register("notes", "ghost", "act1")  # a machine the hub has not heard from since it restarted
    assert card()["state"] == "unreachable"


def test_a_hub_app_card_and_unknown_apps_and_roles(client, bk):  # noqa: F811
    c = client.get("/v1/backups/apps/notes", headers=OWNER).json()
    assert (c["where"], c["state"], c["node_id"]) == ("hub", "hub", None)
    assert client.get("/v1/backups/apps/nope", headers=OWNER).status_code == 404
    assert client.get("/v1/backups/apps/notes", headers={"Authorization": "Bearer dev-guest-token-change-me"}).status_code == 403
