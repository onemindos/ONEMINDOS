# SPDX-License-Identifier: Apache-2.0
"""The ONVIF camera adapter against a stand-in camera that checks the WS-Security digest."""

import base64
import hashlib
import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

import pytest
from onemind_conformance import QUICK, Gateway, Suite, find_schema_dir

from onemind_adapters.camera import CameraAdapter

APP = "onemind-cameras"
SCHEMA = find_schema_dir(Path(__file__))
PASSWORD = "camera-test-password"


class FakeCamera(BaseHTTPRequestHandler):
    """Answers the four ONVIF calls the adapter makes, the way a Profile S camera does."""
    calls: list = []

    def log_message(self, *args):
        pass

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"])).decode()
        nonce = base64.b64decode(re.search(r"<wsse:Nonce>([^<]+)<", body).group(1))
        created = re.search(r"<wsu:Created>([^<]+)<", body).group(1)
        sent = re.search(r'PasswordDigest">([^<]+)<', body).group(1)
        good = base64.b64encode(hashlib.sha1(nonce + created.encode() + PASSWORD.encode()).digest()).decode()
        op = re.search(r"<s:Body><x:(\w+)", body).group(1)
        type(self).calls.append(op)
        if sent != good:
            return self.reply(400, "<s:Fault><s:Reason><s:Text>Sender not authorized</s:Text></s:Reason></s:Fault>")
        host = f"127.0.0.1:{self.server.server_address[1]}"
        self.reply(200, {
            "GetDeviceInformation": "<tds:Manufacturer>Acme</tds:Manufacturer><tds:Model>Cam 2</tds:Model>",
            "GetCapabilities": f"<tt:Media><tt:XAddr>http://{host}/onvif/media_service</tt:XAddr></tt:Media>",
            "GetProfiles": '<trt:Profiles token="profile_1" fixed="true"><tt:Name>main</tt:Name></trt:Profiles>',
            "GetStreamUri": "<trt:MediaUri><tt:Uri>rtsp://192.0.2.10:554/stream1</tt:Uri></trt:MediaUri>",
        }[op])

    def reply(self, status, inner):
        data = f'<?xml version="1.0"?><s:Envelope xmlns:s="http://www.w3.org/2003/05/soap-envelope"><s:Body>{inner}' \
               "</s:Body></s:Envelope>"
        self.send_response(status)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data.encode())


@pytest.fixture
def camera():
    server = ThreadingHTTPServer(("127.0.0.1", 0), FakeCamera)
    Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()


def adapter_for(gw, url, password=PASSWORD, frigate=None):
    entry = {"id": "front-door", "name": "Front door", "onvif": url, "username": "viewer",
             "password_env": "CAM_PW", "lat": 40.7128, "lon": -74.006}
    a = CameraAdapter({**gw.env(), "CAM_PW": password}, APP, 0, [entry], frigate, link_loss_s=1.0)
    a.start()
    return a


def test_reports_the_camera_and_writes_frigate_config(camera, tmp_path):
    out = tmp_path / "frigate-cameras.yml"
    with Gateway(APP) as gw:
        adapter = adapter_for(gw, camera, frigate=out)
        try:
            suite = Suite(gw, adapter.url, SCHEMA)
            assert suite.wait_for(lambda: any(e["field"] == "video" for e in suite.events()), 5)
            ident = suite.devices()[f"{APP}-front-door"]
            assert (ident["type"], ident["vendor"], ident["model"]) == ("camera", "Acme", "Cam 2")
            assert ident["commands"] == []
            fields = {e["field"]: e for e in suite.events()}
            assert fields["video"]["value"] == {"source": "front-door"} and fields["health"]["value"] == "ok"
            assert suite.telemetry().ok, suite.telemetry().detail
        finally:
            adapter.close()
    path = json.loads(out.read_text())["cameras"]["front-door"]["ffmpeg"]["inputs"][0]["path"]
    assert path == "rtsp://{FRIGATE_FRONT_DOOR_USER}:{FRIGATE_FRONT_DOOR_PASSWORD}@192.0.2.10:554/stream1"
    assert PASSWORD not in out.read_text()
    assert FakeCamera.calls[:4] == ["GetDeviceInformation", "GetCapabilities", "GetProfiles", "GetStreamUri"]


def test_a_wrong_password_is_a_fault_not_a_stream(camera):
    with Gateway(APP) as gw:
        adapter = adapter_for(gw, camera, password="wrong")
        try:
            suite = Suite(gw, adapter.url, SCHEMA)
            assert suite.wait_for(lambda: any(e["field"] == "health" for e in suite.events()), 5)
            fields = {e["field"]: e["value"] for e in suite.events() if "value" in e}
            assert fields["health"] == "fault" and fields["state"] == "offline" and "video" not in fields
        finally:
            adapter.close()


def test_passes_the_conformance_suite(camera):
    with Gateway(APP) as gw:
        adapter = adapter_for(gw, camera)
        try:
            checks = Suite(gw, adapter.url, SCHEMA, QUICK).run()
        finally:
            adapter.close()
    assert [c for c in checks if not c.ok] == [] and len(checks) == 7
    assert "no actuate commands declared" in checks[3].detail
