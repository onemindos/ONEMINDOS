# SPDX-License-Identifier: Apache-2.0
"""Exercise scheduled GitHub backups against an HTTP fake and real private Files storage."""

import json
from datetime import timedelta
from uuid import uuid4

import httpx

from conftest import ADULT, OWNER
from onemind_core.connectors.github import GithubProvider
from test_d4_connectors import FIXTURE, GITHUB, connect_body, put_at_tmp

BACKUP = GITHUB + "/offline-backup"
ROOT = "/repos/example/work/issues"


def _issue(number: int, *, state="open", **extra) -> dict:
    return {"id": number + 100, "number": number, "state": state, "title": f"Issue {number} fixture",
            "body": "Untrimmed connection content " * 600, "labels": [{"name": "test"}], **extra}


def _comment(number: int, comment_id: int) -> dict:
    return {"id": comment_id, "issue_url": f"https://api.github.com{ROOT}/{number}", "body": "Comment fixture"}


def _connect(client, source="Example/Work", key="start-test"):
    result = client.post(GITHUB + "/start", headers={**OWNER, "Idempotency-Key": key},
                         json=connect_body(client, "github", source))
    assert result.status_code == 200, result.text
    return result.json()


def _configure(client, enabled: bool, key: str | None = None):
    body = {"enabled": enabled}
    if enabled:
        body["repository"] = _status(client)["repository"]
    result = client.put(BACKUP, headers={**OWNER, "Idempotency-Key": key or str(uuid4())}, json=body)
    assert result.status_code == 200, result.text
    assert result.headers["cache-control"] == "no-store"
    return result.json()


def _status(client):
    return client.get(BACKUP, headers=OWNER).json()


def test_owner_opt_in_archives_all_issue_pages_and_comments_without_importing_work(client, settings, clock, tmp_path):
    put_at_tmp(client, tmp_path / "files")
    calls = []
    archived = False
    throttled = False

    def fake(request):
        assert request.url.host == "api.github.com"
        assert request.headers["authorization"] == f"Bearer {FIXTURE}"
        path, page = request.url.path, request.url.params["page"]
        calls.append((path, page))
        if throttled:
            return httpx.Response(429)
        if path == ROOT:
            assert request.url.params["state"] == "all"
            if not archived:
                return httpx.Response(200, json=[_issue(1)])
            if page == "1":
                return httpx.Response(200, json=[_issue(1), _issue(3, pull_request={})],
                                      headers={"Link": '<https://api.github.com/repositories/99/issues?page=2>; rel="next"'})
            return httpx.Response(200, json=[_issue(2, state="closed")])
        assert path == ROOT + "/comments"
        if page == "1":
            return httpx.Response(200, json=[_comment(1, 10), _comment(3, 11)],
                                  headers={"Link": '<https://api.github.com/repositories/99/issues/comments?page=2>; rel="next"'})
        return httpx.Response(200, json=[_comment(2, 12)])

    client.app.state.connectors.providers["github"] = GithubProvider(httpx.Client(transport=httpx.MockTransport(fake)))
    runner = client.app.state.github_issue_backups
    assert client.get(BACKUP, headers=ADULT).status_code == 403
    assert client.put(BACKUP, headers={**ADULT, "Idempotency-Key": "adult"}, json={"enabled": True}).status_code == 403
    assert client.put(BACKUP, headers={**OWNER, "Idempotency-Key": "unconnected"}, json={"enabled": True}).status_code == 409
    runner.run_due()
    assert calls == []

    _connect(client)
    assert _status(client)["enabled"] is False
    work_before = client.get("/v1/work/tasks", headers=OWNER).json()
    assert len(work_before) == 1
    assert calls == [(ROOT, "1")]
    runner.run_due()
    assert len(calls) == 1
    archived = True
    first = _configure(client, True, "first-enable")
    assert first["next_run_at"] == clock.now.isoformat() and first["repository"] == "example/work"
    runner.run_due()
    saved = _status(client)
    assert saved["last_success_at"] == clock.now.isoformat()
    assert saved["next_run_at"] == (clock.now + timedelta(days=1)).isoformat()
    assert saved["snapshot_path"].startswith("/Imports/github-issues-backup/")
    assert calls[1:] == [(ROOT, "1"), (ROOT, "2"), (ROOT + "/comments", "1"), (ROOT + "/comments", "2")]
    params = {"root": "home:owner", "path": saved["snapshot_path"] + "/issues.json"}
    result = client.get("/v1/files/download", params=params, headers=OWNER)
    assert result.status_code == 200, result.text
    archive = result.json()
    assert [(r["number"], r["state"]) for r in archive["issues"]] == [(1, "open"), (2, "closed")]
    assert archive["issues"][0]["body"] == _issue(1)["body"]
    assert [c["id"] for c in archive["comments"]] == [10, 12]
    assert client.get("/v1/files/download", params=params, headers=ADULT).status_code == 403
    assert client.get("/v1/work/tasks", headers=OWNER).json() == work_before
    assert FIXTURE not in json.dumps(saved) and FIXTURE not in settings.audit_path.read_text()

    runner.run_due()
    assert len(calls) == 5
    clock.advance(24 * 60 * 60)
    throttled = True
    runner.run_due()
    failed = _status(client)
    assert failed["error"] == "rate_limited" and failed["snapshot_path"] == saved["snapshot_path"]
    assert failed["next_run_at"] == (clock.now + timedelta(hours=1)).isoformat()
    assert len(calls) == 6
    enabled_reply = _configure(client, True, "keep-enabled")
    _configure(client, False)
    assert _configure(client, True, "keep-enabled") == enabled_reply
    clock.advance(24 * 60 * 60)
    runner.run_due()
    stopped = _status(client)
    assert len(calls) == 6 and stopped["snapshot_path"] == saved["snapshot_path"] and not stopped["enabled"]


def test_reconnect_changes_scope_and_disable_during_fetch_fences_publication(client, clock, tmp_path):
    put_at_tmp(client, tmp_path / "files")
    stop = False
    seen = []

    def fake(request):
        seen.append(request.url.path)
        if request.url.path.endswith("/comments"):
            if stop:
                _configure(client, False)
            return httpx.Response(200, json=[])
        return httpx.Response(200, json=[_issue(1)])

    client.app.state.connectors.providers["github"] = GithubProvider(httpx.Client(transport=httpx.MockTransport(fake)))
    runner = client.app.state.github_issue_backups
    _connect(client)
    _configure(client, True)
    _connect(client, "example/new", "new-source")
    runner.run_due()
    assert seen == [ROOT, "/repos/example/new/issues"]
    assert _status(client)["error"] == "connection_changed" and not _status(client)["enabled"]
    stale = client.put(BACKUP, headers={**OWNER, "Idempotency-Key": "stale-source"},
                       json={"enabled": True, "repository": "example/work"})
    assert stale.status_code == 409 and stale.json()["reason"] == "connection_changed"
    _configure(client, True)
    stop = True
    runner.run_due()
    assert seen[-2:] == ["/repos/example/new/issues", "/repos/example/new/issues/comments"]
    assert not _status(client)["enabled"] and _status(client)["snapshot_path"] is None
    assert not list((tmp_path / "files").rglob("github-issues-backup"))


def test_restarts_after_publishing_without_refetching_or_duplicating(client, tmp_path, monkeypatch):
    put_at_tmp(client, tmp_path / "files")
    calls = []

    def fake(request):
        calls.append(request.url.path)
        rows = [_comment(1, 10)] if request.url.path.endswith("/comments") else [_issue(1)]
        return httpx.Response(200, json=rows)

    client.app.state.connectors.providers["github"] = GithubProvider(httpx.Client(transport=httpx.MockTransport(fake)))
    runner = client.app.state.github_issue_backups
    _connect(client)
    _configure(client, True)
    save = runner.save
    interrupted = False

    def save_once_late(namespace, actor, profile):
        nonlocal interrupted
        schedule = profile.get("offline_backup", {})
        if schedule.get("snapshot_path") and not interrupted:
            interrupted = True
            raise OSError("fixture interruption after publication")
        save(namespace, actor, profile)

    monkeypatch.setattr(runner, "save", save_once_late)
    runner.run_due()
    assert interrupted and _status(client)["snapshot_path"] is None
    copies = list((tmp_path / "files").rglob("issues.json"))
    assert len(copies) == 1
    runner.run_due()
    assert _status(client)["snapshot_path"] is not None
    assert list((tmp_path / "files").rglob("issues.json")) == copies
    assert calls == [ROOT, ROOT, ROOT + "/comments"]
