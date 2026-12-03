# SPDX-License-Identifier: Apache-2.0
"""The mapped adapter on MQTT (a stand-in broker) and HTTP (a stand-in device), then conformance."""

import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from onemind_conformance import QUICK, Gateway, Suite, find_schema_dir

from onemind_adapters import mqtt_wire
from onemind_adapters.mapped import MappedAdapter, check_mapping

APP = "acme-garden"
SCHEMA = find_schema_dir(Path(__file__))
STATUS = {"status": "ON", "battery": 64, "gps": {"lat": 40.71, "lon": -74.0}, "health": "ok"}
OFF = {"topic": "garden/rover/set", "payload": '{"drive": 0}'}


class Broker:
    """Accepts the adapter, acknowledges CONNECT and SUBSCRIBE, sends status, records PUBLISHes."""

    def __init__(self):
        self.srv = socket.create_server(("127.0.0.1", 0))
        self.port, self.published, self.done = self.srv.getsockname()[1], [], threading.Event()

    def serve(self):
        self.srv.settimeout(0.2)
        while not self.done.is_set():
            try:
                conn, _ = self.srv.accept()
            except TimeoutError:
                continue
            threading.Thread(target=self.client, args=(conn,), daemon=True).start()

    def client(self, conn):
        try:
            mqtt_wire.read_packet(conn)
            conn.sendall(b"\x20\x02\x00\x00")
            head, body = mqtt_wire.read_packet(conn)
            conn.sendall(b"\x90\x03" + body[:2] + b"\x00")
            topic = mqtt_wire._str("garden/rover/status")
            conn.settimeout(0.3)
            while not self.done.is_set():
                conn.sendall(mqtt_wire.packet(3, topic + json.dumps(STATUS).encode()))
                try:
                    head, body = mqtt_wire.read_packet(conn)
                    if head >> 4 == 3:
                        n = int.from_bytes(body[:2], "big")
                        self.published.append((body[2:2 + n].decode(), body[2 + n:].decode()))
                except TimeoutError:
                    pass
        except (OSError, ConnectionError):
            pass

    def __enter__(self):
        threading.Thread(target=self.serve, daemon=True).start()
        return self

    def __exit__(self, *exc):
        self.done.set()
        self.srv.close()


def mapping(source):
    drive = {"name": "drive", "title": "Drive", "plan": "Drive at {speed} m/s", "units": {"speed": "m/s"},
             "input": {"type": "object", "additionalProperties": False, "required": ["speed"],
                       "properties": {"speed": {"type": "number", "minimum": 0, "maximum": 1}},
                       "examples": [{"speed": 0.3}]},
             "send": {"topic": "garden/rover/set", "payload": '{"drive": {speed}}'}}
    return {"source": source, "device": [{
        "id": "rover", "type": "vehicle", "name": "Garden rover", "topic": "garden/rover/status", "path": "rover",
        "read": {"state": "status", "battery": "battery", "lat": "gps.lat", "lon": "gps.lon", "health": "health"},
        "states": {"on": "working", "off": "idle"}, "command": [drive], "stop": {"send": OFF}}]}


def test_a_device_with_commands_must_say_how_it_stops():
    m = mapping({"mqtt": "mqtt://127.0.0.1:1"})
    del m["device"][0]["stop"]
    with pytest.raises(ValueError, match="must say how it stops"):
        check_mapping(m)


def test_mqtt_device_passes_conformance_and_sends_only_approved_commands():
    with Broker() as broker, Gateway(APP) as gw:
        adapter = MappedAdapter(gw.env(), APP, 0, mapping({"mqtt": f"mqtt://127.0.0.1:{broker.port}"}), link_loss_s=1.0)
        adapter.start()
        try:
            suite = Suite(gw, adapter.url, SCHEMA, QUICK)
            assert suite.wait_for(lambda: suite.states(0).get(f"{APP}-rover") == "working", 5)
            checks = suite.run()
        finally:
            adapter.close()
    assert [c for c in checks if not c.ok] == [] and len(checks) == 7
    sends = [p for t, p in broker.published if t == "garden/rover/set"]
    assert sends.count('{"drive": 0.3}') == 1 and '{"drive": 0}' in sends  # one approved drive, then stop


def test_http_device_is_polled_and_read():
    class Device(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            data = json.dumps({"rover": {**STATUS, "status": "off"}}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Device)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with Gateway(APP) as gw:
        m = mapping({"http": f"http://127.0.0.1:{server.server_address[1]}/status", "interval_s": 0.2})
        adapter = MappedAdapter(gw.env(), APP, 0, m)
        adapter.start()
        try:
            suite = Suite(gw, adapter.url, SCHEMA)
            assert suite.wait_for(lambda: any(e["field"] == "position" for e in suite.events()), 5)
            fields = {e["field"]: e for e in suite.events()}
            assert fields["state"]["value"] == "idle" and fields["battery"]["value"] == 64
            assert fields["position"]["position"] == {"lat": 40.71, "lon": -74.0}
            assert suite.devices()[f"{APP}-rover"]["standard"] == "http"
            assert suite.telemetry().ok, suite.telemetry().detail
        finally:
            adapter.close()
            server.shutdown()
