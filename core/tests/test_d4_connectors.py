# SPDX-License-Identifier: Apache-2.0

from dataclasses import replace
from datetime import datetime, timedelta, timezone

import httpx

from conftest import ADULT, OWNER
from onemind_core.appsecrets.crypto import seal_values
from onemind_core.connectors.github import GithubProvider
from onemind_core.connectors.google_drive import SCOPE

DRIVE = "/v1/connectors/google-drive"
CALENDAR = "/v1/connectors/google-calendar"
GITHUB = "/v1/connectors/github"
FIXTURE = "unit-test-provider-value"


def connect_body(client, provider, source):
    key = client.get("/v1/secrets/public-key", headers=OWNER).json()
    return {"sealed": seal_values(key, f"connector:{provider}", {"connector": {"api_key": FIXTURE}}),
            "source": source}


def put_at_tmp(client, path):
    files = client.app.state.files_service
    files.settings = replace(files.settings, root=path, min_free_bytes=0)


def test_drive_connects_and_polls_with_an_owner_private_copy(client, settings, tmp_path):
    put_at_tmp(client, tmp_path / "files")
    state = client.app.state.drive_connector
    now = datetime(2025, 1, 1, tzinfo=timezone.utc)
    state.clock = lambda: now
    polls = []

    def fake(request):
        if request.url.path == "/device/code":
            return httpx.Response(200, json={"device_code": "private-fixture", "user_code": "VIEW-TEST",
                                              "verification_url": "https://www.google.com/device",
                                              "expires_in": 1800, "interval": 5})
        if request.url.path == "/token":
            polls.append(request.url.path)
            if len(polls) == 1:
                return httpx.Response(403, json={"error": "slow_down"})
            return httpx.Response(200, json={"access_token": "access-fixture", "refresh_token": "refresh-fixture",
                                              "scope": SCOPE, "token_type": "Bearer"})
        if request.url.path == "/drive/v3/files":
            assert request.headers["authorization"] == "Bearer access-fixture"
            return httpx.Response(200, json={"files": [{"id": "doc", "name": "Imported note",
                "mimeType": "application/vnd.google-apps.document", "capabilities": {"canDownload": True}}]})
        assert request.url.path == "/drive/v3/files/doc/export"
        return httpx.Response(200, content=b"# Imported content")

    state.provider.client = httpx.Client(transport=httpx.MockTransport(fake))
    body = connect_body(client, "google-drive", "fixture.apps.googleusercontent.com")
    headers = {**OWNER, "Idempotency-Key": "start-drive"}
    first = client.post(DRIVE + "/start", json=body, headers=headers)
    assert first.status_code == 200, first.text
    assert first.json()["authorization"]["user_code"] == "VIEW-TEST" and "private-fixture" not in first.text
    assert client.get(DRIVE, headers=ADULT).status_code == 403
    assert client.post(DRIVE + "/start", json=body, headers=headers).json() == first.json()
    sync_headers = {**OWNER, "Idempotency-Key": "sync-drive"}
    assert client.post(DRIVE + "/sync", headers=sync_headers).status_code == 200
    assert polls == []
    now += timedelta(seconds=5)
    slow = client.post(DRIVE + "/sync", headers=sync_headers)
    assert slow.json()["authorization"]["retry_after_seconds"] == 10 and len(polls) == 1
    now += timedelta(seconds=10)
    copied = client.post(DRIVE + "/sync", headers=sync_headers)
    assert copied.status_code == 200, copied.text
    status = copied.json()
    assert status["connected"] and status["last"]["files"] == 1 and status["authorization"] is None
    assert client.post(DRIVE + "/sync", headers=sync_headers).json() == status and len(polls) == 2
    params = {"root": "home:owner", "path": status["last"]["snapshot_path"] + "/manifest.json"}
    manifest = client.get("/v1/files/download", headers=OWNER, params=params)
    assert manifest.status_code == 200 and manifest.json()["scope"] == "drive.file"
    assert client.get("/v1/files/download", headers=ADULT, params=params).status_code == 403
    notes = client.get("/v1/builtin-apps/notes/records", headers=OWNER).json()
    assert notes[0]["title"] == "Imported note" and notes[0]["body"] == "# Imported content"
    for private in (FIXTURE, "private-fixture", "refresh-fixture", "access-fixture"):
        assert private not in settings.audit_path.read_text() and private not in copied.text
    calendar = client.get(CALENDAR, headers=OWNER).json()
    assert calendar["unavailable_reason"] and not calendar["connected"]
    assert client.post(CALENDAR + "/sync", headers=sync_headers).json()["reason"] == "device_scope_unavailable"


def test_github_issues_reach_work_and_files_through_connect_route(client, tmp_path):
    put_at_tmp(client, tmp_path / "files")
    def fake(request):
        assert request.url.path == "/repos/example/work/issues"
        return httpx.Response(200, json=[{"id": 1, "title": "Completed fixture", "state": "closed"}])
    client.app.state.connectors.providers["github"] = GithubProvider(httpx.Client(transport=httpx.MockTransport(fake)))
    result = client.post(GITHUB + "/start", headers={**OWNER, "Idempotency-Key": "start-github"},
                         json=connect_body(client, "github", "Example/Work"))
    assert result.status_code == 200, result.text
    assert result.json()["last"]["created"] == 1 and result.json()["move_offer"]
    tasks = client.get("/v1/work/tasks", headers=OWNER).json()
    assert [(task["title"], task["status"]) for task in tasks] == [("Completed fixture", "done")]
    snapshot = result.json()["last"]["snapshot_path"]
    assert "/Imports/github/" in snapshot
