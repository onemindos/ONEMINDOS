# SPDX-License-Identifier: Apache-2.0
"""Read-only Dell Latitude 5540 checks for the lab ring."""

import http.client
import json
import os
from pathlib import Path
import ssl
import subprocess
import sys
import time
from urllib.parse import urlsplit

import pytest


BOOT_MILESTONES = (
    "ONEMIND-NETBOOT: NIC driver bound:",
    "ONEMIND-NETBOOT: interface selected:",
    "ONEMIND-NETBOOT: requesting DHCP lease",
    "ONEMIND-NETBOOT: DHCP lease acquired",
    "ONEMIND-NETBOOT: HTTP fetch started",
    "ONEMIND-NETBOOT: HTTP fetch finished",
    "ONEMIND-NETBOOT: ISO SHA-256 verified",
    "ONEMIND-NETBOOT: root mounted: ISO9660",
    "ONEMIND-NETBOOT: handing off to installer",
    "ONEMIND-INSTALLER: ready disks=1",
)


@pytest.fixture(scope="session")
def hub():
    address = os.getenv("LATITUDE_URL")
    if not address:
        pytest.skip("set LATITUDE_URL to the Dell's HTTPS origin")
    url = urlsplit(address)
    assert url.scheme == "https" and url.hostname and not url.username
    assert url.path in ("", "/") and not (url.query or url.fragment)
    ca = os.getenv("LATITUDE_CA")
    context = ssl.create_default_context(cafile=ca) if ca else ssl._create_unverified_context()

    def request(path, *, body=None, token=None):
        if (body is not None or token) and not ca:
            pytest.fail("Set LATITUDE_CA before sending credentials", pytrace=False)
        headers = {"Accept": "application/json"}
        if body is not None:
            headers["Content-Type"] = "application/json"
        if token:
            headers["Authorization"] = f"Bearer {token}"
        connection = http.client.HTTPSConnection(url.hostname, url.port, timeout=10, context=context)
        method = "POST" if body is not None else "GET"
        try:
            connection.request(method, path, body=body, headers=headers)
            response = connection.getresponse()
            if response.status != 200:
                pytest.fail(f"{method} {path} returned {response.status}", pytrace=False)
            return json.load(response)
        except (OSError, ValueError, http.client.HTTPException):
            pytest.fail(f"{method} {path} failed; check the connection and TLS trust", pytrace=False)
        finally:
            connection.close()

    return request


@pytest.fixture(scope="session")
def host():
    alias = os.getenv("LATITUDE_SSH")
    if not alias:
        pytest.skip("SSH unavailable on the fresh image; supply the approved Latitude SSH alias")

    def run(command):
        result = subprocess.run(
            ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5", "--", alias, command],
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
        if result.returncode:
            pytest.fail(f"Latitude command exited {result.returncode}: {command}", pytrace=False)
        return result.stdout.strip()

    return run


def test_a1_pxe_console():
    path = os.getenv("LATITUDE_INSTALL_CONSOLE")
    if not path:
        pytest.skip("provide the serial transcript from this install")
    console = Path(path).read_text(errors="replace")
    cursor = 0
    for milestone in BOOT_MILESTONES:
        index = console.find(milestone, cursor)
        assert index >= 0, f"Missing ordered console milestone: {milestone}"
        cursor = index + len(milestone)


def test_healthz(hub):
    assert hub("/healthz") == {"ok": True}


def test_b1_setup_state(hub):
    expected = os.getenv("LATITUDE_SETUP_STATE", "unclaimed")
    assert expected in {"unclaimed", "pending", "ready"}
    assert hub("/v1/auth/setup/status")["state"] == expected


def test_a5_booted_slot_good(host):
    status = json.loads(host("rauc status --output-format=json"))
    booted = status["booted"]
    slots = [entry for slot in status["slots"] for entry in slot.values() if entry.get("state") == "booted"]
    assert len(slots) == 1
    assert slots[0]["bootname"] in {"A", "B"}
    assert slots[0]["boot_status"] == "good", f"Booted slot {booted} was not marked good"


def test_a6_no_failed_services(host):
    assert not host("systemctl --failed --type=service --no-legend --no-pager --plain")


def test_e1_update_state(host, record_property):
    status = json.loads(host("onemind update status --json"))
    record_property("update_state", status["state"])
    record_property("available_version", status.get("available_version") or "")
    assert status["channel"]
    assert status["state"] == os.getenv("LATITUDE_UPDATE_STATE", "idle")
    if expected := os.getenv("LATITUDE_AVAILABLE_VERSION"):
        assert status.get("available_version") == expected


def test_installed_version(host, record_property):
    version = host('. /usr/lib/os-release && printf "%s" "$ONEMIND_VERSION"')
    assert version
    record_property("os_version", version)
    if expected := os.getenv("LATITUDE_EXPECTED_VERSION"):
        assert version == expected


def test_g5_lid_closed_manual(request, hub):
    if os.getenv("LATITUDE_LID_CLOSED") != "1":
        pytest.skip("manual: close the lid and set LATITUDE_LID_CLOSED=1")
    host = request.getfixturevalue("host")
    assert "closed" in host("cat /proc/acpi/button/lid/*/state").split()
    boot_id = host("cat /proc/sys/kernel/random/boot_id")
    for attempt in range(7):
        assert hub("/healthz") == {"ok": True}
        if attempt < 6:
            time.sleep(5)
    assert "closed" in host("cat /proc/acpi/button/lid/*/state").split()
    assert host("cat /proc/sys/kernel/random/boot_id") == boot_id


def test_c1_sign_in_and_read_gateway_version(hub, record_property):
    username = os.getenv("LATITUDE_OWNER")
    if not username or os.getenv("LATITUDE_PASSWORD_STDIN") != "1" or sys.platform != "darwin":
        pytest.skip("requires the Mac client and the latitude-lab Keychain entry on stdin")
    if hub("/v1/auth/setup/status")["state"] != "ready":
        pytest.skip("wait for the owner to complete OneMind setup")
    password = sys.stdin.readline().rstrip("\r\n")
    if not password:
        pytest.skip("latitude-lab Keychain entry was unavailable")
    token = hub(
        "/v1/auth/login",
        body=json.dumps({"username": username, "password": password, "client": "cli"}),
    )["access_token"]
    del password
    instance = hub("/v1/instance", token=token)
    if not instance.get("version"):
        pytest.fail("The signed-in instance did not report a gateway version", pytrace=False)
    record_property("gateway_version", instance["version"])
