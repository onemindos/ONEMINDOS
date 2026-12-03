# SPDX-License-Identifier: Apache-2.0
"""I15: push-to-talk. Speech becomes text; the gateway never acts, approves or stores the audio."""

from base64 import b64encode
from io import BytesIO
import os
import tempfile
import wave

import httpx
import pytest

from onemind_core.builtin_apps.recorder.whisper import RecorderSettings, Transcriber
from onemind_core.routers.voice import PATH, build_prompt

from conftest import action_body
from files_support import ADULT, AGENT, OWNER, fc, files_root, files_settings  # noqa: F401


KEY = {**OWNER, "Idempotency-Key": "voice-test"}


def wav():
    out = BytesIO()
    with wave.open(out, "wb") as stream:
        stream.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        stream.writeframes(bytes(3200))
    return out.getvalue()


def body(audio=None, labels=("Restart Nextcloud",)):
    return {"audio_base64": b64encode(audio or wav()).decode(), "labels": list(labels)}


def listing(root):
    return sorted(os.path.join(d, f) for d, _, files in os.walk(root) for f in files)


def test_speech_comes_back_as_text_with_a_prompt_built_from_the_palette(fc, monkeypatch):
    seen = {}

    def speech(name, file, prompt=None):
        seen.update(name=name, audio=file.read(), prompt=prompt)
        return "  restart   nextcloud\nnow "

    monkeypatch.setattr(fc.app.state.recorder_transcriber, "transcript", speech)
    response = fc.post(PATH, headers=KEY, json=body(labels=["Restart Nextcloud", "Open Files", "Open Files"]))
    assert response.status_code == 200, response.text
    assert response.json() == {"text": "restart nextcloud now"}  # text only, nothing to approve or run
    assert seen["name"] == "voice.wav" and seen["audio"] == wav()
    assert seen["prompt"] == "OneMind commands: Restart Nextcloud, Open Files"


def test_the_audio_is_never_written_to_disk(fc, monkeypatch, settings):
    monkeypatch.setattr(fc.app.state.recorder_transcriber, "transcript", lambda name, file, prompt=None: file.read() and "open files")
    data = settings.audit_path.parent
    before = {n for n in listing(data) if not n.endswith(".log")}
    monkeypatch.setattr(tempfile, "NamedTemporaryFile", lambda *a, **k: pytest.fail("audio went to a temp file"))
    monkeypatch.setattr(tempfile, "TemporaryFile", lambda *a, **k: pytest.fail("audio went to a temp file"))
    assert fc.post(PATH, headers=KEY, json=body()).json() == {"text": "open files"}
    assert {n for n in listing(data) if not n.endswith(".log")} == before


def test_the_worker_receives_the_prompt_and_a_missing_worker_is_a_clear_503(fc):
    assert fc.post(PATH, headers=KEY, json=body()).json()["reason"] == "engine_unavailable"
    sent = []

    def handler(request: httpx.Request):
        sent.append(request.content)
        return httpx.Response(200, json={"text": "stop"})

    t = Transcriber(RecorderSettings(whisper_origin="http://127.0.0.1:9"), httpx.MockTransport(handler))
    assert t.transcript("voice.wav", BytesIO(wav()), "OneMind commands: Stop") == "stop"
    assert b'name="prompt"' in sent[0] and b"OneMind commands: Stop" in sent[0]
    sent.clear()
    t.transcript("voice.wav", BytesIO(wav()))
    assert b'name="prompt"' not in sent[0]


def test_only_a_signed_in_person_with_real_audio_can_use_it(fc):
    assert fc.post(PATH, json=body()).status_code == 401
    assert fc.post(PATH, headers={**AGENT, "Idempotency-Key": "v"}, json=body()).status_code == 403
    assert fc.post(PATH, headers=KEY, json=body(b"not audio at all")).json()["reason"] == "invalid_audio"
    assert fc.post(PATH, headers=KEY, json={"audio_base64": "!!!notbase64!!!", "labels": []}).status_code == 422
    big = b"RIFF" + bytes(4) + b"WAVE" + bytes(2 * 1024 * 1024)
    assert fc.post(PATH, headers=KEY, json=body(big)).status_code in (413, 422)


def test_a_spoken_request_waits_for_a_person_and_voice_cannot_approve(client, clock, settings):
    body = {**action_body(clock), "input": "voice"}
    filed = client.post("/v1/actions", headers=KEY, json=body)
    assert filed.status_code == 201, filed.text
    action = filed.json()
    assert action["state"] == "awaiting_approval"  # a spoken request is not approved by being spoken
    approve = f"/v1/actions/{action['id']}/approve"
    assert client.post(approve, headers=OWNER, json={"input": "voice"}).status_code == 403  # no spoken way to approve
    assert client.post(approve, headers=OWNER, json={"input": "gesture"}).json()["reason"] == "approval_not_by_voice"
    assert client.get(f"/v1/actions/{action['id']}", headers=OWNER).json()["state"] == "awaiting_approval"
    assert client.post(approve, headers=OWNER, json={"input": "touch"}).status_code == 200  # a screen tap still works
    log = settings.audit_path.read_text()
    assert '"action.input"' in log and '"input": "voice"' in log.replace('"input":"voice"', '"input": "voice"')
    assert client.post("/v1/actions", headers=OWNER, json={**action_body(clock, key="k2"), "input": "telepathy"}).status_code == 422


def test_build_prompt_drops_control_characters_and_stays_short():
    assert build_prompt(["a\nb", "c"]) == "OneMind commands: a b, c"
    assert len(build_prompt([f"{i:02}" + "x" * 78 for i in range(50)])) == 600
