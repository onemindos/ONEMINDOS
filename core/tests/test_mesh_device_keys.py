# SPDX-License-Identifier: Apache-2.0
"""G10: POST /v1/mesh/device-keys gives the signed-in owner's own device (the OneMind app as the Headscale
client) a single-use, 10-minute pre-auth key behind the body-bound step-up. Each test fails without the
change: the route, the owner-session check, the step-up row, the single-use key, the audit and the policy.

Headscale is the fake from test_mesh.py; the proven (biometric-model) key is the soft authenticator."""

from __future__ import annotations

import json
import secrets
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from conftest import ADULT, AGENT, OWNER
from onemind_core.app import create_app
from onemind_core.audit import AuditLog
from onemind_core.ledger import iso
from onemind_core.mesh import HeadscaleClient, HeadscaleError, MeshRefused, MeshService
from test_identity import LOCAL_PEER, audit_events, csrf, enrol, id_settings, setup_owner
from test_identity_levels import AttestedAuthenticator, FakeRoot, add_key, grant_from, step_up_of
from test_mesh import BASE, NOW, FakeHeadscale
from test_net import hs, kube, net_settings  # noqa: F401 (fixtures)

BODY = {"label": "Zeus phone", "platform": "android", "owner_approval": True, "biometric_step_up": True}
PATH = "/v1/mesh/device-keys"


@pytest.fixture
def root():
    return FakeRoot()


@pytest.fixture
def mc(net_settings, clock, executor, tmp_path, root):  # noqa: F811
    allow = tmp_path / "allowlist.json"
    allow.write_text(json.dumps({"version": 1, "entries": [
        {"kind": "fido_aaguid", "aaguid": AttestedAuthenticator(root).aaguid, "name": "Test Bio Key",
         "roots": [root.pem], "user_verification": ["fingerprint_internal"]}]}))
    with TestClient(create_app(id_settings(net_settings, allowlist_file=allow), clock=clock, executor=executor),
                    client=LOCAL_PEER) as c:
        yield c


def owner_with_bio_key(c: TestClient, root) -> AttestedAuthenticator:
    setup_owner(c)
    bio = AttestedAuthenticator(root)
    add_key(c, bio, "bio")  # the household's first proven key: owner changes now need a body-bound L2 step-up
    return bio


def owner_id(c: TestClient) -> str:
    return c.get("/v1/me").json()["principal"]["id"]


def test_owner_gets_a_single_use_ten_minute_key_after_the_step_up(mc, hs, root, clock, settings):  # noqa: F811
    bio = owner_with_bio_key(mc, root)
    r = mc.post(PATH, json=BODY, headers=csrf(mc))
    step = step_up_of(r)  # no grant: refused, naming the exact change to confirm
    assert step["op"] == "mesh.device_keys.create" and step["required_level"] == "L2" and step["body"] == BODY
    assert hs.keys == {}
    g = grant_from(mc, bio, step)
    r = mc.post(PATH, json=BODY, headers={**csrf(mc), "OneMind-Step-Up": g})
    assert r.status_code == 201, r.text
    assert r.headers["cache-control"] == "no-store"
    out = r.json()
    user = "person-" + owner_id(mc).replace("_", "-").lower()
    assert out["v"] == 1 and out["provider"] == "headscale" and out["single_use"] is True and out["user"] == user
    assert out["control_url"].startswith("https://") and out["hub_name"] == "hub.onemind.internal"
    assert out["ca_sha256"] == mc.get("/v1/mesh").json()["ca_sha256"] and len(out["ca_sha256"]) == 64
    assert out["routes"] == ["100.64.0.0/10", "fd7a:115c:a1e0::/48"]
    (raw,) = hs.keys.values()
    assert raw["key"] == out["auth_key"] and raw["id"] == out["key_id"]
    assert raw["reusable"] is False and raw["ephemeral"] is False and raw["aclTags"] == []
    assert raw["user"]["name"] == user
    assert raw["expiration"] == out["expires_at"] == iso(clock() + timedelta(minutes=10))
    # The owner's devices reach the hub: the policy puts the owner's Headscale user in group:owners.
    assert json.loads(hs.policy)["groups"]["group:owners"] == [f"{user}@"]
    # Single use: the grant is spent, so the same request again is refused and mints nothing.
    r = mc.post(PATH, json=BODY, headers={**csrf(mc), "OneMind-Step-Up": g})
    assert step_up_of(r)["op"] == "mesh.device_keys.create" and len(hs.keys) == 1
    # A grant made for another body (another device name) does not fit this one.
    other = grant_from(mc, bio, {**step, "body": {**BODY, "label": "Other"}})
    r = mc.post(PATH, json=BODY, headers={**csrf(mc), "OneMind-Step-Up": other})
    assert r.status_code == 401 and len(hs.keys) == 1
    # Audited with who approved and how; the key itself never reaches the audit log.
    minted = [e for e in audit_events(settings) if e["event"] == "mesh.key.minted"]
    assert len(minted) == 1
    data = minted[0]["data"]
    assert data["for"] == "mesh.device_keys.create" and data["approved_by"] == owner_id(mc)
    assert data["step_up"].startswith("passkey") and data["label"] == "Zeus phone" and data["reusable"] is False
    assert out["auth_key"] not in "\n".join(json.dumps(e) for e in audit_events(settings))


def test_only_a_signed_in_owner_session_gets_a_key(mc, hs, root, settings):  # noqa: F811
    setup_owner(mc)
    adult = enrol(mc, "adult", "ana")
    for headers in (OWNER, ADULT, AGENT):  # API tokens and agents never get a device key
        assert mc.post(PATH, json=BODY, headers=headers).status_code == 403
    r = adult.post(PATH, json=BODY, headers=csrf(adult))
    assert r.status_code == 403
    assert TestClient(mc.app).post(PATH, json=BODY).status_code == 401
    assert hs.keys == {}
    denied = [e for e in audit_events(settings) if e["event"] == "authz.denied"
              and e["data"].get("attempted") == "get a mesh key for a device"]
    assert denied


@pytest.mark.parametrize("change", [{"owner_approval": False}, {"biometric_step_up": False},
                                    {"owner_approval": None}, {"label": ""}, {"label": "a\nb"},
                                    {"platform": "tailscale"}, {"control_url": "https://controlplane.tailscale.com"}])
def test_the_contract_flags_and_fields_are_checked(mc, hs, root, change):  # noqa: F811
    owner_with_bio_key(mc, root)
    body = {k: v for k, v in {**BODY, **change}.items() if v is not None}
    r = mc.post(PATH, json=body, headers=csrf(mc))
    assert r.status_code == 422, r.text
    assert hs.keys == {}


def test_with_the_mesh_off_nothing_is_issued(mc, hs, root):  # noqa: F811
    owner_with_bio_key(mc, root)
    assert mc.put("/v1/mesh/settings", json={"enabled": False}, headers=OWNER).status_code == 200
    r = mc.post(PATH, json=BODY, headers=csrf(mc))
    assert r.status_code == 409 and r.json()["reason"] == "mesh_off"
    assert hs.keys == {}


# ---- the service -----------------------------------------------------------------------------------
class ReusableHeadscale(FakeHeadscale):
    """A coordinator that hands back a reusable key whatever was asked."""

    def __call__(self, method, url, headers, body, timeout):
        status, raw = super().__call__(method, url, headers, body, timeout)
        if url.endswith("/preauthkey") and method == "POST":
            out = json.loads(raw)
            out["preAuthKey"]["reusable"] = True
            return status, json.dumps(out).encode()
        return status, raw


def test_service_refuses_non_owners_and_expires_a_reusable_key(tmp_path):
    api_key = secrets.token_urlsafe(32)
    fake = ReusableHeadscale(api_key)
    audit = AuditLog(tmp_path / "audit.jsonl", lambda: NOW)
    svc = MeshService(HeadscaleClient(BASE, api_key, transport=fake), audit, lambda: NOW)
    owner = {"id": "usr_ABC123", "kind": "person", "role": "owner"}
    for who in ({**owner, "role": "adult"}, {**owner, "kind": "agent"}):
        with pytest.raises(MeshRefused):
            svc.issue_owner_device_key(who, label="x", platform="ios", via="passkey:L2")
    assert fake.keys == {}
    with pytest.raises(HeadscaleError):
        svc.issue_owner_device_key(owner, label="x", platform="ios", via="passkey:L2")
    (raw,) = fake.keys.values()
    assert raw["expiration"].startswith("1970") and raw["user"]["name"] == "person-usr-abc123"
    text = (tmp_path / "audit.jsonl").read_text()
    assert '"event":"mesh.key.mint_failed"' in text and raw["key"] not in text
