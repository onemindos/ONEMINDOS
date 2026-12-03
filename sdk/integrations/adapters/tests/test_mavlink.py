# SPDX-License-Identifier: Apache-2.0
"""The MAVLink adapter against a replayed ArduPilot SITL fixture, then the full conformance suite."""

import json
import socket
import threading
import time
from pathlib import Path

import pytest
from onemind_conformance import QUICK, Gateway, Suite, find_schema_dir

from onemind_adapters import mavlink_wire as wire
from onemind_adapters.mavlink import MavlinkAdapter

APP = "onemind-mavlink"
SCHEMA = find_schema_dir(Path(__file__))
FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "arducopter-sitl-hover.json").read_text())


class Autopilot:
    """Replays the fixture's frames to the adapter in a loop and acknowledges its COMMAND_LONGs."""

    def __init__(self, target: tuple[str, int], ack: bool = True):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("127.0.0.1", 0))
        self.sock.settimeout(0.05)
        self.target, self.ack, self.commands, self.done = target, ack, [], threading.Event()

    def run(self):
        frames, start = FIXTURE["frames"], time.monotonic()
        span, i = frames[-1]["t"] + 0.5, 0
        while not self.done.is_set():
            f = frames[i % len(frames)]
            if time.monotonic() - start >= f["t"] + span * (i // len(frames)):
                self.sock.sendto(bytes.fromhex(f["hex"]), self.target)
                i += 1
            try:
                data, addr = self.sock.recvfrom(4096)
            except TimeoutError:
                continue
            for m in wire.decode(data):
                if m.name == "COMMAND_LONG":
                    self.commands.append(m.fields["command"])
                    if self.ack:
                        self.sock.sendto(wire.encode("COMMAND_ACK", {"command": m.fields["command"], "result": 0},
                                                     sysid=1, compid=1), addr)

    def __enter__(self):
        threading.Thread(target=self.run, daemon=True).start()
        return self

    def __exit__(self, *exc):
        self.done.set()


def free_udp() -> tuple[str, int]:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()


@pytest.fixture
def rig(request):
    ack = getattr(request, "param", True)
    listen = free_udp()
    with Gateway(APP) as gw, Autopilot(listen, ack) as autopilot:
        adapter = MavlinkAdapter(gw.env(), APP, 0, listen, link_loss_s=1.0)
        adapter.start()
        try:
            yield gw, adapter, autopilot
        finally:
            adapter.close()


def test_fixture_frames_decode():
    msgs = [m for f in FIXTURE["frames"] for m in wire.decode(bytes.fromhex(f["hex"]))]
    assert [m.name for m in msgs[:3]] == ["HEARTBEAT", "SYS_STATUS", "GLOBAL_POSITION_INT"] and len(msgs) == 12
    assert msgs[0].fields["autopilot"] == 3 and msgs[1].fields["battery_remaining"] == 87
    assert msgs[2].fields["lat"] == -353632621


def test_wire_rejects_a_corrupted_frame():
    frame = bytearray(wire.encode("COMMAND_ACK", {"command": 20, "result": 0}))
    assert wire.decode(bytes(frame))[0].fields == {"command": 20, "result": 0}
    frame[-3] ^= 0xFF
    assert wire.decode(bytes(frame)) == []


def test_telemetry_follows_the_contract(rig):
    gw, adapter, autopilot = rig
    suite = Suite(gw, adapter.url, SCHEMA)
    assert suite.wait_for(lambda: suite.devices() and suite.states(0), 5)
    ident = suite.devices()[f"{APP}-sys1"]
    assert (ident["type"], ident["vendor"], ident["standard"]) == ("drone", "ArduPilot", "mavlink")
    assert suite.wait_for(lambda: any(e["field"] == "position" for e in suite.events()), 3)
    by_field = {e["field"]: e for e in suite.events()}
    assert by_field["position"]["position"]["lat"] == pytest.approx(-35.3632621, abs=1e-6)
    assert by_field["battery"]["value"] == 87 and by_field["state"]["value"] == "working"
    assert suite.telemetry().ok, suite.telemetry().detail
    assert 511 in autopilot.commands  # asked for SYS_STATUS and GLOBAL_POSITION_INT streams


def test_passes_the_conformance_suite(rig):
    gw, adapter, autopilot = rig
    checks = Suite(gw, adapter.url, SCHEMA, QUICK).run()
    assert [c for c in checks if not c.ok] == [] and len(checks) == 7
    assert autopilot.commands.count(20) == 1  # only the approved return_home reached the vehicle
    assert 193 in autopilot.commands           # Stop and link loss sent hold (MAV_CMD_DO_PAUSE_CONTINUE)


@pytest.mark.parametrize("rig", [False], indirect=True)
def test_an_unacknowledged_command_fails_and_stop_is_not_confirmed(rig):
    gw, adapter, _ = rig
    suite = Suite(gw, adapter.url, SCHEMA)
    assert suite.wait_for(lambda: suite.devices(), 5)
    assert adapter.actuate(f"{APP}-sys1", "land", {})[0] == "failed"
    assert adapter.stop() == [(f"{APP}-sys1", "fault")]
