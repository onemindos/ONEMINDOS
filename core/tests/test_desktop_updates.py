# SPDX-License-Identifier: Apache-2.0
"""Desktop app updates served from the box (routers/desktop_updates.py): only what sits in the box's update folder,
every manifest field checked, downloads by safe file name only, and 204 (nothing) until a signed release is there."""

from __future__ import annotations

import json
from pathlib import Path

from conftest import OWNER
from onemind_core.routers.desktop_updates import offer, update_dir

MANIFEST = {"version": "0.2.0", "notes": "Fixes", "pub_date": "2026-12-01T10:00:00Z",
            "platforms": {"darwin-aarch64": {"signature": "SIG-MAC",
                                             "url": "https://github.com/x/releases/download/desktop-stable/OneMind_0.2.0_aarch64.app.tar.gz"}}}


def put(root: Path, manifest: dict, files=("OneMind_0.2.0_aarch64.app.tar.gz",), channel="stable"):
    d = root / channel
    d.mkdir(parents=True, exist_ok=True)
    (d / "latest.json").write_text(json.dumps(manifest))
    for f in files:
        (d / f).write_bytes(b"signed-bytes")


def test_nothing_on_the_box_is_an_honest_204(client):
    r = client.get("/v1/desktop/update/stable/darwin-aarch64", headers=OWNER)
    assert r.status_code == 204 and r.content == b""
    assert client.get("/v1/desktop/update/stable/darwin-aarch64").status_code == 401
    assert client.get("/v1/desktop/update/beta/darwin-aarch64", headers=OWNER).status_code == 422
    assert client.get("/v1/desktop/update/stable/plan9-mips", headers=OWNER).status_code == 422


def test_the_offer_points_back_at_the_box_and_the_file_comes_from_its_folder(client, settings):
    root = update_dir(client.app.state.gateway)
    put(root, MANIFEST)
    r = client.get("/v1/desktop/update/stable/darwin-aarch64", headers=OWNER)
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    o = r.json()
    assert o["version"] == "0.2.0" and o["signature"] == "SIG-MAC" and o["notes"] == "Fixes"
    assert o["url"].endswith("/v1/desktop/update/files/stable/OneMind_0.2.0_aarch64.app.tar.gz")
    assert "github.com" not in o["url"]  # the box hands out its own copy, never an outside download
    f = client.get("/v1/desktop/update/files/stable/OneMind_0.2.0_aarch64.app.tar.gz", headers=OWNER)
    assert f.status_code == 200 and f.content == b"signed-bytes"
    assert client.get("/v1/desktop/update/stable/windows-x86_64", headers=OWNER).status_code == 204
    for bad in ("latest.json", "..%2Fsecret", ".hidden", "missing.exe"):
        assert client.get(f"/v1/desktop/update/files/stable/{bad}", headers=OWNER).status_code == 404, bad


def test_a_manifest_that_is_not_exactly_right_counts_as_none(tmp_path):
    def with_(**kw):
        m = json.loads(json.dumps(MANIFEST))
        entry = m["platforms"]["darwin-aarch64"]
        for k, v in kw.items():
            (entry if k in ("signature", "url") else m)[k] = v
        return m

    put(tmp_path, MANIFEST)
    assert offer(tmp_path, "stable", "darwin-aarch64", "https://box")["url"] == \
        "https://box/v1/desktop/update/files/stable/OneMind_0.2.0_aarch64.app.tar.gz"
    for bad in (with_(version="latest"), with_(signature=" "), with_(url="https://x/../../etc/passwd"),
                with_(url="https://x/not-in-the-folder.tar.gz"), with_(platforms=[])):
        put(tmp_path, bad)
        assert offer(tmp_path, "stable", "darwin-aarch64", "https://box") is None, bad
    (tmp_path / "stable" / "latest.json").write_text("{not json")
    assert offer(tmp_path, "stable", "darwin-aarch64", "https://box") is None
    (tmp_path / "stable" / "latest.json").write_text(" " * (64 * 1024 + 1))
    assert offer(tmp_path, "stable", "darwin-aarch64", "https://box") is None
