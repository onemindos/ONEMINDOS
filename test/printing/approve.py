# SPDX-License-Identifier: Apache-2.0
"""Exercise the installed gateway as its Unix user, using isolated owner and ledger state."""

import os
import json
import secrets
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from runpy import run_path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

from onemind_core.actions import HOLD_MIN_MS
from onemind_core.app import create_app
from onemind_core.config import Settings
from onemind_core.netpath import LAN_NETS
from onemind_core.identity import IdentitySettings


def approved_release(keys, job, title, no_output):
    """keys: the namespace of core/tests/soft_authenticator.py (FakeRoot, AttestedAuthenticator, BIO_AAGUID)."""
    with TemporaryDirectory() as tmp:
        token = secrets.token_hex(32)
        token_file = Path(tmp, "setup-token")
        token_file.write_text(token + "\n")
        # Printing is a physical action (D-028 tier.P): approving it needs a proven (attested) key, so the
        # owner's test key is an attested one whose test root this box's allow-list trusts.
        root = keys["FakeRoot"]()
        allowlist = Path(tmp, "allowlist.json")
        allowlist.write_text(json.dumps({"version": 1, "entries": [{
            "kind": "fido_aaguid", "aaguid": keys["BIO_AAGUID"], "name": "Test Bio Key", "roots": [root.pem],
            "user_verification": ["fingerprint_internal"]}]}))
        settings = Settings.from_env({
            "ONEMIND_DATA_DIR": tmp, "ONEMIND_NATS_URL": "",
            "ONEMIND_IDENTITY_SETUP_TOKEN_FILE": str(token_file),
            "ONEMIND_IDENTITY_RP_ID": "localhost", "ONEMIND_IDENTITY_COOKIE_SECURE": "0",
            "ONEMIND_IDENTITY_ALLOWLIST_FILE": str(allowlist),
            # The box's own screen code (what onemind-screen shows); proven keys and setup at the box use it.
            "ONEMIND_IDENTITY_BOX_CODE_FILE": str(Path(tmp, "box-code.json")),
        })
        # The default non-IP peer must fail closed, even with a valid setup token.
        with TestClient(create_app(settings), base_url="http://localhost") as unknown:
            reply = unknown.post("/v1/auth/setup",
                                 json={"username": "print-owner", "password": secrets.token_urlsafe(24)},
                                 headers={"Authorization": "Bearer " + token})
            assert reply.status_code == 403, reply.status_code
            assert reply.json()["reason"] == "home_network_required"
        # Model a home-LAN socket peer; the URL's host does not establish trust.
        with TestClient(create_app(settings), base_url="http://localhost",
                        client=(str(LAN_NETS[0].network_address + 1), 50000)) as gateway:
            def post(path, body, expected, headers=None):
                reply = gateway.post(path, json=body, headers=headers)
                assert reply.status_code == expected, f"{path}: {reply.status_code} (expected {expected})"
                return reply.json()

            def box_code():
                path = gateway.app.state.gateway.settings.section(IdentitySettings).box_code_file
                return json.loads(Path(path).read_text())["code"]

            account = {"username": "print-owner", "password": secrets.token_urlsafe(24)}
            if gateway.get("/v1/auth/setup/status").json()["screen"]:
                # D-034: with a box screen, the first owner is claimed at the box with the code it shows.
                options = post("/v1/auth/setup/options", {}, 200)
                post("/v1/auth/setup", {**account, "challenge_id": options["challenge_id"], "box_code": box_code()}, 201)
            else:
                post("/v1/auth/setup", account, 201, {"Authorization": "Bearer " + token})
            gateway.headers["OneMind-CSRF"] = gateway.cookies["onemind_csrf"]
            # D-034: setup only finishes once the owner has saved the recovery kit; until then the box refuses
            # every other action (403 recovery_kit_required). Do what a real owner does.
            kit = post("/v1/auth/setup/kit", {}, 200)
            reply = gateway.post("/v1/auth/setup/finish", json={"saved": True, "method": "download",
                                                                "recovery_code": kit["recovery_code"]})
            assert reply.status_code == 204, f"/v1/auth/setup/finish: {reply.status_code}"
            body = {"type": "print.job.release", "params": {"job": job, "title": title},
                    "idempotency_key": secrets.token_hex(16),
                    "expires_at": (datetime.now(UTC) + timedelta(minutes=5)).isoformat()}
            action = post("/v1/actions", body, 201)
            assert action["state"] == "awaiting_approval" and action["approval"]["physical"] is True
            no_output()
            path = f"/v1/actions/{action['id']}/approve"
            proof = {"plan_sha256": action["plan_sha256"], "hold_ms": HOLD_MIN_MS}
            assert post(path, proof, 401)["reason"] == "step_up_required"
            no_output()
            assert post("/v1/actions", {**body, "idempotency_key": secrets.token_hex(16),
                                       "params": {**body["params"], "title": title[:-1] + "!"}}, 409)["reason"] == "print_job_unavailable"
            key = keys["AttestedAuthenticator"](root)
            options = post("/v1/auth/passkeys/register/options", {}, 200)
            registration = {"label": "test key", "credential": key.register(options)}
            if options.get("box_code_if_proven"):
                # D-034: the household's first proven key is added at the box, confirmed with the code the
                # box's own screen shows (what onemind-screen reads). The owner reads it, like here.
                registration["box_code"] = box_code()
            post("/v1/auth/passkeys/register", registration, 201)
            challenge = post(path + "-options", {}, 200)
            assert challenge["plan_sha256"] == proof["plan_sha256"]
            assertion = key.assert_(challenge["publicKey"]["challenge"])
            result = post(path, {**proof, "webauthn": assertion}, 200)
            assert result["state"] == "succeeded", result.get("result")


if __name__ == "__main__":
    auth, job, title, output = sys.argv[1:]

    def no_file_output():
        time.sleep(0.2)
        assert not os.path.exists(output), "a job reached the printer before owner approval"

    approved_release(run_path(auth), job, title, no_file_output)
    print("QUEUED_OWNER_RELEASE=ok")
