# SPDX-License-Identifier: Apache-2.0
"""Passwords into the Vault: four export formats, one owner request, nothing in clear outside the request."""

import json

import pytest

from conftest import ADULT, OWNER
from onemind_core.appsecrets.crypto import VAULT_NAMESPACE, seal, unb64u
from onemind_core.builtin_apps.vault.importer import import_context, read_export
from onemind_core.errors import ApiError
from test_identity import SoftAuthenticator, at_box, csrf, idc, register_passkey, setup_owner  # noqa: F401

PATH = "/v1/vault/imports"
SECRET = "correct horse battery staple"
# Header rows as each manager writes them; the rows are fixture values only.
CHROME = ("name,url,username,password,note\r\n"
          f"trail club,https://trail.example/login,ana,{SECRET},\r\n"
          "feed store,https://feed.example/,ana,\"pa,ss\"\"word\",note with, comma\r\n"
          "passkey only,https://keys.example/,ana,,\r\n")
APPLE = "﻿Title,URL,Username,Password,Notes,OTPAuth\nmesh,https://mesh.example,zeus,apple-fixture-pw,,otpauth://totp/x\n"
BITWARDEN = ("folder,favorite,type,name,notes,fields,reprompt,login_uri,login_username,login_password,login_totp\n"
             ",,login,Barn cam,,,0,https://cam.example,admin,bw-fixture-pw,\n"
             ",,card,Feed card,,,0,,,,\n")
ONEPASSWORD = "Title,Url,Username,Password,OTPAuth,Favorite,Archived,Tags,Notes\nRouter,http://192.0.2.1,root,op-fixture-pw,,false,false,home,\n"


def sealed(client, text, size=40):
    public = client.get("/v1/secrets/public-key", headers=OWNER).json()
    data = text.encode()
    parts = [data[i:i + size] for i in range(0, len(data), size)]
    return [seal(unb64u(public["key"]), part, import_context(i), public.get("key_id")) for i, part in enumerate(parts)]


def file_import(client, text, key="imp-1", headers=OWNER, **extra):
    return client.post(PATH, headers={**headers, "Idempotency-Key": key}, json={"sealed": sealed(client, text), **extra})


@pytest.mark.parametrize("text, kind, names", [
    (CHROME, "chrome", ["feed-example-ana", "trail-example-ana"]),
    (APPLE, "apple", ["mesh-example-zeus"]),
    (BITWARDEN, "bitwarden", ["cam-example-admin"]),
    (ONEPASSWORD, "1password", ["login-192-0-2-1-root"]),
])
def test_each_format_is_known_by_its_header_and_the_buffer_is_overwritten(text, kind, names, client):
    buf = bytearray(text.encode())
    got, rows = read_export(buf)
    assert got == kind and buf == bytearray(len(buf))
    r = file_import(client, text, key=kind)
    assert r.status_code == 202, r.text
    assert r.json()["params"]["format"] == kind and r.json()["params"]["names"] == names


def test_one_request_carries_counts_and_names_never_a_password(client, settings):
    r = file_import(client, CHROME)
    assert r.status_code == 202 and r.headers["Cache-Control"] == "no-store"
    action = r.json()
    params = action["params"]
    assert (params["count"], params["skipped"]) == (2, 1) and action["state"] == "awaiting_approval"
    assert SECRET not in r.text and "pa,ss" not in r.text
    assert client.get("/v1/vault/credentials", headers=OWNER).json() == []  # nothing until approved
    secrets = client.app.state.app_secrets
    assert len(secrets.repo.staged(action["id"])) == 2
    assert all(SECRET.encode() not in row.ciphertext for row in secrets.repo.staged(action["id"]))
    assert file_import(client, CHROME).json()["id"] == action["id"]  # the same key answers the same request
    ok = client.post(f"/v1/actions/{action['id']}/approve", headers=OWNER)
    assert ok.status_code == 200 and ok.json()["state"] == "succeeded", ok.text
    listed = client.get("/v1/vault/credentials", headers=OWNER).json()
    assert [c["name"] for c in listed] == ["feed-example-ana", "trail-example-ana"]
    row = secrets.repo.current(VAULT_NAMESPACE)[("trail-example-ana", "value")]
    clear = json.loads(secrets.key.decrypt(row.nonce, row.ciphertext, b"onemind/vault/v1\0trail-example-ana\x001"))
    assert clear == {"schema": "onemind.vault-login/v1", "url": "https://trail.example/login", "username": "ana",
                     "password": SECRET, "otp": "", "notes": ""}
    assert not secrets.repo.staged(action["id"])
    audit = settings.audit_path.read_text()
    assert SECRET not in audit and "feed-example-ana" in audit
    # A second import of the same export gets new names: it never overwrites what is in the Vault.
    again = file_import(client, CHROME, key="imp-2").json()
    assert again["params"]["names"] == ["feed-example-ana-2", "trail-example-ana-2"]


def test_deny_drops_the_staged_passwords_and_only_owners_import(client):
    action = file_import(client, APPLE).json()
    assert client.post(f"/v1/actions/{action['id']}/deny", headers=OWNER).status_code == 200
    assert not client.app.state.app_secrets.repo.staged(action["id"])
    assert client.get("/v1/vault/credentials", headers=OWNER).json() == []
    assert file_import(client, APPLE, key="adult", headers=ADULT).status_code == 403
    bad = client.post(PATH, headers={**OWNER, "Idempotency-Key": "x"},
                      json={"sealed": [{"alg": "X25519-AES256GCM", "epk": "AAAA", "ct": "AAAA"}]})
    assert bad.status_code == 422 and bad.json()["reason"] == "bad_sealed"
    wrong = file_import(client, "site,login\nx,y\n", key="nope")
    assert wrong.status_code == 422 and wrong.json()["reason"] == "unknown_format"
    with pytest.raises(ApiError):
        read_export(bytearray(b"\xff\xfe"))


def test_the_move_counts_passwords_only_once_the_vault_holds_them(client):
    job = client.post("/v1/move/jobs", headers=OWNER).json()
    kinds = {k["kind"]: k for k in client.get("/v1/move/kinds", headers=OWNER).json()}
    assert kinds["passwords"]["paths"][0]["state"] == "ready"
    adults = {k["kind"]: k for k in client.get("/v1/move/kinds", headers=ADULT).json()}
    assert adults["passwords"]["paths"][0]["state"] == "unavailable"
    action = file_import(client, CHROME, job_id=job["id"]).json()
    pw = lambda: next(k for k in client.get(f"/v1/move/jobs/{job['id']}", headers=OWNER).json()["kinds"]  # noqa: E731
                      if k["kind"] == "passwords")
    waiting = pw()
    assert (waiting["found"], waiting["verified"], waiting["failed"]) == (3, 0, 1)
    assert any(p["note"] == "Waiting for your approval in Needs you" for p in waiting["problems"])
    client.post(f"/v1/actions/{action['id']}/approve", headers=OWNER)
    done = pw()
    assert (done["found"], done["verified"], done["failed"], done["in_verified_backup"]) == (3, 2, 1, 0)
    assert done["cleanup"]["locked"]
    other = file_import(client, APPLE, key="other-job", job_id="mj_notmine")
    assert other.status_code == 404


def test_import_approval_needs_the_owners_passkey_step_up(idc):
    setup_owner(idc)
    key = SoftAuthenticator()
    register_passkey(idc, key)
    headers = csrf(idc)
    public = idc.get("/v1/secrets/public-key", headers=headers).json()
    body = {"sealed": [seal(unb64u(public["key"]), APPLE.encode(), import_context(0), public.get("key_id"))]}
    reply = idc.post(PATH, json=body, headers={**headers, "Idempotency-Key": "stepped"})
    assert reply.status_code == 202, reply.text
    url = f"/v1/actions/{reply.json()['id']}/approve"
    denied = idc.post(url, headers=headers)
    assert denied.status_code == 401 and denied.json()["reason"] == "step_up_required"
    opts = idc.post(url + "-options", headers=headers).json()
    accepted = idc.post(url, json={"webauthn": key.assert_(opts["challenge"], flat=True), **at_box(idc, opts)},
                        headers=headers)
    assert accepted.status_code == 200 and accepted.json()["state"] == "succeeded", accepted.text
