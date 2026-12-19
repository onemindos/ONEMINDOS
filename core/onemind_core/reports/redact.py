# SPDX-License-Identifier: Apache-2.0
"""Redaction for problem reports (Report a problem).

A report holds text the owner typed, the dashboard route, the last dashboard actions and the gateway's recent log
lines. Each of them passes through `ReportRedactor` before it is stored, and the stored report is redacted again
when it is read, so a rule added later also covers older reports. It extends the journal rules (journalfilter.py:
Authorization headers, bearer and Basic credentials, key=value secrets, URL credentials, JWTs, PEM blocks, cloud
and forge keys, WireGuard, age and NATS keys, e-mail, IP and MAC addresses) with what a report can also carry:

- cookies (`Cookie:` and `Set-Cookie:` headers, the whole value);
- every OneMind token (`om_<kind>_…`), and long random strings that look like a token without a name;
- keys in URLs (`?token=`, `&key=`, `#access_token=`, `?code=`, `?sig=` …);
- env-style `NAME=VALUE` where the name says secret (`*_KEY`, `*_TOKEN`, `*_PASS*`, `*_SECRET*`, `*_SEED` …);
- join codes (7KQ4-M2XP-9D3F) and join QR texts (`onemind-join:v2?…`), sign-in recovery codes (XXXXX-XXXXX),
  disk recovery keys (eight groups of eight modhex letters) and named one-time codes (box code, PIN, OTP).

Like the other filters it replaces and never drops, and it is a safety net: the dashboard never captures form
contents in the first place."""

from __future__ import annotations

import re
from typing import Any

from ..journalfilter import JournalRedactor
from ..monitoring.redact import MAX_LINE, R

_CROCKFORD = "0-9A-HJKMNP-TV-Z"
_RECOVERY = "A-HJKMNP-Z2-9"
_SECRET_WORDS = (r"key|token|secret|sig|signature|auth|password|passwd|pwd|pass|session|ticket|otp|pin|jwt"
                 r"|credential|code|cookie|nonce|state")

_NAMES = (r"passw(?:or)?d|passwd|pwd|secret|token|api[_-]?key|apikey|access[_-]?key|private[_-]?key|client[_-]?secret"
          r"|credential|session[_-]?id|cookie|passphrase|recovery[_-]?(?:code|key)|join[_-]?code|box[_-]?code")
# Run before the journal rules: a quoted value is hidden whole, spaces and all ("correct horse battery staple"),
# where the base rule would stop at the first space.
_QUOTED = re.compile(r"(?i)([\"']?\b[\w.-]*(?:" + _NAMES + r")[\w.-]*[\"']?\s*[:=]\s*)(\"[^\"\n]*\"|'[^'\n]*')")

_RULES: list[tuple[re.Pattern, Any]] = [
    # A cookie header: everything after the name is the value (several cookies, attributes and all).
    (re.compile(r"(?i)\b((?:set-)?cookie\s*[:=]\s*).+"), r"\1" + R),
    # A join QR text carries the join code and the hub's pin.
    (re.compile(r"(?i)onemind-join:v[0-9]+\?\S+"), R),
    # Any OneMind token, whatever its kind (pat, ses, app, wopi, agt …).
    (re.compile(r"\bom_[a-z]{2,6}_[A-Za-z0-9_-]{8,}"), R),
    # A key in a URL's query or fragment: ?token=…, &api_key=…, #access_token=…, ;jsessionid=…
    (re.compile(r"(?i)([?&#;][\w.-]*(?:" + _SECRET_WORDS + r")[\w.-]*=)[^&#\s\"'<>]+"), r"\1" + R),
    # Env-style NAME=VALUE whose upper-case name says secret, quoted or not.
    (re.compile(r"\b([A-Z][A-Z0-9_]*(?:KEY|TOKEN|SECRET|PASS|PWD|AUTH|CRED|SEED|PIN|SALT|PRIVATE|SIGNATURE|COOKIE)"
                r"[A-Z0-9_]*\s*=\s*)(?:\"[^\"]*\"|'[^']*'|\S+)"), r"\1" + R),
    # A named one-time code: box code, join code, recovery code or key, setup or pairing code, PIN, OTP, passphrase.
    (re.compile(r"(?i)([\"']?\b(?:box|join|recovery|pair(?:ing)?|setup|invite|one[_-]?time|verification)[_ -]?"
                r"(?:code|key|phrase)s?[\"']?\s*[:=]\s*[\"']?)[^\s\"',;&}]+"), r"\1" + R),
    (re.compile(r"(?i)([\"']?\b(?:pin|otp|totp|passphrase|seed)[\"']?\s*[:=]\s*[\"']?)[^\s\"',;&}]+"), r"\1" + R),
    # A join code (fabric.new_join_code): 12 Crockford characters in three groups of four.
    (re.compile(rf"(?i)(?<![0-9A-Za-z-])[{_CROCKFORD}]{{4}}-[{_CROCKFORD}]{{4}}-[{_CROCKFORD}]{{4}}(?![0-9A-Za-z-])"), R),
    # A sign-in recovery code (identity/crypto.new_recovery_codes): XXXXX-XXXXX, upper case as it is printed
    # (lower case would also hide ordinary hyphenated words).
    (re.compile(rf"(?<![0-9A-Za-z-])[{_RECOVERY}]{{5}}-[{_RECOVERY}]{{5}}(?![0-9A-Za-z-])"), R),
    # A disk recovery key (systemd-cryptenroll --recovery-key): eight groups of eight modhex letters.
    (re.compile(r"(?<![a-z-])[cbdefghijklnrtuv]{8}(?:-[cbdefghijklnrtuv]{8}){7}(?![a-z])"), R),
    # A long hex string (openssl rand -hex 32 tokens, raw keys); 40-character commit ids stay readable.
    (re.compile(r"(?i)(?<![0-9a-f])[0-9a-f]{48,}(?![0-9a-f])"), R),
]
# A long random run with upper case, lower case and digits is a token even with no name around it.
_RANDOMISH = re.compile(r"(?<![A-Za-z0-9_-])[A-Za-z0-9_-]{32,}(?![A-Za-z0-9_-])")


def _randomish(m: re.Match) -> str:
    s = m.group(0)
    if any(c.islower() for c in s) and any(c.isupper() for c in s) and any(c.isdigit() for c in s):
        return R
    return s


class ReportRedactor(JournalRedactor):
    """JournalRedactor plus the report rules; one instance per stream of lines (PEM blocks span lines)."""

    def line(self, text: str) -> str:
        out = super().line(_QUOTED.sub(lambda m: m.group(1) + '"' + R + '"', text[:MAX_LINE]))
        if out == R:
            return out
        for pattern, repl in _RULES:
            out = pattern.sub(repl, out)
        return _RANDOMISH.sub(_randomish, out)


def redact_text(text: str) -> str:
    """Every line of `text` (one redactor across them, so a multi-line private key is hidden whole)."""
    r = ReportRedactor()
    return "\n".join(r.line(x) for x in text.split("\n"))


def redact_tree(value: Any) -> Any:
    """Every string in a JSON-like tree, keys left alone. A value under a key that names a secret is replaced."""
    if isinstance(value, str):
        return redact_text(value)
    if isinstance(value, list):
        return [redact_tree(v) for v in value]
    if isinstance(value, dict):
        return {k: (R if _secret_key(k) and isinstance(v, str) else redact_tree(v)) for k, v in value.items()}
    return value


_KEY = re.compile(r"(?i)(?:passw|secret|token|api[_-]?key|cookie|authorization|credential|private[_-]?key|recovery|"
                  r"join[_-]?code|box[_-]?code|otp|^pin$|passphrase|seed)")


def _secret_key(key: str) -> bool:
    return bool(_KEY.search(key))
