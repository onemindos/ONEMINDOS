#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""The image workflow's x86_64-efi battery legs: the ONE list of what each leg runs, the matrices image.yml uses, and
the proof that the Secure Boot legs together run every Secure Boot case exactly once (founder, 2026-12-04: make the
long VM batteries fast for the trains; the fast pipeline was approved 2026-12-02 on proven coverage equality).

Since 2026-12-02 image.yml runs the x86_64-efi battery as three jobs: `boot` (first boot F0-F4 + firewall FW1-FW4),
`tests` (the T tests up to T5) and `secureboot` (SB1-SB9, the UKI-route flows U1-U5, the rescue system RS1-RS5).
Measured on main (run 47237421807, one onemind-kvm droplet each): secureboot 133 min, tests 100, boot 73. The
Secure Boot job was the slowest job of every image run. It is now split into SECUREBOOT_LEGS below, which run side by
side, each on its own runner with its own rootfs and its own Secure Boot test image (`make secureboot-image`).

Words used here:
  unit  the smallest thing a leg can run without changing what a case tests:
          - one SB case: secureboot.py boots every SB case from its own fresh copy of the disk with its own firmware
            variables (`fresh_disk`, `VARS-<id>.fd`), so SB cases share no state and `--only` picks them;
          - one UKI-route chain: ukiflows.py runs U1+U2, U3+U4 and U5 as three chains, one VM and one disk copy each;
            a chain is never split (U2 runs on the box U1 left), `--only` picks whole chains;
          - the rescue suite (rescue.py, RS1-RS5): one VM, no case selection, never split.
  leg   one runner: battery.yml `part: secureboot` with `cases:` naming its units.

Why `boot` and `tests` stay one leg each: the T tests are one harness run on one disk and one VM, and the data-disk
cases TD1-TD3 must run "after the last test the run selected ... on the battery's own disk and VM" (pre-registered,
test/qemu/CRITERIA-DATAFAIL.md section 1), so that chain cannot be split without changing its criteria. With the
tests leg at about 100 minutes, splitting `boot` (73) would cost a runner and save no wall-clock time.
Since 2026-12-19 (founder decision, CRITERIA-DATAFAIL.md section 5, a dated amendment) pull_request and merge_group
runs, and only those, split TD1-TD3 off: the `tests` leg runs with datafail=skip and a `datafail` leg runs T0, T1 and
then TD1-TD3 on its own copy of the same fixtures (79 min on run 50455598019, TD1-TD3 about 21 of it). Every other
event (schedule, push, workflow_dispatch) keeps the full order, and so does nightly.yml. The release run
(security-nightly.yml) has three legs of its own since 2026-12-26: RELEASE_LEGS below (CRITERIA.md section 13).

Pass rules are unchanged: SB1-SB9 and U1-U5 block, RS1-RS5 do not until their first green run (battery.yml's
continue-on-error on the rescue step), so the evidence check below reports a missing or red RS but fails only on SB
and U cases.

  python3 -I test/qemu/battery_legs.py matrix --full false --only all --event pull_request   # image.yml scope
  python3 -I test/qemu/battery_legs.py select --cases SB1,SB2,RS          # battery.yml: which steps, which --only
  python3 -I test/qemu/battery_legs.py union DIR                          # image.yml battery-secureboot-gate
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# ---- The single source list of the Secure Boot job's cases (CRITERIA-SECUREBOOT.md, -UKIFLOWS.md, -RESCUE.md). ----
# Ids are exactly what the harnesses write into results.json (green run 47237421807). A new case in a harness is added
# here in the same PR; the evidence check fails on an id it does not know.
SB_CASES = ["SB1", "SB2", "SB3", "SB4", "SB5", "SB6", "SB7", "SB8", "SB9"]
UKI_CHAINS = [["U1", "U2"], ["U3", "U4"], ["U5"]]          # ukiflows.py run_chain(): chain1, chain2, chain3
RESCUE_CASES = ["RS1", "RS2", "RS3", "RS4", "RS5"]
RESCUE = "RS"                                              # the rescue suite's unit id in `cases`
UNITS = SB_CASES + ["+".join(c) for c in UKI_CHAINS] + [RESCUE]

# Measured minutes per unit (run 47237421807, job 144721104805, timestamps of the `===> <id>:` lines). Per leg on top:
# checkout and buildx 0.6, rootfs 22.2, tools image 0.4, Secure Boot test image 15.5 = about 38.7 min.
MINUTES = {"SB1": 2.4, "SB2": 4.2, "SB3": 4.3, "SB4": 4.3, "SB5": 6.8, "SB6": 13.2, "SB7": 7.3, "SB8": 7.1,
           "SB9": 2.5, "U1+U2": 14.5, "U3+U4": 14.0, "U5": 6.1, RESCUE: 8.0}
LEG_BASE_MINUTES = 38.7

# ---- The leg assignment, balanced by MINUTES: about 33 min of cases per leg, 66-72 min per leg in all (was 133). ----
# Order inside a leg is battery.yml's step order (SB, then U, then RS), as in the single job.
SECUREBOOT_LEGS = {
    "1": ["SB1", "SB2", "SB3", "SB4", "SB5", "SB9", RESCUE],   # 24.5 + 8.0  = 32.5
    "2": ["SB6", "SB7", "SB8", "U5"],                         # 27.6 + 6.1  = 33.7
    "3": ["U1+U2", "U3+U4"],                                  # 14.5 + 14.0 = 28.5
}

# ---- The other x86_64-efi legs and the tier 3 boards: the same rows image.yml had before, plus a label. ----
BOOT_ROW = {"label": "boot", "board": "x86_64-efi", "upto": "T5", "runner": "ubuntu-24.04", "part": "boot",
            "firstboot": True, "firewall": True}
TESTS_ROW = {"label": "tests", "board": "x86_64-efi", "upto": "T5", "runner": "ubuntu-24.04", "part": "tests",
             "firstboot": False, "firewall": False}
# CRITERIA-DATAFAIL.md section 5: the split pair, on pull_request and merge_group runs only.
SPLIT_EVENTS = ("pull_request", "merge_group")
TESTS_SPLIT_ROW = {**TESTS_ROW, "datafail": "skip"}
DATAFAIL_ROW = {"label": "datafail", "board": "x86_64-efi", "upto": "T5", "runner": "ubuntu-24.04", "part": "datafail",
                "firstboot": False, "firewall": False}
# No vm-do row since 2026-12-08 (founder: no cloud images are built or tested; CRITERIA.md section 8). To bring it
# back: {"label": "vm-do", "board": "vm-do", "upto": "T5", "runner": "ubuntu-24.04", "part": "all",
# "firstboot": False, "firewall": False}.
TIER3_ROWS = [
    # T1 only: F11 time_to_dashboard failed at 93.9 s against 90 s on the hosted arm64 runner (do not change the budget).
    {"label": "arm64-efi", "board": "arm64-efi", "upto": "T1", "runner": "ubuntu-24.04-arm", "part": "all",
     "firstboot": True, "firewall": False},
]

# ---- The release run (security-nightly.yml, job battery-x86_64-efi; CRITERIA.md section 13, WO-142). ----
# FULL_ORDER is what that job ran as one leg until 2026-12-26, in order (run 51748228403). Each case is owned by one leg.
# `start` are the cases a leg repeats to bring its own box to the state its own cases start from; they fail the leg too.
# Measured minutes of the cases in that run: updates 27.5; stale-ready 7.4 + 19.6 = 27.0; datafail 7.4 + 22.2 = 29.6.
FULL_ORDER = ["T0", "T1", "TN0", "TN1", "TN2", "T2", "T11", "T3", "T4d", "T4", "T4v", "T5", "T5v", "TD1", "TD2", "TD3"]
RELEASE_LEGS = {
    "updates": {"start": [], "own": ["T0", "T1", "TN0", "TN1", "TN2", "T2", "T11", "T3", "T4d", "T4", "T4v"]},
    "stale-ready": {"start": ["T0", "T1", "T3"], "own": ["T5", "T5v"]},
    "datafail": {"start": ["T0", "T1", "T3"], "own": ["TD1", "TD2", "TD3"]},
}

# The dispatch input `only` of image.yml: one leg by name, or all. Smoke legs are test/qemu/smoke_legs.py LEGS.
SMOKE_LEGS = ["firstboot", "rollback", "powercut", "bootlock"]
BATTERY_ONLY = {"battery-boot": BOOT_ROW, "battery-tests": TESTS_ROW}
ONLY_CHOICES = (["all"] + SMOKE_LEGS + list(BATTERY_ONLY)
                + [f"battery-secureboot-{s}" for s in SECUREBOOT_LEGS])
ARTIFACT_PREFIX = "battery-debian-x86_64-efi-T5-secureboot-"   # battery.yml's artifact name for part secureboot


def unit_cases(unit: str) -> list[str]:
    """The case ids one unit writes into results.json."""
    if unit == RESCUE:
        return list(RESCUE_CASES)
    return unit.split("+")


def all_cases() -> list[str]:
    return [c for u in UNITS for c in unit_cases(u)]


def cases_arg(units: list[str]) -> str:
    """The `cases` input of one leg: unit ids, chains spelt out (U1,U2), comma separated."""
    return ",".join(RESCUE if u == RESCUE else ",".join(unit_cases(u)) for u in units)


def check_model() -> list[str]:
    """Every unit in exactly one leg, nothing unknown, no leg empty."""
    errors = []
    assigned = [u for units in SECUREBOOT_LEGS.values() for u in units]
    for u in UNITS:
        n = assigned.count(u)
        if n == 0:
            errors.append(f"unit {u} is in no Secure Boot leg (its cases would not run)")
        elif n > 1:
            errors.append(f"unit {u} is in {n} Secure Boot legs (its cases would run twice)")
    for u in assigned:
        if u not in UNITS:
            errors.append(f"a leg names {u}, which is not a unit (added or split case)")
    for leg, units in SECUREBOOT_LEGS.items():
        if not units:
            errors.append(f"Secure Boot leg {leg} runs nothing")
    if sorted(SECUREBOOT_LEGS, key=int) != [str(i) for i in range(1, len(SECUREBOOT_LEGS) + 1)]:
        errors.append(f"Secure Boot legs must be numbered 1..n, are {list(SECUREBOOT_LEGS)}")
    if set(MINUTES) != set(UNITS):
        errors.append(f"MINUTES and UNITS differ: {sorted(set(MINUTES) ^ set(UNITS))}")
    return errors


def release_cases(leg: str) -> list[str]:
    """Every case id one release leg must record, each exactly once."""
    if leg not in RELEASE_LEGS:
        raise ValueError(f"unknown release leg {leg!r}; one of {list(RELEASE_LEGS)}")
    return RELEASE_LEGS[leg]["start"] + RELEASE_LEGS[leg]["own"]


def release_leg_errors(leg: str, recorded: list[str]) -> list[str]:
    """What stops a release leg from passing besides a verdict: a case missing, repeated or not its own."""
    want = release_cases(leg)
    return ([f"{c} not recorded" for c in want if c not in recorded]
            + [f"{c} recorded {recorded.count(c)} times" for c in want if recorded.count(c) > 1]
            + [f"{c} is not a case of this leg" for c in sorted(set(recorded) - set(want))])


def leg_minutes(leg: str) -> float:
    return round(LEG_BASE_MINUTES + sum(MINUTES[u] for u in SECUREBOOT_LEGS[leg]), 1)


def matrices(full: bool, only: str, event: str = "") -> dict[str, list[dict]]:
    """The two matrices image.yml runs: `battery` (boot, tests, tier 3 boards) and `secureboot` (the SB legs).
    `event` is image.yml's github.event_name: pull_request and merge_group get the split tests + datafail pair
    (CRITERIA-DATAFAIL.md section 5); every other event, and an empty one, the full-order tests leg (section 1). The full-order rows carry no `datafail` key: image.yml passes
    `matrix.datafail || 'after'`, so they are byte for byte the rows from before the split."""
    if only not in ONLY_CHOICES:
        raise ValueError(f"unknown leg {only!r}; one of {ONLY_CHOICES}")
    sb_rows = [{"shard": leg, "of": len(SECUREBOOT_LEGS), "cases": cases_arg(units)}
               for leg, units in SECUREBOOT_LEGS.items()]
    if only == "all":
        tests = [TESTS_SPLIT_ROW, DATAFAIL_ROW] if event in SPLIT_EVENTS else [TESTS_ROW]
        return {"battery": [BOOT_ROW] + tests + (TIER3_ROWS if full else []), "secureboot": sb_rows}
    battery = [BATTERY_ONLY[only]] if only in BATTERY_ONLY else []
    secureboot = [r for r in sb_rows if f"battery-secureboot-{r['shard']}" == only]
    return {"battery": battery, "secureboot": secureboot}


def select(cases: str) -> dict[str, str]:
    """battery.yml: from a leg's `cases` input, which Secure Boot steps run and with which --only. Empty = everything,
    exactly as before the split (nightly, security-nightly, dispatch of battery.yml)."""
    ids = [c.strip() for c in cases.split(",") if c.strip()]
    if not ids:
        return {"sb": "true", "sb_args": "", "uki": "true", "uki_args": "", "rescue": "true"}
    known = set(SB_CASES) | {c for ch in UKI_CHAINS for c in ch} | {RESCUE}
    bad = [c for c in ids if c not in known]
    if bad:
        raise ValueError(f"unknown case ids {bad}; known: {sorted(known)}")
    twice = sorted({c for c in ids if ids.count(c) > 1})
    if twice:
        raise ValueError(f"case ids named twice: {twice}")
    for chain in UKI_CHAINS:
        got = [c for c in chain if c in ids]
        if got and got != chain:
            raise ValueError(f"UKI-route chain {chain} split: only {got} (a chain runs on one box, never in parts)")
    sb = [c for c in SB_CASES if c in ids]
    uki = [c for ch in UKI_CHAINS for c in ch if c in ids]
    return {"sb": str(bool(sb)).lower(), "sb_args": f"--only {','.join(sb)}" if sb else "",
            "uki": str(bool(uki)).lower(), "uki_args": f"--only {','.join(uki)}" if uki else "",
            "rescue": str(RESCUE in ids).lower()}


def _rows(path: Path) -> list[dict] | None:
    try:
        rows = json.loads(path.read_text(encoding="utf-8")).get("results")
    except (OSError, ValueError, AttributeError):
        return None
    return rows if isinstance(rows, list) else None


def union(directory: Path) -> tuple[list[str], list[str]]:
    """The Secure Boot legs' evidence: DIR/<ARTIFACT_PREFIX><leg>/battery-leg.txt and its results.json files. Every
    SB and U case ran exactly once, in the leg that owns it, and passed. RS (non-blocking) only warns."""
    errors, warnings = [], []
    seen: dict[str, str] = {}
    suites = {"secureboot-x86_64-efi": SB_CASES, "ukiflows-x86_64-efi": [c for ch in UKI_CHAINS for c in ch],
              "rescue-x86_64-efi": RESCUE_CASES}
    for leg, units in SECUREBOOT_LEGS.items():
        art = directory / f"{ARTIFACT_PREFIX}{leg}"
        if not art.is_dir():
            errors.append(f"Secure Boot leg {leg}: no evidence artifact {art.name}")
            continue
        marker = art / "battery-leg.txt"
        if not marker.is_file() or marker.read_text(encoding="utf-8").strip() != f"secureboot-{leg}":
            errors.append(f"Secure Boot leg {leg}: {art.name}/battery-leg.txt missing or names another leg")
        own = [c for u in units for c in unit_cases(u)]
        for d, known in suites.items():
            f = art / d / "results.json"
            want = [c for c in known if c in own]
            if not f.is_file():
                if not want:
                    continue
                (warnings if d.startswith("rescue") else errors).append(f"Secure Boot leg {leg}: no {d}/results.json")
                continue
            rows = _rows(f)
            if rows is None:
                (warnings if d.startswith("rescue") else errors).append(f"Secure Boot leg {leg}: {d}/results.json unreadable")
                continue
            ids = [str(r.get("test")) for r in rows]
            for i in ids:
                if i in seen:
                    errors.append(f"case {i} ran twice ({seen[i]} and leg {leg})")
                seen[i] = f"leg {leg}"
            new = [i for i in ids if i not in want]
            if new:
                errors.append(f"Secure Boot leg {leg}: {d} ran cases this leg does not own {new} "
                              "(add new ids to test/qemu/battery_legs.py)")
            lost = [c for c in want if c not in ids]
            red = [str(r.get("test")) for r in rows if r.get("verdict") != "PASS"]
            sink = warnings if d.startswith("rescue") else errors
            if lost:
                sink.append(f"Secure Boot leg {leg}: {d} did not run {lost}")
            if red:
                sink.append(f"Secure Boot leg {leg}: {d} did not pass {red}")
    lost = [c for c in all_cases() if c not in seen and c not in RESCUE_CASES]
    if lost and not errors:
        errors.append(f"Secure Boot cases with no result: {lost}")
    return errors, warnings


def _emit(errors: list[str], warnings: list[str], ok: str) -> int:
    gh = "GITHUB_ACTIONS" in __import__("os").environ
    for w in warnings:
        print(f"::warning::{w}" if gh else f"WARNING {w}")
    for e in errors:
        print(f"::error::{e}" if gh else f"ERROR {e}")
    if not errors:
        print(ok)
    return 1 if errors else 0


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("matrix")
    m.add_argument("--full", default="false")
    m.add_argument("--only", default="all")
    m.add_argument("--event", default="")
    s = sub.add_parser("select")
    s.add_argument("--cases", default="")
    u = sub.add_parser("union")
    u.add_argument("dir")
    sub.add_parser("check")
    a = ap.parse_args(argv)
    if a.cmd == "check":
        return _emit(check_model(), [], f"battery legs: {len(all_cases())} Secure Boot cases in {len(UNITS)} units "
                                        f"over {len(SECUREBOOT_LEGS)} legs, each exactly once")
    if check_model():
        return _emit(check_model(), [], "")
    try:
        if a.cmd == "matrix":
            out = matrices(a.full == "true", a.only or "all", a.event)
            print(f"battery={json.dumps(out['battery'], separators=(',', ':'))}")
            print(f"secureboot={json.dumps(out['secureboot'], separators=(',', ':'))}")
            return 0
        if a.cmd == "select":
            for k, v in select(a.cases).items():
                print(f"{k}={v}")
            return 0
    except ValueError as e:
        print(f"::error::{e}", file=sys.stderr)
        return 1
    errors, warnings = union(Path(a.dir))
    return _emit(errors, warnings, f"battery legs: every one of the {len(all_cases()) - len(RESCUE_CASES)} blocking "
                                   "Secure Boot cases ran exactly once and passed")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
