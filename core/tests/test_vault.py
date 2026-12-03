# SPDX-License-Identifier: Apache-2.0
"""Owner-only metadata and the Vault approval lifecycle, with fixture values."""

import io
import json

from conftest import ADULT, AGENT, OWNER
from onemind_core.appsecrets.crypto import VAULT_NAMESPACE, seal_values
from test_identity import SoftAuthenticator, at_box, csrf, idc, register_passkey, setup_owner  # noqa: F401
from test_mcp import rpc
from test_secrets_cli import run

PATH = "/v1/vault/credentials"
NAME = "fixture-service"
FIRST = "fixture value only"
SECOND = "replacement fixture value"


def submit(client, key, value, version=0, *, headers=OWNER, name=NAME, sealed_for=NAME):
    public = client.get("/v1/secrets/public-key", headers=headers).json()
    sealed = seal_values(public, f"{VAULT_NAMESPACE}/{sealed_for}", {"credential": {"value": value}})
    return client.post(PATH, json={"name": name, "expected_version": version, "sealed": sealed},
                       headers={**headers, "Idempotency-Key": key})


def test_vault_add_rotate_and_approval_conflicts(client, executor, settings):
    events = []
    client.app.state.events.publish = lambda subject, body: events.append((subject, json.loads(body)))
    secrets = client.app.state.app_secrets
    assert client.get(PATH, headers=OWNER).json() == []
    wrong_name = submit(client, "wrong-name", FIRST, name="another-fixture")
    assert wrong_name.status_code == 422 and wrong_name.json()["reason"] == "bad_sealed"
    reply = submit(client, "first", FIRST)
    assert reply.status_code == 202, reply.text
    action = reply.json()["id"]
    assert FIRST not in reply.text
    assert reply.headers["Cache-Control"] == "no-store"
    assert client.get(PATH, headers=OWNER).json() == []
    assert secrets.repo.staged(action)[0].ciphertext
    approvable = client.post(f"/v1/actions/{action}/approve", headers=OWNER)
    assert approvable.status_code == 200 and approvable.json()["state"] == "succeeded", approvable.text
    assert not secrets.repo.staged(action)
    assert submit(client, "first", FIRST).json()["id"] == action
    assert submit(client, "first", SECOND).status_code == 409
    assert submit(client, "second-add", FIRST).status_code == 409

    # A second approval for the same version must not overwrite a completed rotation.
    candidates = [submit(client, f"rotation-{i}", SECOND, 1) for i in range(2)]
    assert all(r.status_code == 202 for r in candidates)
    first, stale = [r.json()["id"] for r in candidates]
    assert client.post(f"/v1/actions/{first}/approve", headers=OWNER).json()["state"] == "succeeded"
    assert client.post(f"/v1/actions/{stale}/approve", headers=OWNER).status_code == 409
    assert client.post(f"/v1/actions/{stale}/deny", headers=OWNER).status_code == 200
    assert not secrets.repo.staged(stale)
    listed = client.get(PATH, headers=OWNER)
    assert listed.headers["Cache-Control"] == "no-store"
    records = listed.json()
    assert len(records) == 1 and records[0]["name"] == NAME and records[0]["version"] == 2
    assert set(records[0]) == {"name", "version", "updated_at"}
    row = secrets.repo.current(VAULT_NAMESPACE)[(NAME, "value")]
    aad = "\0".join(("onemind/vault/v1", NAME, "2")).encode()
    assert secrets.key.decrypt(row.nonce, row.ciphertext, aad) == SECOND.encode()
    assert SECOND.encode() not in row.ciphertext
    assert not executor.calls
    audit = settings.audit_path.read_text()
    assert FIRST not in audit and SECOND not in audit
    assert [(subject, body["data"]) for subject, body in events if subject.startswith("onemind.event.vault.")] == [
        ("onemind.event.vault.created", {"version": 1}), ("onemind.event.vault.rotated", {"version": 2}),
    ]


def test_vault_refuses_nonowners_and_seal_helper_does_not_print_a_value(client):
    for headers in (ADULT, AGENT):
        assert client.get(PATH, headers=headers).status_code == 403
        assert submit(client, "unauthorized", FIRST, headers=headers).status_code == 403
    assert client.get(PATH).status_code == 401
    code, out = run(client, ["vault-seal", NAME], stdin=io.StringIO(FIRST + "\n"))
    assert code == 0 and FIRST not in out
    reply = client.post(PATH, headers={**OWNER, "Idempotency-Key": "helper"},
                        json={"sealed": json.loads(out), "name": NAME, "expected_version": 0})
    assert reply.status_code == 202, reply.text
    assert client.get(f"/v1/apps/{VAULT_NAMESPACE}/secrets", headers=OWNER).status_code == 404
    assert client.get("/v1/builtin-apps/vault/records", headers=OWNER).status_code == 409
    assert NAME not in client.get(f"/v1/search?q={NAME}", headers=OWNER).text
    assert "vault" not in rpc(client, "tools/list").text


def test_vault_needs_the_existing_owner_approval_proof(idc):
    setup_owner(idc)
    key = SoftAuthenticator()
    register_passkey(idc, key)
    headers = csrf(idc)
    reply = submit(idc, "verified", FIRST, headers=headers)
    assert reply.status_code == 202, reply.text
    url = f"/v1/actions/{reply.json()['id']}/approve"
    denied = idc.post(url, headers=headers)
    assert denied.status_code == 401 and denied.json()["reason"] == "step_up_required"
    assert idc.get(PATH, headers=headers).json() == []
    options = idc.post(url + "-options", headers=headers)
    assert options.status_code == 200, options.text
    opts = options.json()
    proof = {"webauthn": key.assert_(opts["challenge"], flat=True), **at_box(idc, opts)}
    accepted = idc.post(url, json=proof, headers=headers)
    assert accepted.status_code == 200 and accepted.json()["state"] == "succeeded", accepted.text
