# SPDX-License-Identifier: Apache-2.0
from base64 import b64encode
from io import BytesIO
import wave

from files_support import ADULT, AGENT, OWNER, fc, files_root, files_settings  # noqa: F401

PATH = "/v1/dictation"


def clip():
    out = BytesIO()
    with wave.open(out, "wb") as stream:
        stream.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        stream.writeframes(bytes(3200))
    return b64encode(out.getvalue()).decode()


def test_status_is_honest_when_the_box_has_no_speech_engine(fc):
    body = fc.get(PATH, headers=OWNER).json()
    assert body["state"] == "not_set_up" and body["engine_configured"] is False
    assert body["active_model"] is None and body["kit"] == "speech-kit"
    assert body["models"] and all(not m["installed"] and not m["active"] for m in body["models"])
    assert all(m["size_mb"] > 0 for m in body["models"])
    assert fc.get(PATH, headers=AGENT).status_code == 403
    refused = fc.post(PATH + "/transcribe", headers=OWNER, json={"audio": clip()})
    assert refused.status_code == 503 and refused.json()["reason"] == "engine_unavailable"
    assert fc.get(PATH + "/history", headers=OWNER).json() == []


def test_bad_clips_are_refused_before_the_engine(fc):
    assert fc.post(PATH + "/transcribe", headers=OWNER, json={"audio": ""}).status_code == 422
    bad = fc.post(PATH + "/transcribe", headers=OWNER, json={"audio": b64encode(b"not audio at all").decode()})
    assert bad.status_code == 422 and bad.json()["reason"] == "invalid_audio"


def test_dictation_is_saved_as_a_private_record_and_listed_newest_first(fc, monkeypatch):
    monkeypatch.setattr(fc.app.state.dictation_transcriber, "origin", "http://127.0.0.1:1")
    spoken = iter(["First [thought]", "Second thought"])
    monkeypatch.setattr(fc.app.state.dictation_transcriber, "transcript", lambda name, file: next(spoken))
    first = fc.post(PATH + "/transcribe", headers=OWNER, json={"audio": clip()})
    assert first.status_code == 200, first.text
    assert first.json()["text"] == "First [thought]" and first.json()["record_id"]
    unsaved = fc.post(PATH + "/transcribe", headers=OWNER, json={"audio": clip(), "save": False})
    assert unsaved.json() == {"text": "Second thought", "record_id": None}
    history = fc.get(PATH + "/history", headers=OWNER).json()
    assert [row["text"] for row in history] == ["First [thought]"]
    note = fc.get(f"/v1/builtin-apps/notes/records/{first.json()['record_id']}", headers=OWNER).json()
    assert note["tags"] == ["dictation"]
    assert fc.get(PATH + "/history", headers=ADULT).json() == []
    assert "First" not in fc.app.state.gateway.settings.audit_path.read_text()


def test_a_retried_dictation_with_the_same_key_files_one_note(fc, monkeypatch):
    monkeypatch.setattr(fc.app.state.dictation_transcriber, "origin", "http://127.0.0.1:1")
    runs = []
    monkeypatch.setattr(fc.app.state.dictation_transcriber, "transcript", lambda name, file: runs.append(1) or "Buy [milk]")
    headers = {**OWNER, "Idempotency-Key": "dictation-1"}
    first = fc.post(PATH + "/transcribe", headers=headers, json={"audio": clip()})
    again = fc.post(PATH + "/transcribe", headers=headers, json={"audio": clip()})
    assert first.status_code == again.status_code == 200
    assert again.json() == first.json() == {"text": "Buy [milk]", "record_id": first.json()["record_id"]}
    assert again.headers["OneMind-Idempotent-Replay"] == "true" and len(runs) == 1
    assert len(fc.get(PATH + "/history", headers=OWNER).json()) == 1
    other = fc.post(PATH + "/transcribe", headers={**OWNER, "Idempotency-Key": "dictation-2"}, json={"audio": clip()})
    assert other.json()["record_id"] != first.json()["record_id"]
    assert len(fc.get(PATH + "/history", headers=OWNER).json()) == 2


def test_only_installed_models_can_be_chosen_and_only_by_the_owner(fc):
    missing = fc.put(PATH + "/model", headers=OWNER, json={"id": "whisper-base.en"})
    assert missing.status_code == 409 and missing.json()["reason"] == "model_not_installed"
    assert fc.put(PATH + "/model", headers=OWNER, json={"id": "nope"}).status_code == 404
    assert fc.put(PATH + "/model", headers=ADULT, json={"id": "whisper-base.en"}).status_code == 403


def test_a_clip_that_claims_another_format_is_refused(fc):
    wrong = fc.post(PATH + "/transcribe", headers=OWNER, json={"audio": clip(), "format": "m4a"})
    assert wrong.status_code == 422 and wrong.json()["reason"] == "invalid_audio"


def test_model_choice_is_not_offered_while_the_engine_ignores_it(fc):
    # The whisper worker's model is fixed by its own setting and no speech kit ships models (alpha truth batch):
    # the status says the choice is not available and why, and never sends people to a Market kit that does not exist.
    body = fc.get(PATH, headers=OWNER).json()
    assert body["model_choice"]["available"] is False
    assert "not available on this box yet, because" in body["model_choice"]["reason"]
    assert "Market" not in body["message"]


def test_a_running_engine_is_ready_without_a_chosen_model(fc, monkeypatch):
    # The engine transcribes with its own model, so "no model chosen" must not hide a dictation key that works.
    monkeypatch.setattr(fc.app.state.dictation_transcriber, "origin", "http://127.0.0.1:1")
    body = fc.get(PATH, headers=OWNER).json()
    assert body["state"] == "ready" and body["active_model"] is None


def test_choosing_an_installed_model_is_refused_because_the_worker_would_ignore_it(settings, clock, executor, files_settings, tmp_path):
    # An installed model used to be saved to a file nothing reads and answered as a success.
    from dataclasses import replace

    from fastapi.testclient import TestClient

    from onemind_core.app import create_app
    from onemind_core.routers.dictation import DictationSettings
    (tmp_path / "ggml-base.en.bin").write_bytes(b"x")
    s = replace(settings, sections={**settings.sections, "files": files_settings,
                                    "dictation": DictationSettings(models_dir=tmp_path)})
    with TestClient(create_app(s, clock=clock, executor=executor)) as c:
        status = c.get(PATH, headers=OWNER).json()
        assert [m["installed"] for m in status["models"]].count(True) == 1 and not any(m["active"] for m in status["models"])
        refused = c.put(PATH + "/model", headers=OWNER, json={"id": "whisper-base.en"})
        assert refused.status_code == 409 and refused.json()["reason"] == "model_choice_unavailable"
        assert not any(m["active"] for m in c.get(PATH, headers=OWNER).json()["models"])
