# SPDX-License-Identifier: Apache-2.0
"""Notification text is a sentence a person can read (never "None" or an internal id), and each person
is notified once: the retired install-token principal is not a person (lab review E6, V5)."""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from types import SimpleNamespace

import yaml

from onemind_core.auth import TokenStore
from onemind_core.notify import catalogue
from onemind_core.notify.service import NotifyService


def _action(type_, params=None, plan=None, by=None):
    when = datetime(2026, 12, 6, 22, 17, tzinfo=timezone.utc)
    return SimpleNamespace(id="act_1", type=type_, params=params or {}, plan=plan, expires_at=when,
                           requested_by=by or {"id": "usr_01M94M0BXYZ", "kind": "person"})


def _requested(action):
    spec = catalogue.lookup("approval.requested")
    mapped = catalogue.from_audit({"event": "action.awaiting_approval", "action_id": action.id, "data": {}}, lambda _i: action)
    assert mapped is not None and mapped[0] == "approval.requested"
    data = mapped[1]
    return catalogue.render(spec.title, data), catalogue.render(spec.body, data)


def test_time_zone_request_reads_as_a_sentence_without_none_or_user_ids():
    title, body = _requested(_action("system.set_timezone", {"zone": "America/New_York"}))
    assert title == "Needs your approval: set the box time zone to America/New_York"
    for text in (title, body):
        assert "None" not in text and "usr_" not in text and "?" not in text


def test_plan_summary_is_used_when_the_plan_has_one():
    title, _ = _requested(_action("app.install", {"app_id": "grafana"}, plan={"summary": "Install Grafana 13.3.1"}))
    assert title == "Needs your approval: install Grafana 13.3.1"


def test_app_actions_name_the_app_and_unknown_types_still_read_plainly():
    assert _requested(_action("app.install", {"app_id": "bentopdf"}))[0] == "Needs your approval: install bentopdf"
    title, body = _requested(_action("widget.frob_it"))
    assert title == "Needs your approval: widget frob it" and "None" not in body and "usr_" not in body


def test_an_agent_requester_is_named_but_a_person_id_is_not():
    _, body = _requested(_action("app.install", {"app_id": "x"}, by={"id": "hermes", "kind": "agent"}))
    assert body.startswith("hermes asked.")
    _, body = _requested(_action("app.install", {"app_id": "x"}))
    assert body.startswith("A household member asked.")


def test_done_and_failed_use_the_same_words():
    a = _action("system.set_timezone", {"zone": "UTC"})
    for event, spec_type, title in (("action.succeeded", "action.succeeded", "Done: set the box time zone to UTC"),
                                    ("action.failed", "action.failed", "Failed: set the box time zone to UTC")):
        mapped = catalogue.from_audit({"event": event, "action_id": a.id, "data": {}}, lambda _i: a)
        assert catalogue.render(catalogue.lookup(spec_type).title, mapped[1]) == title


def _tokens(tmp_path):
    first = "first-boot-token-0123456789abcdef"
    p = tmp_path / "tokens.yaml"
    p.write_text(yaml.safe_dump({"tokens": {
        "sha256:" + hashlib.sha256(first.encode()).hexdigest(): {"id": "owner", "kind": "person", "role": "owner", "retire_on_setup": True},
        "install-owner-token-0123456789ab": {"id": "other", "kind": "person", "role": "owner"},
    }}))
    return TokenStore(p)


def test_a_retired_install_principal_is_not_a_person_to_notify(tmp_path):
    store = _tokens(tmp_path)
    done = {"v": False}
    store.retire_when = lambda: done["v"]
    fake = SimpleNamespace(gw=SimpleNamespace(tokens=store, people_sources=[lambda: {"usr_zeus": "owner"}]))
    assert set(NotifyService.people(fake)) == {"owner", "other", "usr_zeus"}   # before setup ends it still counts
    done["v"] = True
    assert set(NotifyService.people(fake)) == {"other", "usr_zeus"}
    ids = NotifyService._recipients(SimpleNamespace(people=lambda: NotifyService.people(fake)), {"roles": ["owner"], "persons": []})
    assert ids.count("usr_zeus") == 1 and "owner" not in ids
