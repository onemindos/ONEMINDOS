# SPDX-License-Identifier: Apache-2.0
from uuid import uuid4

import pytest

from conftest import AGENT, OWNER
from test_identity import SoftAuthenticator, csrf, enrol, register_passkey, setup_owner
from test_my_devices import NEW_PHONE, OLD_PHONE, bearer, by_label, hc, phone_login  # noqa: F401 (fixture)


def phone(hc, label="Test phone", install=OLD_PHONE):
    client, result = phone_login(hc, name=label, install_id=install)
    return client, bearer(result)


def change(client, headers, body):
    return client.put("/v1/find/device", headers={**headers, "Idempotency-Key": str(uuid4())}, json=body)


def test_find_consent_and_isolation(hc):
    setup_owner(hc)
    client, headers = phone(hc)
    other, other_headers = phone(hc, "Other phone", NEW_PHONE)
    sample = {"latitude": 0.125, "longitude": 0.25}
    assert change(client, headers, sample).status_code == 409
    assert change(client, headers, {"location_enabled": True}).status_code == 200
    assert change(client, headers, {"latitude": 1}).status_code == 422
    assert change(client, headers, {**sample, "location_enabled": True}).status_code == 422
    assert change(client, headers, sample).status_code == 200
    data = hc.get("/v1/find")
    assert data.headers["cache-control"] == "no-store"
    assert by_label(data.json()["devices"], "Test phone")["location"]["latitude"] == sample["latitude"]
    assert by_label(data.json()["devices"], "Other phone")["location"] is None
    assert change(hc, csrf(hc), {"location_enabled": False}).status_code == 403
    assert hc.get("/v1/find", headers=AGENT).status_code == 403
    assert hc.get("/v1/find", headers=OWNER).status_code == 403
    assert enrol(hc, "adult", "test-adult").get("/v1/find").status_code == 403
    assert change(other, other_headers, {"location_enabled": False}).status_code == 200
    assert by_label(hc.get("/v1/find").json()["devices"], "Test phone")["location"] is not None
    assert change(client, headers, {"location_enabled": False}).status_code == 200
    assert by_label(hc.get("/v1/find").json()["devices"], "Test phone")["location"] is None


@pytest.mark.parametrize("revoke_consent", [False, True])
def test_find_ring_requires_approval_and_live_device_consent(hc, revoke_consent):
    setup_owner(hc)
    client, headers = phone(hc)
    view = "/v1/find"
    id = by_label(hc.get(view).json()["devices"], "Test phone")["id"]
    approval_headers = csrf(hc)
    request_headers = {**approval_headers, "Idempotency-Key": "test-ring-once"}
    ring_route = f"{view}/devices/{id}/ring"
    assert hc.post(ring_route, headers=request_headers).status_code == 409
    assert change(client, headers, {"ring_enabled": True}).status_code == 200
    r = hc.post(ring_route, headers=request_headers)
    assert r.status_code == 200, r.text
    action = r.json()
    assert action["state"] == "awaiting_approval"
    assert not client.get(view, headers=headers).json()["current"]["ring_pending"]
    assert hc.post(ring_route, headers=request_headers).json()["id"] == action["id"]
    if revoke_consent:
        assert change(client, headers, {"ring_enabled": False}).status_code == 200
        assert change(client, headers, {"ring_enabled": True}).status_code == 200
    key = SoftAuthenticator()
    register_passkey(hc, key)
    approval = f"/v1/actions/{action['id']}"
    options = hc.post(f"{approval}/approve-options", headers=approval_headers).json()
    response = hc.post(f"{approval}/approve", headers=approval_headers,
                       json={"webauthn": key.assert_(options["challenge"], flat=True)})
    assert response.status_code == 200, response.text
    current = client.get(view, headers=headers).json()["current"]
    assert current["ring_pending"] is not revoke_consent
    if not revoke_consent:
        receipt = {"acknowledge_ring": current["ring_id"]}
        assert change(client, headers, receipt).status_code == 200
        assert change(client, headers, receipt).status_code == 409
        assert not client.get(view, headers=headers).json()["current"]["ring_pending"]
