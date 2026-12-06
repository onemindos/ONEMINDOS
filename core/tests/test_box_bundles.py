# SPDX-License-Identifier: Apache-2.0
"""Recovery bundle download and approved import of layer a (BOX-EXPORT-IMPORT.md §6, §8, §9)."""

import base64
import io
import json
import tarfile
from dataclasses import replace

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat

from conftest import ADULT, AGENT, OWNER, owner_approve
from onemind_core.automation.registry import automatable, policy_may_cover
from onemind_core.automation.updatepolicy import UpdatePolicyRepository
from onemind_core.boxbundle import sovereign as copy
from onemind_core.boxbundle.envelope import certify_export_key, open_bundle
from onemind_core.boxbundle.manifest import canonical, sha256
from onemind_core.boxbundle.recovery import owner_key, unpack
from test_backups import FakeAgent
from test_sovereign_copies import make_kit

SETTINGS = "/v1/onboarding/settings"
BODY = {"box_name": "home-hub", "time_zone": "UTC", "backup_choice": "later"}
EXPORTS = "/v1/box/exports"
INSPECT = "/v1/box/imports/inspect"
IMPORTS = "/v1/box/imports"
PASSPHRASE = "correct horse battery staple"


def provision(client, clock, tmp_path, *, bundle_certificate=True):
    svc = client.app.state.backups
    svc.agent = FakeAgent(clock)
    svc.worker.inline = True
    svc.s = replace(svc.s, copy_keys_dir=tmp_path)
    box = svc.gw.settings.node_id
    root, signer = Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()
    root_pub = root.public_key().public_bytes_raw()
    trust = {"root": copy.b64(root_pub), "certificate": copy.certificate(root, signer.public_key(), box)}
    if bundle_certificate:
        trust["bundle_certificate"] = certify_export_key(root, signer.public_key(), source_instance_id=box)
    (tmp_path / "trust.json").write_bytes(canonical(trust))
    keyfile = tmp_path / "export.key"
    keyfile.write_bytes(signer.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption()))
    keyfile.chmod(0o600)
    return sha256(root_pub)


@pytest.fixture
def box(client, clock, tmp_path):
    root = provision(client, clock, tmp_path)
    assert client.put(SETTINGS, headers=OWNER, json=BODY).status_code == 200
    return root, make_kit(client, OWNER)


def export(client, recovery_key, **extra):
    r = client.post(EXPORTS, headers=OWNER, json={"recovery_key": recovery_key, **extra})
    assert r.status_code == 202, r.text
    action = r.json()
    assert action["type"] == "box.export.download" and action["state"] == "awaiting_approval"
    done = owner_approve(client, action["id"])
    assert done.status_code == 200 and done.json()["state"] == "succeeded", done.text
    step = done.json()["result"]["steps"][0]
    got = client.get(step["file"], headers=OWNER)
    assert got.status_code == 200, got.text
    assert got.headers["cache-control"] == "no-store"
    bundle = base64.b64decode(got.json()["bundle"])
    assert sha256(bundle) == step["sha256"] == got.json()["sha256"]
    return action, step, bundle


def box_actions(client):
    return [a["type"] for a in client.get("/v1/actions", headers=OWNER).json() if a["type"].startswith("box.")]


def b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode()


def test_cli_certificate_vector_matches_the_gateway():
    # cmd/onemind/cli/backup_copy_certify_test.go pins the same vector for `onemind backup copy certify`.
    root = Ed25519PrivateKey.from_private_bytes(bytes(range(32)))
    export_key = Ed25519PrivateKey.from_private_bytes(bytes(range(32, 64)))
    cert = certify_export_key(root, export_key.public_key(), source_instance_id="box-1")
    assert cert["signature"] == (
        "33c1043a9a8465b10f7f28b926d17134976ff0990a377b86dc624def3138cd9368b10309ba7bfe1fdc5f5bd8fa2a9514a5d1afa975fdc"
        "1224189e78029a17305")


def test_export_is_sealed_owner_approved_and_downloads_once(client, box, settings):
    root, recovery_key = box
    action, step, bundle = export(client, recovery_key, passphrase=PASSPHRASE)
    assert recovery_key not in json.dumps(action) and PASSPHRASE not in json.dumps(action)
    assert step["layers"] == ["box_config"] and step["filename"].endswith(".omb")
    # Sealed: no setting is readable in the file, and it opens with the kit or the passphrase only.
    assert bundle.startswith(b"ONEMIND-BOX-BUNDLE\n") and b"home-hub\"," not in bundle.split(b"\n", 2)[2]
    for credential in ({"owner_key": owner_key(recovery_key)}, {"passphrase": PASSPHRASE}):
        opened = open_bundle(bundle, root_fingerprint=root, **credential)
        manifest, newer, unknown, layers = unpack(opened.payload)
        assert not newer and not unknown and layers["box_config"]["box"]["box_name"] == "home-hub"
        assert any(e["what"] == "the emergency kit's owner key" for e in manifest["excluded"])
    with pytest.raises(Exception):
        open_bundle(bundle, root_fingerprint=root, passphrase="wrong passphrase!")
    # Once only.
    assert client.get(step["file"], headers=OWNER).status_code == 404
    audit = settings.audit_path.read_text()
    assert recovery_key not in audit and PASSPHRASE not in audit
    events = [json.loads(line)["event"] for line in audit.splitlines()]
    assert "box.export.completed" in events and "box.export.downloaded" in events


def test_export_needs_the_confirmed_kit_and_the_bundle_certificate(client, clock, tmp_path):
    from onemind_core.backups.kit import new_owner_key

    provision(client, clock, tmp_path, bundle_certificate=False)
    assert client.put(SETTINGS, headers=OWNER, json=BODY).status_code == 200
    recovery_key = make_kit(client, OWNER)
    other = new_owner_key().password
    assert client.post(EXPORTS, headers=OWNER, json={"recovery_key": other}).status_code == 409
    r = client.post(EXPORTS, headers=OWNER, json={"recovery_key": recovery_key})
    assert r.status_code == 409 and "certify" in r.json()["message"]
    assert box_actions(client) == []


def test_every_route_is_owner_only_and_never_an_agents(client, box):
    root, recovery_key = box
    body = {"bundle": b64(b"x"), "root_fingerprint": root, "recovery_key": recovery_key}
    for principal in (ADULT, AGENT):
        assert client.get("/v1/box/bundle/preview", headers=principal).status_code == 403
        assert client.post(EXPORTS, headers=principal, json={"recovery_key": recovery_key}).status_code == 403
        assert client.post(INSPECT, headers=principal, json=body).status_code == 403
        assert client.post(IMPORTS, headers=principal, json=body).status_code == 403
    # Never a standing approval or an automation (§8.3).
    for action_type in ("box.export.download", "box.import"):
        assert policy_may_cover(action_type) and automatable(action_type)


def test_preview_lists_layers_without_writing(client, box):
    r = client.get("/v1/box/bundle/preview", headers=OWNER)
    assert r.status_code == 200, r.text
    assert [layer["id"] for layer in r.json()["layers"]] == ["box_config"]
    assert "people" in r.json()["not_yet"]
    assert box_actions(client) == []


def test_inspect_and_import_bring_settings_back_only_after_bound_approval(client, box, settings, clock):
    root, recovery_key = box
    policy = client.get("/v1/update-policy", headers=OWNER).json()
    doc = {key: policy[key] for key in ("window_id", "cool_off_hours", "same_major_only",
                                        "backoff_after_failures", "ai_schedule")}
    doc.update(after_update_unhealthy="rollback", unhealthy_minutes=30)
    UpdatePolicyRepository(client.app.state.gateway.db).put(now=clock.now, doc=doc)
    _, _, bundle = export(client, recovery_key)
    # The box changes after the export.
    assert client.put(SETTINGS, headers=OWNER, json={**BODY, "box_name": "other-hub"}).status_code == 200
    UpdatePolicyRepository(client.app.state.gateway.db).put(now=clock.now, doc=None)
    body = {"bundle": b64(bundle), "recovery_key": recovery_key}  # root: this box's own pin

    seen = client.post(INSPECT, headers=OWNER, json=body)
    assert seen.status_code == 200, seen.text
    assert seen.headers["cache-control"] == "no-store"
    lines = {(line["section"], line["field"]): line for line in seen.json()["plan"]}
    assert lines[("box", "box_name")] == {"section": "box", "field": "box_name", "current": "other-hub",
                                         "incoming": "home-hub", "action": "change"}
    assert lines[("updates", "policy")]["action"] == "change"
    assert client.get(SETTINGS, headers=OWNER).json()["box_name"] == "other-hub"

    r = client.post(IMPORTS, headers={**OWNER, "Idempotency-Key": "import-1"}, json=body)
    assert r.status_code == 202, r.text
    action = r.json()
    assert action["type"] == "box.import" and action["state"] == "awaiting_approval"
    assert recovery_key not in json.dumps(action)
    assert client.get(SETTINGS, headers=OWNER).json()["box_name"] == "other-hub"
    replay = client.post(IMPORTS, headers={**OWNER, "Idempotency-Key": "import-1"}, json=body)
    assert replay.json()["id"] == action["id"] and replay.headers["onemind-idempotent-replay"] == "true"

    approval = f"/v1/actions/{action['id']}/approve"
    assert client.post(approval, headers=ADULT, json={"plan_sha256": action["plan_sha256"]}).status_code == 403
    assert client.post(approval, headers=OWNER, json={"plan_sha256": "wrong"}).json()["reason"] == "plan_changed"
    done = owner_approve(client, action["id"])
    assert done.status_code == 200 and done.json()["state"] == "succeeded", done.text
    assert done.json()["result"]["steps"][0]["written"] == ["box.box_name", "updates.policy"]
    assert client.get(SETTINGS, headers=OWNER).json()["box_name"] == "home-hub"
    stored = UpdatePolicyRepository(client.app.state.gateway.db).get()["doc"]
    assert stored["after_update_unhealthy"] == "rollback" and stored["unhealthy_minutes"] == 30
    audit = settings.audit_path.read_text()
    assert recovery_key not in audit and '"event":"box.import.completed"' in audit


def test_a_change_after_the_preview_keeps_the_import_waiting(client, box):
    root, recovery_key = box
    _, _, bundle = export(client, recovery_key)
    assert client.put(SETTINGS, headers=OWNER, json={**BODY, "box_name": "other-hub"}).status_code == 200
    body = {"bundle": b64(bundle), "root_fingerprint": root, "recovery_key": recovery_key, "sections": ["box"]}
    action = client.post(IMPORTS, headers=OWNER, json=body).json()
    assert client.put(SETTINGS, headers=OWNER, json={**BODY, "box_name": "third-hub"}).status_code == 200
    stale = owner_approve(client, action["id"])
    assert stale.status_code == 409 and stale.json()["error"] == "stale_precondition"
    assert client.get(SETTINGS, headers=OWNER).json()["box_name"] == "third-hub"


def test_nothing_to_change_files_nothing(client, box):
    root, recovery_key = box
    _, _, bundle = export(client, recovery_key)
    body = {"bundle": b64(bundle), "root_fingerprint": root, "recovery_key": recovery_key}
    assert client.post(IMPORTS, headers=OWNER, json=body).status_code == 409
    assert box_actions(client) == ["box.export.download"]


def test_forged_changed_or_foreign_bundles_are_refused_before_anything_is_written(client, box):
    root, recovery_key = box
    _, _, bundle = export(client, recovery_key, passphrase=PASSPHRASE)
    tampered = bytearray(bundle)
    tampered[-5] ^= 1
    cases = [
        {"bundle": b64(bytes(tampered)), "recovery_key": recovery_key},
        {"bundle": b64(bundle), "passphrase": "not the passphrase"},
        {"bundle": b64(bundle), "root_fingerprint": "0" * 64, "recovery_key": recovery_key},
        {"bundle": b64(bundle)},  # no credential
        {"bundle": b64(bundle), "recovery_key": recovery_key, "passphrase": PASSPHRASE},  # two credentials
        {"bundle": "not base64!", "recovery_key": recovery_key},
    ]
    for body in cases:
        r = client.post(INSPECT, headers=OWNER, json=body)
        assert r.status_code == 422, (body.keys(), r.text)
        assert recovery_key not in r.text and PASSPHRASE not in r.text
    assert client.post(INSPECT, headers=OWNER, json={"bundle": b64(bundle), "passphrase": PASSPHRASE}).status_code == 200


def test_unpack_refuses_unlisted_files_and_paths():
    def tar(members):
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode="w", format=tarfile.USTAR_FORMAT) as out:
            for name, data in members:
                info = tarfile.TarInfo(name)
                info.size = len(data)
                out.addfile(info, io.BytesIO(data))
        return buffer.getvalue()

    from onemind_core.boxbundle.manifest import BundleRefused

    for members in ([("../etc/passwd", b"x")], [("layers/box_config.json", b"{}")], [("manifest.json", b"{ }")]):
        with pytest.raises(BundleRefused):
            unpack(tar(members))
