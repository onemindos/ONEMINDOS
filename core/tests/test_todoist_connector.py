# SPDX-License-Identifier: Apache-2.0
from dataclasses import replace

import httpx

from conftest import ADULT, OWNER
from onemind_core.appsecrets.crypto import seal_values
from onemind_core.connectors.todoist import TodoistProvider
from test_geo import SITE

ROOT = "/v1/connectors/todoist"
FIXTURE = "synthetic-connector-test-value"


def test_paged_todoist_import_is_private_idempotent_and_reusable(client, settings, tmp_path):
    files = client.app.state.files_service
    files.settings = replace(files.settings, root=tmp_path / "files", min_free_bytes=0)
    calls = []

    def fake(request):
        assert request.url.host == "api.todoist.com"
        assert request.method == "GET"
        assert request.headers["Authorization"] == "Bearer " + FIXTURE
        calls.append((request.url.path, request.url.params.get("cursor")))
        if request.url.path.endswith("/projects"):
            return httpx.Response(200, json={"results": [{"id": "project-1", "name": "Tasks"}], "next_cursor": None})
        if not request.url.params.get("cursor"):
            row = {"id": "task-1", "project_id": "project-1", "content": "Check bench", "labels": ["wORkshop"],
                   "description": "Fixture detail", "priority": 4}
            return httpx.Response(200, json={"results": [row], "next_cursor": "next page"})
        assert request.url.params["cursor"] == "next page"
        return httpx.Response(200, json={"results": [
            {"id": "task-2", "project_id": "project-1", "content": "Write a note", "labels": []},
        ], "next_cursor": None})

    transport = httpx.Client(transport=httpx.MockTransport(fake))
    client.app.state.connectors.providers["todoist"] = TodoistProvider(transport)
    place = client.post("/v1/sites", headers=OWNER, json=SITE | {"id": "workshop", "name": "Workshop"})
    assert place.status_code == 201, place.text
    public = client.get("/v1/secrets/public-key", headers=OWNER).json()
    body = {"sealed": seal_values(public, "connector:todoist", {"connector": {"api_key": FIXTURE}})}
    headers = {**OWNER, "Idempotency-Key": "import-first"}
    assert client.post(ROOT + "/start", json=body, headers={**headers, **ADULT}).status_code == 403
    first = client.post(ROOT + "/start", json=body, headers=headers)
    assert first.status_code == 200, first.text
    status = first.json()
    assert status["connected"] and status["move_offer"] and status["last"]["created"] == 2
    assert len(calls) == 3
    assert client.post(ROOT + "/start", json=body, headers=headers).json() == status
    assert len(calls) == 3
    projects = client.get("/v1/work/projects", headers=OWNER).json()
    matched = next(project for project in projects if project["place_id"] == "workshop")
    assert matched["ai_access"] == "none"
    tasks = client.get("/v1/work/tasks", headers=OWNER).json()
    task = next(task for task in tasks if task["title"] == "Check bench")
    assert task["project_id"] == matched["id"] and task["priority"] == 1
    path = status["last"]["snapshot_path"]
    for name in ("tasks.json", "tasks.md"):
        params = {"root": "home:owner", "path": f"{path}/{name}"}
        downloaded = client.get("/v1/files/download", headers=OWNER, params=params)
        assert downloaded.status_code == 200 and b"Check bench" in downloaded.content
        assert client.get("/v1/files/download", headers=ADULT, params=params).status_code == 403
        assert FIXTURE.encode() not in downloaded.content
    second = client.post(ROOT + "/sync", headers={**OWNER, "Idempotency-Key": "import-next"})
    assert second.status_code == 200 and second.json()["last"]["created"] == 0
    assert len(client.get("/v1/work/tasks", headers=OWNER).json()) == 2
    assert FIXTURE not in settings.audit_path.read_text()


def test_redirect_and_bad_key_do_not_connect_or_expose_credentials(client):
    for status, expected in ((302, 503), (401, 422)):
        seen = []

        def fake(request):
            seen.append(request.url.host)
            return httpx.Response(status, headers={"Location": "https://redirect.example.test/"})

        source = httpx.Client(transport=httpx.MockTransport(fake), follow_redirects=True)
        client.app.state.connectors.providers["todoist"] = TodoistProvider(source)
        public = client.get("/v1/secrets/public-key", headers=OWNER).json()
        body = {"sealed": seal_values(public, "connector:todoist", {"connector": {"api_key": FIXTURE}})}
        response = client.post(ROOT + "/start", headers={**OWNER, "Idempotency-Key": "failed-connect"}, json=body)
        assert response.status_code == expected and FIXTURE not in response.text
        assert seen == ["api.todoist.com"]
        assert client.get(ROOT, headers=OWNER).json()["connected"] is False
