# SPDX-License-Identifier: Apache-2.0
import json
from concurrent.futures import ThreadPoolExecutor

from conftest import GUEST, OWNER, make_client
from onemind_core.fabric import parse_join_qr
from onemind_core.netconf import FabricSettings, NetSettings

CLAIM = "/v1/fabric/phone-pairings/claim"
DISPLAY = "/v1/fabric/phone-pairings/display"


def test_only_one_phone_claim_wins_and_no_credentials_are_returned(client):
    out = client.post("/v1/fabric/join-tickets", json={"role": "phone"}, headers=OWNER)
    assert out.status_code == 201, out.text
    data = {"join_code": out.json()["one_time"]["join_code"]}
    with ThreadPoolExecutor(2) as callers:
        statuses = list(callers.map(lambda _: client.post(CLAIM, json=data), range(2)))
    assert sorted(r.status_code for r in statuses) == [204, 409]
    winner = next(r for r in statuses if r.status_code == 204)
    assert winner.content == b""
    assert "set-cookie" not in winner.headers
    rows = client.get("/v1/fabric/join-tickets", headers=OWNER).json()
    assert rows[0]["used_at"] is not None and rows[0]["used_by_node_id"] is None
    assert data["join_code"] not in client.app.state.gateway.settings.audit_path.read_text()


def test_wrong_role_and_expired_phone_codes_are_refused(client, clock):
    worker = client.post("/v1/fabric/join-tickets", json={"role": "worker"}, headers=OWNER).json()
    assert client.post(CLAIM, json={"join_code": worker["one_time"]["join_code"]}).status_code == 401
    phone = client.post("/v1/fabric/join-tickets", json={"role": "phone", "expires_in_s": 60}, headers=OWNER).json()
    clock.advance(61)
    assert client.post(CLAIM, json={"join_code": phone["one_time"]["join_code"]}).status_code == 401


def test_only_local_owner_can_arm_display_and_code_rotates(settings, clock, tmp_path):
    path = tmp_path / "phone.json"
    sections = {**settings.sections, "fabric": FabricSettings(screen_pairing_file=path),
                "net": NetSettings(box_name="box1")}
    url = "http://127.0.0.1:8080" + DISPLAY
    with make_client(settings, clock, sections=sections) as remote:
        assert remote.post(url, headers={**OWNER, "X-Forwarded-For": "127.0.0.1"}).status_code == 403
        assert not path.exists()
    with make_client(settings, clock, peer=("127.0.0.1", 50000), sections=sections) as local:
        assert local.post(url, headers=GUEST).status_code == 403
        assert local.post(url, headers={**OWNER, "X-Forwarded-Host": "onemind.local"}).status_code == 403
        out = local.post(url, headers=OWNER)
        assert out.status_code == 200, out.text
        assert set(out.json()) == {"display_until"}
        first = json.loads(path.read_text())
        assert path.stat().st_mode & 0o777 == 0o600
        parsed = parse_join_qr(first["payload"])
        # #1719: the box's own name, never the onemind.local every box shares (which answers from another box).
        assert parsed.kind == "phone" and parsed.hub == "https://box1.local" and parsed.mdns == "box1.local"
        screen = local.app.state.phone_display
        clock.advance(299)
        screen.tick()
        assert json.loads(path.read_text()) == first
        clock.advance(1)
        screen.tick()
        second = json.loads(path.read_text())
        assert second["payload"] != first["payload"]
        assert second["expires_at"] - first["expires_at"] == 300
        clock.advance(300)
        screen.tick()
        assert not path.exists()
