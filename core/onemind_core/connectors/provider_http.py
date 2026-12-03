# SPDX-License-Identifier: Apache-2.0
"""Bounded requests to the fixed provider endpoints."""

import json
from contextlib import contextmanager
from collections.abc import Iterator
from time import monotonic

import httpx

from ..errors import ApiError


@contextmanager
def provider_client(client: httpx.Client | None) -> Iterator[httpx.Client]:
    if client is not None:
        yield client
    else:
        with httpx.Client(timeout=10, trust_env=False) as managed:
            yield managed


def unavailable(message: str) -> ApiError:
    return ApiError(503, "unavailable", message, reason="provider_unavailable")


def read(
    client: httpx.Client, url: str, *, headers: dict[str, str] | None = None,
    params: dict | None = None, form: dict | None = None, limit: int = 4 * 1024 * 1024,
    deadline: float | None = None,
) -> tuple[httpx.Response, bytes]:
    deadline = deadline if deadline is not None else monotonic() + 20
    if monotonic() >= deadline:
        raise unavailable("Connector provider exceeded its read deadline")
    try:
        with client.stream("GET" if form is None else "POST", url, headers=headers, params=params, data=form,
                           follow_redirects=False) as response:
            payload = bytearray()
            for chunk in response.iter_bytes():
                if monotonic() >= deadline:
                    raise unavailable("Connector provider exceeded its read deadline")
                if len(payload) + len(chunk) > limit:
                    raise ApiError(503, "unavailable", "Connector response exceeds its size limit",
                                   reason="provider_response_too_large")
                payload.extend(chunk)
            return response, bytes(payload)
    except httpx.HTTPError:
        raise unavailable("Could not reach the connector provider") from None


def decode(payload: bytes):
    try:
        return json.loads(payload)
    except (ValueError, RecursionError):
        raise unavailable("Connector returned invalid JSON") from None


def require_ok(response: httpx.Response) -> None:
    if response.is_success:
        return
    if response.status_code == 429 or response.headers.get("x-ratelimit-remaining") == "0":
        raise ApiError(429, "rate_limited", "Connector provider is rate limiting requests")
    if response.status_code in {401, 403, 404}:
        raise ApiError(422, "conflict", "Connector cannot read this source with the supplied access",
                       reason="provider_access_denied")
    raise unavailable("Connector provider rejected the request")
