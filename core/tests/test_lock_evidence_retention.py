# SPDX-License-Identifier: Apache-2.0
"""Accepted passwords stay on record, and a deadline that was seen stays as it was."""

from pathlib import Path

import pytest

from test_lock_completion_continuity import cached_owner
from test_lock_request_answer import ask
from test_lock_request_exact import number
from test_screen_sign_in import box  # noqa: F401 - pytest fixture


@pytest.mark.parametrize("a_evidence", ["temporarily-inaccessible", "missing", "malformed"])
def test_writer_does_not_discard_answer_evidence_when_recording_b(box, tmp_path, monkeypatch, a_evidence):
    look = cached_owner(box, tmp_path, monkeypatch)
    a = number(look.request)
    look.at(105)
    if a_evidence == "missing":
        look.request.unlink()  # synthetic loss of an unanswered A
        assert not look.answer.exists()
        prior = None
    else:
        look.accept()
        assert not look.request.exists()
        assert a in look.answer.read_text()
        if a_evidence == "malformed":
            look.answer.write_text(look.answer.read_text() + "malformed trailing data\n")
        prior = look.answer.read_bytes()

    look.at(106)
    ask(box)
    b = number(look.request)
    assert b != a and look.request.read_text().splitlines()[0].split()[3] != a
    pending_b = look.request.read_bytes()
    look.at(107)
    real_open = Path.open
    opened = []

    def writer_open(path, *args, **kwargs):
        if path == look.answer and not opened:
            opened.append(path)
            raise OSError("synthetic writer-only receipt read fault")
        return real_open(path, *args, **kwargs)

    if a_evidence == "temporarily-inaccessible":
        with monkeypatch.context() as patched:
            patched.setattr(Path, "open", writer_open)
            look.accept()  # authentication succeeds even if the answer cannot yet be recorded
        assert opened == [look.answer]
    else:
        look.accept()

    if prior is not None:
        assert look.answer.read_bytes() == prior
        assert look.request.read_bytes() == pending_b
    if a_evidence == "temporarily-inaccessible":
        look.at(108)
        look.accept()  # retry the same exact authenticated B after the read becomes available
        assert not look.request.exists()
        assert a in look.answer.read_text() and b in look.answer.read_text()
    elif a_evidence == "missing":
        assert not look.request.exists()
        assert b in look.answer.read_text()

    if a_evidence != "malformed":
        look.sample(151)
        assert look.clock.ends == ([151] if a_evidence == "missing" else [])


@pytest.mark.parametrize("authenticated_d", [True, False], ids=["linked-D-answer", "D-lost-without-proof"])
def test_completed_a_cannot_erase_independent_b_seen_in_two_inconsistent_reads(box, tmp_path, monkeypatch, authenticated_d):
    look = cached_owner(box, tmp_path, monkeypatch)
    a = number(look.request)
    look.at(105)
    look.accept()
    assert not look.request.exists()

    look.at(106)
    ask(box)
    b = number(look.request)
    assert b != a
    assert look.request.read_text().splitlines()[0].split()[3] == b
    replacements = []
    read_answer = look.clock.disp.lock_answer

    def replace_during_read(conf):
        ask(box)
        replacements.append(number(look.request))
        return read_answer(conf)

    with monkeypatch.context() as patched:
        patched.setattr(look.clock.disp, "lock_answer", replace_during_read)
        look.sample(106)
    assert len(replacements) == len(set(replacements)) == 2
    assert b not in replacements
    assert number(look.request) == replacements[-1]
    assert look.request.read_text().splitlines()[0].split()[3] == b
    assert look.clock.ends == []

    look.at(107)
    if authenticated_d:
        look.accept()
        assert b in look.answer.read_text() and replacements[-1] in look.answer.read_text()
    else:
        look.request.unlink()  # synthetic loss of D with only the unrelated A proof remaining
        assert b not in look.answer.read_text() and a in look.answer.read_text()
    assert not look.request.exists()
    look.sample(151)
    look.sample(155)
    assert look.clock.ends == []
    look.sample(156)
    assert look.clock.ends == ([] if authenticated_d else [156])


def test_failed_atomic_answer_publish_keeps_exact_request_for_retry(box, tmp_path, monkeypatch):
    from onemind_core.identity import screenlock

    look = cached_owner(box, tmp_path, monkeypatch)
    a = number(look.request)
    look.at(105)
    look.accept()
    prior = look.answer.read_bytes()
    look.at(106)
    ask(box)
    pending = look.request.read_bytes()
    b = number(look.request)
    publish = screenlock.os.replace
    failed_publications = []

    def fail_answer_replace(source, destination):
        if Path(destination) == look.answer:
            failed_publications.append(destination)
            raise OSError("synthetic failed receipt publish")
        return publish(source, destination)

    with monkeypatch.context() as patched:
        patched.setattr(screenlock.os, "replace", fail_answer_replace)
        look.accept()
    assert failed_publications == [look.answer]
    assert look.request.read_bytes() == pending
    assert look.answer.read_bytes() == prior
    look.accept()
    assert not look.request.exists()
    assert a in look.answer.read_text() and b in look.answer.read_text()
    look.sample(151)
    assert look.clock.ends == []
