# SPDX-License-Identifier: Apache-2.0
"""An accepted password is recognized between two looks of the watcher, and nothing else counts as one.

The real gateway and watcher in process, with a stand-in seat, clock and lock."""

import builtins
from types import SimpleNamespace

import pytest

from test_deadline_receipt_review import Look
from test_lock_request_answer import ask
from test_lock_request_exact import number
from test_screen_sign_in import box  # noqa: F401 - pytest fixture


def cached_owner(box, tmp_path, monkeypatch):
    look = Look(box, tmp_path, monkeypatch)
    look.at(101)
    ask(box)
    look.keeper_status = None

    def spawn(argv, env):
        look.spawn(argv, env)
        return SimpleNamespace(poll=lambda: look.keeper_status)

    look.cover.follow(spawn, lambda: [], look.conf)
    look.sample(104)
    assert look.started == [104]
    return look


@pytest.mark.parametrize("first_answered", [True, False], ids=["two-completions", "unrelated-receipt"])
def test_distinct_lineages_between_looks(box, tmp_path, monkeypatch, first_answered):
    look = cached_owner(box, tmp_path, monkeypatch)
    old = number(look.request)
    look.at(105)
    if first_answered:
        look.accept()
    else:
        look.request.unlink()  # fault against the test fixture, with no accepted answer for A
    assert not look.request.exists()
    look.at(106)
    ask(box)
    assert number(look.request) != old
    assert look.request.read_text().splitlines()[0].split()[3] != old  # B really starts a new lineage
    look.accept()
    assert not look.request.exists()

    look.sample(107)
    look.sample(151)
    assert look.clock.ends == ([] if first_answered else [151])
    assert look.started == [104]


@pytest.mark.parametrize("authenticated", [True, False], ids=["exact-answer", "departure-only"])
def test_actual_reader_error_under_cover_preserves_request_identity(box, tmp_path, monkeypatch, authenticated):
    look = cached_owner(box, tmp_path, monkeypatch)
    look.clock.locked = True
    failures = []

    def unreadable(path, *args, **kwargs):
        if path == str(look.request):
            failures.append(path)
            raise OSError("synthetic read failure")
        return builtins.open(path, *args, **kwargs)

    with monkeypatch.context() as patched:
        patched.setattr(look.clock.disp, "open", unreadable, raising=False)
        look.sample(107)
    assert failures and look.clock.ends == []

    look.at(108)
    if authenticated:
        look.accept()
    else:
        look.request.unlink()
    assert not look.request.exists()
    look.clock.locked = False
    look.keeper_status = 0
    look.sample(109)
    assert look.clock.ends == [], "a transient failed read must not shorten the cached cutoff"
    look.sample(151)
    assert look.clock.ends == ([] if authenticated else [151])
    assert look.started == ([104] if authenticated else [104, 109])


@pytest.mark.parametrize("authenticated", [True, False], ids=["accepted-B", "pending-B"])
def test_replacement_between_request_and_receipt_reads_at_cutoff(box, tmp_path, monkeypatch, authenticated):
    look = cached_owner(box, tmp_path, monkeypatch)
    old = number(look.request)
    read_answer = look.clock.disp.lock_answer
    replacements = []

    def transition_before_receipt(conf):
        if not replacements:
            ask(box)
            replacements.append(number(look.request))
            assert replacements[0] != old
            if authenticated:
                look.accept()
        return read_answer(conf)

    with monkeypatch.context() as patched:
        patched.setattr(look.clock.disp, "lock_answer", transition_before_receipt)
        look.sample(151)
    assert len(replacements) == 1
    assert look.request.exists() == (not authenticated)
    assert look.clock.ends == ([] if authenticated else [151])
    assert look.started == [104]


def test_higher_revision_without_exact_link_does_not_answer_missing_request(box, tmp_path, monkeypatch):
    look = cached_owner(box, tmp_path, monkeypatch)
    current = number(look.request)
    boot = look.request.read_text().splitlines()[0].split()[1]
    look.request.unlink()
    look.answer.write_text(f"answered {boot} 100\n{current} {'2' * 32}\n")
    look.sample(151)
    assert look.clock.ends == [151]


@pytest.mark.parametrize("completed", [8, 9])
def test_receipt_retention_boundary(box, tmp_path, monkeypatch, completed):
    look = cached_owner(box, tmp_path, monkeypatch)
    original = number(look.request)
    look.at(105)
    look.accept()
    for _ in range(completed - 1):
        ask(box)
        look.accept()
    assert not look.request.exists()
    receipt = look.answer.read_text()
    assert len(receipt.splitlines()) == min(completed, 8) * 2
    assert (original in receipt) == (completed == 8)
    look.sample(151)
    assert look.clock.ends == ([] if completed == 8 else [151])


@pytest.mark.parametrize("replacements", [8, 9])
def test_exact_predecessor_retention_boundary(box, tmp_path, monkeypatch, replacements):
    look = cached_owner(box, tmp_path, monkeypatch)
    original = number(look.request)
    look.at(105)
    for _ in range(replacements):
        ask(box)
    header = look.request.read_text().splitlines()[0]
    predecessors = header.split(" via ")[1].split(",")
    assert len(predecessors) == 8
    assert (original in predecessors) == (replacements == 8)
    look.accept()
    look.sample(151)
    assert look.clock.ends == ([] if replacements == 8 else [151])


def test_uninterrupted_unanswered_replacements_cannot_postpone_cutoff(box, tmp_path, monkeypatch):
    look = cached_owner(box, tmp_path, monkeypatch)
    read_answer = look.clock.disp.lock_answer
    replacements = []

    def replace_on_every_read(conf):
        ask(box)
        replacements.append(number(look.request))
        return read_answer(conf)

    with monkeypatch.context() as patched:
        patched.setattr(look.clock.disp, "lock_answer", replace_on_every_read)
        look.sample(150)
        assert look.clock.ends == []
        look.sample(151)
    assert len(set(replacements)) == 4
    assert look.clock.ends == [151]
    assert look.started == [104]
