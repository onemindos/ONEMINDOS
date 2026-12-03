# SPDX-License-Identifier: Apache-2.0
import json

from conftest import OWNER, make_client
from test_builtin_apps import KIND, NOTES, create, credentials, mcp


def test_legacy_notes_migrate_with_full_history_and_exact_markdown(client):
    root = client.app.state.builtin_apps.records.root / "notes"
    before = "# Bench\r\n\r\n---\r\n☃"
    original = create(client, {**KIND, "body": before, "place_id": "workshop"})
    note_id = original["id"]
    markdown = root / f"{note_id}.md"
    legacy = root / f"{note_id}.json"
    markdown.unlink()
    legacy.write_text(json.dumps([original]), encoding="utf-8")
    paths = {"q": "bench", "place_id": "workshop", "tag": "BENCH"}
    assert client.get(NOTES, params=paths, headers=OWNER).json() == [original]
    assert client.get(NOTES, params={**paths, "place_id": "garden"}, headers=OWNER).json() == []
    assert client.get(NOTES, params={**paths, "tag": "ben"}, headers=OWNER).json() == []
    item = f"{NOTES}/{note_id}"
    body = "---\n# Bench plan\n\nWith café and a sketch.\n\n"
    updated = client.put(item, json={**KIND, "body": body, "version": 1, "place_id": "workshop"}, headers=OWNER)
    assert updated.status_code == 200, updated.text
    assert not legacy.exists()
    assert markdown.read_bytes().endswith(body.encode())
    assert markdown.stat().st_mode & 0o777 == 0o600
    assert client.get(item + "/history", headers=OWNER).json() == [original, updated.json()]
    assert client.get("/v1/search?q=sketch", headers=OWNER).json()[0]["id"] == note_id


def test_attachment_shares_the_current_note_acl_and_replays_safely(settings, clock, tmp_path):
    tokens, (adult, agent, _) = credentials(tmp_path)
    with make_client(settings, clock, tokens_file=tokens) as client:
        row = create(client)
        item = f"{NOTES}/{row['id']}"
        collection = item + "/attachments"
        upload = {"name": "diagram.txt", "content_b64": "AAEC/w=="}
        headers = {**OWNER, "Idempotency-Key": "attach-diagram"}
        assert client.get(collection, headers=adult).status_code == 404
        first = client.post(collection, json=upload, headers=headers)
        assert first.status_code == 201, first.text
        attachment = first.json()
        assert attachment == {"id": attachment["id"], "name": "diagram.txt", "size": 4}
        assert client.post(collection, json=upload, headers=headers).status_code == 200
        assert client.post(collection, json={**upload, "name": "renamed.txt"}, headers=headers).status_code == 409
        assert client.post(collection, json={**upload, "name": "../../diagram.txt"}, headers=headers).status_code == 422
        assert client.post(collection, json={**upload, "content_b64": "++++!"}, headers=headers).status_code == 422
        link = collection + "/" + attachment["id"]
        assert client.get(link, headers=adult).status_code == 404
        shared = {**KIND, "version": 1, "shared_roles": ["adult"], "shared_agents": ["record-reader"]}
        assert client.put(item, json=shared, headers=OWNER).status_code == 200
        assert client.get(collection, headers=adult).json() == [attachment]
        download = client.get(link, headers=adult)
        assert download.headers["Cache-Control"] == "no-store"
        assert download.json() == {**attachment, "content_b64": upload["content_b64"]}
        assert client.post(collection, json=upload, headers={**adult, "Idempotency-Key": "other"}).status_code == 404
        out = mcp(client, agent, "tools/call", name="get_notes_records", arguments={"id": row["id"]})
        assert out["structuredContent"]["body"] == KIND["body"]
        assert client.delete(item, headers=OWNER, params={"version": 2}).status_code == 204
        assert client.get(link, headers=OWNER).status_code == 404
        assert upload["content_b64"] not in settings.audit_path.read_text()
