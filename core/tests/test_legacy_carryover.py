# SPDX-License-Identifier: Apache-2.0
"""X4 / P4: a Legacy conversation goes on past 5 turns with a box-made recap, and the box can read an answer aloud."""
import json
import stat

import pytest

from conftest import ADULT, OWNER, make_client
from onemind_core.legacy.model import LegacySettings
from test_legacy_runtime import FakeModel, events, legacy, turn  # noqa: F401  (the fixture)

SPEAK = "/v1/legacy/speak"


def ask(client, prompt, key, **extra):
    return events(turn(client, {"prompt": prompt, **extra}, key=key))


def fill(client, model, count=5):
    model.frames = [[{"content": f"Answer {n}."}] for n in range(count + 3)]
    first = ask(client, "Question 0", "k0")
    cid = first[-1]["conversation_id"]
    for n in range(1, count):
        ask(client, f"Question {n}", f"k{n}", conversation_id=cid)
    return cid


def test_sixth_turn_still_refused_without_a_carry_over(legacy):
    client, model = legacy
    cid = fill(client, model)
    refused = turn(client, {"prompt": "One more", "conversation_id": cid}, key="k6")
    assert refused.status_code == 409
    assert "Start another" in refused.text


def test_continue_from_starts_a_linked_conversation_with_a_recap_and_loses_nothing(legacy):
    client, model = legacy
    old = fill(client, model)
    reply = ask(client, "Where were we?", "k6", continue_from=old)
    kinds = [e["type"] for e in reply]
    assert kinds[0] == "carried" and kinds[-1] == "done"
    assert reply[0]["carried_from"] == old
    assert "You asked: Question 0 | Legacy said: Answer 0." in reply[0]["text"]
    assert "Question 4" in reply[0]["text"]
    new = reply[-1]["conversation_id"]
    assert new != old
    sent = model.calls[-1][0]
    assert any(m["role"] == "system" and "Question 3" in m["content"] for m in sent)
    assert sent[-1] == {"role": "user", "content": "Where were we?"}
    # the old conversation is untouched, and the new one keeps going on its own
    records = client.get("/v1/builtin-apps/legacy/records", headers=OWNER).json()
    saved = {r["id"]: json.loads(client.get(f"/v1/builtin-apps/legacy/records/{r['id']}", headers=OWNER).json()["body"])
             for r in records}
    assert len(saved[old]["turns"]) == 5 and "carried" not in saved[old]
    assert len(saved[new]["turns"]) == 1 and saved[new]["carried"]["from"] == old
    follow = ask(client, "And then?", "k7", conversation_id=new)
    assert follow[0]["type"] == "carried" and follow[-1]["conversation_id"] == new


def test_a_repeated_carry_over_turn_replays_without_asking_the_model_again(legacy):
    client, model = legacy
    old = fill(client, model)
    first = ask(client, "Where were we?", "k6", continue_from=old)
    calls = len(model.calls)
    again = ask(client, "Where were we?", "k6", continue_from=old)
    assert len(model.calls) == calls
    assert [e["type"] for e in again] == ["carried", "sources", "text", "done"]
    assert again[-1]["conversation_id"] == first[-1]["conversation_id"]


def test_carry_over_cannot_read_someone_elses_or_a_missing_conversation(legacy):
    client, model = legacy
    old = fill(client, model)
    other = turn(client, {"prompt": "Peek", "continue_from": old}, key="peek", credential=ADULT)
    assert other.status_code == 404
    missing = turn(client, {"prompt": "Peek", "continue_from": "00000000-0000-4000-8000-000000000000"}, key="gone")
    assert missing.status_code == 404
    both = turn(client, {"prompt": "x", "continue_from": old, "conversation_id": old}, key="both")
    assert both.status_code == 422


@pytest.fixture
def voice(settings, clock, executor, tmp_path):
    engine = tmp_path / "fake-espeak"
    engine.write_text("#!/bin/sh\nif [ \"$1\" != \"--stdout\" ]; then exit 3; fi\n"
                      "for last; do :; done\nprintf 'RIFF....WAVEfmt %s' \"$last\"\n")
    engine.chmod(engine.stat().st_mode | stat.S_IXUSR)
    sections = {**settings.sections, "legacy": LegacySettings(model="fake-model", speech_engine=str(engine))}
    with make_client(settings, clock, executor, sections=sections) as client:
        yield client


def test_speak_returns_audio_made_by_the_engine(voice):
    reply = voice.post(SPEAK, headers=OWNER, json={"text": "Good morning"})
    assert reply.status_code == 200, reply.text
    assert reply.headers["content-type"] == "audio/wav"
    assert reply.content.startswith(b"RIFF") and reply.content.endswith(b"Good morning")
    # the words are passed after "--", so a leading dash is never an option
    dash = voice.post(SPEAK, headers=OWNER, json={"text": "-s 999"})
    assert dash.status_code == 200 and dash.content.endswith(b"-s 999")


def test_speak_is_refused_honestly_with_no_engine_and_for_bad_input(legacy, voice):
    client, _ = legacy
    none = client.post(SPEAK, headers=OWNER, json={"text": "Hello"})
    assert none.status_code == 503 and "no voice engine" in none.text
    assert voice.post(SPEAK, headers=OWNER, json={"text": "   "}).status_code == 422
    assert voice.post(SPEAK, headers=OWNER, json={"text": "x" * 2001}).status_code == 422
    assert voice.post(SPEAK, json={"text": "Hello"}).status_code == 401


def test_the_speech_engine_setting_only_takes_espeak_or_an_absolute_path():
    LegacySettings(speech_engine="espeak-ng").validate()
    LegacySettings(speech_engine="/usr/bin/espeak-ng").validate()
    with pytest.raises(ValueError):
        LegacySettings(speech_engine="rm").validate()
