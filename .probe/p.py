import os, secrets, tempfile, pathlib
from datetime import datetime, timedelta, UTC
d = pathlib.Path(tempfile.mkdtemp()); tok = secrets.token_urlsafe(24); (d/"t").write_text(tok)
ENV={"ONEMIND_DATA_DIR": str(d), "ONEMIND_NATS_URL": "", "ONEMIND_IDENTITY_SETUP_TOKEN_FILE": str(d/"t"), "ONEMIND_IDENTITY_RP_ID": "localhost", "ONEMIND_IDENTITY_COOKIE_SECURE": "0"}
from fastapi.testclient import TestClient
from onemind_core.app import create_app
from onemind_core.config import Settings
from onemind_core.netpath import LAN_NETS
with TestClient(create_app(Settings.from_env(ENV)), base_url="http://localhost", client=(str(LAN_NETS[0].network_address + 1), 50000)) as g:
    r = g.post("/v1/auth/setup", json={"username": "p-owner", "password": secrets.token_urlsafe(24)}, headers={"Authorization": "Bearer " + tok}); print("setup", r.status_code, r.text[:100], flush=True)
    g.headers["OneMind-CSRF"] = g.cookies.get("onemind_csrf", "")
    k = g.post("/v1/auth/setup/kit", json={}); print("kit", k.status_code, k.text[:160], flush=True)
    if k.status_code == 200:
        f = g.post("/v1/auth/setup/finish", json={"saved": True, "method": "download", "recovery_code": k.json()["recovery_code"]}); print("finish", f.status_code, f.text[:160], flush=True)
    body = {"type": "print.job.release", "params": {"job": "1", "title": "t"}, "idempotency_key": secrets.token_hex(16), "expires_at": (datetime.now(UTC)+timedelta(minutes=5)).isoformat()}
    a = g.post("/v1/actions", json=body); print("action", a.status_code, a.text[:200], flush=True)
    from runpy import run_path
    import json as _j
    from onemind_core.identity import IdentitySettings
    key = run_path("tests/soft_authenticator.py")["SoftAuthenticator"]()
    o = g.post("/v1/auth/passkeys/register/options", json={}); print("regopts", o.status_code, "box_code_if_proven=", o.json().get("box_code_if_proven"), flush=True)
    reg = {"label": "test key", "credential": key.register(o.json())}
    if o.json().get("box_code_if_proven"):
        reg["box_code"] = _j.loads(pathlib.Path(g.app.state.gateway.settings.section(IdentitySettings).box_code_file).read_text())["code"]
    rr = g.post("/v1/auth/passkeys/register", json=reg); print("register", rr.status_code, rr.text[:200], flush=True)
