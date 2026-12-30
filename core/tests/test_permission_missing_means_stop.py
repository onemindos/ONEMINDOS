# SPDX-License-Identifier: Apache-2.0
"""WO-02: a missing part of the gateway counts as stopped. The cases beside the proof's own gap 1 to 4 tests.

Every yes/no fact has a strict answer. These tests check that a fact nobody wired in, a lookup that answers
nothing (or something that is not true or false) and a missing service all give it, and that a plain answer
still counts as what it says.
"""

from __future__ import annotations

import pytest

from onemind_core.permissions.engine import PermissionEngine
from permission_proof_kit import (AGENT_P, AUTOMATION_P, PHYSICAL, WRITE, answer, no_network, recorder,
                                  rule, yes_to_everything)  # noqa: F401
from test_automation import auto_settings, client  # noqa: F401

fire = pytest.mark.rules_may_fire

# the fact, its strict answer, who asks, what they ask for
FACTS = (("agents_stopped", True, AGENT_P, WRITE), ("automation_paused", True, AUTOMATION_P, WRITE),
         ("motion_lockout", True, AGENT_P, PHYSICAL), ("floor_settings_on", False, AGENT_P, WRITE),
         ("owner_passkey", False, AGENT_P, WRITE), ("licence_green", False, AGENT_P, WRITE))


def _facts(engine, who, type_):
    return engine.facts({"id": who.id, "kind": who.kind}, type_, {}, "write", physical=type_ == PHYSICAL)


@pytest.mark.parametrize("name, strict, who, type_", FACTS)
def test_every_starting_value_of_a_new_engine_is_the_strict_one(client, name, strict, who, type_):
    wired = client.app.state.permissions
    f = _facts(PermissionEngine(wired.denies, wired.clock_guard, wired.audit), who, type_)
    assert getattr(f, name) is strict
    assert (f.mode, f.accepted, f.tainted, f.exposed) == ("ask", False, True, True)


@pytest.mark.parametrize("empty", (None, "", 0, [], "off", 1), ids=repr)
@pytest.mark.parametrize("name, strict, who, type_", FACTS)
def test_an_answer_that_is_not_true_or_false_is_the_strict_one(client, monkeypatch, name, strict, who, type_, empty):
    engine = client.app.state.permissions
    monkeypatch.setattr(engine, name, lambda *_: empty)
    assert getattr(_facts(engine, who, type_), name) is strict


@pytest.mark.parametrize("name, strict, who, type_", FACTS)
def test_a_plain_answer_counts_as_what_it_says(client, monkeypatch, name, strict, who, type_):
    engine = client.app.state.permissions
    for said in (True, False):
        monkeypatch.setattr(engine, name, lambda *_, said=said: said)
        assert getattr(_facts(engine, who, type_), name) is said


@fire
def test_a_missing_automation_service_counts_as_paused(client, clock, recorder):
    """The twin of gap 2. The rule store goes wrong too, so only the pause can hold the request back."""
    yes_to_everything(client)
    assert answer(client, clock, who=AUTOMATION_P) == "succeeded"
    client.app.state.automation = None
    assert answer(client, clock, who=AUTOMATION_P) == "refused"
    assert len(recorder.ran) == 1


@fire
def test_a_missing_outside_text_ledger_counts_as_outside_text(client, clock, recorder):
    """Nobody can say what the requester read, so the request waits as if it had read something (rule 17)."""
    rule(client, clock)
    assert answer(client, clock) == "succeeded"
    client.app.state.permissions.taint = None
    assert answer(client, clock) == "awaiting_approval"
    assert len(recorder.ran) == 1


@fire
def test_without_the_engine_even_a_rule_store_that_says_yes_approves_nothing(client, clock, recorder):
    """The twin of gap 4: the action service itself holds the request, not the rule store."""
    yes_to_everything(client)
    client.app.state.actions.permissions = None
    assert answer(client, clock) == "awaiting_approval"
    assert answer(client, clock, who=AUTOMATION_P) == "awaiting_approval"
    assert recorder.ran == []
