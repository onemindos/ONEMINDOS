# SPDX-License-Identifier: Apache-2.0
from io import BytesIO
from time import monotonic, sleep
from uuid import UUID
import wave

import httpx
import pytest

from onemind_core.builtin_apps.recorder.whisper import RecorderSettings, Transcriber

from files_support import ADULT, AGENT, OWNER, fc, files_root, files_settings, upload  # noqa: F401

PATH = "/v1/recorder"
AUDIO = f"recording-{UUID(int=1)}.wav"
HEADERS = {**OWNER, "Idempotency-Key": "test-recorder-save"}


def audio():
    output = BytesIO()
    with wave.open(output, "wb") as stream:
        stream.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        stream.writeframes(bytes(3200))
    return output.getvalue()


def test_recorder_creates_a_private_note_using_real_files(fc):
    assert fc.get(PATH, headers=OWNER).json() == {"transcription_configured": False}
    assert fc.get(PATH, headers=AGENT).status_code == 403
    assert upload(fc, OWNER, "home:owner", "/", AUDIO, audio()).status_code == 204
    assert fc.get("/v1/files/download", params={"root": "home:owner", "path": "/" + AUDIO}, headers=OWNER).content == audio()
    body = {"filename": AUDIO, "title": "Workshop sound", "transcribe": False}
    created = fc.post(PATH, headers=HEADERS, json=body)
    assert created.status_code == 200, created.text
    id = created.json()["note_id"]
    target = f"/v1/builtin-apps/notes/records/{id}"
    note = fc.get(target, headers=OWNER)
    assert note.status_code == 200, note.text
    assert note.json()["title"] == body["title"]
    assert note.json()["body"].endswith(f"[Play recording](/apps/recorder?file={AUDIO})")
    assert fc.get(target, headers=ADULT).status_code == 404
    assert fc.post(PATH, headers={**ADULT, "Idempotency-Key": HEADERS["Idempotency-Key"]}, json=body).status_code == 404
    assert fc.post(PATH, headers=HEADERS, json=body).json() == created.json()
    assert fc.post(PATH, headers=HEADERS, json={**body, "transcribe": True}).status_code == 409


def test_recorder_without_worker_or_with_bad_audio_leaves_files_intact(fc):
    source = audio()
    assert upload(fc, OWNER, "home:owner", "/", AUDIO, source).status_code == 204
    body = {"filename": AUDIO, "title": "Untitled", "transcribe": True}
    response = fc.post(PATH, headers=HEADERS, json=body)
    assert response.status_code == 503 and response.json()["reason"] == "engine_unavailable"
    path = f"recording-{UUID(int=2)}.wav"
    assert upload(fc, OWNER, "home:owner", "/", path, b"not audio").status_code == 204
    refusal = fc.post(PATH, headers=HEADERS, json={**body, "filename": path, "transcribe": False})
    assert refusal.status_code == 422 and refusal.json()["reason"] == "invalid_audio"
    assert fc.get("/v1/builtin-apps/notes/records", headers=OWNER).json() == []
    assert fc.get("/v1/files/download", params={"root": "home:owner", "path": "/" + AUDIO}, headers=OWNER).content == source


def test_transcribed_text_is_searchable_and_its_contents_stay_out_of_audit(fc, monkeypatch):
    source = audio()
    transcriber = fc.app.state.recorder_transcriber
    calls = []

    def speech(name, file):
        assert name == AUDIO and file.read() == source
        calls.append(name)
        return "Workbench memo: [unsafe link](https://example.com)"

    monkeypatch.setattr(transcriber, "transcript", speech)
    assert upload(fc, OWNER, "home:owner", "/", AUDIO, source).status_code == 204
    body = {"filename": AUDIO, "title": "Workshop", "transcribe": True}
    response = fc.post(PATH, headers=HEADERS, json=body)
    assert response.status_code == 200, response.text
    assert fc.post(PATH, headers=HEADERS, json=body).json() == response.json()
    assert calls == [AUDIO]
    note_id = response.json()["note_id"]
    note = fc.get(f"/v1/builtin-apps/notes/records/{note_id}", headers=OWNER).json()
    assert note["body"].startswith(r"> Workbench memo: \[unsafe link\]\(https://example.com\)")
    assert fc.get("/v1/search", params={"q": "Workbench memo"}, headers=OWNER).json()[0]["id"] == note_id
    assert "Workbench memo" not in fc.app.state.gateway.settings.audit_path.read_text()


def test_cli_proposal_waits_for_the_owner_and_keeps_title_private(fc):
    assert upload(fc, OWNER, "home:owner", "/", AUDIO, audio()).status_code == 204
    body = {"filename": AUDIO, "title": "Private draft title", "transcribe": False}
    queued = fc.post(PATH + "?approval=true", headers=HEADERS, json=body)
    assert queued.status_code == 200, queued.text
    proposal = queued.json()["action_id"]
    assert fc.get("/v1/builtin-apps/notes/records", headers=OWNER).json() == []
    assert fc.get(f"{PATH}/requests/{proposal}", headers=ADULT).status_code == 403
    assert fc.get(f"{PATH}/requests/{proposal}", headers=OWNER).json() == body
    accepted = fc.post(f"/v1/actions/{proposal}/approve", headers=OWNER)
    assert accepted.status_code == 200, accepted.text
    until = monotonic() + 3
    while monotonic() < until:
        action = fc.get(f"/v1/actions/{proposal}", headers=OWNER).json()
        if action["state"] in {"succeeded", "failed", "outcome_unknown"}:
            break
        sleep(0.025)
    assert action["state"] == "succeeded", action
    assert fc.get("/v1/builtin-apps/notes/records", headers=OWNER).json()[0]["title"] == body["title"]
    assert body["title"] not in fc.app.state.gateway.settings.audit_path.read_text()

def test_whisper_protocol_uses_only_configured_local_worker():
    with pytest.raises(ValueError):
        RecorderSettings("https://example.com:443").validate()
    settings = RecorderSettings("http://[::1]:8080")
    settings.validate()

    def respond(request):
        assert request.method == "POST"
        assert request.url.path == "/inference"
        assert request.url.host == "::1"
        assert b'name="response_format"' in request.content
        assert b'name="file"' in request.content
        assert audio() in request.content
        return httpx.Response(200, json={"text": "  spoken phrase  "})

    worker = Transcriber(settings, httpx.MockTransport(respond))
    assert worker.transcript(AUDIO, BytesIO(audio())) == "spoken phrase"
