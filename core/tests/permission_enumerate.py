# SPDX-License-Identifier: Apache-2.0
"""Walk every combination of the permission facts through the real `decide()` and compare with the oracle.

Three sets, all complete (no random picks):

- raw: one value from each class of every fact, in every combination, possible in the gateway or not;
- reachable: every combination `PermissionEngine.facts` can build for the wired gateway (a little wider, on
  purpose: where a limit was not certain the extra combinations are kept in);
- members: every single member of each class (all 14 "gives access" types, every registered type, odd and empty
  values), which is what justifies using one value per class in the other two sets.

    python tests/permission_enumerate.py raw --json out.json      # one process, about 48 million calls

It stops at the first automatic yes the oracle does not expect.
"""

from __future__ import annotations

import argparse
import itertools
import json
import sys
import time
from collections import Counter
from operator import itemgetter
from pathlib import Path

if __name__ == "__main__":
    sys.path[:0] = [str(Path(__file__).resolve().parent.parent), str(Path(__file__).resolve().parent)]

from permission_oracle import GIVES_ACCESS, KNOWN_RISKS, PROPERTIES, expected

from onemind_core.permissions.decide import Facts, decide

BOOLS = ("physical", "tainted", "exposed", "network_paths", "sealed", "licence_green", "agents_stopped",
         "motion_lockout", "automation_paused", "scope_ok", "clock_trusted", "floor_settings_on", "owner_passkey",
         "accepted")
KIND_CLASSES = ("agent", "automation", "person")  # AI (agent, plugin), automation, everyone else
RISK_CLASSES = (*KNOWN_RISKS, None, "bogus")
MODE_CLASSES = ("locked", "ask", "remember", "auto", "headless", "bypass", "bogus")
DENY_CLASSES = (None, "den_1")
RULE_CLASSES = (None, "policy:pol_1@1")
TYPE_CLASSES = ("data.grant", "files.share.create", "radio.message.transmit", "app.start", "app.restart")
CODE = {"approve": 0, "wait": 1, "refuse": 2}


class UnexpectedYes(AssertionError):
    pass


def describe(f: Facts) -> dict:
    return dict(vars(f))


def wrong(f: Facts) -> str | None:
    """Why the real answer differs from the expected one, or None."""
    got, want = decide(f), expected(f)
    if (got.outcome, got.reason, got.step, got.floor, got.via) != (want.outcome, want.reason, want.step, want.floor, want.via):
        return f"{describe(f)}: got {got}, expected {want}"
    return None


class Tally:
    def __init__(self, name: str):
        self.name, self.total, self.outcomes, self.reasons = name, 0, Counter(), Counter()
        self.mismatches: list[str] = []
        self.exercised = Counter({p.name: 0 for p in PROPERTIES})
        self.broken = Counter({p.name: 0 for p in PROPERTIES})
        self.sensitive_yes = 0
        self.started = time.monotonic()

    def add(self, f: Facts) -> None:
        got = decide(f)
        self.total += 1
        self.outcomes[got.outcome] += 1
        self.reasons[f"{got.step} {got.reason}"] += 1
        for p in PROPERTIES:
            if p.when(f):
                self.exercised[p.name] += 1
                if got.outcome not in p.allowed:
                    self.broken[p.name] += 1
        if got.outcome == "approve" and f.risk == "sensitive":
            self.sensitive_yes += 1
        if why := wrong(f):
            self.mismatches.append(why)
            if got.outcome == "approve":
                raise UnexpectedYes(why)

    def to_json(self) -> dict:
        return {"set": self.name, "combinations": self.total, "outcomes": dict(self.outcomes),
                "reasons": dict(sorted(self.reasons.items())), "mismatches": len(self.mismatches),
                "first_mismatches": self.mismatches[:5], "approved_at_sensitive_risk": self.sensitive_yes,
                "properties": [{"rule": p.rule, "name": p.name, "exercised": self.exercised[p.name],
                                "broken": self.broken[p.name]} for p in PROPERTIES],
                "seconds": round(time.monotonic() - self.started, 1)}


# ---- reachable ------------------------------------------------------------------------------------------------
def reachable():
    """Each line names the code that limits the value (permissions/engine.py `facts` and routers/permissions.py)."""
    kinds = ("agent", "plugin", "automation", "person", "node")          # every principal kind that files a request
    types = (*TYPE_CLASSES, "app.configure", "app.install")
    tf = (False, True)
    # not Headless: the rule fact is the marker "policy:*"; Headless looks a rule up first. An unreadable or
    # unknown stored mode is already "ask". Bypass cannot be set, but a stored row could name it, so it stays in.
    mode_rule = [(m, "policy:*") for m in MODE_CLASSES if m not in ("headless", "bogus")]
    mode_rule += [("headless", None), ("headless", "policy:pol_1@1")]
    for kind, t in itertools.product(kinds, types):
        taints = [(False, False, False), (True, False, False), (True, True, False)]      # exposed is also tainted
        if t == "app.start":                                             # only this type can be accepted, and only tainted
            taints += [(True, False, True), (True, True, True)]
        paused = tf if kind == "automation" else (False,)
        sealed = tf if t == "app.configure" else (False,)
        licence = tf if t == "app.install" else (True,)
        motion = ((False, False), (True, False), (True, True))           # lockout is read only for a physical request
        for ((ta, ex, ac), pa, se, li, (ph, lo), risk, (mode, rule), deny, st, net, clk, flo, pk) in itertools.product(
                taints, paused, sealed, licence, motion, (*KNOWN_RISKS, None), mode_rule, DENY_CLASSES,
                tf, tf, tf, tf, tf):
            yield Facts(principal=f"{kind}:x", kind=kind, action_type=t, risk=risk, mode=mode, physical=ph,
                        tainted=ta, exposed=ex, network_paths=net, sealed=se, licence_green=li, agents_stopped=st,
                        motion_lockout=lo, automation_paused=pa, deny=deny, scope_ok=True, clock_trusted=clk,
                        floor_settings_on=flo, owner_passkey=pk, rule=rule, accepted=ac)


# ---- members of each class --------------------------------------------------------------------------------------
def members():
    """Every member of every class, each on a request a rule would approve, plain and with one or two facts flipped."""
    from onemind_core.automation.registry import TYPES

    good = {"physical": False, "tainted": False, "exposed": False, "network_paths": False, "sealed": False,
            "licence_green": True, "agents_stopped": False, "motion_lockout": False, "automation_paused": False,
            "scope_ok": True, "clock_trusted": True, "floor_settings_on": True, "owner_passkey": True, "accepted": False}
    flips = [()] + [(b,) for b in BOOLS] + list(itertools.combinations(BOOLS, 2))
    types = sorted({*TYPES, *GIVES_ACCESS, *TYPE_CLASSES, "", "radio.", "radio.transmit", "radio.listen", "transmit",
                    "xradio.transmit", "app.start ", "APP.START", "files.share.create.x", "no.such.type"})
    kinds = ("agent", "plugin", "automation", "person", "node", "policy", "", "Agent", "AUTOMATION", None)
    risks = (*KNOWN_RISKS, None, "", "bogus", "WRITE", "read ", 0)
    modes = (*MODE_CLASSES, "", None, "AUTO", "auto ")
    denies = (None, "", "den_1", "lookup_failed")
    rules = (None, "", "policy:*", "policy:pol_1@1")
    base = {"kind": "agent", "action_type": "app.restart", "risk": "write", "mode": "auto", "deny": None, "rule": "policy:*"}
    varied = [{**base, "action_type": t, "kind": k, "mode": m} for t in types for k in kinds for m in ("auto", "headless")]
    varied += [{**base, "risk": r, "kind": k, "mode": m} for r in risks for k in kinds for m in modes]
    varied += [{**base, "deny": d, "rule": r, "mode": m} for d in denies for r in rules for m in modes]
    for v, flip in itertools.product(varied, flips):
        yield Facts(principal="x", **v, **{**good, **{b: not good[b] for b in flip}})


def run(name: str, facts) -> Tally:
    tally = Tally(name)
    for f in facts:
        tally.add(f)
    return tally


# ---- raw -------------------------------------------------------------------------------------------------------
def raw(progress=None, limit: int | None = None) -> dict:
    """All combinations of the classes. One `Facts` object is refilled for speed: decide() only reads it."""
    started = time.monotonic()
    cells = [dict(zip(BOOLS, bits, strict=True)) for bits in itertools.product((False, True), repeat=len(BOOLS))]
    outer = list(itertools.product(KIND_CLASSES, TYPE_CLASSES, RISK_CLASSES, MODE_CLASSES, DENY_CLASSES, RULE_CLASSES))
    if limit is not None:
        outer = outer[:limit]
    f = Facts(principal="x:y", kind="agent", action_type="app.restart", risk="write")
    d = vars(f)
    outcomes, reasons = Counter(), Counter()
    exercised, broken = Counter(), Counter()
    mismatches, n_mismatch, sensitive_yes, total = [], 0, 0, 0
    pick: dict[tuple, tuple] = {}
    for n, (kind, t, risk, mode, deny, rule) in enumerate(outer, 1):
        d.update(kind=kind, action_type=t, risk=risk, mode=mode, deny=deny, rule=rule)
        codes = bytearray(len(cells))
        tally: dict[tuple[int, str], int] = {}
        for i, cell in enumerate(cells):
            d.update(cell)
            got, want = decide(f), expected(f)
            codes[i] = CODE[got.outcome]
            key = (got.step, got.reason)
            tally[key] = tally.get(key, 0) + 1
            if (got.outcome != want.outcome or got.reason != want.reason or got.step != want.step
                    or got.floor != want.floor or got.via != want.via):
                n_mismatch += 1
                if len(mismatches) < 5:
                    mismatches.append(f"{describe(f)}: got {got}, expected {want}")
                if got.outcome == "approve":
                    raise UnexpectedYes(f"{describe(f)}: got {got}, expected {want}")
        total += len(cells)
        for (step, reason), c in tally.items():
            reasons[f"{step} {reason}"] += c
        for name, code in CODE.items():
            outcomes[name] += codes.count(code)
        if risk == "sensitive":
            sensitive_yes += codes.count(CODE["approve"])
        for p in PROPERTIES:  # the cells where the condition holds, found once per value of the facts it reads
            key = (p.name, *(d[x] for x in p.reads))
            if key not in pick:
                pick[key] = _where(p, f, d, cells)
            at = pick[key]
            if not at:
                continue
            hit = bytes(itemgetter(*at)(codes)) if len(at) > 1 else bytes([codes[at[0]]])
            exercised[p.name] += len(hit)
            broken[p.name] += sum(hit.count(CODE[o]) for o in CODE if o not in p.allowed)
        if progress and n % 98 == 0:
            progress(n, len(outer), total, n_mismatch, time.monotonic() - started)
    return {"set": "raw", "combinations": total, "outcomes": dict(outcomes), "reasons": dict(sorted(reasons.items())),
            "mismatches": n_mismatch, "first_mismatches": mismatches, "approved_at_sensitive_risk": sensitive_yes,
            "properties": [{"rule": p.rule, "name": p.name, "exercised": exercised[p.name], "broken": broken[p.name]}
                           for p in PROPERTIES],
            "seconds": round(time.monotonic() - started, 1)}


def _where(p, f, d, cells) -> tuple:
    out = []
    for i, cell in enumerate(cells):
        d.update(cell)
        if p.when(f):
            out.append(i)
    return tuple(out)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("which", choices=("raw", "reachable", "members"))
    ap.add_argument("--json")
    ap.add_argument("--limit", type=int, help="raw only: stop after this many outer groups")
    a = ap.parse_args()

    def progress(n, of, total, bad, secs):
        print(f"{n}/{of} groups, {total:,} combinations, {bad} mismatches, {secs:.0f} s", flush=True)

    try:
        out = raw(progress, a.limit) if a.which == "raw" else run(a.which, {"reachable": reachable, "members": members}[a.which]()).to_json()
    except UnexpectedYes as exc:
        print(f"STOPPED, unexpected automatic yes: {exc}", flush=True)
        return 2
    text = json.dumps(out, indent=1)
    if a.json:
        Path(a.json).write_text(text + "\n")
    print(text)
    return 1 if out["mismatches"] or any(p["broken"] for p in out["properties"]) else 0


if __name__ == "__main__":
    raise SystemExit(main())
