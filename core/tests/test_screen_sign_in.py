# SPDX-License-Identifier: Apache-2.0
"""WO-72, the hub's side of the box's one sign-in screen (identity/screenlock.py, screenpeer.py).

GET /v1/auth/screen/people gives the tiles to a program of the box screen's own account and to nobody else, and
POST /v1/auth/screen/unlock takes the chosen person or a typed sign-in name: then only that person's password counts."""
from __future__ import annotations

from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from conftest import OWNER
from files_support import audit_events
from onemind_core import screenpeer
from onemind_core.app import create_app
from onemind_core.display import DisplaySettings
from onemind_core.guard import GuardMiddleware, LimitSettings
from onemind_core.identity import crypto
from onemind_core.identity.crypto import hash_password
from onemind_core.identity.models import UserRow
from test_identity import LOCAL_PEER, PASSWORD, id_settings, setup_owner

PEOPLE, UNLOCK = "/v1/auth/screen/people", "/v1/auth/screen/unlock"
BOX, GATEWAY = ("127.0.0.1", 40000), "http://127.0.0.1:8080"
ANA, MARIA = "ana's own password", "maria's own password"


class Box:
    """A box with two owners (Zeus, Ana) and an adult (Maria), each with their own password."""

    def __init__(self, app, clock, settings, folder, uid):
        self.app, self.clock, self.settings, self.folder, self.uid = app, clock, settings, folder, uid
        self.svc = app.state.identity
        self.zeus = self.svc.active_owner_ids()[0]
        self.ana = self.add("usr_ana", "ana", "Ana", "owner", ANA)
        self.maria = self.add("usr_maria", "maria", "Maria", "adult", MARIA)
        self.screen = self.client()

    def add(self, uid, username, name, role, password, **more) -> str:
        now = self.svc.now()
        self.svc.repo.add(UserRow(id=uid, username=username, display_name=name, role=role, created_at=now, updated_at=now,
                                  password_hash=hash_password(password) if password else None, **more))
        return uid

    def client(self, peer=BOX, base_url=GATEWAY, **headers) -> TestClient:
        return TestClient(self.app, client=peer, base_url=base_url, headers=headers)

    def sign_in(self, username, password) -> TestClient:
        """A sign-in in the browser on the box's screen: a screen session."""
        c = self.client()
        r = c.post("/v1/auth/login", json={"username": username, "password": password})
        assert r.status_code == 200, r.text
        return c

    def names(self) -> list[str]:
        r = self.screen.get(PEOPLE)
        assert r.status_code == 200, r.text
        return [p["name"] for p in r.json()["people"]]

    def unlock(self, password, **who):
        return self.screen.post(UNLOCK, json={"password": password, **who})

    def tries(self) -> list[dict]:
        return [e["data"]["payload"] for e in audit_events(self.settings) if e["event"] == "auth.screen.unlock_failed"]


@pytest.fixture
def box(settings, clock, executor, tmp_path, monkeypatch):
    yield from start_box(settings, clock, executor, tmp_path, monkeypatch)


@pytest.fixture
def strict_box(settings, clock, executor, tmp_path, monkeypatch):
    """The box with the real limits of the whole address (conftest.py turns them up), and that limit's own clock."""
    now = {"value": 1000.0}
    settings = replace(settings, sections={**settings.sections, "limits": LimitSettings()})
    for box in start_box(settings, clock, executor, tmp_path, monkeypatch):
        layer = box.app.middleware_stack
        while not isinstance(layer, GuardMiddleware):
            layer = layer.app
        monkeypatch.setattr(layer.auth, "now", lambda: now["value"])
        yield box, now


def start_box(settings, clock, executor, tmp_path, monkeypatch):
    uid = {"value": 965}
    monkeypatch.setattr(screenpeer, "screen_uid", lambda: 965)
    monkeypatch.setattr(screenpeer, "peer_uid", lambda client, server: uid["value"])
    folder = tmp_path / "display"
    s = id_settings(settings)
    s = replace(s, sections={**s.sections, "display": DisplaySettings(dir=folder, outputs_file=tmp_path / "outputs.json")})
    app = create_app(s, clock=clock, executor=executor)
    with TestClient(app, client=LOCAL_PEER) as lan:
        setup_owner(lan)
        yield Box(app, clock, settings, folder, uid)


# ---- the tiles --------------------------------------------------------------------------------------------------
def test_the_tiles_are_only_the_people_who_could_open_the_screen_now(box):
    box.add("usr_off", "otto", "Otto", "owner", "otto's password", disabled=True)
    box.add("usr_new", "nora", "Nora", "owner", None)
    r = box.screen.get(PEOPLE)
    assert r.json() == {"people": [{"id": box.ana, "name": "Ana"}, {"id": box.zeus, "name": "Zeus"}]}
    assert r.headers["cache-control"] == "no-store"
    # Maria can open it while she has a session on this screen, exactly as unlock() says.
    box.sign_in("maria", MARIA)
    assert sorted(box.names()) == ["Ana", "Maria", "Zeus"]
    assert box.unlock(MARIA, person_id=box.maria).status_code == 200


def test_the_person_who_used_the_screen_last_comes_first(box):
    assert box.unlock(PASSWORD, person_id=box.zeus).status_code == 200
    assert box.names() == ["Zeus", "Ana"]
    box.clock.advance(60)
    maria = box.sign_in("maria", MARIA)
    assert box.names() == ["Maria", "Ana", "Zeus"]
    box.clock.advance(60)
    assert box.unlock(ANA, person_id=box.ana).status_code == 200
    box.clock.advance(60)
    assert maria.get("/v1/me").status_code == 200    # an open dashboard keeps asking: that is not using the screen
    assert box.names() == ["Ana", "Maria", "Zeus"]
    kept = box.folder / "last-person.json"
    assert kept.stat().st_mode & 0o777 == 0o600
    for broken in ("", "[]", '{"id": "usr_gone", "at": "2026-12-25T10:00:00Z"}', '{"id": "usr_ana", "at": "soon"}'):
        kept.write_text(broken)
        assert box.names() == ["Maria", "Ana", "Zeus"]


@pytest.mark.parametrize("headers", [
    {"Origin": "https://shop.example"}, {"Origin": "http://127.0.0.1:3000"}, {"Origin": "null"},
    {"Sec-Fetch-Site": "cross-site"}, {"Sec-Fetch-Site": "same-site"}, {"Sec-Fetch-Site": "same-origin"},
    {"Host": "shop.example:8080"},                       # a page whose own name was pointed at 127.0.0.1
    {"X-Forwarded-For": "192.0.2.9"}, {"Forwarded": "for=192.0.2.9"}])
def test_a_web_page_or_a_proxy_on_the_box_never_reads_the_names(box, headers):
    r = box.client(**headers).get(PEOPLE)
    assert r.status_code == 404 and "Zeus" not in r.text


def test_the_refusal_is_word_for_word_the_answer_to_an_address_that_does_not_exist(box):
    lan = box.client(peer=LOCAL_PEER)
    refused, unknown = lan.get(PEOPLE), lan.get("/v1/auth/screen/nothing-here")
    assert (refused.status_code, refused.text) == (unknown.status_code, unknown.text) == (404, unknown.text)
    assert dict(refused.headers) == dict(unknown.headers)


def test_nobody_but_the_screens_own_account_reads_the_names(box):
    for uid in (0, 1000, None):
        box.uid["value"] = uid
        assert box.screen.get(PEOPLE).status_code == 404
    box.uid["value"] = 965
    assert box.screen.get(PEOPLE).status_code == 200
    # From the home network, also with the owner's own credential.
    assert box.client(peer=LOCAL_PEER).get(PEOPLE).status_code == 404
    assert box.client(peer=LOCAL_PEER, **OWNER).get(PEOPLE).status_code == 404


# ---- signing in as one person -----------------------------------------------------------------------------------
def test_only_the_chosen_persons_password_opens_the_screen(box):
    for who, wrong, right in (({"person_id": box.zeus}, ANA, PASSWORD), ({"username": "ana"}, PASSWORD, ANA)):
        r = box.unlock(wrong, **who)
        assert r.status_code == 401 and r.json()["reason"] == "bad_credentials"
        assert box.unlock(right, **who).status_code == 200
    assert box.unlock(ANA, username="  ANA ").json()["person"] == "Ana"
    # swaylock, the fallback, asks for no name: any owner's password opens it, as before.
    assert box.unlock(ANA).status_code == 200 and box.unlock(PASSWORD).status_code == 200
    assert box.unlock("wrong").status_code == 401
    both = box.unlock(ANA, person_id=box.ana, username="ana")
    assert both.status_code == 422 and ANA not in both.text


def test_a_wrong_name_and_a_wrong_password_get_the_same_answer(box):
    box.add("usr_off", "otto", "Otto", "owner", "otto's password", disabled=True)
    box.add("usr_new", "nora", "Nora", "owner", None)
    answers = [box.unlock("wrong", username="ana"), box.unlock("wrong", username="nobody"),
               box.unlock("wrong", person_id="usr_nobody"), box.unlock("otto's password", username="otto"),
               box.unlock("not-a-real-passwordx", username="nora"),
               box.unlock("wrong", username="ana\x00"), box.unlock("wrong", person_id="usr_ana\x00")]
    assert {(r.status_code, r.text) for r in answers} == {(401, answers[0].text)}


def test_a_name_nobody_has_costs_exactly_one_password_check_like_a_wrong_password(box, monkeypatch):
    """So the time an answer takes does not tell who has an account here. Counted is the expensive step itself (scrypt)."""
    box.unlock("wrong", username="nobody")   # the first such try in a process also makes the hash these are compared with
    spent, scrypt = [], crypto.hashlib.scrypt
    monkeypatch.setattr(crypto.hashlib, "scrypt", lambda *a, **kw: (spent.append((kw["n"], kw["r"], kw["p"])), scrypt(*a, **kw))[1])
    costs = {}
    for who in ({"username": "ana"}, {"person_id": box.ana}, {"username": "nobody"}, {"person_id": "usr_nobody"}):
        spent.clear()
        assert box.unlock("wrong", **who).status_code == 401
        costs[str(who)] = list(spent)
    assert set(map(tuple, costs.values())) == {((crypto.SCRYPT_N, crypto.SCRYPT_R, crypto.SCRYPT_P),)}, costs


def test_a_right_password_of_someone_who_may_not_open_the_screen_says_so(box):
    r = box.unlock(MARIA, username="maria")
    assert (r.status_code, r.json()["reason"]) == (403, "owner_only")
    assert r.json()["message"] == "Only an owner can open this screen after a restart."
    # Without her name nothing changes: her password is simply not one that opens this screen.
    assert box.unlock(MARIA).status_code == 401
    # With a session on the screen she may, and it opens her own session only.
    zeus, maria = box.sign_in("zeus", PASSWORD), box.sign_in("maria", MARIA)
    assert box.screen.post("/v1/auth/screen/lock").json()["locked_sessions"] == 2
    assert box.unlock(MARIA, person_id=box.maria).json() == {"unlocked_sessions": 1, "person": "Maria"}
    assert maria.get("/v1/me").status_code == 200
    assert zeus.get("/v1/me").json()["reason"] == "screen_locked"


def test_one_limit_for_the_whole_screen_whatever_names_are_tried(box):
    tries = [{"person_id": box.zeus}, {"person_id": box.ana}, {"username": "maria"}, {"username": "nobody"}, {}]
    for n in range(10):
        assert box.unlock("wrong", **tries[n % len(tries)]).status_code == 401
    for who in ({"person_id": box.ana}, {"username": "ana"}, {}):
        r = box.unlock(ANA, **who)
        assert r.status_code == 429 and 14 * 60 < r.json()["retry_after_s"] <= 15 * 60 + 1
    box.clock.advance(15 * 60 + 1)
    assert box.unlock(ANA, person_id=box.ana).status_code == 200


# ---- "Too many tries. Wait 12 minutes.": the real wait, for each of the two limits ---------------------------------
def wait_of(r, reason) -> int:
    """The seconds a refused try has to wait: the same number in Retry-After and in the body, and which limit it is."""
    assert (r.status_code, r.json()["error"], r.json()["reason"]) == (429, "rate_limited", reason), r.text
    assert int(r.headers["retry-after"]) == r.json()["retry_after_s"]
    return int(r.headers["retry-after"])


def test_the_screens_own_limit_says_how_long_the_wait_really_is(box):
    for _ in range(10):
        assert box.unlock("wrong", person_id=box.ana).status_code == 401
    first = wait_of(box.unlock(ANA, person_id=box.ana), "too_many_failures")
    assert 15 * 60 <= first <= 15 * 60 + 1
    box.clock.advance(200)
    assert wait_of(box.unlock(ANA, username="ana"), "too_many_failures") == first - 200
    assert wait_of(box.unlock(ANA), "too_many_failures") == first - 200    # the fallback lock hears the same
    tried = len(box.tries())
    box.clock.advance(first - 200)                                        # exactly as long as it said
    assert box.unlock(ANA, person_id=box.ana).status_code == 200 and len(box.tries()) == tried == 10


def test_the_limit_of_the_whole_address_says_how_long_too_and_no_password_was_checked(strict_box):
    box, now = strict_box
    for _ in range(11):      # wrong tokens from another program on the box, never a try at the screen
        assert box.client(Authorization="Bearer not-a-real-token").get("/v1/me").status_code == 401
    assert wait_of(box.unlock(ANA, person_id=box.ana), "auth_backoff") == 900
    now["value"] += 180.5
    for who in ({"username": "ana"}, {}):
        assert wait_of(box.unlock(ANA, **who), "auth_backoff") == 720      # 719.5 seconds left: rounded up, never down
    assert wait_of(box.screen.get(PEOPLE), "auth_backoff") == 720          # the tiles wait as well: the screen says why
    assert box.tries() == []                                               # not one of them was a wrong password
    now["value"] += 719.5
    assert box.unlock(ANA, person_id=box.ana).status_code == 200


def test_with_both_limits_running_the_wait_is_the_longer_one(strict_box):
    box, now = strict_box
    for _ in range(10):
        assert box.unlock("wrong", person_id=box.ana).status_code == 401
    box.clock.advance(30)
    now["value"] += 30
    assert box.client(Authorization="Bearer not-a-real-token").get("/v1/me").status_code == 401   # the 11th in a minute
    wait = wait_of(box.unlock(ANA, person_id=box.ana), "auth_backoff")
    assert wait == 900
    box.clock.advance(wait)
    now["value"] += wait
    assert box.unlock(ANA, person_id=box.ana).status_code == 200           # the screen's own limit was over before it


def test_every_try_is_in_the_audit_log_and_a_mistyped_name_is_not(box):
    box.unlock("wrong", person_id=box.ana)
    box.unlock("wrong", username="my secret, typed in the wrong field")
    box.unlock("wrong")
    box.unlock(MARIA, username="maria")
    assert box.tries() == [{"reason": "bad_credentials", "user_id": box.ana}, {"reason": "bad_credentials", "user_id": None},
                           {"reason": "bad_credentials"}, {"reason": "owner_only", "user_id": box.maria}]
    box.unlock(ANA, person_id=box.ana)
    log = box.settings.audit_path.read_text()
    assert audit_events(box.settings)[-1]["data"]["payload"] == {"session_ids": [], "user_id": box.ana}
    assert "typed in the wrong field" not in log and ANA not in log and MARIA not in log


def test_naming_a_person_does_not_open_the_screen_from_elsewhere(box):
    r = box.client(peer=LOCAL_PEER).post(UNLOCK, json={"password": ANA, "person_id": box.ana})
    assert r.status_code == 403 and r.json()["reason"] == "screen_not_at_box"
