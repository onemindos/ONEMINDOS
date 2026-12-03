# SPDX-License-Identifier: Apache-2.0
"""Lane J2 end to end: the integration SDK's simulated rover joins through the real gateway. Its telemetry goes
through the real bridge intake, it shows as a Fabric node of kind device and in the devices list, an approved
drive reaches it with a real dispatch token, and a Stop puts it in its safe state. Only the cluster network
between the gateway and the adapter is replaced: requests go straight to the SDK's Adapter.handle."""

from __future__ import annotations

import sys
from datetime import timedelta
from pathlib import Path

import httpx
import pytest

from conftest import ADULT, GUEST, OWNER
from onemind_core import integrations
from onemind_core.backups.jobs import load_or_create_job_key, public_pem
from onemind_core.plugins import dispatch
from test_bridge_intake import install
from test_integrations import APP, MANIFEST
from test_physical_actions import AGENT_P, OWNER_P, PASSKEY_HOLD
from test_stop import apply

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "sdk" / "integrations" / "python" / "src"))
from onemind_integrations import Adapter, DispatchVerifier, Door, SimulatedRover  # noqa: E402


@pytest.fixture
def rover(client, clock, settings, monkeypatch):
    headers, _ = install(client, clock, app_id=APP, manifest=MANIFEST)
    now = lambda: clock.now.timestamp()  # noqa: E731 the gateway's own (test) clock
    door = Door("http://testserver", headers["Authorization"][7:], APP, http=client, clock=now)
    sim = SimulatedRover(f"{APP}-1", 52.1, 4.3)
    key = public_pem(load_or_create_job_key(settings.audit_path.parent / "plugins" / "dispatch.key"))
    adapter = Adapter(DispatchVerifier(key, APP, clock=now), actuate=sim.actuate, stop=sim.stop)

    def network(request: httpx.Request) -> httpx.Response:
        status, body = adapter.handle(request.url.path.rsplit("/", 1)[1], request.headers.get("Authorization"),
                                      request.content)
        return httpx.Response(status, json=body)

    monkeypatch.setattr(dispatch, "client", lambda: httpx.Client(transport=httpx.MockTransport(network)))
    door.register(sim.device)
    door.post(sim.telemetry(door))
    return sim


def test_the_rover_joins_the_fabric_as_a_simulated_device(client, rover):
    [device] = client.get("/v1/integrations/devices", headers=OWNER).json()
    assert device | {"last_seen": None} == {
        "id": f"{APP}-1", "kind": "device", "integration": APP, "type": "robot", "name": "Simulated rover",
        "state": "idle", "battery": 100.0, "position": {"lat": 52.1, "lon": 4.3, "heading_deg": 0.0},
        "simulated": True, "commands": ["drive_to"], "last_seen": None}
    fabric = client.get("/v1/fabric", headers=ADULT).json()
    assert fabric["counts"]["device"] == 1
    assert fabric["devices"] == [{"node_id": f"{APP}-1", "kind": "device", "type": "robot", "hostname": "Simulated rover",
                                  "integration": APP, "state": "idle", "simulated": True,
                                  "last_seen": device["last_seen"]}]
    guest = client.get("/v1/fabric", headers=GUEST)
    assert guest.status_code != 200 or guest.json()["devices"] == [], "only owners and adults see devices"
    # The same values ride the asset subjects OneMap draws (GET /v1/events?types=asset.*).
    latest = client.get(f"/v1/bridges/{APP}/latest", headers=OWNER).json()
    assert {v["field"] for v in latest} == {"identity", "position", "state", "battery"}


def test_an_approved_drive_reaches_the_rover_and_a_stop_makes_it_safe(client, clock, rover):
    params = {"app_id": APP, "device_id": f"{APP}-1", "command": "drive_to",
              "args": {"lat": 52.1005, "lon": 4.3, "speed_mps": 1.0}}
    action, _ = client.app.state.actions.request_feature(AGENT_P, integrations.ACTUATE, params, idempotency_key="k1",
                                                         expires_at=clock.now + timedelta(minutes=10))
    assert rover.target is None, "nothing moves before a person approves"
    out = client.app.state.actions.approve(OWNER_P, action["id"], action["plan_sha256"], extra=PASSKEY_HOLD)
    assert out["state"] == "succeeded" and rover.target == (52.1005, 4.3) and rover.mode == "moving"
    rover.step(10)
    stop = apply(client, "category", "physical", level="safe_state", duration="15m").json()
    assert {"kind": "integration", "id": APP, "status": "confirmed",
            "detail": "Every device of this integration reports its safe state"} in stop["targets"]
    assert rover.mode == "safe" and rover.target is None and rover.speed == 0.0
