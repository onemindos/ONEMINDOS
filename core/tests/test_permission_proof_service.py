# SPDX-License-Identifier: Apache-2.0
"""The permission rules where they are wired in: startup, the action service, rule matching, modes, scopes, the ledger.

Everything here is synthetic and in-process: the only effect is a recorder that counts calls (permission_proof_kit).
"""

from __future__ import annotations

import inspect
import itertools
import json
from datetime import timedelta

import pytest

from conftest import ADULT, AGENT, GUEST, OWNER, action_body
from onemind_core.audit import verify
from onemind_core.auth import Principal
from onemind_core.automation import registry
from onemind_core.automation.policies import closed_keys_ok
from onemind_core.errors import ApiError
from onemind_core.ledger import STATES, Action
from onemind_core.permissions import remember
from onemind_core.permissions.engine import PermissionEngine
from onemind_core.permissions.modes import ORDER, ModeStore
from onemind_core.scope_rules import ALL, BASE_SCOPES, allowed_for_kind
from permission_proof_kit import (AGENT_P, AUTOMATION_P, DESTRUCTIVE, OWNER_P, PHYSICAL, SENSITIVE, WRITE, answer, ask,
                                  audit, no_network, recorder, rule, yes_to_everything)  # noqa: F401
from test_automation import auto_settings, client, svc  # noqa: F401
from test_stop import apply, resume

fire = pytest.mark.rules_may_fire
STOP_AGENTS = "/v1/agents/kill-switch"


def _raises(*_a, **_k):
    raise RuntimeError("synthetic: this fact cannot be read")


# ---- startup and wiring (rules 10, 12) --------------------------------------------------------------------------
def test_startup_replaces_every_permissive_default(client):
    """An unwired engine is permissive. A started gateway must have replaced each of its stand-in lookups."""
    engine = client.app.state.permissions
    assert client.app.state.actions.permissions is engine
    stand_ins = [n for n, v in vars(engine).items() if inspect.isfunction(v) and "PermissionEngine.__init__" in v.__qualname__]
    assert stand_ins == []
    assert engine.taint is client.app.state.actions.taint and engine.taint is not None
    assert client.app.state.agent_stop is not None and client.app.state.automation is not None


@pytest.mark.real_mode_defaults
def test_a_fresh_box_approves_nothing_by_itself(client, clock, recorder):
    """No passkey, no mode set: even a rule store that says yes to everything changes nothing (D-028)."""
    yes_to_everything(client)
    assert answer(client, clock) == "awaiting_approval"
    assert answer(client, clock, who=AUTOMATION_P) == "awaiting_approval"
    assert recorder.ran == []


LOOKUPS = ("agents_stopped", "motion_lockout", "automation_paused", "floor_settings_on", "owner_passkey", "mode_of",
           "licence_green", "denies.match", "clock_guard.check", "taint.get")


@fire
@pytest.mark.parametrize("name", LOOKUPS)
def test_a_fact_that_cannot_be_read_never_ends_in_an_automatic_yes(client, clock, recorder, monkeypatch, name):
    rule(client, clock, who=("agent:hermes", "automation:proof"))
    who = AUTOMATION_P if name == "automation_paused" else AGENT_P
    assert answer(client, clock, who=who) == "succeeded"  # the same request goes through when every fact is readable
    done = list(recorder.ran)
    yes_to_everything(client)
    engine = client.app.state.permissions
    owner, _, attr = name.rpartition(".")
    monkeypatch.setattr(getattr(engine, owner) if owner else engine, attr, _raises)
    try:
        got = answer(client, clock, who=who, type_=PHYSICAL if name == "motion_lockout" else WRITE)
    except RuntimeError:
        got = "refused"  # the request itself fails and nothing is filed
    assert got in ("refused", "awaiting_approval")
    assert recorder.ran == done


@fire
def test_a_headless_requester_is_refused_when_rules_cannot_be_read(client, clock, recorder, monkeypatch):
    rule(client, clock)
    engine = client.app.state.permissions
    monkeypatch.setattr(engine, "mode_of", lambda *_: "headless")
    assert answer(client, clock) == "succeeded"
    monkeypatch.setattr(engine, "rule_for", _raises)
    assert answer(client, clock) == "refused"
    assert len(recorder.ran) == 1


def test_a_missing_identity_service_means_no_owner_passkey(client):
    """floor_settings_on() answers "on" without an identity service; the passkey check then holds the line."""
    from onemind_core.routers.permissions import owner_has_passkey

    client.app.state.identity = None
    assert owner_has_passkey(client.app) is False


# ---- the action service: later checks hold even if a rule store says yes to everything ---------------------------
@fire
@pytest.mark.parametrize("type_", (SENSITIVE, DESTRUCTIVE, PHYSICAL))
def test_only_read_and_write_can_ever_be_automatic(client, clock, recorder, type_):  # rules 3, 5, 13
    yes_to_everything(client)
    assert answer(client, clock) == "succeeded"  # the control: a write does go through this store
    assert answer(client, clock, type_=type_) == "awaiting_approval"
    assert len(recorder.ran) == 1


@fire
def test_the_rule_book_alone_does_not_hold_back_sensitive_requests(client, clock, recorder):
    """Where rule 13 lives: decide() trusts the rule fact, so the action service and the rule store must refuse."""
    a = client.app.state.actions.repo.get(ask(client, clock, type_=SENSITIVE)["id"])
    assert client.app.state.permissions.filed(a).outcome == "approve"
    assert a.state == "awaiting_approval" and recorder.ran == []
    matched, why = svc(client).policies.candidates(a.type, a.params, a.requested_by, clock.now, False, a.risk)
    assert (matched, why) == ([], "never_by_policy")


@fire
def test_outside_text_waits_even_with_a_yes(client, clock, recorder):  # rule 17
    yes_to_everything(client)
    client.app.state.actions.taint.mark("hermes", "rest:GET /v1/apps/{app_id}")
    assert answer(client, clock) == "awaiting_approval"
    assert recorder.ran == []


@fire
def test_a_deny_and_a_lock_beat_a_yes_and_are_written_down(client, clock, recorder):  # rules 6, 7, 23
    yes_to_everything(client)
    d = client.post("/v1/approval-denies", headers=OWNER, json={"principal": "agent:hermes", "action_type": WRITE})
    assert d.status_code == 201, d.text
    assert answer(client, clock) == "refused"
    line = audit(client)[-1]
    assert (line["event"], line["data"]["reason"], line["data"]["step"]) == ("authz.denied", "denied_by_rule", 3)
    denies = client.app.state.permissions.denies
    for p in (AGENT_P, Principal("ana", "person", "adult"), AUTOMATION_P):
        with pytest.raises(ApiError) as e:
            denies.remove(p, d.json()["id"], "none")
        assert e.value.status == 403
    denies.remove(OWNER_P, d.json()["id"], "token")
    assert answer(client, clock) == "succeeded"
    assert client.put("/v1/permission-modes/agent:hermes", headers=OWNER, json={"mode": "locked"}).status_code == 200
    assert answer(client, clock) == "refused"
    assert audit(client)[-1]["data"]["reason"] == "mode_locked"
    assert len(recorder.ran) == 1


@fire
def test_agent_owner_and_others_have_different_authority(client, clock, recorder):  # rules 1, 2
    a = ask(client, clock)
    url = f"/v1/actions/{a['id']}/approve"
    body = {"plan_sha256": a["plan_sha256"]} if a["plan_sha256"] else {}
    for headers in (AGENT, ADULT, GUEST):
        assert client.post(url, headers=headers, json=body).status_code == 403
    for p in (AGENT_P, AUTOMATION_P, Principal("policy:x@1", "policy", "policy"), Principal("hermes", "agent", "owner")):
        with pytest.raises(ApiError) as e:
            client.app.state.actions.approve(p, a["id"], a["plan_sha256"])
        assert e.value.status == 403
    assert recorder.ran == []
    assert sum(1 for x in audit(client) if x["event"] == "authz.denied") >= 4
    assert client.post(url, headers=OWNER, json=body).json()["state"] == "succeeded"
    assert recorder.ran == [a["id"]]


def test_only_a_person_with_the_owner_role_is_an_owner():  # rule 1, every kind with every role
    kinds = ("person", "agent", "plugin", "automation", "node", "policy", "")
    roles = ("owner", "adult", "teen", "child", "guest", "agent", "plugin", "automation", "policy", "")
    owners = [(k, r) for k, r in itertools.product(kinds, roles) if Principal("x", k, r).is_owner]
    assert owners == [("person", "owner")]


# ---- Stop (rule 24) ---------------------------------------------------------------------------------------------
@fire
def test_stopping_agents_refuses_agents_and_plugins_and_nobody_else(client, clock, recorder):
    rule(client, clock)
    waiting = ask(client, clock, type_=SENSITIVE)
    assert client.put(STOP_AGENTS, headers=OWNER, json={"on": True, "reason": "proof"}).status_code == 200
    assert answer(client, clock) == "refused"  # past the web guard: the service itself refuses
    assert audit(client)[-1]["data"]["reason"] == "agents_stopped"
    engine = client.app.state.permissions
    with pytest.raises(ApiError) as e:
        engine.gate({"id": "plugin:p", "kind": "plugin"}, WRITE, {}, "write")
    assert e.value.reason == "agents_stopped"
    r = client.post(f"/v1/actions/{waiting['id']}/approve", headers=OWNER, json={})
    assert r.status_code == 403 and r.json()["reason"] == "agents_stopped"
    assert answer(client, clock, who=OWNER_P) == "awaiting_approval"  # the owner can still ask
    assert recorder.ran == []


@fire
@pytest.mark.parametrize("scope, ident", [("everything", None), ("category", "agents"), ("started_by", "hermes"),
                                          ("category", "actions")])
def test_every_stop_that_covers_an_agent_keeps_its_rules_from_firing(client, clock, recorder, scope, ident):
    rule(client, clock)
    assert answer(client, clock) == "succeeded"
    stop = apply(client, scope, ident)
    assert stop.status_code == 200, stop.text
    assert answer(client, clock) in ("refused", "awaiting_approval")
    assert len(recorder.ran) == 1
    assert resume(client, stop.json()["id"]).status_code == 200
    assert answer(client, clock) == "succeeded"


@fire
def test_the_motion_lockout_refuses_a_physical_request(client, clock, recorder, monkeypatch):
    monkeypatch.setattr(client.app.state.actions, "motion_lockout", lambda: True)
    assert answer(client, clock, type_=PHYSICAL) == "refused"
    assert answer(client, clock, who=OWNER_P, type_=PHYSICAL) == "refused"
    assert recorder.ran == []


# ---- identity of a request, replay, finished actions (rule 29) ----------------------------------------------------
@fire
def test_a_repeated_request_never_runs_twice_and_a_changed_one_is_refused(client, clock, recorder):
    rule(client, clock)
    first = ask(client, clock, params={"n": 1}, key="same")
    again = ask(client, clock, params={"n": 1}, key="same")
    assert again["id"] == first["id"] and recorder.ran == [first["id"]]
    for change in ({"params": {"n": 2}}, {"type_": SENSITIVE, "params": {"n": 1}},
                   {"who": Principal("other", "agent", "agent"), "params": {"n": 1}}):
        with pytest.raises(ApiError) as e:
            ask(client, clock, key="same", **change)
        assert (e.value.status, e.value.error) == (409, "conflict")
    with pytest.raises(ApiError) as e:
        client.app.state.actions.approve(OWNER_P, first["id"], first["plan_sha256"])
    assert e.value.status == 409
    assert recorder.ran == [first["id"]]


def test_every_move_between_states_is_the_contracts(client, clock):
    """All 81 pairs of states. Expected moves are typed out from the contract's action states."""
    moves = {("requested", "awaiting_approval"), ("requested", "expired"), ("requested", "cancelled"),
             ("awaiting_approval", "accepted"), ("awaiting_approval", "expired"), ("awaiting_approval", "cancelled"),
             ("accepted", "dispatched"), ("accepted", "failed"), ("accepted", "outcome_unknown"),
             ("dispatched", "succeeded"), ("dispatched", "failed"), ("dispatched", "outcome_unknown")}
    repo, n = client.app.state.actions.repo, 0
    for start, end in itertools.product(STATES, STATES):
        n += 1
        a = Action(id=f"act_{n}", type=WRITE, params={}, state=start, requested_by={"id": "hermes", "kind": "agent"},
                   idempotency_key=f"m{n}", created_at=clock.now, updated_at=clock.now,
                   expires_at=clock.now + timedelta(minutes=5), risk="write")
        repo.create(a)
        if (start, end) in moves:
            assert repo.transition(a.id, {start}, end, clock.now).state == end
        else:
            with pytest.raises(ValueError, match="illegal transition"):
                repo.transition(a.id, {start}, end, clock.now)
            assert repo.get(a.id).state == start
    assert n == 81


@fire
def test_every_answer_is_written_down_and_the_record_is_whole(client, clock, recorder):
    rule(client, clock)
    done = ask(client, clock)
    mine = [e for e in audit(client) if e.get("action_id") == done["id"]]
    assert [e["event"] for e in mine] == ["action.requested", "action.awaiting_approval", "action.approved",
                                         "action.dispatched", "action.succeeded"]
    approved = mine[2]["data"]
    assert approved["approved_via"] == "policy" and approved["permission"] == {"step": 10, "reason": "rule"}
    assert approved["requested_by"] == "hermes" and approved["approved_by"].startswith("policy:")
    client.put(STOP_AGENTS, headers=OWNER, json={"on": True, "reason": "proof"})
    before = len(audit(client))
    assert answer(client, clock) == "refused"
    assert [e["event"] for e in audit(client)[before:]] == ["authz.denied"]
    assert verify(client.app.state.settings.audit_path)


# ---- the risk table and rule matching (rules 4, 13 to 16, 25, 26) ------------------------------------------------
RISK_ORDER = ("read", "write", "sensitive", "destructive", "actuate")
NEVER = ("automation.rule.create", "automation.rule.enable", "automation.rule.update", "builtin_record.change")


def test_the_higher_risk_always_counts_for_every_type_and_stored_class():
    for t, stored in itertools.product(registry.TYPES, (*RISK_ORDER, None, "bogus")):
        got = registry.effective_risk(t, {}, stored)
        if stored not in RISK_ORDER:
            assert got is None
            continue
        table = registry.TYPES[t].risk
        assert got == RISK_ORDER[max(RISK_ORDER.index(table), RISK_ORDER.index(stored))]
        covered = registry.policy_may_cover(t, {}, stored) is None
        assert covered is (got in ("read", "write") and t not in NEVER and t not in registry.PHYSICAL), (t, stored)


def test_an_automation_may_never_ask_for_physical_destructive_or_actuate(recorder):
    n = 0
    for t in registry.TYPES:
        for params in ({}, {"delete_data": True}, {"reboot": "now"}, {"restore_data": True}, {"sealed": {"x": 1}}):
            risk = registry.risk_of(t, params)
            if t in registry.PHYSICAL or risk in ("destructive", "actuate"):
                n += 1
                assert registry.automatable(t, params) is not None, (t, params)
    assert n and registry.automatable("no.such.type") is not None


def test_one_type_has_one_risk_class():
    for t, info in list(registry.TYPES.items()):
        for risk in RISK_ORDER:
            if risk != info.risk:
                with pytest.raises(ValueError):
                    registry.register_feature(t, risk)
            assert registry.TYPES[t].risk == info.risk
    with pytest.raises(ValueError):
        registry.register_feature("proof.unknown_risk", "bogus")
    assert not registry.known("proof.unknown_risk")


def test_a_closed_rule_covers_only_the_parameters_it_shows():
    names = ("a", "b", "c")
    sets = [frozenset(c) for n in range(4) for c in itertools.combinations(names, n)]
    for pinned, opened, sent in itertools.product(sets, sets, sets):
        allow = {"params": {k: {"const": 1} for k in pinned}, "open": sorted(opened)}
        assert closed_keys_ok(allow, dict.fromkeys(sent, 1)) is all(k in pinned or k in opened for k in sent)


@pytest.mark.parametrize("lifetime", ["30d", "90d", "180d", "forever"])
def test_a_remembered_rule_is_the_request_and_nothing_more(clock, lifetime):
    action = {"id": "act_1", "type": "app.restart", "params": {"app_id": "whoami"}, "risk": "write",
              "requested_by": {"id": "hermes", "kind": "agent"}}
    r = remember.narrowest_rule(action, remember.RememberChoice(lifetime=lifetime), clock.now)
    assert r["allow"] == {"types": ["app.restart"], "requested_by": ["agent:hermes"],
                          "params": {"app_id": {"const": "whoami"}}, "open": []}
    for change in ({"name": "x"}, {"forever": not r["forever"]}, {"limits": {"per_day": 11}},
                   {"allow": {**r["allow"], "open": ["app_id"]}}):
        assert remember.rule_sha256({**r, **change}) != remember.rule_sha256(r)


def test_a_phone_key_makes_only_a_dated_fully_fixed_rule(clock):
    """Every key level x lifetime x open parameter x risk x requester, against the rule written out in words."""
    n = 0
    for level, lifetime, opened, (type_, risk), same in itertools.product(
            (1, 2, 3), ("30d", "forever"), (False, True), (("system.check", "read"), ("app.restart", "write"),
                                                          ("app.install", "sensitive")), (True, False)):
        action = {"id": "act_1", "type": type_, "params": {"app_id": "whoami"}, "risk": risk,
                  "requested_by": {"id": "hermes", "kind": "agent"}}
        r = remember.narrowest_rule(action, remember.RememberChoice(lifetime=lifetime, open=["app_id"] if opened else []), clock.now)
        if not same:
            r["allow"]["requested_by"] = ["agent:hermes", "agent:other"]
        ok = same and not opened and lifetime != "forever" and (risk == "read" or (risk == "write" and level >= 2))
        assert (remember.phone_key_refusal(r, action, level) is None) is ok, (level, lifetime, opened, type_, same)
        n += 1
    assert n == 72


# ---- modes and scopes (rules 12, 20 to 22, 28) -------------------------------------------------------------------
def test_who_may_change_a_mode_every_mode_pair_and_requester(client):
    """Six modes to six modes for six requesters, with and without an owner passkey."""
    base = client.app.state.permissions.modes
    people = {"owner": OWNER_P, "their person": Principal("ana", "person", "adult"), "other adult": Principal("bo", "person", "adult"),
              "itself": AGENT_P, "other agent": Principal("x", "agent", "agent"), "automation": AUTOMATION_P}
    n = 0
    for old, new, (who, p), passkey in itertools.product(ORDER, ORDER, people.items(), (True, False)):
        store = ModeStore(base.db, base.audit, base.clock)
        store.effective = lambda _name, _kind=None, old=old: old
        store.owner_passkey = lambda passkey=passkey: passkey
        store.owned_by = lambda uid: {"agent:hermes"} if uid == "ana" else set()
        try:
            got = store.check_change(p, "agent:hermes", new, p.id if p.kind == "person" else None)
        except ApiError:
            got = "refused"
        looser = ORDER.index(new) > ORDER.index(old)
        if new == "bypass" or who not in ("owner", "their person"):
            want = "refused"
        elif new == old:
            want = "same"
        elif not looser:
            want = "tighten"
        else:
            want = "loosen" if who == "owner" and passkey else "refused"
        assert got == want, (old, new, who, passkey)
        n += 1
    assert n == 432


@pytest.mark.parametrize("name", ["person:owner"])
def test_the_owner_has_no_mode_and_never_loosens_their_own_requests(client, name):
    modes = client.app.state.permissions.modes
    for m in ORDER:
        with pytest.raises(ApiError):
            modes.check_change(OWNER_P, name, m, "owner")
    engine = client.app.state.permissions
    engine.mode_of = lambda *_: "locked"
    assert engine._mode("person:owner", "person", {"id": "owner", "kind": "person"}) == "auto"
    assert engine._mode("agent:owner", "agent", {"id": "owner", "kind": "agent"}) == "locked"


def test_no_scope_that_approves_or_administers_goes_to_anything_but_a_person():
    n = 0
    for kind, scope in itertools.product(("agent", "plugin", "automation", "node"), (ALL, *sorted(BASE_SCOPES))):
        n += 1
        if scope == ALL or scope.endswith((":admin", ":approve")) or scope.startswith(("users:", "tokens:")):
            assert not allowed_for_kind(scope, kind), (kind, scope)
    assert n == 4 * (len(BASE_SCOPES) + 1)


# ---- the web API (rules 2, 6, 24) --------------------------------------------------------------------------------
@fire
def test_the_web_api_gives_the_same_answers(client, clock, executor):
    def post(key, type_="app.install"):
        return client.post("/v1/actions", headers=AGENT, json=action_body(clock, "whoami", type_, key=key))

    yes_to_everything(client)
    r = post("api-1")
    assert r.status_code == 201 and r.json()["state"] == "awaiting_approval"  # an install is sensitive
    assert client.post(f"/v1/actions/{r.json()['id']}/approve", headers=AGENT, json={}).status_code == 403
    client.post("/v1/approval-denies", headers=OWNER, json={"principal": "agent:hermes", "tier": "T2"})
    r = post("api-2")
    assert r.status_code == 403 and r.json()["reason"] == "denied_by_rule"
    client.put(STOP_AGENTS, headers=OWNER, json={"on": True, "reason": "proof"})
    r = post("api-3")
    assert r.status_code == 403 and r.json()["reason"] == "agents_stopped"
    assert executor.calls == []
    assert json.dumps(audit(client)).count("denied_by_rule") >= 1


def test_the_engine_class_is_the_one_under_test(client):
    assert type(client.app.state.permissions) is PermissionEngine
