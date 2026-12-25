# SPDX-License-Identifier: Apache-2.0
"""The permission rule book, checked over every combination instead of examples.

The expected answers come from permission_oracle.py, which is written from the decisions and imports nothing from
the gateway. The full raw walk (about 48 million combinations) is a script: `python tests/permission_enumerate.py raw`.
"""

from __future__ import annotations

import itertools

import pytest

from onemind_core.automation.registry import RISKS
from onemind_core.permissions import decide as rulebook
from onemind_core.permissions.floor import GRANTS_ACCESS
from onemind_core.taint import ACCEPTABLE_RISK_TYPES
from permission_enumerate import (BOOLS, DENY_CLASSES, KIND_CLASSES, MODE_CLASSES, RISK_CLASSES, RULE_CLASSES,
                                  TYPE_CLASSES, Facts, UnexpectedYes, decide, members, raw, reachable, run, wrong)
import permission_enumerate
import permission_oracle as oracle


def _clean(result: dict) -> None:
    assert result["mismatches"] == 0, result["first_mismatches"]
    assert [p for p in result["properties"] if p["broken"]] == []


def test_every_reachable_combination_answers_as_the_decisions_say():
    result = run("reachable", reachable()).to_json()
    _clean(result)
    # Every kind of answer was seen, and every rule was really put to the test (scope is checked on the raw set:
    # the gateway's request paths refuse a missing scope before the rule book runs).
    assert set(result["outcomes"]) == {"approve", "wait", "refuse"}
    idle = {p["name"] for p in result["properties"] if not p["exercised"]}
    assert idle == {"a missing scope refuses"}


def test_every_member_of_each_class_answers_as_the_decisions_say():
    result = run("members", members()).to_json()
    _clean(result)
    assert all(p["exercised"] for p in result["properties"])


def test_the_fast_raw_walk_is_the_same_check():
    """The raw walk refills one Facts object; on its first groups it must match building each one normally."""
    groups = 24
    fast = raw(limit=groups)
    _clean(fast)
    outer = itertools.islice(itertools.product(KIND_CLASSES, TYPE_CLASSES, RISK_CLASSES, MODE_CLASSES, DENY_CLASSES,
                                               RULE_CLASSES), groups)
    cells = list(itertools.product((False, True), repeat=len(BOOLS)))
    slow = run("slow", (Facts(principal="x:y", kind=k, action_type=t, risk=r, mode=m, deny=d, rule=u,
                              **dict(zip(BOOLS, c, strict=True)))
                        for (k, t, r, m, d, u) in outer for c in cells)).to_json()
    for key in ("combinations", "outcomes", "reasons", "properties"):
        assert fast[key] == {**slow, "outcomes": {**dict.fromkeys(("approve", "wait", "refuse"), 0), **slow["outcomes"]}}[key]


def test_each_property_reads_only_the_facts_it_declares():
    """The raw walk reuses a condition's answer for facts it does not declare, so an undeclared one would hide cells."""
    names = ("kind", "action_type", "risk", "mode", "deny", "rule")
    values = dict(zip(names, (KIND_CLASSES, TYPE_CLASSES, RISK_CLASSES, MODE_CLASSES, DENY_CLASSES, RULE_CLASSES), strict=True))
    cells = [{b: False for b in BOOLS}, {b: True for b in BOOLS}, *({**dict.fromkeys(BOOLS, False), b: True} for b in BOOLS)]
    for p in oracle.PROPERTIES:
        free = [n for n in names if n not in p.reads]
        for read in itertools.product(*(values[n] for n in p.reads)):
            for cell in cells:
                seen = {bool(p.when(Facts(principal="x", **dict(zip(p.reads, read, strict=True)),
                                          **dict(zip(free, rest, strict=True)), **cell)))
                        for rest in itertools.product(*(values[n] for n in free))}
                assert len(seen) == 1, (p.name, read, cell)


def test_the_lists_typed_out_in_the_oracle_are_the_lists_the_gateway_uses():
    """A list that grows or shrinks in the gateway must be agreed in the oracle too."""
    assert set(oracle.GIVES_ACCESS) == GRANTS_ACCESS and len(oracle.GIVES_ACCESS) == len(GRANTS_ACCESS)
    assert set(oracle.KNOWN_RISKS) == set(RISKS)
    assert set(oracle.KNOWN_MODES) == set(rulebook.MODES)
    assert set(oracle.RULES_APPLY_IN) == rulebook.RULE_MODES
    assert set(oracle.RISK_MAY_BE_ACCEPTED_FOR) == ACCEPTABLE_RISK_TYPES


def test_every_fact_is_covered_by_the_walk():
    """A new fact added to the rule book fails here until the walk includes it."""
    walked = {*BOOLS, "principal", "kind", "action_type", "risk", "mode", "deny", "rule"}
    assert set(Facts.__dataclass_fields__) == walked


BREAKS = [
    # (what a wrong rule book would do, the facts that show it)
    ("a floor item approved", {"physical": True}),
    ("a deny ignored", {"deny": "den_1"}),
    ("locked ignored", {"mode": "locked"}),
    ("a stop ignored", {"agents_stopped": True}),
    ("an untrusted clock ignored", {"clock_trusted": False}),
]


@pytest.mark.parametrize("what, change", BREAKS, ids=[b[0] for b in BREAKS])
def test_the_check_would_notice_a_broken_rule_book(monkeypatch, what, change):
    """The proof can fail: a rule book that says yes to `change` is stopped at once."""
    real = rulebook.decide

    def broken(f):
        hit = all(getattr(f, k) == v for k, v in change.items())
        return rulebook.Decision("approve", "rule", 10, via="policy:*") if hit else real(f)

    monkeypatch.setattr(permission_enumerate, "decide", broken)
    with pytest.raises(UnexpectedYes):
        run("broken", reachable())


def test_the_principal_name_never_changes_the_answer():
    f = {"kind": "agent", "action_type": "app.restart", "risk": "write", "rule": "policy:*"}
    assert {decide(Facts(principal=p, **f)) for p in ("agent:x", "person:owner", "", "agent:owner")} == {
        decide(Facts(principal="agent:x", **f))}
    assert wrong(Facts(principal="agent:x", **f)) is None
