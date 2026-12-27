# SPDX-License-Identifier: Apache-2.0
import json
from uuid import UUID

import pytest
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
        assert client.post(collection, json={**upload, "name": "../../diagram.txt"}, headers=headers).status_code == 409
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


FAMILY = "\U0001f468\u200d\U0001f469\u200d\U0001f467"


@pytest.mark.parametrize("name, kept", [
    ("Screenshot 2026-12-26 at 7.02.11\u202fAM.png", "Screenshot 2026-12-26 at 7.02.11 AM.png"),
    (f"{FAMILY} at the lake.jpg", f"{FAMILY} at the lake.jpg"),
    ("\u2764\ufe0f\u200d\U0001f525.png", "\u2764\ufe0f\u200d\U0001f525.png"),
    ("\U0001f469\U0001f3fd\u200d\U0001f52c.png", "\U0001f469\U0001f3fd\u200d\U0001f52c.png"),
    ("\u0645\u06cc\u200c\u062e\u0648\u0627\u0647\u0645.txt", "\u0645\u06cc\u200c\u062e\u0648\u0627\u0647\u0645.txt"),
    ("\U0001f642\u200d\u2194\ufe0f.png", "\U0001f642\u200d\u2194\ufe0f.png"),
    ("\U0001f9d1\U0001f3fb\u200d\U0001faef\u200d\U0001f9d1\U0001f3fd.png", "\U0001f9d1\U0001f3fb\u200d\U0001faef\u200d\U0001f9d1\U0001f3fd.png"),
    ("\u0d05\u0d35\u0d28\u0d4d\u200d.txt", "\u0d05\u0d35\u0d28\u0d4d\u200d.txt"),
    ("\u0915\u094d\u200d \u0916.txt", "\u0915\u094d\u200d \u0916.txt"),
    ("\u0647\u200d.\u0634.txt", "\u0647\u200d.\u0634.txt"),
    ("a\u200d\u0645.txt", "a\u0645.txt"),
    ("\u0635\u0648\u0631\u0629.png", "\u0635\u0648\u0631\u0629.png"),
    ("\u05ea\u05de\u05d5\u05e0\u05d4 \u05d7\u05d3\u05e9\u05d4.png", "\u05ea\u05de\u05d5\u05e0\u05d4 \u05d7\u05d3\u05e9\u05d4.png"),
    ("\u5199\u771f\u3000\u4e00.png", "\u5199\u771f \u4e00.png"),
    ("cafe\u0301.txt", "cafe\u0301.txt"),
    ("a" * 251 + ".png", "a" * 251 + ".png"),
    ("a" * 400 + ".png", "a" * 251 + ".png"),
    ("a" * 400 + ".jpeg", "a" * 250 + ".jpeg"),
    ("a" * 300 + "." + "b" * 40, "a" * 255),
    ("a" * 400, "a" * 255),
    ("../../x", "..-..-x"),
    ("..\\..\\x.txt", "..-..-x.txt"),
    ("/etc/passwd", "-etc-passwd"),
    ("bill\u202egnp.exe", "billgnp.exe"),
    ("pass\u200dword\u200b.txt", "password.txt"),
    ("two\r\nlines\x00.txt", "two  lines.txt"),
    (".gitignore", ".gitignore"),
    ("\u202f\u200b.png", "File.png"),
    ("   ", "File"),
    ("", "File"),
    (".", "File"),
    ("..", "File"),
])
def test_a_file_by_any_name_is_taken_and_never_reaches_a_path(client, name, kept):
    folder = client.app.state.builtin_apps.records.root / "notes"
    item = f"{NOTES}/{create(client)['id']}"
    before = set(folder.parent.parent.rglob("*"))
    upload, headers = {"name": name, "content_b64": "AAEC/w=="}, {**OWNER, "Idempotency-Key": "any-name"}
    added = client.post(item + "/attachments", json=upload, headers=headers)
    assert added.status_code == 201, added.text
    assert added.json()["name"] == kept
    again = client.post(item + "/attachments", json=upload, headers=headers)
    assert (again.status_code, again.json()) == (200, added.json())
    # Only a file named by its id is new, in the note's own folder; the name stands inside it.
    new = {path for path in set(folder.parent.parent.rglob("*")) - before if path.is_file()}
    assert new == {folder / "attachments" / item.rsplit("/", 1)[1] / f"{UUID(added.json()['id'])}.json"}
    download = client.get(f"{item}/attachments/{added.json()['id']}", headers=OWNER)
    assert download.json() == {**added.json(), "content_b64": upload["content_b64"]}
    # The name is in the answer's text only, never in a header.
    assert "content-disposition" not in download.headers
    assert client.get(item + "/attachments", headers=OWNER).json() == [added.json()]
