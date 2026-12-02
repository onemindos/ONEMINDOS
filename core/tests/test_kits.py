# SPDX-License-Identifier: Apache-2.0
"""Market 3.0 task 13: kits as catalogue entries (GET /v1/kits), read from real kit files and the real catalogue."""

import json

from conftest import AGENT, OWNER
from onemind_core.appstore.kits import read_kits

APP = "uptime-kuma"


def put_kit(settings, kit_id="starter-kit", apps=None, raw=None):
    d = settings.apps_dir / "_bundles" / kit_id
    d.mkdir(parents=True, exist_ok=True)
    doc = {"id": kit_id, "name": "Starter kit", "description": "d", "profiles": {"small": {}},
           "apps": apps if apps is not None else [{"id": APP, "why": "status page"}, {"id": "no-such-app", "optional": True}]}
    (d / "bundle.json").write_text(raw if raw is not None else json.dumps(doc))


def test_no_kits_is_an_honest_empty_list(client):
    r = client.get("/v1/kits", headers=OWNER)
    assert r.status_code == 200 and isinstance(r.json(), list)


def test_a_kit_lists_each_member_with_its_real_state(client, settings):
    put_kit(settings)
    kit = next(k for k in client.get("/v1/kits", headers=OWNER).json() if k["id"] == "starter-kit")
    by_id = {m["id"]: m for m in kit["apps"]}
    assert by_id[APP]["in_catalog"] is True and by_id[APP]["status"] == "not_installed" and by_id[APP]["risk"] in (
        "green", "amber", "red", "blocked")
    assert by_id["no-such-app"] == {"id": "no-such-app", "optional": True, "why": "", "in_catalog": False,
                                    "status": "not_installed", "tier": None, "risk": None, "installable": False}
    assert kit["profiles"] == ["small"]
    assert client.get("/v1/kits/starter-kit", headers=OWNER).json() == kit


def test_a_missing_required_app_means_the_kit_is_not_ready(client, settings):
    put_kit(settings, apps=[{"id": "no-such-app"}])
    assert client.get("/v1/kits/starter-kit", headers=OWNER).json()["ready"] is False


def test_an_optional_missing_app_does_not_block_a_ready_kit(client, settings):
    put_kit(settings)
    kit = client.get("/v1/kits/starter-kit", headers=OWNER).json()
    assert kit["ready"] == kit["apps"][0]["installable"]


def test_a_broken_kit_file_is_skipped_and_named(settings):
    put_kit(settings, kit_id="bad-kit", raw="{not json")
    put_kit(settings, kit_id="dup-kit", apps=[{"id": APP}, {"id": APP}])
    put_kit(settings, kit_id="other-id", raw=json.dumps({"id": "x", "name": "n", "apps": [{"id": APP}]}))
    kits, bad = read_kits(settings.apps_dir)
    assert "bad-kit" not in kits and sorted(bad) == ["bad-kit", "dup-kit", "other-id"]


def test_unknown_kit_is_404_and_a_kit_installs_nothing(client, settings):
    put_kit(settings)
    assert client.get("/v1/kits/nope", headers=OWNER).status_code == 404
    assert client.get("/v1/kits/..%2Fx", headers=OWNER).status_code == 404
    assert client.get("/v1/kits", headers=OWNER).status_code == 200
    assert client.get(f"/v1/apps/{APP}", headers=OWNER).json()["status"] == "not_installed"


def test_needs_a_token(client):
    assert client.get("/v1/kits").status_code == 401
    assert client.get("/v1/kits", headers=AGENT).status_code in (200, 403)
