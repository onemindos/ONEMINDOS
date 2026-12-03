# SPDX-License-Identifier: Apache-2.0
import os
from dataclasses import replace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from conftest import AGENT
from onemind_core.app import create_app
from onemind_core.files.access import Root
from onemind_core.files.settings import FilesSettings
from test_builtin_apps import mcp
from test_identity import LOCAL_PEER, PASSWORD, csrf, enrol, id_settings, new_session_client, setup_owner

PATH = "/v1/nearby-share"


@pytest.fixture
def box(settings, clock, executor, tmp_path):
    settings = replace(settings, sections={**settings.sections, "files": FilesSettings(tmp_path / "files", min_free_bytes=0)})
    with TestClient(create_app(id_settings(settings), clock=clock, executor=executor), client=LOCAL_PEER) as client:
        setup_owner(client, username="owner")
        yield client


def id_of(client):
    return client.get("/v1/me").json()["principal"]["id"]


def post(client, action, key=None, **body):
    return client.post(PATH, json={"action": action, **body},
                       headers={**csrf(client), "Idempotency-Key": key or str(uuid4())})


def file(box, client, content: bytes, name="handbook.txt"):
    value = box.app.state.files_service
    with value._space(Root("home", id_of(client))) as folder:
        fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o640, dir_fd=folder)
        with os.fdopen(fd, "wb") as handle:
            handle.write(content)
    return {"root": "home:" + id_of(client), "path": "/" + name}


def test_nearby_offer_private_bytes_and_idempotency(box):
    recipient = enrol(box, "adult", "recipient")
    other = enrol(box, "adult", "other")
    body = b"Printed in the workshop"
    source = file(box, box, body)
    key = str(uuid4())
    seen = []
    box.app.state.gateway.events.subscribe("nearby.changed", seen.append)
    offered = post(box, "offer", key, to=id_of(recipient), **source)
    assert offered.status_code == 200, offered.text
    assert offered.headers["Cache-Control"] == "no-store"
    offer = offered.json()["offers"][0]
    assert post(box, "offer", key, to=id_of(recipient), **source).json()["offers"][0]["id"] == offer["id"]
    assert post(box, "offer", key, to=id_of(other), **source).status_code == 409
    assert post(box, "accept", id=offer["id"]).status_code == 404
    assert other.get(PATH).json()["offers"] == []
    assert post(other, "accept", id=offer["id"]).status_code == 404
    initial = recipient.get(PATH).json()["offers"][0]
    assert initial["incoming"] and initial["saved_path"] is None
    assert source["root"] not in str(initial)
    dest = {**source, "root": "home:" + id_of(recipient)}
    assert recipient.get("/v1/files/download", params=dest).status_code == 404

    accepted = post(recipient, "accept", id=offer["id"])
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["offers"][0]["saved_path"] == "/handbook.txt"
    assert post(recipient, "accept", id=offer["id"]).status_code == 200
    assert recipient.get("/v1/files/download", params=dest).content == body
    assert recipient.get("/v1/files/download", params=source).status_code == 403
    assert post(recipient, "decline", id=offer["id"]).status_code == 409
    assert len(seen) == 2 and all(event["data"] == {} for event in seen)
    assert mcp(box, AGENT, "tools/call", name="get_nearby_status", arguments={})["structuredContent"] == {"enabled": True}
    assert box.get(PATH, headers=AGENT).status_code == 403


def test_nearby_refuses_replaced_source_collision_and_expiry(box, clock, monkeypatch):
    recipient = enrol(box, "adult", "recipient")
    source = file(box, box, b"the file originally offered")
    changed = post(box, "offer", to=id_of(recipient), **source).json()["offers"][0]["id"]
    file(box, box, b"replacement with a different size")
    assert post(recipient, "accept", id=changed).status_code == 404
    fresh = post(box, "offer", to=id_of(recipient), **source).json()["offers"][-1]["id"]
    dest = {**source, "root": "home:" + id_of(recipient)}
    original_link = os.link

    def race(src, dst, **options):
        # A direct filesystem writer (for example SMB) just won the destination name.
        if src.startswith("nearby-"):
            fd = os.open(dst, os.O_WRONLY | os.O_CREAT | os.O_EXCL, dir_fd=options["dst_dir_fd"])
            with os.fdopen(fd, "wb") as handle:
                handle.write(b"keep this local version")
        return original_link(src, dst, **options)

    monkeypatch.setattr(os, "link", race)
    collision = post(recipient, "accept", id=fresh)
    assert collision.status_code == 409 and collision.json()["reason"] == "exists"
    assert recipient.get("/v1/files/download", params=dest).content == b"keep this local version"
    clock.advance(601)
    assert recipient.get(PATH).json()["offers"] == []
    assert post(recipient, "accept", id=fresh).status_code == 404


def test_nearby_same_account_requires_another_sign_in(box):
    sender = new_session_client(box)
    device_a = {"username": "owner", "password": PASSWORD, "install_id": "device-a-0123456789"}
    assert sender.post("/v1/auth/login", json=device_a).status_code == 200
    source = file(box, sender, b"same account")
    sent = post(sender, "offer", to=id_of(sender), **source)
    offer = sent.json()["offers"][0]["id"]
    assert post(sender, "accept", id=offer).status_code == 404
    reopened = new_session_client(box)
    assert reopened.post("/v1/auth/login", json=device_a).status_code == 200
    assert reopened.get(PATH).json()["offers"] == []
    assert post(reopened, "accept", id=offer).status_code == 404
    second = new_session_client(box)
    signed_in = second.post("/v1/auth/login", json={**device_a, "install_id": "device-b-0123456789"})
    assert signed_in.status_code == 200, signed_in.text
    assert post(second, "accept", id=offer).json()["offers"][0]["saved_path"] == source["path"]
    assert second.get("/v1/files/download", params=source).content == b"same account"
