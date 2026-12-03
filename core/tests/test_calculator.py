# SPDX-License-Identifier: Apache-2.0
import pytest

from conftest import OWNER
from onemind_core.builtin_apps.calculator import evaluate
from onemind_core.errors import ApiError


@pytest.mark.parametrize("expression,expected", [
    ("0.1 + 0.2", "0.3"), ("(-6 + 4) * 5 / 2", "-5"),
    ("11 % 3", "2"), ("128 - 128", "0"), ("3 / -2", "-1.5"),
])
def test_exact_decimal_result(expression, expected):
    assert evaluate(expression) == expected


@pytest.mark.parametrize("expression", ["1 / 0", "1 ** 2", "1//2", "abs(4)", "0x10", "1,2", "1+" * 80])
def test_refuses_unsupported_or_nonfinite_expression(expression):
    with pytest.raises(ApiError):
        evaluate(expression)


def test_calculator_is_reachable_with_app_permission(client):
    response = client.get("/v1/calculator", headers=OWNER, params={"expression": "0.1 + .2"})
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == {"result": "0.3"}


def test_clock_records_require_valid_zone_or_absolute_time(client):
    headers = {**OWNER, "Idempotency-Key": "clock-zone"}
    records = "/v1/builtin-apps/clock/records"
    invalid = {"kind": "zone", "title": "Test clock", "body": "Bad/TimeZone"}
    assert client.post(records, headers=headers, json=invalid).status_code == 422
    assert client.post(records, headers=headers, json={**invalid, "kind": "alarm", "body": "Europe/Paris"}).status_code == 422
    assert client.post(records, headers=headers, json={**invalid, "body": "2026-12-01T20:00:00Z"}).status_code == 422
    assert client.post(records, headers=headers, json={**invalid, "body": "Europe/Paris"}).status_code == 201
    alarm = {"kind": "alarm", "title": "Test alarm", "body": "2026-12-01T20:00:00+01:00"}
    assert client.post(records, headers={**headers, "Idempotency-Key": "clock-alarm"}, json=alarm).status_code == 201
    assert {row["body"] for row in client.get(records, headers=OWNER).json()} == {"Europe/Paris", alarm["body"]}
