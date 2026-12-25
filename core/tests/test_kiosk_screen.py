# SPDX-License-Identifier: Apache-2.0
"""The box code on the kiosk (founder "Not built" list: "showing the box code while kiosk is on").

With the kiosk on, the text screen that shows the 6-digit box code is not running. GET /v1/instance/kiosk/screen
gives setup and password recovery codes only to the box's own screen account over loopback. It shows the phone
pairing QR only while an owner has opened pairing on the box's screen.
"""

import json
import os
import time
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from onemind_core import screenpeer
from onemind_core.app import create_app
from onemind_core.netconf import FabricSettings
from test_identity import LOCAL_PEER, box_code, id_settings
from test_identity_signin import SETUP, confirm_setup_kit, csrf

SCREEN_UID = 965
KIOSK_PEER = ("127.0.0.1", 41000)
GATEWAY = "http://127.0.0.1:8080"
PAIR = "onemind-join:v2?code=ABCD-EFGH-JKLM&ca=00&hub=https%3A%2F%2Fbox.local"


@pytest.fixture
def screen(settings, clock, executor, tmp_path, monkeypatch):
    """A gateway whose loopback caller is the kiosk account, unless a test says otherwise."""
    pair = tmp_path / "display.json"
    fab = replace(settings.section(FabricSettings), screen_pairing_file=pair)
    s = id_settings(settings)
    s = replace(s, sections={**s.sections, "fabric": fab})
    uid = {"value": SCREEN_UID}
    monkeypatch.setattr(screenpeer, "screen_uid", lambda: SCREEN_UID)
    monkeypatch.setattr(screenpeer, "peer_uid", lambda client, server: uid["value"])
    app = create_app(s, clock=clock, executor=executor)
    # These reader tests write the display file directly. The live writer would
    # clear that fixture on its next tick because no owner armed its timer.
    monkeypatch.setattr(app.state.phone_display, "tick", lambda: None)
    with TestClient(app, client=KIOSK_PEER, base_url=GATEWAY) as c:
        yield c, uid, pair


def test_the_box_screen_sees_setup_but_not_approval_codes(screen):
    c, _, _ = screen
    r = c.get("/v1/instance/kiosk/screen")
    assert r.status_code == 200 and r.json() == {"box_code": None, "phone_pair": None}
    assert r.headers["cache-control"] == "no-store"
    challenge = c.post("/v1/auth/setup/options").json()["challenge_id"]
    shown = c.get("/v1/instance/kiosk/screen").json()["box_code"]
    assert shown["code"] == box_code(c) and len(shown["code"]) == 6 and shown["what"] == "set up OneMind"
    created = c.post("/v1/auth/setup", json={**SETUP, "challenge_id": challenge, "box_code": shown["code"]})
    assert created.status_code == 201, created.text
    confirm_setup_kit(c, csrf(c))
    # Approval and other post-setup challenges are separate from password recovery.
    c.app.state.identity.presence.issue("approve something", c.app.state.identity.now().replace(year=2100))
    assert c.get("/v1/instance/kiosk/screen").json()["box_code"] is None


def test_password_recovery_code_reaches_only_the_box_screen_and_clears_after_use(screen, clock):
    c, uid, _ = screen
    path = "/v1/instance/kiosk/screen"
    challenge = c.post("/v1/auth/setup/options").json()["challenge_id"]
    created = c.post("/v1/auth/setup", json={**SETUP, "challenge_id": challenge, "box_code": box_code(c)})
    assert created.status_code == 201
    kit = confirm_setup_kit(c, csrf(c))
    c.cookies.clear()

    def request_recovery():
        options = c.post("/v1/auth/recovery/options", json={"username": SETUP["username"]})
        assert options.status_code == 200
        assert options.json().keys() == {"challenge_id", "expires_at"}
        return options.json()

    request_recovery()
    display = c.get(path)
    assert display.headers["cache-control"] == "no-store"
    shown = display.json()["box_code"]
    assert shown is not None
    assert shown["code"] == box_code(c) and shown["what"] == "reset a OneMind password"
    uid["value"] = 0
    assert c.get(path).status_code == 404
    uid["value"] = SCREEN_UID
    assert c.get(path, headers={"Forwarded": "for=203.0.113.9"}).status_code == 404
    lan = TestClient(c.app, client=LOCAL_PEER, base_url=GATEWAY)
    assert lan.get(path).status_code == 404

    clock.advance(121)
    assert c.get(path).json()["box_code"] is None
    options = request_recovery()
    new_code = c.get(path).json()["box_code"]["code"]
    reset = c.post("/v1/auth/recovery/reset", json={
        "challenge_id": options["challenge_id"], "box_code": new_code,
        "recovery_code": kit["recovery_code"], "new_password": "a replacement fixture password",
    })
    assert reset.status_code == 200
    assert c.get(path).json()["box_code"] is None


def test_an_expired_code_is_not_shown(screen, clock):
    c, _, _ = screen
    c.post("/v1/auth/setup/options")
    assert c.get("/v1/instance/kiosk/screen").json()["box_code"] is not None
    clock.advance(121)
    assert c.get("/v1/instance/kiosk/screen").json()["box_code"] is None


@pytest.mark.parametrize("who", ["another account", "no row"])
def test_any_other_local_account_gets_404(screen, who):
    c, uid, _ = screen
    c.post("/v1/auth/setup/options")
    uid["value"] = 0 if who == "another account" else None
    r = c.get("/v1/instance/kiosk/screen")
    assert r.status_code == 404 and "code" not in r.text.replace('"error"', "")


def test_proxied_or_lan_requests_get_404(screen, settings, clock, executor):
    c, _, _ = screen
    c.post("/v1/auth/setup/options")
    for h in ("X-Forwarded-For", "Forwarded", "X-Forwarded-Host", "X-Real-IP"):
        assert c.get("/v1/instance/kiosk/screen", headers={h: "203.0.113.9"}).status_code == 404
    with TestClient(c.app, client=LOCAL_PEER, base_url=GATEWAY) as lan:
        assert lan.get("/v1/instance/kiosk/screen").status_code == 404
    with TestClient(c.app, client=KIOSK_PEER, base_url="https://box.local") as named:
        assert named.get("/v1/instance/kiosk/screen").status_code == 404   # server end not loopback


def test_no_screen_account_on_this_install_means_404(screen, monkeypatch):
    c, _, _ = screen
    monkeypatch.setattr(screenpeer, "screen_uid", lambda: None)
    assert c.get("/v1/instance/kiosk/screen").status_code == 404


def test_the_pairing_qr_shows_only_while_the_owner_has_it_open(screen):
    c, _, pair = screen
    assert c.get("/v1/instance/kiosk/screen").json()["phone_pair"] is None
    pair.write_text(json.dumps({"payload": PAIR, "expires_at": time.time() + 300}))
    assert c.get("/v1/instance/kiosk/screen").json()["phone_pair"]["payload"] == PAIR
    pair.write_text(json.dumps({"payload": PAIR, "expires_at": time.time() - 1}))
    assert c.get("/v1/instance/kiosk/screen").json()["phone_pair"] is None
    pair.write_text(json.dumps({"payload": "https://elsewhere.example/", "expires_at": time.time() + 300}))
    assert c.get("/v1/instance/kiosk/screen").json()["phone_pair"] is None
    pair.unlink()
    assert c.get("/v1/instance/kiosk/screen").json()["phone_pair"] is None


# ---- the person at the box's own screen is on the home network (D-046 password sign-in there) -------------------
def test_the_box_screen_is_home_so_setup_and_password_sign_in_work_there(screen):
    c, _, _ = screen
    challenge = c.post("/v1/auth/setup/options")
    assert challenge.status_code == 200, challenge.text
    created = c.post("/v1/auth/setup", json={**SETUP, "challenge_id": challenge.json()["challenge_id"],
                                             "box_code": box_code(c)})
    assert created.status_code == 201, created.text
    confirm_setup_kit(c, csrf(c))
    c.post("/v1/auth/logout", headers=csrf(c))
    c.cookies.clear()
    signed = c.post("/v1/auth/login", json={"username": SETUP["username"], "password": SETUP["password"]})
    assert signed.status_code == 200, signed.text
    assert c.get("/v1/me").status_code == 200


def test_other_loopback_callers_stay_outside_the_home_network(screen):
    c, uid, _ = screen
    uid["value"] = 0                     # e.g. a proxy or a script running as another account
    r = c.post("/v1/auth/setup/options")
    assert r.status_code == 403 and r.json()["reason"] == "home_network_required"
    uid["value"] = SCREEN_UID
    r = c.post("/v1/auth/setup/options", headers={"X-Forwarded-For": "203.0.113.9"})
    assert r.status_code == 403 and r.json()["reason"] == "home_network_required"


# ---- the socket table lookup ---------------------------------------------------------------------------------
HEADER = "  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode\n"


def row(n, local, rem, uid, st="01"):
    return f"   {n}: {local} {rem} {st} 00000000:00000000 00:00000000 00000000 {uid:5d}        0 {1000 + n} 1\n"


def test_peer_uid_reads_the_callers_own_row(tmp_path):
    e = screenpeer.encode
    (tmp_path / "tcp").write_text(HEADER
        + row(0, e("127.0.0.1", 8080), e("0.0.0.0", 0), 961, st="0A")                       # the listener
        + row(1, e("127.0.0.1", 8080), e("127.0.0.1", 41000), 961)                          # the gateway's end
        + row(2, e("127.0.0.1", 41000), e("127.0.0.1", 8080), SCREEN_UID)                   # the kiosk's end
        + row(3, e("127.0.0.1", 41001), e("127.0.0.1", 8080), 1000, st="06"))               # closed: ignored
    (tmp_path / "tcp6").write_text(HEADER + row(0, e("::1", 41500), e("::1", 8080), 4242))
    assert screenpeer.peer_uid(("127.0.0.1", 41000), ("127.0.0.1", 8080), tmp_path) == SCREEN_UID
    assert screenpeer.peer_uid(("::ffff:127.0.0.1", 41000), ("::ffff:127.0.0.1", 8080), tmp_path) == SCREEN_UID
    assert screenpeer.peer_uid(("::1", 41500), ("::1", 8080), tmp_path) == 4242
    assert screenpeer.peer_uid(("127.0.0.1", 41001), ("127.0.0.1", 8080), tmp_path) is None
    assert screenpeer.peer_uid(("127.0.0.1", 9), ("127.0.0.1", 8080), tmp_path) is None
    assert screenpeer.peer_uid(("not an address", 1), ("127.0.0.1", 8080), tmp_path) is None
    assert screenpeer.peer_uid(("127.0.0.1", 41000), ("127.0.0.1", 8080), tmp_path / "missing") is None


@pytest.mark.skipif(not os.path.exists("/proc/net/tcp"), reason="Linux socket table")
def test_peer_uid_finds_this_process_on_a_real_loopback_socket():
    import socket

    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    cli = socket.create_connection(srv.getsockname())
    acc, _ = srv.accept()
    try:
        assert screenpeer.peer_uid(cli.getsockname(), srv.getsockname()) == os.getuid()
    finally:
        for s in (acc, cli, srv):
            s.close()


def test_the_kiosk_origin_is_a_valid_passkey_relying_party(screen):
    # Passkeys on the Dell's screen: the kiosk opens http://localhost:8080 (onemind_kiosk.KIOSK_URL). Without a fixed
    # rp_id the gateway's relying party is the request's host name, and localhost is allowed over plain HTTP.
    from types import SimpleNamespace

    c, _, _ = screen
    svc = c.app.state.identity
    svc.cfg = replace(svc.cfg, rp_id=None, origins=())
    kiosk = SimpleNamespace(headers={"host": "localhost:8080"}, url=SimpleNamespace(hostname="localhost"))
    rp_id, origins = svc.rp(kiosk)
    assert rp_id == "localhost" and "http://localhost:8080" in origins
    # The old kiosk address was an IP literal, which WebAuthn refuses as a relying party ID.
    old, _ = svc.rp(SimpleNamespace(headers={"host": "127.0.0.1:8080"}, url=SimpleNamespace(hostname="127.0.0.1")))
    assert old == "127.0.0.1"
