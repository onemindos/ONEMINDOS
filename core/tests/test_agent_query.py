# SPDX-License-Identifier: Apache-2.0
"""MH-10: query chunks are classified by harness; permission questions become Approvals cards."""

from __future__ import annotations

import asyncio

import pytest
from conftest import OWNER

from onemind_core.agent_query import (
    CLARIFICATION,
    MAX_TEXT,
    PERMISSION,
    TYPE,
    classify,
)


@pytest.mark.parametrize("harness,chunk,expected", [
    ("claude-code", {"kind": "ask_user_question"}, CLARIFICATION),
    ("claude-code", {"kind": "permission"}, PERMISSION),
    ("codex", {"kind": "question"}, CLARIFICATION),
    ("codex", {"kind": "exec_approval"}, PERMISSION),
    ("opencode", {"kind": "question"}, CLARIFICATION),
    ("mystery", {"kind": "question"}, PERMISSION),  # unknown harness means permission
    (None, {"kind": "question"}, PERMISSION),
    ("codex", {}, PERMISSION),
    ("codex", {"kind": 7}, PERMISSION),
    ("codex", "question", PERMISSION),
])
def test_classification_table(harness, chunk, expected):
    assert classify(harness, chunk) == expected


def run(coro):
    return asyncio.run(coro)


def make(client, chat=None):
    q = client.app.state.agent_queries  # registered by the Legacy router at startup
    q.chat = chat.append if chat is not None else q.chat
    return q


def test_permission_creates_a_card_and_approval_allows(client, clock):
    chat = []
    q = make(client, chat)
    seen = {}

    async def owner_decides(_):
        if not seen:
            card = [a for a in client.get("/v1/actions", headers=OWNER).json() if a["type"] == TYPE]
            assert len(card) == 1 and card[0]["state"] == "awaiting_approval"
            assert card[0]["params"]["question"] == "run rm?" and card[0]["params"]["harness"] == "codex"
            seen["id"] = card[0]["id"]
            r = client.post(f"/v1/actions/{card[0]['id']}/approve", headers=OWNER,
                            json={"plan_sha256": card[0].get("plan_sha256")})
            assert r.status_code == 200, r.text

    out = run(q.handle("hermes", "codex", {"kind": "exec_approval", "text": "run rm?"}, sleep=owner_decides))
    assert out == {"route": "approval", "decision": "allow", "action_id": seen["id"]} and chat == []


def test_owner_denial_denies(client):
    q = make(client)

    async def deny(_):
        card = next(a for a in client.get("/v1/actions", headers=OWNER).json() if a["type"] == TYPE)
        assert client.post(f"/v1/actions/{card['id']}/deny", headers=OWNER).status_code == 200

    assert run(q.handle("hermes", None, {"text": "may I?"}, sleep=deny))["decision"] == "deny"


def test_timeout_means_no_and_the_card_expires(client, clock):
    q = make(client)

    async def time_passes(_):
        clock.advance(61)

    out = run(q.handle("hermes", "claude-code", {"kind": "permission", "text": "write?"}, timeout_s=60, sleep=time_passes))
    assert out["route"] == "approval" and out["decision"] == "deny"
    card = client.get(f"/v1/actions/{out['action_id']}", headers=OWNER).json()
    assert card["state"] == "expired"


def test_clarification_goes_to_chat_and_files_no_card(client):
    chat = []
    q = make(client, chat)
    out = run(q.handle("hermes", "codex", {"kind": "question", "text": "which file?"}))
    assert out == {"route": "chat"} and chat == [{"agent": "hermes", "harness": "codex", "text": "which file?"}]
    assert not [a for a in client.get("/v1/actions", headers=OWNER).json() if a["type"] == TYPE]


def _approve_first(client):
    async def approve(_):
        cards = [a for a in client.get("/v1/actions", headers=OWNER).json()
                 if a["type"] == TYPE and a["state"] == "awaiting_approval"]
        if cards:
            r = client.post(f"/v1/actions/{cards[0]['id']}/approve", headers=OWNER,
                            json={"plan_sha256": cards[0].get("plan_sha256")})
            assert r.status_code == 200, r.text
    return approve


def test_a_repeated_question_id_never_reuses_an_earlier_yes(client, clock):
    """R2-04: the same id and text again files a new card; the old approval does not answer it."""
    q = make(client)
    chunk = {"id": "q1", "kind": "exec_approval", "text": "delete the backups?"}
    first = run(q.handle("hermes", "codex", chunk, sleep=_approve_first(client)))
    assert first["decision"] == "allow"

    async def nobody_answers(_):
        clock.advance(61)

    second = run(q.handle("hermes", "codex", chunk, timeout_s=60, sleep=nobody_answers))
    assert second["decision"] == "deny" and second["action_id"] not in (None, first["action_id"])
    card = client.get(f"/v1/actions/{second['action_id']}", headers=OWNER).json()
    assert len(card["params"]["chunk_sha256"]) == 64


def test_an_over_long_question_is_refused_not_cut(client):
    """R2-04: the owner never approves a truncated question."""
    q = make(client)
    out = run(q.handle("hermes", "codex", {"kind": "exec_approval", "text": "ok? " + "x" * MAX_TEXT}))
    assert out == {"route": "approval", "decision": "deny", "action_id": None}
    assert not [a for a in client.get("/v1/actions", headers=OWNER).json() if a["type"] == TYPE]
