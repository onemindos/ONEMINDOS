# SPDX-License-Identifier: Apache-2.0
"""'Check my connection' (I26): the Network screen's one-shot `mtr` report.

The host service (`onemindd host serve`, internal/mtr) runs `mtr --report --json -c 10 <target>` in a sandboxed
transient unit and answers `GET /v1/network/mtr?target=`. This module checks that answer again field by field (a
hop that fails a check is dropped and counted) and never raises on a bad host answer: the screen shows a plain
sentence instead. A failed probe (no network, name not found) is an answer from the host, not an error here.
"""

from __future__ import annotations

import ipaddress
import math
import re
from typing import Any, Literal
from urllib.parse import quote

from pydantic import BaseModel, ConfigDict, Field

from .hostnet import HostNetClient
from .storage import StorageTimeout, StorageUnavailable

SCHEMA = "onemind.mtr/v1"
PATH = "/v1/network/mtr"
DEFAULT_TARGET = "1.1.1.1"
MAX_HOPS = 64
# 10 probes at one a second plus name lookup: the host gives up at 45 s, so the gateway waits a little longer.
TIMEOUT_S = 50.0

Problem = Literal["no_network", "name_not_found", "no_probe", "failed", "host_service_unreachable", "host_service_error", "bad_response"]
PROBLEMS = ("no_network", "name_not_found", "no_probe", "failed")
_LABEL = re.compile(r"^[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?$")
_HOST_OK = re.compile(r"^[A-Za-z0-9.:_-]{1,253}$")


class MtrHop(BaseModel):
    model_config = ConfigDict(extra="forbid")
    n: int = Field(description="Hop number, 1 is the box's own router.")
    host: str = Field(description="Address of the hop, or ??? when it did not answer.")
    loss_pct: float = Field(description="Percent of probes this hop did not answer, 0 to 100.")
    sent: int
    last_ms: float | None = None
    avg_ms: float | None = None
    best_ms: float | None = None
    worst_ms: float | None = None


class MtrReport(BaseModel):
    model_config = ConfigDict(extra="forbid")
    target: str
    ok: bool = Field(description="True when the run produced hops.")
    problem: Problem | None = Field(default=None, description="Why there are no hops; null when ok.")
    message: str | None = Field(default=None, description="One plain sentence for the owner when not ok.")
    hops: list[MtrHop]
    dropped: int = Field(default=0, description="Hops the gateway refused because they failed a check.")


def valid_target(t: Any) -> bool:
    """An IPv4 or IPv6 address (no zone) or a dotted host name; never anything that could be read as a flag."""
    if not isinstance(t, str) or not 0 < len(t) <= 253 or t.startswith("-") or not _HOST_OK.fullmatch(t):
        return False
    try:
        ipaddress.ip_address(t)
        return True
    except ValueError:
        pass
    return ":" not in t and all(_LABEL.fullmatch(x) for x in t.rstrip(".").split("."))


def _ms(v: Any) -> float | None:
    if v is None:
        return None
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or not 0 <= v <= 1_000_000:
        raise ValueError("bad time")
    return float(v)


def _hop(d: Any) -> MtrHop:
    if not isinstance(d, dict):
        raise ValueError("not an object")
    n, sent, loss, host = d.get("n"), d.get("sent"), d.get("loss_pct"), d.get("host")
    if not isinstance(n, int) or isinstance(n, bool) or not 1 <= n <= MAX_HOPS:
        raise ValueError("bad hop number")
    if not isinstance(sent, int) or isinstance(sent, bool) or not 0 <= sent <= 1000:
        raise ValueError("bad sent")
    if isinstance(loss, bool) or not isinstance(loss, (int, float)) or not 0 <= loss <= 100:
        raise ValueError("bad loss")
    if host != "???" and not (isinstance(host, str) and _HOST_OK.fullmatch(host)):
        raise ValueError("bad host")
    return MtrHop(n=n, host=host, loss_pct=float(loss), sent=sent, last_ms=_ms(d.get("last_ms")), avg_ms=_ms(d.get("avg_ms")),
                  best_ms=_ms(d.get("best_ms")), worst_ms=_ms(d.get("worst_ms")))


def _unavailable(target: str, problem: Problem, message: str) -> MtrReport:
    return MtrReport(target=target, ok=False, problem=problem, message=message, hops=[])


def parse_report(body: Any, target: str) -> MtrReport:
    """The host service's answer, checked. Anything that does not fit becomes `bad_response`."""
    if not isinstance(body, dict) or body.get("schema") != SCHEMA or not isinstance(body.get("hops"), list):
        return _unavailable(target, "bad_response", "the host service sent something the gateway does not understand")
    hops, dropped = [], 0
    for raw in body["hops"][:MAX_HOPS]:
        try:
            hops.append(_hop(raw))
        except (ValueError, TypeError):
            dropped += 1
    if body.get("ok") is True and hops:
        return MtrReport(target=target, ok=True, hops=hops, dropped=dropped)
    problem = body.get("problem")
    msg = body.get("message")
    return _unavailable(target, problem if problem in PROBLEMS else "failed",
                        msg[:300] if isinstance(msg, str) and msg else "The check could not run.")


def run_check(client: HostNetClient, target: str) -> MtrReport:
    """Ask the host to check the connection to `target` (already validated by the caller)."""
    try:
        status, body = client.fetch(f"{PATH}?target={quote(target, safe='')}")
    except (StorageUnavailable, StorageTimeout):
        return _unavailable(target, "host_service_unreachable", "the host service is not reachable from the gateway, so the connection cannot be checked yet")
    if status != 200:
        return _unavailable(target, "host_service_error", f"the host service answered {status}")
    return parse_report(body, target)
