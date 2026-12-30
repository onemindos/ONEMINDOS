# SPDX-License-Identifier: Apache-2.0
"""Founder follow-up 2026-11-28, "setup saving the recovery key into your kit" (D-034, D-028, design 25a/25c).

First-run setup refuses to finish until the owner saved the recovery kit (D-034). That one page now also carries the
owner recovery key, so it alone resets a password at the box, opens the box's recovery menu (25c), unlocks the disk
and opens every backup. The box keeps only salted hashes; a box that already has a kit keeps it.
"""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from fastapi.testclient import TestClient

from onemind_core.errors import ApiError
from onemind_core.backups.kit import check_group_ok, parse_typed_key
from onemind_core.backups.store import DestinationRow
from onemind_core.identity.kit_recovery import CONSOLE

from conftest import OWNER
from test_backups import bk, notes_app  # noqa: F401  (fixtures)
from test_identity import LOCAL_PEER, PASSWORD, claim_owner, csrf, id_settings


@pytest.fixture
def settings(settings):
    return id_settings(settings)


@pytest.fixture
def home(client):
    return TestClient(client.app, client=LOCAL_PEER)


def claim(home) -> dict:
    r = claim_owner(home, username="zeus", display_name="Zeus", password=PASSWORD)
    assert r.status_code == 201, r.text
    return csrf(home)


def finish(home, headers, kit) -> None:
    r = home.post("/v1/auth/setup/finish", headers=headers,
                  json={"saved": True, "method": "print", "recovery_code": kit["recovery_code"]})
    assert r.status_code == 204, r.text


def test_the_setup_kit_carries_the_owner_key_and_finishing_confirms_it(client, bk, home, settings):
    headers = claim(home)
    assert client.get("/v1/backups/kit", headers=OWNER).json()["state"] == "missing"
    kit = home.post("/v1/auth/setup/kit", headers=headers).json()
    groups = kit["owner_key"].split("-")
    assert len(groups) == 13 and check_group_ok(groups, kit["owner_key_check"])
    state = client.get("/v1/backups/kit", headers=OWNER).json()
    assert state["state"] == "issued" and state["uncovered_destinations"] == []
    assert client.get("/v1/backups/status", headers=OWNER).json()["setup"]["blocking"] == ["emergency_kit"]
    finish(home, headers, kit)
    state = client.get("/v1/backups/kit", headers=OWNER).json()
    assert state["state"] == "confirmed", "the owner confirmed saving the page that holds the key"
    assert client.get("/v1/backups/status", headers=OWNER).json()["setup"]["blocking"] == []
    # the same key opens the box's recovery menu (25c) and is the backups' restic password
    assert bk.verify_console_kit(CONSOLE, kit["owner_key"] + "-" + kit["owner_key_check"])["fingerprint"] == state["fingerprint"]
    assert parse_typed_key(kit["owner_key"]) == kit["owner_key"]
    # the box never keeps the key: not in its kit row, its audit log or its events
    row = bk.repo.kit()
    assert kit["owner_key"] not in json.dumps(row.challenge) and "setup_code_sha256" not in row.challenge
    assert kit["owner_key"] not in settings.audit_path.read_text()
    assert groups[0] + "-" + groups[1] not in settings.audit_path.read_text()


def test_a_kit_shown_again_replaces_only_the_key_setup_minted(client, bk, home):
    headers = claim(home)
    first = home.post("/v1/auth/setup/kit", headers=headers).json()
    second = home.post("/v1/auth/setup/kit", headers=headers).json()
    assert first["owner_key"] != second["owner_key"]
    finish(home, headers, second)
    assert bk.verify_console_kit(CONSOLE, second["owner_key"])
    with pytest.raises(ApiError) as e:
        bk.verify_console_kit(CONSOLE, first["owner_key"])  # the page that was replaced opens nothing
    assert e.value.status == 401


def test_a_box_that_already_has_a_kit_keeps_it(client, bk, home):
    issued = client.post("/v1/backups/kit", headers=OWNER).json()  # before setup, with the install token
    before = client.get("/v1/backups/kit", headers=OWNER).json()
    headers = claim(home)
    kit = home.post("/v1/auth/setup/kit", headers=headers).json()
    assert kit["owner_key"] is None and kit["owner_key_check"] is None
    finish(home, headers, kit)
    after = client.get("/v1/backups/kit", headers=OWNER).json()
    assert after["fingerprint"] == before["fingerprint"] and after["state"] == "issued", "never replaced or confirmed by setup"
    assert bk.verify_console_kit(CONSOLE, issued["one_time"]["owner_key"])


def test_with_a_destination_already_set_up_setup_mints_no_key(client, bk, home):
    from test_backups import add_usb

    add_usb(client, bk)
    headers = claim(home)
    kit = home.post("/v1/auth/setup/kit", headers=headers).json()
    assert kit["owner_key"] is None, "a destination would need the key added first: the backups kit flow does that"
    assert client.get("/v1/backups/kit", headers=OWNER).json()["state"] == "missing"


def test_adding_a_destination_during_setup_does_not_split_the_previously_issued_kit(bk, home):
    headers = claim(home)
    path = "/v1/auth/setup/kit"
    saved = home.post(path, headers=headers).json()
    assert saved["owner_key"]
    # Model a destination already present in the ledger when the owner asks to reissue the kit.
    bk.repo.add_destination(DestinationRow(
        id="test-usb-destination", kind="usb", label="USB disk",
        config={"usb_uuid": "1234-ABCD"}, created_at=bk.gw.clock(),
    ))
    refused = home.post(path, headers=headers)
    assert refused.status_code == 409, refused.text
    assert refused.json()["reason"] == "setup_kit_changed"
    finish(home, headers, saved)
    assert bk.repo.kit().state == "confirmed"
    assert bk.verify_console_kit(CONSOLE, saved["owner_key"])


def test_the_setup_page_alone_opens_the_box_recovery_menu(client, bk, home):
    """An owner who never issued a backups kit can still recover at the box (25c) with the page setup made them save."""
    headers = claim(home)
    kit = home.post("/v1/auth/setup/kit", headers=headers).json()
    finish(home, headers, kit)
    console = TestClient(client.app, client=("127.0.0.1", 40000))
    console.headers["OneMind-Console"] = client.app.state.kit_recovery.key()
    r = console.post("/v1/auth/recovery/kit", json={"groups": kit["owner_key"].split("-"), "check": kit["owner_key_check"]})
    assert r.status_code == 200, r.text
    assert [o["username"] for o in r.json()["owners"]] == ["zeus"]


def test_failed_reissue_keeps_the_previous_kit_valid(client, bk, home, monkeypatch):
    headers = claim(home)
    path = "/v1/auth/setup/kit"
    saved = home.post(path, headers=headers).json()
    issue = bk.setup_owner_key

    def fail_commit(*args, **kwargs):
        issue(*args, **kwargs)
        raise RuntimeError("simulated issuance write failure")

    with monkeypatch.context() as patch:
        patch.setattr(bk, "setup_owner_key", fail_commit)
        with pytest.raises(RuntimeError, match="simulated issuance write failure"):
            home.post(path, headers=headers)

    finish(home, headers, saved)
    assert bk.repo.kit().state == "confirmed"
    assert bk.verify_console_kit(CONSOLE, saved["owner_key"])


def test_concurrent_kit_requests_leave_one_confirmable_owner_key(client, bk, home):
    headers = claim(home)
    ready = Barrier(2)

    def request_kit():
        ready.wait(timeout=5)
        response = home.post("/v1/auth/setup/kit", headers=headers)
        assert response.status_code == 200, response.text
        return response.json()

    with ThreadPoolExecutor(max_workers=2) as workers:
        requests = [workers.submit(request_kit) for _ in range(2)]
        kits = [request.result(timeout=10) for request in requests]

    assert kits[0]["owner_key"] != kits[1]["owner_key"]
    for kit in kits:
        response = home.post("/v1/auth/setup/finish", headers=headers,
                             json={"saved": True, "method": "print", "recovery_code": kit["recovery_code"]})
        if response.status_code == 204:
            assert bk.repo.kit().state == "confirmed"
            assert bk.verify_console_kit(CONSOLE, kit["owner_key"])
            break
        assert response.status_code == 422
    else:
        pytest.fail("Neither issued kit could complete setup")
