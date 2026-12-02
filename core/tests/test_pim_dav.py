# SPDX-License-Identifier: Apache-2.0
"""D5 gateway tests. Set ONEMIND_TEST_GUNICORN to run the real Radicale 3.5.3 case."""

from __future__ import annotations

import os
import socket
import subprocess
import tempfile
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from starlette.responses import Response

from conftest import GUEST, OWNER
from onemind_core.app import create_app
from onemind_core.auth import Principal
from onemind_core.files.apppasswords import CreateBody
from onemind_core.files.pim_dav import MAX_BODY, PimDavMiddleware, PimDavSettings
from test_files_webdav import LAN_PEER, PW, basic
from test_identity import SoftAuthenticator, csrf, id_settings, register_passkey, setup_owner

BASE = "https://169.254.1.10"
PREFIX = "/pim-dav"
PIM_BODY = {"label": "Calendar test device", "scopes": ["pim:rw"]}
PROPERTIES = b'<propfind xmlns="DAV:"><prop><current-user-principal/></prop></propfind>'
CALENDAR = (b"BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//OneMind test//EN\r\nBEGIN:VEVENT\r\nUID:test-event\r\n"
            b"DTSTAMP:20261130T120000Z\r\nDTSTART:20261201T120000Z\r\nSUMMARY:Test event\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n")
CONTACT = b"BEGIN:VCARD\r\nVERSION:3.0\r\nUID:test-contact\r\nFN:Test Contact\r\nN:Contact;Test;;;\r\nEND:VCARD\r\n"
ADDRESSBOOK = b'<mkcol xmlns="DAV:"><set><prop><resourcetype><collection/><addressbook xmlns="urn:ietf:params:xml:ns:carddav"/></resourcetype></prop></set></mkcol>'


@pytest.fixture
def listener():
    # Keep sun_path short on macOS. Gunicorn accepts this same inherited AF_UNIX descriptor.
    with tempfile.TemporaryDirectory(prefix="omdav-", dir="/tmp") as home:
        path = Path(home) / "dav.sock"
        with socket.socket(socket.AF_UNIX) as listener:
            listener.bind(str(path))
            listener.listen()
            yield path, listener


@pytest.fixture
def pim_box(settings, clock, executor, listener):
    path, _ = listener
    settings = id_settings(settings)
    settings = replace(settings, sections={**settings.sections, "pim_dav": PimDavSettings(socket=path)})
    with TestClient(create_app(settings, clock=clock, executor=executor),
                    client=(LAN_PEER, 50000), base_url=BASE) as box:
        yield box


def credential(box, person: str, scopes=("pim:rw",)):
    return box.app.state.app_passwords.create(
        Principal(id=person, kind="person", role="adult"), CreateBody(label="Test device", scopes=list(scopes)))


def test_credential_is_only_issued_to_a_fresh_person_session(pim_box, clock):
    assert pim_box.post(PW, headers=GUEST, json=PIM_BODY).status_code == 403
    assert pim_box.post(PW, headers=OWNER, json=PIM_BODY).status_code == 401
    setup_owner(pim_box, username="calendar-test")
    assert pim_box.post(PW, headers=csrf(pim_box), json=PIM_BODY).status_code == 401
    register_passkey(pim_box, SoftAuthenticator())
    mixed = PIM_BODY | {"scopes": ["pim:rw", "home:rw"]}
    assert pim_box.post(PW, headers=csrf(pim_box), json=mixed).status_code == 422
    made = pim_box.post(PW, headers=csrf(pim_box), json=PIM_BODY)
    assert made.status_code == 201, made.text
    assert made.headers["cache-control"] == "no-store"
    listed = pim_box.get(PW).json()
    assert listed["pim_dav"] == {"enabled": True, "path": "/pim-dav/"}
    assert listed["app_passwords"][0]["scopes"] == ["pim:rw"]
    assert made.json()["password"] not in str(listed)
    clock.advance(360)
    assert pim_box.post(PW, headers=csrf(pim_box), json=PIM_BODY).status_code == 401


def test_gateway_drops_spoofing_and_passes_only_verified_account(pim_box, monkeypatch):
    seen = []

    async def proxy(_self, method, path, headers, body):
        seen.append((method, path, headers, body))
        return Response(status_code=207)

    monkeypatch.setattr(PimDavMiddleware, "proxy", proxy)
    password = credential(pim_box, "adult")
    files_password = credential(pim_box, "adult", ("home:rw",))
    spoof = {"X-Remote-User": "owner", "Remote-User": "owner", "X-Script-Name": "/",
             "X-Forwarded-Host": "spoof.invalid", "Connection": "Authorization",
             "Cookie": "onemind_session=untrusted"}
    url = PREFIX + "/"
    with TestClient(pim_box.app, client=("203.0.113.20", 50000), base_url=BASE) as outside:
        assert outside.request("PROPFIND", url, headers=basic(password) | {"X-OneMind-Path": "lan"}).status_code == 404
    with TestClient(pim_box.app, client=(LAN_PEER, 50000), base_url=BASE.replace("https:", "http:")) as plain:
        assert plain.request("PROPFIND", url, headers=basic(password)).status_code == 404
    assert pim_box.request("PROPFIND", url, headers=spoof).status_code == 401
    assert pim_box.request("PROPFIND", url, headers=basic(files_password)).status_code == 401
    assert pim_box.request("PROPFIND", "/dav/", headers=basic(password)).status_code == 401
    assert pim_box.request("PUT", url, headers=basic(password), content=b"x" * (MAX_BODY + 1)).status_code == 413
    assert pim_box.request("MOVE", url, headers=basic(password) | {"Destination": BASE + "/dav/Home/moved"}).status_code == 400
    assert not seen
    r = pim_box.request("PROPFIND", url, headers=basic(password) | spoof | {"Depth": "0"}, content=PROPERTIES)
    assert r.status_code == 207 and r.headers["cache-control"] == "no-store"
    assert seen == [("PROPFIND", url, {"depth": "0", "x-remote-user": "adult", "x-script-name": PREFIX,
                                      "x-forwarded-host": "radicale", "x-forwarded-port": "443",
                                      "x-forwarded-proto": "https", "accept-encoding": "identity",
                                      "accept": "*/*"}, PROPERTIES)]
    assert pim_box.post(f"{PW}/{password['id']}/revoke", headers=OWNER).status_code == 200
    assert pim_box.request("PROPFIND", url, headers=basic(password)).status_code == 401


def test_native_clients_create_read_and_move_real_collections(pim_box, listener, tmp_path):
    gunicorn = os.environ.get("ONEMIND_TEST_GUNICORN")
    if not gunicorn:
        pytest.skip("set ONEMIND_TEST_GUNICORN to a Gunicorn executable with Radicale 3.5.3")
    template = (Path(__file__).resolve().parents[2] /
                "os/rootfs/layers/onemind/usr/lib/onemind/radicale.ini").read_text()
    storage = tmp_path / "storage"
    config = tmp_path / "radicale.ini"
    config.write_text(template.replace("/data/onemind/pim-dav", str(storage)))
    _, sock = listener
    with subprocess.Popen([gunicorn, "--bind", f"fd://{sock.fileno()}", "radicale:application"],
                          env=os.environ | {"RADICALE_CONFIG": str(config)}, pass_fds=(sock.fileno(),)) as service:
        try:
            _exercise_clients(pim_box, storage)
        finally:
            service.terminate()
            service.wait(timeout=10)


def _exercise_clients(box, storage: Path):
    owner = basic(credential(box, "owner"))
    adult = basic(credential(box, "adult"))

    def req(method, path, auth=owner, body=None, **headers):
        return box.request(method, path, headers=auth | headers, content=body, follow_redirects=False)

    for protocol in ("caldav", "carddav"):
        redirect = req("GET", f"/.well-known/{protocol}", auth={})
        assert redirect.status_code == 301 and redirect.headers["location"] == PREFIX + "/"
    principal = req("PROPFIND", PREFIX + "/", body=PROPERTIES, Depth="0")
    assert principal.status_code == 207 and f"{PREFIX}/owner/" in principal.text, principal.text
    assert "calendar-access" in req("OPTIONS", PREFIX + "/").headers["dav"]
    assert req("MKCALENDAR", PREFIX + "/owner/calendar/").status_code == 201
    assert req("MKCOL", PREFIX + "/owner/contacts/", body=ADDRESSBOOK, **{"Content-Type": "application/xml"}).status_code == 201

    calendar = PREFIX + "/owner/calendar/event.ics"
    contact = PREFIX + "/owner/contacts/contact.vcf"
    event = req("PUT", calendar, body=CALENDAR, **{"If-None-Match": "*", "Content-Type": "text/calendar"})
    assert event.status_code == 201 and event.headers["etag"]
    assert req("PUT", calendar, body=CALENDAR, **{"If-None-Match": "*"}).status_code == 412
    assert req("PUT", contact, body=CONTACT, **{"Content-Type": "text/vcard"}).status_code == 201
    assert "Test event" in req("GET", calendar).text
    assert "Test Contact" in req("GET", contact).text
    for resource, ns, report, data in (
            (calendar, "caldav", "calendar-multiget", "calendar-data"),
            (contact, "carddav", "addressbook-multiget", "address-data")):
        collection = resource.rsplit("/", 1)[0] + "/"
        xml = (f'<{report} xmlns="urn:ietf:params:xml:ns:{ns}" xmlns:d="DAV:">'
               f'<d:prop><d:getetag/><{data}/></d:prop><d:href>{resource}</d:href></{report}>')
        result = req("REPORT", collection, body=xml, Depth="1", **{"Content-Type": "application/xml"})
        assert result.status_code == 207 and resource in result.text and data in result.text
    assert req("GET", contact, auth=adult, **{"X-Remote-User": "owner"}).status_code == 403
    assert req("MOVE", calendar, Destination=BASE + "/dav/Home/no.ics").status_code == 400
    renamed = PREFIX + "/owner/calendar/renamed.ics"
    assert req("MOVE", calendar, Destination=BASE + renamed).status_code == 201
    assert "Test event" in req("GET", renamed).text
    assert req("GET", calendar).status_code == 404
    saved = storage / "collection-root" / "owner"
    assert "Test Contact" in (saved / "contacts" / "contact.vcf").read_text()
    assert "Test event" in (saved / "calendar" / "renamed.ics").read_text()
