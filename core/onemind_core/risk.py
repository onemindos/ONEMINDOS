# SPDX-License-Identifier: Apache-2.0
"""Market 3.0 task 4: one risk level per app (MARKET-3.md section 4.4), computed on the box.

Green, Amber, Red or Blocked, with plain reasons. Only proof of harm blocks (malware, a secret, a
failed gate that is not a CVE, a tier set by a human, a licence class that is never allowed). A CVE
alone never blocks: a fixable CRITICAL is Red, which is an L2 approval by the owner in person and
shows the CVE count. Red is **off by default** (ONEMIND_RISK_ALLOW_RED=1 turns it on, until
MARKET-Z1 is decided): while it is off, a Red app still shows Red and the gate refuses it exactly
as before.

The level is read from what the box already holds: the app's scan record (scan.py: CI record or
this box's own per-digest scan), its tier and its licence class. What is not recorded yet is said
so, never guessed. Market 3.0 task 7 adds the CISA KEV list: a CVE on it that the scan found in the app's
images is Red, even when the scan passed, because it is being exploited now. A VEX statement never hides a
KEV CVE (the suppressed ids still reach the record, second review N-02). The list comes from the signed catalogue release (vexkev.py); without one, "kev" stays in
`unchecked`. Not computed yet, because the box holds no such data: signature and provenance
classes P1/P2/P3, digest-versus-catalogue checks, "withdrawn", and sandbox
violations (the install gate still refuses those at approval time). A tier "verified" app counts
as a known publisher; anything else is P3.

The level never approves anything. The approval rules (owner only, no agent, no standing rule for
Red) are enforced in actions.py through RiskGate; this module only decides which level the facts give.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime

from .audit import AuditLog
from .auth import Principal
from .catalog import AppEntry
from .errors import ApiError
from .ledger import Action
from .scan import MAX_AGE, MAX_FUTURE_SKEW, ScanRecord
from .sections import FALSE, TRUE, config_section

ENV = "ONEMIND_RISK_ALLOW_RED"
LEVELS = ("green", "amber", "red", "blocked")
UNCHECKED = ["signature", "kev", "digest_vs_catalogue", "sandbox", "withdrawn"]
KEV_SHOWN = 5  # CVE ids named in the reason text; the count is always exact


@config_section("risk")
@dataclass(frozen=True)
class RiskSettings:
    allow_red: bool = False  # ONEMIND_RISK_ALLOW_RED=1: L2 approval of a fixable CRITICAL (off until MARKET-Z1)

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> RiskSettings:
        raw = (env.get(ENV) or "").strip().lower()
        if raw in ("",) + FALSE:
            return cls(allow_red=False)
        if raw in TRUE:
            return cls(allow_red=True)
        raise ValueError(f"{ENV} must be 1 or 0, got {raw!r}")


def _r(code: str, text: str) -> dict:
    return {"code": code, "text": text}


def _plural(n: int, one: str, many: str) -> str:
    return one if n == 1 else many


def _scan_age_problem(record: ScanRecord | None, now: datetime) -> dict | None:
    if record is None:
        return _r("scan_missing", "No security scan of this app is on record. The box scans it when you ask to install it.")
    age = now - record.scanned_at
    if age < -MAX_FUTURE_SKEW:
        return _r("scan_invalid", "The scan record is dated in the future, so it cannot be trusted.")
    if age > MAX_AGE:
        return _r("scan_stale", f"The last scan is {age.days} days old; a scan from the last 7 days is needed. "
                                "The box scans again when you ask to install it.")
    return None


def kev_hits(app: AppEntry, kev: frozenset[str] | None) -> list[str]:
    """The KEV CVEs the app's scan found in its images (sorted); [] without a list or without CVE ids in the record."""
    cves = ((app.scan.findings if app.scan else None) or {}).get("cves") or []
    return sorted(set(cves) & kev) if kev else []


def assess(app: AppEntry, now: datetime, allow_red: bool, kev: frozenset[str] | None = None) -> dict:
    """The risk level of the app now: {level, approval, approvable, standing_rule_allowed, reasons, fix, ...}.

    `kev` is the CISA KEV list of the active catalogue release (None: the box has none, so it is not checked)."""
    record = app.scan
    md = app.manifest.get("metadata") or {}
    blockers: list[dict] = []
    amber: list[dict] = []
    red: list[dict] = []
    fix: str | None = None

    if md.get("tier") == "blocked":
        blockers.append(_r("tier_blocked", "A person reviewed this app and blocked it."))
        fix = "Only a human review can lift this."
    if app.licence_class == "blocked":
        blockers.append(_r("licence_never", "The app's licence class is never allowed on OneMind."))
        fix = fix or "Nothing on this box can change an app's licence."
    problem = _scan_age_problem(record, now)
    if problem is not None:
        blockers.append(problem)
        fix = fix or "Ask to install the app: the box scans it first and shows its level again."
    elif record is not None:
        f = record.findings or {}
        crit = f.get("critical_fixable") or 0
        if record.malware:
            blockers.append(_r("malware", f"The scan found {record.malware} malware hit(s)."))
            fix = fix or "Wait for the publisher to ship a clean image."
        if f.get("secrets"):
            blockers.append(_r("secret", f"The scan found {f['secrets']} secret(s) baked into an image layer."))
            fix = fix or "Wait for the publisher to remove the secret and rotate it."
        if record.result != "pass" and not blockers:
            if crit and not f.get("other_fail"):
                red.append(_r("critical_fixable", f"{crit} CRITICAL {_plural(crit, 'vulnerability', 'vulnerabilities')} with a "
                                                  "fix available (the publisher has not rebuilt the image yet)."))
            else:
                blockers.append(_r("scan_failed", record.reason or "The app failed its last security scan."))
                fix = fix or "See the scan reason; a new scan or a new release is needed."
        elif crit and not blockers:
            red.append(_r("critical_fixable", f"{crit} CRITICAL {_plural(crit, 'vulnerability', 'vulnerabilities')} with a fix available."))
        if not blockers:
            unfixed = max((f.get("critical") or 0) - crit, 0)
            if unfixed:
                amber.append(_r("critical_unfixed", f"{unfixed} CRITICAL {_plural(unfixed, 'vulnerability', 'vulnerabilities')} "
                                                    "that no patch exists for yet."))
            if f.get("high_fixable"):
                amber.append(_r("high_fixable", f"{f['high_fixable']} HIGH vulnerabilities with a fix available."))
            elif f.get("high") and f.get("high_fixable") is None:
                amber.append(_r("high_unknown", f"{f['high']} HIGH vulnerabilities; the scan does not say which have a fix."))
            if record.malware is None:
                amber.append(_r("malware_unknown", "The scan did not record a malware check result."))
    hits = [] if blockers else kev_hits(app, kev)
    if hits:
        shown = ", ".join(hits[:KEV_SHOWN]) + (f" and {len(hits) - KEV_SHOWN} more" if len(hits) > KEV_SHOWN else "")
        red.append(_r("kev", f"{len(hits)} {_plural(len(hits), 'vulnerability', 'vulnerabilities')} in this app's images "
                             f"{_plural(len(hits), 'is', 'are')} on CISA's Known Exploited Vulnerabilities list "
                             f"(attackers use {_plural(len(hits), 'it', 'them')} now): {shown}."))
    if type(app) is not AppEntry:
        amber.append(_r("own_source", "This app comes from a community source or your own repository, not the signed catalogue."))
    elif md.get("tier") not in ("verified", "blocked"):
        amber.append(_r("publisher_unverified", "The publisher is not a verified one (provenance class P3)."))
    if app.licence_class == "unknown":
        amber.append(_r("licence_review", "The licence needs a review before you accept it."))

    if blockers:
        level, reasons = "blocked", blockers
    elif red:
        level, reasons = "red", red + amber
    elif amber:
        level, reasons = "amber", amber
    else:
        level, reasons = "green", [_r("clean", "Verified publisher, no fixable CRITICAL vulnerability, no malware or secret, licence is fine.")]
    if level == "red" and not allow_red:
        reasons = reasons + [_r("red_off", f"This box does not install Red apps, those with a fixable CRITICAL or an actively "
                                           f"exploited (KEV) vulnerability ({ENV} is off).")]
        fix = "Wait for the publisher to rebuild the image; the box shows the new level then."
    return {
        "app_id": app.id, "level": level,
        "approvable": level in ("green", "amber") or (level == "red" and allow_red),
        "approval": {"green": "L1", "amber": "L1", "red": "L2"}.get(level),
        "standing_rule_allowed": level == "green" and type(app) is AppEntry and md.get("tier") == "verified",
        "red_enabled": allow_red, "reasons": reasons, "fix": fix if level in ("blocked", "red") else None,
        "scan": record.summary() if record is not None else None,
        "unchecked": UNCHECKED if kev is None else [u for u in UNCHECKED if u != "kev"],
    }


class RiskGate:
    """The one place the Red row changes an approval (actions.py calls it when the scan gate refuses)."""

    def __init__(self, allow_red: bool, audit: AuditLog, kev: Callable[[], frozenset[str] | None] | None = None):
        self.allow_red, self.audit = allow_red, audit
        self._kev = kev or (lambda: None)

    def describe(self, app: AppEntry, now: datetime) -> dict:
        return assess(app, now, self.allow_red, self._kev())

    def kev_problem(self, app: AppEntry, now: datetime) -> str | None:
        """Why a scan that passed still stops the install: its images hold a KEV CVE (a Red row, L2 by the owner)."""
        hits = kev_hits(app, self._kev())
        if not hits:
            return None
        return (f"app {app.id!r} is Red: {len(hits)} vulnerability(ies) in its images are on CISA's Known Exploited "
                f"Vulnerabilities list ({', '.join(hits[:KEV_SHOWN])})")

    def describe_red(self, app: AppEntry, now: datetime) -> str:
        return assess(app, now, True, self._kev())["level"]

    def accepts_red(self, principal: Principal, a: Action, app: AppEntry, now: datetime, extra, standing: dict | None) -> bool:
        """True when the scan refusal is a Red finding the owner may accept with L2; False leaves the refusal alone.

        Raises 403 for a standing rule (Red is never delegated) and 401 step_up_required without a
        passkey or action-bound proof. Agents may ask for the install; only the owner approves."""
        if not self.allow_red or self.describe_red(app, now) != "red":
            return False
        if standing is not None or not principal.is_owner:
            self.audit.append("authz.denied", principal.as_dict(), a.id,
                              {"attempted": "approve a Red app", "app_id": app.id, "reason": "red_needs_owner_in_person"})
            raise ApiError(403, "permission_denied", "a Red app needs the owner in person; no standing rule")
        if not (extra.webauthn or extra.verified_presence):
            raise ApiError(401, "unauthenticated", f"app {app.id!r} is Red (a fixable CRITICAL or an actively exploited vulnerability): it needs L2 verification",
                           reason="step_up_required")
        record = app.scan
        self.audit.append("app.risk_accepted", principal.as_dict(), a.id,
                          {"app_id": app.id, "level": "red",
                           "critical_fixable": ((record.findings if record else None) or {}).get("critical_fixable"),
                           "kev": kev_hits(app, self._kev())})
        return True
