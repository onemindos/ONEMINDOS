# SPDX-License-Identifier: Apache-2.0
"""Map pack requests use the ledger and verified catalog; reads serve the index and tile bytes."""
import base64
import errno
import hashlib
import io
import json
import os
from collections import namedtuple
from contextlib import contextmanager
from pathlib import Path

import anyio
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from conftest import AGENT, OWNER, action_body, make_client
from onemind_core.geo import map_packs
from onemind_core.geo.map_packs import MapSettings

ARCHIVE = (Path(__file__).parent / "fixtures" / "roads.pmtiles").read_bytes()
SHA256 = hashlib.sha256(ARCHIVE).hexdigest()
REGION_ID = "test-region"
ARCHIVE_URL = f"/v1/map/packs/{REGION_ID}/archive"
Disk = namedtuple("Disk", "total used free")


def _sign_region(catalog, key, archive):
    body = json.dumps({"schema": "onemind.map.regions/v1", "regions": [{
        "id": REGION_ID, "region": "Test Region", "url": "https://example.test/region.pmtiles",
        "sha256": hashlib.sha256(archive).hexdigest(), "bytes": len(archive),
    }]}).encode()
    catalog.write_bytes(body)
    catalog.with_suffix(".json.sig").write_bytes(base64.b64encode(key.sign(body)))


def signed_catalog(tmp_path, key=None):
    key = key or Ed25519PrivateKey.generate()
    public = tmp_path / "regions.pub"
    public.write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM,
                                                     serialization.PublicFormat.SubjectPublicKeyInfo))
    catalog = tmp_path / "regions.json"
    _sign_region(catalog, key, ARCHIVE)
    return catalog, public


@pytest.fixture
def box(settings, clock, tmp_path, monkeypatch):
    root = tmp_path / "packs"
    root.mkdir()
    catalog, public = signed_catalog(tmp_path)
    monkeypatch.setattr(map_packs.MapPacks, "_usage", staticmethod(lambda _: Disk(1000, 0, 1000)))
    sections = {**settings.sections, "map": MapSettings(root, catalog, public)}
    with make_client(settings, clock, sections=sections) as client:
        client.app.state.actions.spawn = lambda fn: fn()
        yield client, root, catalog


def request_pack(client, clock, kind, params, *, headers=AGENT):
    body = action_body(clock, type_=f"map.pack.{kind}", key=f"{kind}-{next(iter(params.values()))}")
    body["params"] = params
    return client.post("/v1/actions", json=body, headers=headers)


def test_agent_requests_but_owner_approves_verified_add_and_remove(box, clock, monkeypatch):
    client, root, _ = box
    downloads = []

    def download(region):
        downloads.append(region.id)
        return io.BytesIO(ARCHIVE)

    monkeypatch.setattr(map_packs, "_open_download", download)
    response = request_pack(client, clock, "add", {"region_id": REGION_ID})
    assert response.status_code == 201, response.text
    action = f"/v1/actions/{response.json()['id']}/approve"
    assert client.post(action, headers=AGENT).status_code == 403
    assert downloads == [] and list(root.iterdir()) == []
    done = client.post(action, headers=OWNER)
    assert done.json()["state"] == "succeeded", done.text
    assert (root / REGION_ID / "archive.pmtiles").read_bytes() == ARCHIVE
    assert (root / REGION_ID).stat().st_mode & 0o777 == 0o755
    assert all(entry.stat().st_mode & 0o777 == 0o644 for entry in (root / REGION_ID).iterdir())
    rows = client.get("/v1/map/packs", headers=OWNER).json()["packs"]
    assert [(r["id"], r["bytes"]) for r in rows] == [(REGION_ID, len(ARCHIVE))]
    response = request_pack(client, clock, "remove", {"pack_id": REGION_ID})
    assert response.status_code == 201, response.text
    done = client.post(f"/v1/actions/{response.json()['id']}/approve", headers=OWNER)
    assert done.json()["state"] == "succeeded", done.text
    assert list(root.iterdir()) == []
    assert client.get("/v1/map/packs", headers=OWNER).json()["packs"] == []
    assert request_pack(client, clock, "remove", {"pack_id": "missing"}).status_code == 404


def test_checksum_mismatch_leaves_no_pack_or_staging_file(box, clock, monkeypatch):
    client, root, _ = box
    monkeypatch.setattr(map_packs, "_open_download", lambda _: io.BytesIO(b"x" * len(ARCHIVE)))
    offered = request_pack(client, clock, "add", {"region_id": REGION_ID})
    assert offered.status_code == 201, offered.text
    result = client.post(f"/v1/actions/{offered.json()['id']}/approve", headers=OWNER)
    assert result.json()["state"] == "failed", result.text
    assert list(root.iterdir()) == []


def test_preview_provides_signed_size_without_downloading(box, clock, monkeypatch):
    client, _, _ = box
    monkeypatch.setattr(map_packs, "_open_download", lambda _: pytest.fail("a preview cannot download"))
    before = client.get("/v1/map/packs", headers=OWNER)
    assert before.json() == {"packs": [], "free_bytes": 1000}
    preview = client.get("/v1/map/packs", params={"region": REGION_ID}, headers=OWNER)
    assert preview.status_code == 200, preview.text
    assert preview.json() == {**before.json(), "available_region": {
        "id": REGION_ID, "region": "Test Region", "bytes": len(ARCHIVE), "sha256": SHA256,
    }}
    assert client.get("/v1/map/packs?region=unknown", headers=OWNER).status_code == 404
    assert client.get("/v1/map/packs?region=..", headers=OWNER).status_code == 422
    stale = request_pack(client, clock, "add", {"region_id": REGION_ID, "expected_bytes": len(ARCHIVE) + 1})
    assert stale.status_code == 409 and stale.json()["reason"] == "map_region_changed"


def test_download_progress_tracks_verified_bytes(box, clock, monkeypatch):
    client, root, _ = box
    assert client.get("/v1/map/packs", params={"region": REGION_ID}, headers=AGENT).status_code == 200
    params = {"region_id": REGION_ID, "expected_bytes": len(ARCHIVE), "expected_sha256": SHA256}
    offered = request_pack(client, clock, "add", params)
    assert offered.status_code == 201, offered.text
    action = offered.json()["id"]
    pending = client.get(f"/v1/actions/{action}", headers=OWNER).json()
    assert pending["plan"]["download"]["bytes"] == len(ARCHIVE)
    assert pending["plan"]["download"]["sha256"] == SHA256
    assert pending["plan_sha256"].startswith("sha256:")
    assert pending["progress"] is None
    progress = []

    class Download(io.BytesIO):
        def read(self, size):
            progress.append(client.app.state.repo.get(action).progress["pct"])
            return super().read(min(size, len(ARCHIVE) // 2))

    monkeypatch.setattr(map_packs, "_open_download", lambda _: Download(ARCHIVE))
    approved = client.post(f"/v1/actions/{action}/approve", headers=OWNER,
                           json={"plan_sha256": pending["plan_sha256"]})
    assert approved.json()["state"] == "succeeded", approved.text
    assert progress[:2] == [0, (len(ARCHIVE) // 2) * 100 // len(ARCHIVE)]
    assert progress[-1] == 99 and progress == sorted(set(progress))
    assert approved.json()["progress"] == {"step": "Map pack installed", "pct": 100}
    assert (root / REGION_ID / "archive.pmtiles").read_bytes() == ARCHIVE


@pytest.mark.parametrize("change_at", ["approval", "dispatch"])
def test_changed_signed_catalogue_cannot_replace_an_approved_download(box, clock, monkeypatch, change_at):
    client, root, catalog = box
    key = Ed25519PrivateKey.generate()
    signed_catalog(catalog.parent, key)
    monkeypatch.setattr(map_packs, "_open_download", lambda _: pytest.fail("a stale plan cannot download"))
    offered = request_pack(client, clock, "add", {"region_id": REGION_ID})
    action = offered.json()["id"]
    queue = []
    client.app.state.actions.spawn = queue.append
    if change_at == "approval":
        _sign_region(catalog, key, ARCHIVE + b"2")
    decision = client.post(f"/v1/actions/{action}/approve", headers=OWNER)
    if change_at == "approval":
        assert decision.status_code == 409 and decision.json()["error"] == "stale_precondition"
        replay = request_pack(client, clock, "add", {"region_id": REGION_ID})
        assert replay.status_code == 200 and replay.json()["id"] == action
        assert replay.json()["state"] == "awaiting_approval" and not queue
    else:
        assert decision.json()["state"] == "dispatched"
        _sign_region(catalog, key, ARCHIVE + b"2")
        queue.pop()()
        result = client.get(f"/v1/actions/{action}", headers=OWNER).json()
        assert result["state"] == "failed" and "plan changed" in result["result"]["message"]
    assert list(root.iterdir()) == []


def test_full_disk_and_unsigned_catalog_never_download(box, clock, monkeypatch):
    client, root, catalog = box

    def unexpected(_):
        raise AssertionError("refused requests cannot open a download")

    monkeypatch.setattr(map_packs, "_open_download", unexpected)
    monkeypatch.setattr(map_packs.MapPacks, "_usage", staticmethod(lambda _: Disk(1000, 900, 100)))
    response = request_pack(client, clock, "add", {"region_id": REGION_ID})
    assert response.status_code == 409 and response.json()["reason"] == "map_disk_reserve", response.text
    assert request_pack(client, clock, "add", {"region_id": REGION_ID, "url": "https://example.test"}).status_code == 422
    catalog.write_bytes(catalog.read_bytes() + b" ")
    response = request_pack(client, clock, "add", {"region_id": REGION_ID})
    assert response.status_code == 503 and response.json()["reason"] == "map_catalog_unavailable", response.text
    assert list(root.iterdir()) == []


def _installed_pack(root, pack_id=REGION_ID, archive=ARCHIVE):
    folder = root / pack_id
    folder.mkdir()
    (folder / "archive.pmtiles").write_bytes(archive)
    (folder / "pack.json").write_text(json.dumps({
        "id": pack_id, "region": "Test Region", "bytes": len(archive),
        "sha256": hashlib.sha256(archive).hexdigest(), "installed_at": "2026-11-01T00:00:00Z",
    }))
    return folder


def test_archive_authorizes_and_serves_byte_ranges(box):
    client, root, _ = box
    _installed_pack(root)
    assert client.get(ARCHIVE_URL).status_code == 401
    whole = client.get(ARCHIVE_URL, headers=OWNER)
    assert whole.status_code == 200 and whole.content == ARCHIVE
    assert whole.headers["content-length"] == str(len(ARCHIVE))
    assert whole.headers["content-type"] == "application/octet-stream"
    assert whole.headers["accept-ranges"] == "bytes"

    for value, first, last in [
        ("bytes=0-16383", 0, len(ARCHIVE) - 1),
        ("bytes=0-7", 0, 7),
        ("bytes=8-", 8, len(ARCHIVE) - 1),
        ("bytes=-8", len(ARCHIVE) - 8, len(ARCHIVE) - 1),
    ]:
        part = client.get(ARCHIVE_URL, headers={**AGENT, "Range": value})
        assert part.status_code == 206, part.text
        assert part.headers["etag"] == whole.headers["etag"]
        assert part.headers["content-range"] == f"bytes {first}-{last}/{len(ARCHIVE)}"
        assert part.content == ARCHIVE[first:last + 1]

    invalid = client.get(ARCHIVE_URL, headers={**OWNER, "Range": "bytes=65535-"})
    assert invalid.status_code == 416
    assert invalid.headers["content-range"] == f"bytes */{len(ARCHIVE)}"


def test_pack_replacement_changes_etag_but_open_archive_keeps_original_bytes(box):
    client, root, _ = box
    folder = _installed_pack(root)
    first = client.get(ARCHIVE_URL, headers=OWNER)
    with client.app.state.map_packs.open_archive(REGION_ID) as (fd, _, _):
        folder.rename(root / ".old")
        replacement = ARCHIVE + b"\x00"
        _installed_pack(root, archive=replacement)
        assert os.pread(fd, len(ARCHIVE), 0) == ARCHIVE
        second = client.get(ARCHIVE_URL, headers={**OWNER, "Range": "bytes=0-7", "If-Range": first.headers["etag"]})
    assert second.status_code == 200 and second.content == replacement
    assert second.headers["etag"] != first.headers["etag"]


def test_archive_descriptor_closes_on_stream_disconnect(box, monkeypatch):
    client, root, _ = box
    _installed_pack(root, archive=ARCHIVE + bytes(1024 * 1024))
    service = client.app.state.map_packs
    opened = service.open_archive
    descriptors = []

    @contextmanager
    def track(pack_id):
        with opened(pack_id) as archive:
            descriptors.append(archive[0])
            yield archive

    monkeypatch.setattr(service, "open_archive", track)

    async def disconnect():
        async def receive():
            await anyio.sleep_forever()

        async def send(message):
            if message["type"] == "http.response.body" and message.get("body"):
                assert os.fstat(descriptors[0]).st_size > len(ARCHIVE)
                raise BrokenPipeError("client disconnected")

        scope = {
            "type": "http", "asgi": {"version": "3.0", "spec_version": "2.4"}, "http_version": "1.1",
            "method": "GET", "scheme": "http", "path": ARCHIVE_URL,
            "raw_path": ARCHIVE_URL.encode(), "query_string": b"", "root_path": "",
            "headers": [(key.lower().encode(), value.encode()) for key, value in OWNER.items()],
            "client": ("testclient", 50000), "server": ("testserver", 80), "state": {},
        }
        with anyio.fail_after(3), pytest.raises(BrokenPipeError):
            await client.app(scope, receive, send)

    client.portal.call(disconnect)
    with pytest.raises(OSError) as closed:
        os.fstat(descriptors[0])
    assert closed.value.errno == errno.EBADF


def test_missing_pack_and_symlinks_cannot_be_served(box, tmp_path):
    client, root, _ = box
    assert client.get(ARCHIVE_URL, headers=OWNER).status_code == 404
    outside = _installed_pack(tmp_path)
    link = root / REGION_ID
    link.symlink_to(outside, target_is_directory=True)
    assert client.get(ARCHIVE_URL, headers=OWNER).status_code == 404
    link.unlink()
    folder = _installed_pack(root)
    for name in ("archive.pmtiles", "pack.json"):
        item = folder / name
        content = item.read_bytes()
        item.unlink()
        item.symlink_to(outside / name)
        assert client.get(ARCHIVE_URL, headers=OWNER).status_code == 404
        item.unlink()
        item.write_bytes(content)


@pytest.mark.parametrize("missing", ["key", "catalog", "unset"])
def test_box_without_a_region_catalog_lists_and_removes_but_refuses_add(settings, clock, tmp_path, monkeypatch,
                                                                       missing):
    # A fresh hub ships neither the signed region catalogue nor its key (first boot only points at
    # them). Not set up is a state the owner can change, never a 503: installed packs stay listed and
    # removable, and adding one is a 409 that names why. No download is ever attempted.
    root = tmp_path / "packs"
    root.mkdir()
    catalog, key = signed_catalog(tmp_path)
    monkeypatch.setattr(map_packs.MapPacks, "_usage", staticmethod(lambda _: Disk(1000, 0, 1000)))
    monkeypatch.setattr(map_packs, "_open_download", lambda _: pytest.fail("no catalogue, no download"))
    if missing == "key":
        key.unlink()
    elif missing == "catalog":
        catalog.unlink()
    sections = {**settings.sections, "map": MapSettings(root, None if missing == "unset" else catalog, key)}
    _installed_pack(root)
    with make_client(settings, clock, sections=sections) as fresh:
        fresh.app.state.actions.spawn = lambda fn: fn()
        listed = fresh.get("/v1/map/packs", headers=OWNER)
        assert listed.status_code == 200, listed.text
        assert [p["id"] for p in listed.json()["packs"]] == [REGION_ID]
        refused = request_pack(fresh, clock, "add", {"region_id": "other-region"})
        assert refused.status_code == 409, refused.text
        assert refused.json()["reason"] == "map_catalog_not_configured", refused.text
        offered = request_pack(fresh, clock, "remove", {"pack_id": REGION_ID})
        assert offered.status_code == 201, offered.text
        done = fresh.post(f"/v1/actions/{offered.json()['id']}/approve", headers=OWNER)
        assert done.json()["state"] == "succeeded", done.text
        assert list(root.iterdir()) == []
        assert fresh.get("/v1/map/packs", headers=OWNER).json()["packs"] == []


def test_present_key_with_a_bad_signature_is_still_unavailable(box, clock):
    # A catalogue and key that exist but do not verify are a real fault on the box: 503, no install.
    client, root, catalog = box
    catalog.with_suffix(".json.sig").write_bytes(b"AAAA")
    response = request_pack(client, clock, "add", {"region_id": REGION_ID})
    assert response.status_code == 503 and response.json()["reason"] == "map_catalog_unavailable", response.text
    assert client.get("/v1/map/packs", headers=OWNER).status_code == 200
    assert list(root.iterdir()) == []


def test_box_without_offline_maps_lists_nothing_and_refuses_with_a_reason(settings, clock):
    # api-fuzz run 45729613634: GET /v1/map/packs answered 503 on a box with no packs volume configured.
    # Not set up is a state the owner can change, not a server fault: the list is empty and a pack
    # request is a 409 that names why.
    with make_client(settings, clock) as client:
        listed = client.get("/v1/map/packs", headers=AGENT)
        assert listed.status_code == 200, listed.text
        assert listed.json() == {"packs": [], "free_bytes": None}
        preview = client.get("/v1/map/packs", params={"region": REGION_ID}, headers=AGENT)
        assert preview.status_code == 409 and preview.json()["reason"] == "map_storage_not_configured"
        for kind, params in (("add", {"region_id": REGION_ID}), ("remove", {"pack_id": REGION_ID})):
            refused = request_pack(client, clock, kind, params)
            assert refused.status_code == 409, refused.text
            assert refused.json()["reason"] == "map_storage_not_configured", refused.text


def test_configured_volume_that_did_not_mount_is_still_unavailable(settings, clock, tmp_path):
    # A configured path that is missing (or a symlink) is a real fault on the box and stays 503.
    sections = {**settings.sections, "map": MapSettings(tmp_path / "absent", None)}
    with make_client(settings, clock, sections=sections) as client:
        response = client.get("/v1/map/packs", headers=OWNER)
        assert response.status_code == 503, response.text
        assert response.json()["reason"] == "map_storage_unavailable", response.text


def test_a_packs_folder_the_gateway_cannot_reach_is_unavailable_not_a_crash(settings, clock, tmp_path, monkeypatch):
    # Alpha lab box: /data/onemind/maps was root 0700, so looking at maps/packs raised PermissionError and
    # GET /v1/map/packs answered 500 (25 times). It is the same fault as a volume that did not mount: a 503 that
    # says so, which the dashboard shows next to "Map data".
    packs = tmp_path / "maps" / "packs"
    packs.mkdir(parents=True)
    real = Path.is_symlink

    def is_symlink(self):
        if self == packs:
            raise PermissionError(errno.EACCES, "Permission denied", str(self))
        return real(self)

    monkeypatch.setattr(Path, "is_symlink", is_symlink)
    sections = {**settings.sections, "map": MapSettings(packs, None)}
    with make_client(settings, clock, sections=sections) as client:
        response = client.get("/v1/map/packs", headers=OWNER)
        assert response.status_code == 503, response.text
        assert response.json()["reason"] == "map_storage_unavailable", response.text
