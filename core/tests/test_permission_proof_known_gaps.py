# SPDX-License-Identifier: Apache-2.0
"""Baseline failures of the permission proof, kept as ordinary failing tests (no xfail, no skip).

Each one states what the decisions ask for, and fails on today's code. None was reached through a normally started
gateway unless its docstring says so. See docs/redirection/phase-0/permission-rules-proof.md for what each means.
"""

from __future__ import annotations

from datetime import timedelta

import pytest

from onemind_core.auth import Principal
from onemind_core.errors import ApiError
from onemind_core.permissions.engine import PermissionEngine
from permission_proof_kit import (AGENT_P, AUTOMATION_P, OWNER_P, PHYSICAL, WRITE, answer, ask, no_network, recorder,
                                  rule)  # noqa: F401
from test_automation import auto_settings, client, install, svc  # noqa: F401

fire = pytest.mark.rules_may_fire


@fire
def test_gap_1_an_engine_whose_lookups_were_never_set_does_not_approve(client, clock, recorder):
    """Rule 10, startup. A new PermissionEngine answers "not stopped, passkey present, mode auto" until it is wired."""
    rule(client, clock)
    wired = client.app.state.permissions
    client.app.state.actions.permissions = PermissionEngine(wired.denies, wired.clock_guard, wired.audit)
    assert answer(client, clock) in ("refused", "awaiting_approval")
    assert recorder.ran == []


@fire
def test_gap_2_a_missing_stop_service_counts_as_stopped(client, clock, recorder):
    """Rules 10 and 24, wiring. routers/permissions.py reads a missing `agent_stop` as "not stopped"."""
    rule(client, clock)
    client.app.state.agent_stop = None
    assert answer(client, clock) in ("refused", "awaiting_approval")
    assert recorder.ran == []


@fire
@pytest.mark.parametrize("name, who, type_", [("agents_stopped", AGENT_P, WRITE), ("automation_paused", AUTOMATION_P, WRITE),
                                              ("motion_lockout", AGENT_P, PHYSICAL)])
def test_gap_3_a_fact_that_answers_nothing_is_not_read_as_safe(client, clock, recorder, name, who, type_):
    """Rule 10. A lookup that raises is handled strictly; one that returns None is read as "not stopped"."""
    engine = client.app.state.permissions
    setattr(engine, name, lambda: None)
    f = engine.facts({"id": who.id, "kind": who.kind}, type_, {}, "write", physical=type_ == PHYSICAL)
    assert getattr(f, name) is True


@fire
def test_gap_4_an_action_service_without_the_engine_approves_nothing(client, clock, recorder):
    """Rule 10, startup. With `permissions` unset, both the gate and the check after filing are skipped."""
    rule(client, clock)
    client.app.state.actions.permissions = None
    assert answer(client, clock) == "awaiting_approval"
    assert recorder.ran == []
