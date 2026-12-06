# SPDX-License-Identifier: Apache-2.0
"""#1735: the authenticator app (TOTP) as an optional factor, with single-use recovery codes.

Setting up an authenticator already existed (POST /v1/auth/totp/setup and /confirm) and ends D-046's
password_bootstrap for an owner (test_password_bootstrap.py). What #1735 adds and this file pins: a first set
of ten recovery codes, shown once, each standing in for one authenticator code; a new set replaces the old;
turning the authenticator off removes them; and a client that does not ask for codes sees the old 204."""

from __future__ import annotations

import re

from test_identity import PASSWORD, audit_events, csrf, idc, new_session_client, setup_owner  # noqa: F401

from onemind_core.identity.crypto import normalize_recovery_code, totp_code

CODE = re.compile(r"^[A-HJKMNP-Z2-9]{5}-[A-HJKMNP-Z2-9]{5}$")


def enable(c, clock, recovery: bool = True):
    secret = c.post("/v1/auth/totp/setup", headers=csrf(c), json={"password": PASSWORD}).json()["one_time"]["secret"]
    body = {"code": totp_code(secret, int(clock.now.timestamp() // 30))}
    if recovery:
        body["recovery_codes"] = True
    return secret, c.post("/v1/auth/totp/confirm", json=body, headers=csrf(c))


def login(c, totp: str):
    other = new_session_client(c)
    return other.post("/v1/auth/login", json={"username": "zeus", "password": PASSWORD, "totp": totp})


def test_confirm_returns_ten_codes_once_and_each_signs_in_once(idc, clock, settings):  # noqa: F811
    setup_owner(idc)
    _secret, r = enable(idc, clock)
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store", r.text
    codes = r.json()["recovery_codes"]
    assert len(codes) == 10 and len(set(codes)) == 10 and all(CODE.match(x) for x in codes)
    assert idc.get("/v1/me").json()["totp_recovery_codes_left"] == 10
    # A code in place of the authenticator's, typed loosely (lower case, no dash): signs in once.
    loose = codes[0].lower().replace("-", " ")
    ok = login(idc, loose)
    assert ok.status_code == 200, ok.text
    again = login(idc, codes[0])
    assert again.status_code == 401 and again.json()["reason"] == "totp_invalid"
    assert idc.get("/v1/me").json()["totp_recovery_codes_left"] == 9
    used = [e for e in audit_events(settings) if e["event"] == "auth.totp.recovery_code_used"]
    assert used and used[-1]["data"]["payload"]["left"] == 9
    assert codes[0] not in str(audit_events(settings))  # codes are never written to the audit
    # Something that is no code at all is refused as a wrong authenticator code.
    assert login(idc, "ZZZZZ-ZZZZZ").json()["reason"] == "totp_invalid"


def test_a_new_set_replaces_the_old_and_turning_off_removes_them(idc, clock):  # noqa: F811
    setup_owner(idc)
    _secret, r = enable(idc, clock)
    first = r.json()["recovery_codes"]
    assert idc.post("/v1/auth/totp/recovery-codes", json={"password": "wrong password!"},
                    headers=csrf(idc)).status_code == 401
    r = idc.post("/v1/auth/totp/recovery-codes", json={"password": PASSWORD}, headers=csrf(idc))
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store", r.text
    second = r.json()["recovery_codes"]
    assert not set(first) & set(second)
    assert login(idc, first[1]).status_code == 401
    assert login(idc, second[1]).status_code == 200
    assert idc.post("/v1/auth/totp/disable", json={"password": PASSWORD}, headers=csrf(idc)).status_code == 204
    assert idc.get("/v1/me").json()["totp_recovery_codes_left"] is None
    r = idc.post("/v1/auth/totp/recovery-codes", json={"password": PASSWORD}, headers=csrf(idc))
    assert r.status_code == 409


def test_without_asking_the_answer_stays_204_and_no_codes_exist(idc, clock):  # noqa: F811
    setup_owner(idc)
    _secret, r = enable(idc, clock, recovery=False)
    assert r.status_code == 204 and r.content == b""
    assert idc.get("/v1/me").json()["totp_recovery_codes_left"] == 0


def test_normalize_refuses_look_alikes_and_wrong_lengths():
    assert normalize_recovery_code("abcde-fghjk") == "ABCDEFGHJK"
    for bad in ("ABCDE-FGHJ", "ABCDE-FGHJKM", "OBCDE-FGHJK", "1BCDE-FGHJK", "123456", ""):
        assert normalize_recovery_code(bad) is None, bad
