# SPDX-License-Identifier: Apache-2.0
"""Provider responses use documented shapes, with no network or provider keys."""

import json
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock
from urllib.parse import parse_qs

import httpx
import pytest

from onemind_core.auth import Principal
from onemind_core.builtin_apps import load_registry
from onemind_core.builtin_apps.records import RecordUpdate, Records, UpdateRecordRequest
from onemind_core.connectors.github import GithubProvider
from onemind_core.connectors.google_drive import GoogleDriveProvider, SCOPE
from onemind_core.connectors.import_records import RecordImporter
from onemind_core.errors import ApiError


def fake_client(handle):
    return httpx.Client(transport=httpx.MockTransport(handle), follow_redirects=True)


def test_github_reads_two_issue_pages_and_copies_native_status():
    requested = []

    def handle(request):
        assert request.url.host == "api.github.com"
        assert request.url.path == "/repos/example/work/issues"
        assert request.headers["Authorization"] == "Bearer fixture"
        assert request.url.params["state"] == "all"
        page = request.url.params["page"]
        requested.append(page)
        if page == "1":
            return httpx.Response(200, headers={"Link": '<https://api.github.com/repositories/9/issues?page=2>; rel="next"'},
                                  json=[{"id": 10, "title": "First", "state": "open", "body": "Markdown",
                                         "labels": [{"name": "Field"}]}, {"id": 11, "pull_request": {}}])
        return httpx.Response(200, json=[{"id": 12, "title": "Done", "state": "closed", "body": None}])

    with fake_client(handle) as client:
        snapshot = GithubProvider(client).snapshot("fixture", "Example/Work")
    assert requested == ["1", "2"]
    assert snapshot.projects == {"example/work": "Example/Work"}
    assert [(task.id, task.status, task.labels) for task in snapshot.tasks] == [
        ("10", "todo", ("Field",)), ("12", "done", ()),
    ]
    assert [row["id"] for row in snapshot.raw["issues"]] == [10, 12]


@pytest.mark.parametrize("link", ["https://example.invalid/repositories/9/issues?page=2",
                                  "https://api.github.com/repositories/9/issues?page=1"])
def test_github_rejects_foreign_and_repeated_pagination(link):
    handle = Mock(return_value=httpx.Response(200, headers={"Link": f'<{link}>; rel="next"'}, json=[]))
    with fake_client(handle) as client:
        adapter = GithubProvider(client)
        with pytest.raises(ApiError, match="owner/repo"):
            adapter.snapshot("fixture", "example/..")
        with pytest.raises(ApiError, match="invalid pagination"):
            adapter.snapshot("fixture", "example/work")
    assert handle.call_count == 1


def test_drive_requests_only_file_scope_and_leaves_device_credentials_private():
    states = iter(["authorization_pending", "slow_down", "granted"])

    def handle(request):
        assert request.url.host == "oauth2.googleapis.com"
        form = parse_qs(request.content.decode())
        if request.url.path == "/device/code":
            assert form == {"client_id": ["fixture"], "scope": [SCOPE]}
            return httpx.Response(200, json={"device_code": "private-fixture", "user_code": "VIEW-TEST",
                                              "verification_url": "https://www.google.com/device",
                                              "expires_in": 1800, "interval": 5})
        assert request.url.path == "/token"
        assert form["client_secret"] == ["fixture"]
        if form["grant_type"] == ["refresh_token"]:
            assert form["refresh_token"] == ["refresh-fixture"]
            return httpx.Response(200, json={"access_token": "new-fixture", "token_type": "Bearer"})
        assert form["device_code"] == ["private-fixture"]
        state = next(states)
        if state != "granted":
            return httpx.Response(403, json={"error": state})
        return httpx.Response(200, json={"access_token": "access-fixture", "refresh_token": "refresh-fixture",
                                          "scope": SCOPE, "token_type": "Bearer"})

    with fake_client(handle) as client:
        adapter = GoogleDriveProvider(client)
        grant = adapter.begin("fixture")
        assert grant.user_code == "VIEW-TEST" and grant.interval == 5 and grant.expires_in == 1800
        assert "private-fixture" not in repr(grant)
        assert adapter.poll("fixture", "fixture", grant.device_code) == "authorization_pending"
        assert adapter.poll("fixture", "fixture", grant.device_code) == "slow_down"
        tokens = adapter.poll("fixture", "fixture", grant.device_code)
        assert tokens.access_token == "access-fixture" and "fixture" not in repr(tokens)
        assert adapter.refresh("fixture", "fixture", tokens.refresh_token).access_token == "new-fixture"


def test_drive_copies_blob_and_markdown_after_an_empty_page():
    def handle(request):
        assert request.url.host == "www.googleapis.com"
        assert request.headers["Authorization"] == "Bearer fixture"
        key = request.url.path.rsplit("/", 1)[-1]
        if key == "files":
            assert request.url.params["q"] == "trashed = false"
            if request.url.params.get("pageToken") is None:
                return httpx.Response(200, json={"files": [], "nextPageToken": "page-two"})
            assert request.url.params["pageToken"] == "page-two"
            return httpx.Response(200, json={"files": [
                {"id": "blob", "name": "../escape", "mimeType": "application/octet-stream",
                 "size": "3", "capabilities": {"canDownload": True}},
                {"id": "doc", "name": "My note", "mimeType": "application/vnd.google-apps.document",
                 "capabilities": {"canDownload": True}},
                {"id": "blocked", "name": "Hidden", "mimeType": "application/pdf",
                 "capabilities": {"canDownload": False}},
            ]})
        if key == "export":
            assert request.url.path.endswith("/doc/export")
            assert request.url.params["mimeType"] == "text/markdown"
            return httpx.Response(200, content=b"# Real note")
        assert key == "blob" and request.url.params["alt"] == "media"
        return httpx.Response(200, content=b"a\x00b")

    with fake_client(handle) as client:
        snapshot = GoogleDriveProvider(client).snapshot("fixture")
    assert (snapshot.copied, snapshot.skipped) == (2, 1)
    assert snapshot.notes == {"doc": ("My note", "# Real note")}
    manifest = json.loads(snapshot.files["manifest.json"])["files"]
    assert snapshot.files[manifest["blob"]["file"]] == b"a\x00b"
    assert "/" not in manifest["blob"]["file"] and ".." not in manifest["blob"]["file"]
    assert snapshot.files[manifest["doc"]["file"]] == b"# Real note"
    assert manifest["blocked"]["skipped"] == "download_not_permitted"


def test_imports_portable_private_records_without_overwriting_edits(tmp_path):
    registry = load_registry(None)
    current = datetime(2025, 1, 1, tzinfo=timezone.utc)
    records = Records(tmp_path / "records", SimpleNamespace(clock=lambda: current, events=Mock()))
    owner = Principal("example-owner", "person", "owner")
    importer = RecordImporter(records, registry, owner, "fixture")
    note = importer.note("doc-a", "A note", "original Markdown")
    update = RecordUpdate(kind="note", title="A note", body="native edit", version=1)
    records.change(registry["notes"], owner, UpdateRecordRequest(change="update", record_id=note, record=update))
    assert importer.note("doc-a", "Provider rename", "copy changed") == note
    assert records.current(registry["notes"], note, owner).body == "native edit"
    assert records.current(registry["notes"], note, owner).shared_roles == []
    assert len(records.history(registry["notes"], note, owner)) == 2
    with pytest.raises(ApiError) as failure:
        records.current(registry["notes"], note, Principal("other", "person", "adult"))
    assert failure.value.status == 404
    contact = importer.contact("card-a", "Office", phone="555", notes="portable")
    assert records.current(registry["contacts"], contact, owner).body.startswith("onemind.contact/v1\n")
    event = importer.event("event-a", "Meeting", current, current.replace(hour=1))
    body = json.loads(records.current(registry["calendar"], event, owner).body)
    assert body["schema_version"] == "onemind.calendar-event/v1" and body["ends_at"].endswith("+00:00")
    with pytest.raises(ApiError, match="ordered"):
        importer.event("event-b", "Backwards", current, current)
