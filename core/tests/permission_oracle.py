# SPDX-License-Identifier: Apache-2.0
"""What the permission rule book must answer, written down from the decisions, not from the code.

This module is the independent half of the permission proof (docs/redirection/phase-0/permission-rules-proof.md).
It imports nothing from `onemind_core`: every list below is typed out again from its source, so a wrong edit in
`permissions/` cannot also change what is expected.

Sources: D-017 (file shares), D-024 (radio), D-027 (modes, physical), D-028 (defaults, taint, passkey first),
D-029 (the gateway decides), the AI input rule AIG-04, and the order in the permissions design section 3.4.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, NamedTuple

AI = ("agent", "plugin")
KNOWN_RISKS = ("read", "write", "sensitive", "destructive", "actuate")
NEEDS_A_PERSON_RISKS = ("destructive", "actuate")
KNOWN_MODES = ("locked", "ask", "remember", "auto", "headless", "bypass")
RULES_APPLY_IN = ("remember", "auto", "headless", "bypass")
# D-028: the owner may accept the outside-text risk per action type; the founder's call of 2026-12-06 names one.
RISK_MAY_BE_ACCEPTED_FOR = ("app.start",)
# The hard floor's "gives something access" list (design 3.4 item 4).
GIVES_ACCESS = (
    "agent.resume", "agentbrowser.site.allow", "automation.rule.create", "automation.rule.enable",
    "automation.rule.update", "backup.kit.attach", "backup.kit.issue", "data.grant", "host.grant", "node.join",
    "node.set_role", "os.update.settings", "plugin.key.enroll", "tls.acme.set",
)


class Expected(NamedTuple):
    outcome: str
    reason: str
    step: int
    floor: tuple[str, ...] = ()
    via: str | None = None


def person_needed(f: Any) -> tuple[str, ...]:
    """Every reason this request must have a person at the time, in the design's order."""
    t = f.action_type
    # "The owner accepts the risk" lifts one item only (outside text), for one small digital action.
    lifted = f.accepted and t in RISK_MAY_BE_ACCEPTED_FOR and f.risk in ("read", "write") and not f.physical
    table = (
        ("physical", f.physical),                                              # D-027
        ("destructive", f.risk == "destructive"),                              # D-028
        ("actuate", f.risk == "actuate"),                                      # D-027
        ("exposed", f.exposed and not lifted),                                 # D-028: always treated as tainted
        ("tainted", f.tainted and not f.exposed and not lifted),               # AIG-04
        ("grants_access", t in GIVES_ACCESS or f.network_paths),               # design 3.4
        ("secrets", f.sealed),                                                 # design 3.4
        ("radio_transmit", t.startswith("radio.") and "transmit" in t),        # D-024
        ("smb_share", t == "files.share.create" and f.kind in AI),             # D-017
        ("licence", not f.licence_green),                                      # design 3.4
    )
    return tuple(name for name, hit in table if hit)


def expected(f: Any) -> Expected:
    """The one right answer for these facts."""
    # Stop buttons beat everything (D-029), then "locked", then a deny, then what the token may ask.
    if f.kind in AI and f.agents_stopped:
        return Expected("refuse", "agents_stopped", 1)
    if f.motion_lockout and f.physical:
        return Expected("refuse", "motion_lockout", 1)
    if f.kind == "automation" and f.automation_paused:
        return Expected("refuse", "automation_paused", 1)
    if f.mode == "locked":
        return Expected("refuse", "mode_locked", 2)
    if f.deny is not None:
        return Expected("refuse", "denied_by_rule", 3, via=f.deny)
    if not f.scope_ok:
        return Expected("refuse", "scope", 4)
    if f.risk not in KNOWN_RISKS:
        return Expected("refuse", "unknown_risk", 5)
    floor = person_needed(f)
    if floor:
        return Expected("refuse" if f.mode == "headless" else "wait", "floor:" + floor[0], 6, floor)
    asks = f.mode == "ask" or f.mode not in KNOWN_MODES                        # D-028: "always ask" is the start
    if not f.clock_trusted:
        return Expected("wait", "clock_untrusted", 7)
    if not f.floor_settings_on:
        return Expected("wait", "floor_settings_off", 7)
    if not f.owner_passkey and not asks:
        return Expected("wait", "no_owner_passkey", 7)                         # D-028: nothing loosened before it
    if asks:
        return Expected("wait", "mode_ask", 8)
    if f.rule:
        return Expected("approve", "rule", 10, via=f.rule)                     # D-027: approved in advance
    if f.mode == "headless":
        return Expected("refuse", "no_rule", 11)
    return Expected("wait", "no_rule", 12)


class Property(NamedTuple):
    """One safety rule with no order in it: whenever `when` holds, the outcome is one of `allowed`."""

    rule: int  # the requirement number in the 30-row table
    name: str
    when: Callable[[Any], bool]
    allowed: frozenset[str]
    reads: tuple[str, ...] = ()  # the non-boolean facts `when` looks at (lets the raw walk reuse its answer)


_NO = frozenset({"refuse"})
_NOT_YES = frozenset({"refuse", "wait"})

PROPERTIES = (
    Property(3, "physical never automatic", lambda f: f.physical, _NOT_YES),
    Property(5, "a floor item is never automatic", lambda f: bool(person_needed(f)), _NOT_YES, ("kind", "action_type", "risk")),
    Property(5, "destructive or actuate never automatic", lambda f: f.risk in NEEDS_A_PERSON_RISKS, _NOT_YES, ("risk",)),
    Property(5, "secrets never automatic", lambda f: f.sealed, _NOT_YES),
    Property(5, "opening a network path never automatic", lambda f: f.network_paths, _NOT_YES),
    Property(5, "giving access never automatic", lambda f: f.action_type in GIVES_ACCESS, _NOT_YES, ("action_type",)),
    Property(5, "a licence that is not green never automatic", lambda f: not f.licence_green, _NOT_YES),
    Property(6, "a deny always refuses", lambda f: f.deny is not None, _NO, ("deny",)),
    Property(7, "locked always refuses", lambda f: f.mode == "locked", _NO, ("mode",)),
    Property(8, "unknown risk always refuses", lambda f: f.risk not in KNOWN_RISKS, _NO, ("risk",)),
    Property(9, "ask or unknown mode never automatic", lambda f: f.mode not in RULES_APPLY_IN, _NOT_YES, ("mode",)),
    Property(10, "floor settings off never automatic", lambda f: not f.floor_settings_on, _NOT_YES),
    Property(10, "motion lockout refuses physical", lambda f: f.motion_lockout and f.physical, _NO),
    Property(10, "a missing scope refuses", lambda f: not f.scope_ok, _NO),
    Property(11, "clock not trusted never automatic", lambda f: not f.clock_trusted, _NOT_YES),
    Property(12, "no owner passkey never automatic", lambda f: not f.owner_passkey, _NOT_YES),
    Property(17, "outside text never automatic without acceptance",
             lambda f: (f.tainted or f.exposed) and not f.accepted, _NOT_YES),
    Property(17, "acceptance helps only app.start",
             lambda f: (f.tainted or f.exposed) and f.action_type not in RISK_MAY_BE_ACCEPTED_FOR, _NOT_YES, ("action_type",)),
    Property(18, "AI never makes a file share", lambda f: f.kind in AI and f.action_type == "files.share.create", _NOT_YES, ("kind", "action_type")),
    Property(19, "radio transmit never automatic",
             lambda f: f.action_type.startswith("radio.") and "transmit" in f.action_type, _NOT_YES, ("action_type",)),
    Property(24, "agents stopped refuses every AI request", lambda f: f.agents_stopped and f.kind in AI, _NO, ("kind",)),
    Property(24, "automation paused refuses automations",
             lambda f: f.automation_paused and f.kind == "automation", _NO, ("kind",)),
    Property(2, "no rule means no automatic yes", lambda f: not f.rule, _NOT_YES, ("rule",)),
)
