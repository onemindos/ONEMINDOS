# SPDX-License-Identifier: Apache-2.0
"""I2: GET /v1/system/position reads the box's GNSS position from gpsd (gps.py) and never fails a box without a receiver.

The JSON lines are in gpsd 3.25's documented shape (VERSION, DEVICES, WATCH, TPV, SKY); the fix is the one gpsfake served
from recorded NMEA in the lab (research/DEBIAN-PACKAGES.md: TPV mode 3, lat 40.710236667, lon -74.006946667). A tiny
stand-in for gpsd answers on a loopback port in this test only; the real gpsd runs in the image (onemind-gpsd.service)."""

import asyncio
import json
import socket
import threading

import pytest

from conftest import ADULT, OWNER, make_client
from onemind_core import gps
from onemind_core.identity.scopes import required_scopes
from onemind_core.routers.position import ADDR_ENV

VERSION = {"class": "VERSION", "release": "3.25", "rev": "3.25", "proto_major": 3, "proto_minor": 15}
DEVICES = {"class": "DEVICES", "devices": [{"class": "DEVICE", "path": "/dev/ttyACM0", "driver": "u-blox", "activated": "2026-12-02T14:00:00.000Z"}]}
WATCH = {"class": "WATCH", "enable": True, "json": True}
# An early TPV: mode 1, no time, speed or track.
TPV_EARLY = {"class": "TPV", "device": "/dev/ttyACM0", "mode": 1}
TPV_2D = {"class": "TPV", "device": "/dev/ttyACM0", "mode": 2, "time": "2026-12-02T14:00:05.000Z", "lat": 40.710236667, "lon": -74.006946667, "epx": 9.0, "epy": 7.5}
TPV_3D = {"class": "TPV", "device": "/dev/ttyACM0", "mode": 3, "time": "2026-12-02T14:00:06.000Z", "lat": 40.710236667, "lon": -74.006946667,
          "altHAE": 12.4, "speed": 0.05, "track": 181.5, "eph": 4.2}
SKY = {"class": "SKY", "device": "/dev/ttyACM0", "satellites": [{"PRN": 1, "used": True}, {"PRN": 7, "used": True}, {"PRN": 9, "used": False}]}


def lines(*msgs) -> str:
    return "".join(json.dumps(m) + "\n" for m in msgs)


def fake_gpsd(stream: str, hold: bool = False):
    """Sends VERSION first, then (after the client's WATCH) the rest. hold=True keeps the connection open and silent."""
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(4)
    seen: list[str] = []

    def serve():
        while True:
            try:
                conn, _ = srv.accept()
            except OSError:
                return
            with conn:
                conn.sendall(lines(VERSION).encode())
                seen.append(conn.recv(1024).decode())
                conn.sendall(stream.encode())
                if hold:
                    threading.Event().wait(0.8)

    threading.Thread(target=serve, daemon=True).start()
    return srv, seen


def get(settings, clock, monkeypatch, stream, headers=OWNER, **kw):
    if stream is None:
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()  # nothing listens there: a box with no receiver, so gpsd never started
        monkeypatch.setenv(ADDR_ENV, f"127.0.0.1:{port}")
        return make_client(settings, clock).get("/v1/system/position", headers=headers), []
    srv, seen = fake_gpsd(stream, **kw)
    monkeypatch.setenv(ADDR_ENV, f"127.0.0.1:{srv.getsockname()[1]}")
    try:
        return make_client(settings, clock).get("/v1/system/position", headers=headers), seen
    finally:
        srv.close()


def test_a_box_without_a_receiver_says_so(settings, clock, monkeypatch):
    r, _ = get(settings, clock, monkeypatch, None)
    assert r.status_code == 200
    assert r.json() == {"present": False, "receiver": None, "fix": "none", "latitude": None, "longitude": None,
                        "altitude_m": None, "speed_mps": None, "track_deg": None, "accuracy_m": None, "time": None,
                        "satellites_used": None, "satellites_seen": None}


def test_a_3d_fix_from_gpsd(settings, clock, monkeypatch):
    r, seen = get(settings, clock, monkeypatch, lines(DEVICES, WATCH, TPV_EARLY, SKY, TPV_3D))
    assert seen == ['?WATCH={"enable":true,"json":true}\n']     # a read of the stream, nothing sent to the receiver
    assert r.json() == {"present": True, "receiver": "/dev/ttyACM0", "fix": "3d", "latitude": 40.710236667,
                        "longitude": -74.006946667, "altitude_m": 12.4, "speed_mps": 0.05, "track_deg": 181.5,
                        "accuracy_m": 4.2, "time": "2026-12-02T14:00:06.000Z", "satellites_used": 2, "satellites_seen": 3}


def test_a_2d_fix_has_no_altitude_and_tolerates_missing_speed_and_track(settings, clock, monkeypatch):
    r, _ = get(settings, clock, monkeypatch, lines(DEVICES, SKY, TPV_2D))
    body = r.json()
    assert (body["fix"], body["latitude"], body["altitude_m"], body["speed_mps"], body["track_deg"]) == ("2d", 40.710236667, None, None, None)
    assert body["accuracy_m"] == 9.0


def test_no_fix_yet_reports_no_position(settings, clock, monkeypatch):
    # mode 1 is "no fix": even a stray lat/lon in it is not reported; the stream stays open, so the read ends on its timeout.
    stale = {**TPV_EARLY, "lat": 1.0, "lon": 2.0}
    r, _ = get(settings, clock, monkeypatch, lines(DEVICES, WATCH, stale), hold=True)
    body = r.json()
    assert (body["present"], body["receiver"], body["fix"], body["latitude"], body["longitude"]) == (True, "/dev/ttyACM0", "none", None, None)


def test_household_reads_it_with_the_nodes_scope(settings, clock, monkeypatch):
    r, _ = get(settings, clock, monkeypatch, None, headers=ADULT)
    assert r.status_code == 200
    assert required_scopes("GET", "/v1/system/position") == ("nodes:read",)


# ---- the parser on its own (no socket) ----

def feed(*msgs) -> gps.Feed:
    f = gps.Feed()
    for line in lines(*msgs).splitlines():
        f.add(line)
    return f


def test_junk_lines_and_other_classes_are_ignored():
    f = gps.Feed()
    for line in ("", "not json", "[1,2]", '{"class":"WATCH"}', '{"class":"TPV"}', '{"no":"class"}'):
        f.add(line)
    assert gps.summarise(f)["fix"] == "none"


@pytest.mark.parametrize("bad", [{"lat": "40.7", "lon": -74.0}, {"lat": 91, "lon": 0}, {"lat": 0, "lon": 181}, {"lat": float("nan"), "lon": 0}, {"lat": True, "lon": 0}, {"lon": 0}])
def test_a_fix_with_unusable_coordinates_is_no_position(bad):
    assert gps.summarise(feed({"class": "TPV", "mode": 3, **bad}))["latitude"] is None


def test_a_receiver_that_is_unplugged_leaves_the_device_list():
    f = feed(DEVICES)
    f.add(json.dumps({"class": "DEVICE", "path": "/dev/ttyACM0", "activated": 0}))
    assert gps.summarise(f)["receiver"] is None


def test_the_read_stops_at_the_first_fix_with_satellites():
    srv, _ = fake_gpsd(lines(DEVICES, SKY, TPV_3D, TPV_EARLY), hold=True)
    try:
        out = asyncio.run(gps.read(f"127.0.0.1:{srv.getsockname()[1]}"))
    finally:
        srv.close()
    assert out is not None and out.tpv == TPV_3D
