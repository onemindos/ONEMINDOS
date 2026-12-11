import json, pathlib, secrets, tempfile
from runpy import run_path
from fastapi.testclient import TestClient
from onemind_core.app import create_app
from onemind_core.config import Settings
from onemind_core.netpath import LAN_NETS
from onemind_core.identity import IdentitySettings
keys = run_path("tests/soft_authenticator.py")
d = pathlib.Path(tempfile.mkdtemp()); tok = secrets.token_hex(32); (d/"t").write_text(tok + "\n")
root = keys["FakeRoot"](); allow = d/"allow.json"
allow.write_text(json.dumps({"version": 1, "entries": [{"kind": "fido_aaguid", "aaguid": keys["BIO_AAGUID"], "name": "Test Bio Key", "roots": [root.pem], "user_verification": ["fingerprint_internal"]}]}))
env = {"ONEMIND_DATA_DIR": str(d), "ONEMIND_NATS_URL": "", "ONEMIND_IDENTITY_SETUP_TOKEN_FILE": str(d/"t"), "ONEMIND_IDENTITY_RP_ID": "localhost", "ONEMIND_IDENTITY_COOKIE_SECURE": "0", "ONEMIND_IDENTITY_ALLOWLIST_FILE": str(allow), "ONEMIND_IDENTITY_BOX_CODE_FILE": str(d/"box-code.json")}
with TestClient(create_app(Settings.from_env(env)), base_url="http://localhost", client=(str(LAN_NETS[0].network_address + 1), 50000)) as g:
    acct = {"username": "p-owner", "password": secrets.token_urlsafe(24)}
    if g.get("/v1/auth/setup/status").json()["screen"]:
        so = g.post("/v1/auth/setup/options"); print("setup-options", so.status_code)
        code = json.loads(pathlib.Path(g.app.state.gateway.settings.section(IdentitySettings).box_code_file).read_text())["code"]
        su = g.post("/v1/auth/setup", json={**acct, "challenge_id": so.json()["challenge_id"], "box_code": code})
    else:
        su = g.post("/v1/auth/setup", json=acct, headers={"Authorization": "Bearer " + tok})
    print("setup", su.status_code, su.text[:200])
    g.headers["OneMind-CSRF"] = g.cookies["onemind_csrf"]
    k = g.post("/v1/auth/setup/kit", json={}); print("kit", k.status_code)
    print("finish", g.post("/v1/auth/setup/finish", json={"saved": True, "method": "download", "recovery_code": k.json()["recovery_code"]}).status_code)
    key = keys["AttestedAuthenticator"](root)
    o = g.post("/v1/auth/passkeys/register/options", json={}).json(); print("box_code_if_proven", o.get("box_code_if_proven"))
    reg = {"label": "test key", "credential": key.register(o)}
    if o.get("box_code_if_proven"):
        reg["box_code"] = json.loads(pathlib.Path(g.app.state.gateway.settings.section(IdentitySettings).box_code_file).read_text())["code"]
    r = g.post("/v1/auth/passkeys/register", json=reg); print("register", r.status_code, r.text[:400]); print("opts", {k: v for k, v in o.items() if k != "publicKey"})
