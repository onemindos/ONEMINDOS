# SPDX-License-Identifier: Apache-2.0
"""Settings > Remote access and its owner API agree (founder 2026-12-14): every request in
dashboard/src/pages/remoteAccess.agreement.json goes to the real /v1/mesh/reach and gets the status, error and reason the
page was built for; the page's methods and body fields are the API's; the view has every field the page reads. The
dashboard side (RemoteAccessCard.test.tsx) checks the same file against the page."""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path

import pytest

from conftest import ADULT, OWNER
from onemind_core.reach import ReachBody
from test_mesh_reach import router, turn_on  # noqa: F401 (fixtures)
from test_net import hs, kube, nc, net_settings  # noqa: F401 (fixtures)
from test_remote_access import host  # noqa: F401 (fixture)

AGREEMENT = json.loads((Path(__file__).resolve().parents[2] / "dashboard/src/pages/remoteAccess.agreement.json").read_text())
WHO = {"owner": OWNER, "adult": ADULT}


def test_the_pages_methods_and_fields_are_the_apis():
    schema = ReachBody.model_json_schema()
    assert set(AGREEMENT["methods"]) <= set(schema["properties"]["mode"]["enum"])
    assert set(AGREEMENT["body_fields"]) <= set(schema["properties"])


def test_the_view_has_every_field_the_page_reads(nc, router, host):  # noqa: F811
    for setup in ({"mode": "port_forward"}, {"mode": "relay", "relay_pairing": AGREEMENT["pairing"]}):
        turn_on(nc, **setup)
        v = nc.get("/v1/mesh/reach", headers=OWNER).json()
        for field in AGREEMENT["view_fields"]:
            here = v
            for part in field.split("."):
                assert part in here, f"{field} missing in mode {setup['mode']}"
                here = here[part]
        assert v["status"]["state"] in AGREEMENT["states"]
    off = nc.post("/v1/mesh/reach", json={"mode": "off"}, headers=OWNER).json()
    assert off["status"]["state"] in AGREEMENT["states"]


@pytest.mark.parametrize("case", AGREEMENT["refusals"], ids=[c["name"] for c in AGREEMENT["refusals"]])
def test_each_refusal_is_the_one_the_page_says(nc, router, host, monkeypatch, case):  # noqa: F811
    if case.get("approve"):  # the passkey is asked when the request is approved, every time once passkeys are active
        ident = nc.app.state.identity
        monkeypatch.setattr(ident, "passkeys_active", lambda: True)
        monkeypatch.setattr(ident, "cfg", dataclasses.replace(ident.cfg, require_passkey_approval=False))
    r = nc.post("/v1/mesh/reach", json=case["send"], headers=WHO[case["who"]])
    if case.get("approve"):
        assert r.status_code == 202, r.text
        r = nc.post(f"/v1/actions/{r.json()['id']}/approve", headers=WHO[case["who"]])
    assert r.status_code == case["status"], r.text
    assert r.json()["error"] == case["error"]
    assert r.json().get("reason") == case["reason"], r.text
    assert router.calls == [] and host.calls == []  # a refusal opens nothing
