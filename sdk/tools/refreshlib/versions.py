# SPDX-License-Identifier: Apache-2.0
"""Version policy: which upstream tags an app may move to (spec.updates.track in onemind.app.yaml).

A policy has two parts, both optional:
- `tags`: a regular expression a tag must match in full. Its capture groups are the version numbers (`(\\d+)`);
  without groups every run of digits counts. Without `tags`, the pattern is made from the tag pinned today, so
  `1.37.5` follows `X.Y.Z`, `2.5.12-rootless` follows `X.Y.Z-rootless`, `v1.6.2-ls374` follows `vX.Y.Z-lsN` and a
  build hash (`2026.11.11-626105eec`) may change without counting as a version.
- `range`: comparators on those numbers, separated by spaces or commas: `>=1.2`, `<2`, `=3.1.0`, `^1.37` (same
  major), `~1.37` (same minor). Without `range`, the app's own image stays on today's major version, except for date
  or build numbers (a first number of 100 or more, such as `2026.11.2` or `261029`), which have no major to keep.
  A helper image (a database, cache or extension image the app runs next to its own, with no track entry) only moves
  its last number: `9.1.3-trixie` may become `9.1.4-trixie`, never `9.2.0-trixie`, and
  `14-vectorchord0.4.3-pgvectors0.2.0` never changes its extension versions by itself (the install test starts on an
  empty volume, so it cannot prove a data migration).

Floating tags (`latest`, `stable`, `edge`, ...) are never followed: a policy that would match one is refused.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

FLOATING = frozenset({"latest", "stable", "edge", "nightly", "main", "master", "dev", "develop", "beta", "alpha",
                      "rc", "next", "release", "current", "lts", "testing", "unstable"})
HEX_BUILD = re.compile(r"[0-9a-f]{7,40}")
COMPARATOR = re.compile(r"^(>=|<=|>|<|=|\^|~)?v?(\d+(?:\.\d+)*)$")
CALVER_MAJOR = 100  # a first number this large is a year or a build number, not a major version
MAX_PATTERN = 256


class PolicyError(ValueError):
    """A version policy that cannot be followed (bad regex, bad range, floating tag)."""


Version = tuple[int, ...]


def _cmp(a: Version, b: Version) -> int:
    n = max(len(a), len(b))
    a, b = a + (0,) * (n - len(a)), b + (0,) * (n - len(b))
    return (a > b) - (a < b)


def default_pattern(tag: str) -> str | None:
    """A pattern with the shape of the tag pinned today, or None when the tag carries no version (floating)."""
    if tag.lower() in FLOATING or not re.search(r"\d", tag):
        return None
    out = []
    for seg in re.split(r"(-)", tag):
        if seg == "-":
            out.append("-")
        elif HEX_BUILD.fullmatch(seg) and re.search(r"[a-f]", seg) and re.search(r"\d", seg):
            out.append("[0-9a-f]{7,40}")   # a build hash: may change, never a version number
        else:
            out.extend(r"(\d+)" if piece.isdigit() else re.escape(piece) for piece in re.split(r"(\d+)", seg) if piece)
    return "^" + "".join(out) + "$"


def compile_pattern(pattern: str) -> re.Pattern:
    if len(pattern) > MAX_PATTERN:
        raise PolicyError(f"tag pattern longer than {MAX_PATTERN} characters")
    try:
        rx = re.compile(pattern)
    except re.error as exc:
        raise PolicyError(f"tag pattern {pattern!r} is not a valid regular expression: {exc}") from exc
    for word in FLOATING:
        if rx.fullmatch(word):
            raise PolicyError(f"tag pattern {pattern!r} matches the floating tag {word!r}")
    return rx


def parse(tag: str, rx: re.Pattern) -> Version | None:
    """The version numbers of a tag under a pattern, or None when the tag does not follow it."""
    m = rx.fullmatch(tag)
    if not m:
        return None
    groups = [g for g in m.groups() if g is not None]
    if groups:
        if not all(g.isdigit() for g in groups):
            return None
        return tuple(int(g) for g in groups)
    nums = re.findall(r"\d+", tag)
    return tuple(int(n) for n in nums) if nums else None


@dataclass(frozen=True)
class Range:
    """Comparators that must all hold. An empty range allows every version."""
    terms: tuple[tuple[str, Version], ...] = ()
    text: str = ""

    def allows(self, v: Version) -> bool:
        for op, bound in self.terms:
            c = _cmp(v, bound)
            if not {">=": c >= 0, ">": c > 0, "<=": c <= 0, "<": c < 0, "=": c == 0}[op]:
                return False
        return True


def parse_range(text: str) -> Range:
    terms: list[tuple[str, Version]] = []
    for token in [t for t in re.split(r"[\s,]+", text.strip()) if t]:
        m = COMPARATOR.match(token)
        if not m:
            raise PolicyError(f"range term {token!r} is not one of >=X, >X, <=X, <X, =X, ^X, ~X")
        op, ver = m.group(1) or "=", tuple(int(n) for n in m.group(2).split("."))
        if op == "^":
            upper = (ver[0] + 1,) if ver[0] > 0 or len(ver) == 1 else (0, ver[1] + 1)
            terms += [(">=", ver), ("<", upper)]
        elif op == "~":
            upper = (ver[0] + 1,) if len(ver) == 1 else (ver[0], ver[1] + 1)
            terms += [(">=", ver), ("<", upper)]
        else:
            terms.append((op, ver))
    if not terms:
        raise PolicyError("range is empty")
    return Range(tuple(terms), text.strip())


def default_range(current: Version) -> Range:
    """Today's major version; no upper bound for date or build numbers."""
    if current[0] >= CALVER_MAJOR:
        return Range(((">=", current),), f">={'.'.join(map(str, current))}")
    return Range(((">=", current), ("<", (current[0] + 1,))),
                 f">={'.'.join(map(str, current))} <{current[0] + 1}")


@dataclass(frozen=True)
class Policy:
    rx: re.Pattern
    range: Range
    current: Version

    def candidates(self, tags: list[str]) -> tuple[list[tuple[Version, str]], list[tuple[Version, str]]]:
        """(allowed, held): allowed tags at or above today's version, newest first; held = newer tags the range
        keeps out (shown in the status file so a person sees a new major is waiting)."""
        allowed, held = [], []
        for tag in tags:
            v = parse(tag, self.rx)
            if v is None or _cmp(v, self.current) < 0:
                continue
            (allowed if self.range.allows(v) else held).append((v, tag))
        key = _sort_key
        return sorted(allowed, key=key, reverse=True), sorted(held, key=key, reverse=True)


def _sort_key(item: tuple[Version, str]):
    v, tag = item
    return (v + (0,) * (12 - len(v)), tag)


def last_number_range(current: Version) -> Range:
    """Only the last version number may move (1.4.2 -> 1.4.9, never 1.5.0): the default for an app's helper images."""
    if len(current) < 2:
        return Range(((">=", current), ("<", (current[0] + 1,))), f"={current[0]}")
    upper = current[:-2] + (current[-2] + 1,)
    text = f">={'.'.join(map(str, current))} <{'.'.join(map(str, upper))}"
    return Range(((">=", current), ("<", upper)), text)


def policy_for(current_tag: str, rule: dict | None, *, helper: bool = False) -> Policy:
    """The policy for one pinned image. rule is its spec.updates.track entry (or None for the defaults). helper: the
    image is not the app's own (a database, cache or extension image) and has no rule: only its last number moves."""
    rule = rule or {}
    pattern = rule.get("tags") or default_pattern(current_tag)
    if pattern is None:
        raise PolicyError(f"the pinned tag {current_tag!r} is floating; set spec.updates.track with a version pattern")
    rx = compile_pattern(pattern)
    current = parse(current_tag, rx)
    if current is None:
        raise PolicyError(f"the pinned tag {current_tag!r} does not match the tag pattern {pattern!r}")
    if rule.get("range"):
        rng = parse_range(rule["range"])
    else:
        rng = last_number_range(current) if helper and not rule else default_range(current)
    if not rng.allows(current):
        raise PolicyError(f"the pinned tag {current_tag!r} is outside the range {rng.text!r}")
    return Policy(rx, rng, current)


def compare(a: Version, b: Version) -> int:
    return _cmp(a, b)
