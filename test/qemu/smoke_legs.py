#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""The image workflow's smoke, split into parallel legs: the ONE list of its cases and the proof that the legs run
exactly that list (founder, 2026-12-02/03: fast CI pipeline, on the condition that coverage equality is proven).

Until 2026-12-03 the `smoke` job ran everything below in one serial job (about 2 h 10 min on an onemind-kvm droplet,
run 47159585455 attempt 2). Now image.yml runs it as matrix legs (`smoke`, matrix.leg), one VM per runner, and the
job named `smoke` (id smoke-gate) passes only when every leg passed AND the union of the case ids the legs wrote
equals SUITES below.

Words used here:
  suite  one harness invocation (one `make` target, one results.json). Its cases share one VM and the state each case
         leaves behind (F27 runs on the box F26 left, F28 after F33, F3/F4 after F1/F2), so a suite is never split:
         it is assigned whole to one leg and its own order inside the harness is untouched.
  leg    one runner. It builds the tools image, gets the fixtures its suites need, then runs its suites in the order
         the serial job ran them. Since 2026-12-13 (BUILD ONCE, test/qemu/CRITERIA.md section 11) the rootfs and each
         fixture set are built once per run by a build job in image.yml (BUILD_ONCE below) with exactly the command
         the leg ran before; the leg downloads it and checks the SHA-256 the build job published before it boots it.

Pass criteria are unchanged: each suite is the same command with the same arguments as in the serial job (COMMAND
below is compared with image.yml character for character), and the criteria files keep their meaning.

  python3 -I test/qemu/smoke_legs.py check            # image.yml legs == SUITES (the `ci` unit job runs this via
                                                      # test/unit/test_smoke_legs.py)
  python3 -I test/qemu/smoke_legs.py union DIR        # the aggregate `smoke` job: DIR/<artifact per leg>/**/results.json
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github" / "workflows" / "image.yml"
LEG_JOB = "smoke"          # the matrix job that runs the legs (check names "smoke-leg (<leg>)")
GATE_JOB = "smoke-gate"    # the aggregate job; its check name stays `smoke`
ARTIFACT_PREFIX = "smoke-debian-x86_64-efi-"

# ---- The single source list: every smoke suite and its case ids, in the order the serial job ran them. ----
# Case ids are exactly the ids the harness writes into results.json, taken from the green serial run 47159585455
# (attempt 2) logs; the order inside a suite is the harness's own and is not checked (it is fixed by the harness).
# Adding a case to a harness means adding its id here in the same PR; the aggregate job fails on an unknown id.
SUITES = {
    # Printing regression (test/printing/check.py) in the rootfs container. It writes no results.json of its own;
    # the step writes the one-line marker PRINT only after check.py exited 0.
    "print": {
        "step": "Verify device TLS and owner-only print release",
        "results": "print-x86_64-efi",
        "needs": "rootfs",
        "cases": ["PRINT"],
    },
    # First boot into OneMind (test/qemu/firstboot.py, CRITERIA-FIRSTBOOT.md), FUPTO=F4: one VM, many reboots.
    "firstboot": {
        "step": "First boot into OneMind (F0-F4)",
        "results": "firstboot-x86_64-efi",
        "needs": "fixtures",
        "cases": ["F0", "F1", "F2", "FB1", "F5", "F6", "F7", "F8", "F9", "F10", "F11", "F12", "F13", "F37", "F41", "F43", "F40", "F45", "F60", "F61", "F42", "F47", "F48", "F49", "F66", "F72", "F73", "F58", "NW1", "NW2",
                  "NW3", "F34", "F15", "RC1", "F16", "F14", "F17", "F18", "F21", "F23", "F24", "F25", "FP1", "F29", "NS3",
                  "NS1", "F20", "F24b", "F25b", "F19", "F3", "F30", "FP2", "F22", "NW4", "F34r", "F16r", "NS2",
                  "F24c", "F25c", "F74", "F4", "F31", "FP3", "F16u", "F32"],
    },
    # Go back to the previous version (test/qemu/rollback.py, CRITERIA-ROLLBACK.md): RB0 leaves the update RB1-RB4 use.
    "rollback": {
        "step": "Go back to the previous version (RB0-RB4)",
        "results": "rollback-x86_64-efi",
        "needs": "fixtures",
        "cases": ["RB0", "RB1", "RB4", "RB2", "RB3"],
    },
    # Power cut and k3s repair (test/qemu/powercut.py, CRITERIA-FIRSTBOOT.md sections 21, 22, 25, 30, 36): F35, F27,
    # F33, F28h, F28 and F39 each run on the box the previous case left.
    "powercut": {
        "step": "Power cut in the first minute, k3s repair (F26-F28, F33)",
        "results": "powercut-x86_64-efi",
        "needs": "fixtures",
        "cases": ["F26", "F35", "F27", "F33", "F28h", "F28", "F39"],
    },
    # Boot menu lock (test/qemu/bootlock.py, CRITERIA-BOOTLOCK.md): needs GRUB-route fixtures made right before it.
    "bootlock": {
        "step": "Boot menu lock (B1-B6)",
        "results": "bootlock-x86_64-efi",
        "needs": "grub-fixtures",
        "cases": ["B1", "B2", "B3", "B4", "B5", "B6"],
    },
}
ORDER = list(SUITES)   # the serial job's order: print, firstboot, rollback, powercut, bootlock

# The exact commands of the serial job (main before this split). A leg must run the very same line.
COMMAND = {
    "print": "docker run --rm -v \"$PWD:/src:ro\" \"$print_image\" /usr/lib/onemind/gateway/venv/bin/python3 -I "
             "/src/test/printing/check.py",
    "firstboot": "make firstboot BOARD=x86_64-efi FUPTO=F4 TOOLS=onemind-tools:ci",
    "rollback": "make rollback BOARD=x86_64-efi TOOLS=onemind-tools:ci",
    "powercut": "make powercut BOARD=x86_64-efi TOOLS=onemind-tools:ci",
    "bootlock": "make bootlock BOARD=x86_64-efi TOOLS=onemind-tools:ci",
}
# Prerequisite steps (not cases): name -> exact command.
PREREQ = {
    "rootfs": ("Build rootfs (x86_64-efi)", "--output type=tar,dest=out/rootfs-debian-x86_64-efi.tar"),
    "tools": ("Build tools image", "--load -t onemind-tools:ci"),
    "fixtures": ("Fixtures", "make fixtures BOARD=x86_64-efi UPTO=T5 TOOLS=onemind-tools:ci"),
    "grub-fixtures": ("GRUB-route fixtures for the boot menu lock",
                      "make fixtures BOARD=x86_64-efi UPTO=T1 SECUREBOOT=0 TOOLS=onemind-tools:ci"),
}

# Build once (CRITERIA.md section 11): step name, recipe, producer, artifact name, and publish command.
FETCH = "./test/qemu/fetch-build"
PUBLISH = "sh test/qemu/built-once.sh"
BUILD_ONCE = {
    "rootfs": ("Rootfs as built once (x86_64-efi)", "rootfs-x86_64-efi", "build-rootfs",
               "built-once-rootfs-x86_64-efi", f"{PUBLISH} sum out/rootfs-debian-x86_64-efi.tar"),
    "fixtures": ("Fixtures", "fixtures-uki", "build-fixtures",
                 "built-once-fixtures-uki", f"{PUBLISH} pack fixtures-uki built-once/fixtures-uki.tar"),
    "grub-fixtures": ("GRUB-route fixtures for the boot menu lock", "fixtures-grub", "build-fixtures-grub",
                      "built-once-fixtures-grub", f"{PUBLISH} pack fixtures-grub built-once/fixtures-grub.tar"),
}


def build_inputs(kind, job):
    return {"kind": kind, "artifact-id": f"${{{{ needs.{job}.outputs.artifact_id }}}}",
            "sha256": f"${{{{ needs.{job}.outputs.sha256 }}}}"}


UPLOAD = "actions/upload-artifact@"


def _lines(run: str) -> list[str]:
    return [line.strip() for line in _flat(run).splitlines()]


def check_build_job(jobs: dict, key: str) -> list[str]:
    """The build job behind a fetched prerequisite runs PREREQ's exact command once, checks the rootfs it builds on,
    publishes its SHA-256 as `sha256` and uploads exactly the artifact the leg downloads (one day)."""
    _, _, job_id, artifact, publish = BUILD_ONCE[key]
    job = jobs.get(job_id)
    if not job:
        return [f"image.yml has no {job_id} job (the build behind {key})"]
    errors = []
    steps = job.get("steps") or []
    runs = [_lines(st.get("run", "")) for st in steps]
    cmd = PREREQ[key][1]
    built = [i for i, r in enumerate(runs) if (cmd in r if key != "rootfs" else any(cmd in line for line in r))]
    if len(built) != 1:
        errors.append(f"{job_id}: must run {cmd!r} exactly once, found {len(built)}")
    if key != "rootfs":
        needs = job.get("needs") or []
        needs = [needs] if isinstance(needs, str) else needs
        if "build-rootfs" not in needs:
            errors.append(f"{job_id}: must need build-rootfs (it builds on the rootfs made once)")
        chk = [i for i, st in enumerate(steps) if st.get("uses") == FETCH
               and st.get("with") == build_inputs("rootfs-x86_64-efi", "build-rootfs")]
        if not chk or (built and chk[0] > built[0]):
            errors.append(f"{job_id}: must check the rootfs SHA-256 from build-rootfs before {cmd!r}")
    pub = [i for i, st in enumerate(steps) if any(line.startswith(publish) for line in _lines(st.get("run", "")))]
    if len(pub) != 1 or (built and pub[0] < built[0]):
        errors.append(f"{job_id}: must publish with {publish!r} once, after the build")
    else:
        sid = steps[pub[0]].get("id")
        if not sid or (job.get("outputs") or {}).get("sha256") != f"${{{{ steps.{sid}.outputs.sha256 }}}}":
            errors.append(f"{job_id}: output sha256 must come from its publish step")
    ups = [st for st in steps if str(st.get("uses", "")).startswith(UPLOAD)]
    if len(ups) != 1 or (ups[0].get("with") or {}).get("name") != artifact + "-${{ github.run_attempt }}":
        errors.append(f"{job_id}: must upload exactly one artifact, {artifact}")
    elif (ups[0].get("with") or {}).get("retention-days") != 1:
        errors.append(f"{job_id}: its artifact keeps one day (retention-days: 1)")
    else:
        upload = ups[0]
        if (job.get("outputs") or {}).get("artifact_id") != f"${{{{ steps.{upload.get('id')}.outputs.artifact-id }}}}":
            errors.append(f"{job_id}: artifact_id must come from its upload step")
        if upload["with"].get("path") != publish.split()[-1] or upload["with"].get("if-no-files-found") != "error":
            errors.append(f"{job_id}: upload must require the published payload")
    return errors


# ---- The leg assignment, balanced by measured minutes (run 47159585455 attempt 2, one onemind-kvm droplet). ----
# Every leg pays about 8.5 min for checkout, buildx, rootfs (7.8) and tools (0.4); the UKI-route fixtures take
# 25.3 min, the GRUB-route fixtures 35.9 min. Suites: print 5.8, firstboot 19.1, rollback 11.5, powercut 21.1,
# bootlock 5.5. Expected legs: firstboot 52.9, rollback+print 51.0, powercut 54.9, bootlock 49.9 (serial: 133).
LEGS = {
    "firstboot": ["firstboot"],
    "rollback": ["print", "rollback"],
    "powercut": ["powercut"],
    "bootlock": ["bootlock"],
}

# Cases that depend on each other's state. A suite keeps them in one harness run; these pairs are spelled out so a
# future split of a suite into two steps cannot separate them without this check failing.
DEPENDENT = [
    ("F26", "F35"), ("F35", "F27"), ("F27", "F33"), ("F33", "F28h"), ("F28h", "F28"), ("F28", "F39"),   # powercut.py: one box
    ("F1", "F3"), ("F3", "F4"), ("F2", "F4"),                                            # firstboot.py: one box
    ("RB0", "RB1"), ("RB1", "RB4"), ("RB4", "RB2"), ("RB2", "RB3"),                      # rollback.py: one box
    ("B1", "B2"), ("B2", "B3"),                                                          # bootlock.py: one box
]


def all_cases() -> list[str]:
    return [c for s in ORDER for c in SUITES[s]["cases"]]


def check_model() -> list[str]:
    """The source list and the leg assignment agree: no case missing, duplicated, added; dependent pairs intact."""
    errors = []
    cases = all_cases()
    dups = sorted({c for c in cases if cases.count(c) > 1})
    if dups:
        errors.append(f"case ids listed twice in SUITES: {dups}")
    if set(COMMAND) != set(SUITES):
        errors.append(f"COMMAND and SUITES name different suites: {sorted(set(COMMAND) ^ set(SUITES))}")
    assigned = [s for leg in LEGS.values() for s in leg]
    missing = [s for s in ORDER if s not in assigned]
    extra = [s for s in assigned if s not in SUITES]
    twice = sorted({s for s in assigned if assigned.count(s) > 1})
    if missing:
        errors.append(f"suites in no leg (their cases would not run): {missing}")
    if extra:
        errors.append(f"legs run suites that are not in SUITES (added cases): {extra}")
    if twice:
        errors.append(f"suites in more than one leg (cases would run twice): {twice}")
    for leg, suites in LEGS.items():
        if not suites:
            errors.append(f"leg {leg} runs nothing")
        known = [s for s in suites if s in SUITES]
        if known != sorted(known, key=ORDER.index):
            errors.append(f"leg {leg} reorders suites against the serial job: {suites}")
    leg_of_case = {c: leg for leg, suites in LEGS.items() for s in suites if s in SUITES for c in SUITES[s]["cases"]}
    suite_of_case = {c: s for s in ORDER for c in SUITES[s]["cases"]}
    for a, b in DEPENDENT:
        if a not in suite_of_case or b not in suite_of_case:
            errors.append(f"dependent pair {a}->{b} names an unknown case")
            continue
        if leg_of_case.get(a) != leg_of_case.get(b) or suite_of_case[a] != suite_of_case[b]:
            errors.append(f"dependent cases {a}->{b} are split across legs or suites")
        elif SUITES[suite_of_case[a]]["cases"].index(a) > SUITES[suite_of_case[a]]["cases"].index(b):
            errors.append(f"dependent cases {a}->{b} are listed in the wrong order")
    return errors


# image.yml's smoke matrix with the dispatch input `only`: all legs by default, one named leg on a dispatch. Only this
# exact shape is read; anything else is reported as a wrong matrix.leg.
_ONLY_MATRIX = re.compile(r"""^\$\{\{ fromJSON\(\(inputs\.only \|\| 'all'\) == 'all' && '(\[[^']*\])' \|\| """
                          r"""format\('\["\{0\}"\]', inputs\.only\)\) \}\}$""")
_LEG_IF = re.compile(r"^matrix\.leg == '([a-z0-9-]+)'(?: \|\| matrix\.leg == '([a-z0-9-]+)')*$")


def step_legs(step: dict, legs: list[str]) -> list[str]:
    """The legs a step runs in. Only `matrix.leg == 'x' || matrix.leg == 'y'` (or no leg condition) is accepted, so
    a condition this check cannot read never passes silently."""
    cond = str(step.get("if", "")).strip()
    if cond.startswith("${{") and cond.endswith("}}"):
        cond = cond[3:-2].strip()
    if "matrix.leg" not in cond:
        return list(legs)
    if not _LEG_IF.match(cond):
        raise ValueError(f"step {step.get('name')!r}: unreadable leg condition {cond!r}")
    return re.findall(r"matrix\.leg == '([a-z0-9-]+)'", cond)


def _flat(run: str) -> str:
    return re.sub(r"\s*\\\n\s*", " ", run or "")


def check_workflow(path: Path = WORKFLOW) -> list[str]:
    """image.yml runs exactly LEGS: each leg's suite steps, with the serial job's commands and prerequisites."""
    import yaml   # the `ci` unit job has PyYAML; the aggregate job does not need it
    errors = []
    jobs = yaml.safe_load(path.read_text(encoding="utf-8"))["jobs"]
    job = jobs.get(LEG_JOB)
    if not job:
        return [f"image.yml has no {LEG_JOB} job"]
    strategy = job.get("strategy") or {}
    legs = (strategy.get("matrix") or {}).get("leg")
    if isinstance(legs, str):   # the dispatch input `only` (2026-12-04): `all` must still run exactly LEGS
        m = _ONLY_MATRIX.match(legs.strip())
        try:
            legs = json.loads(m.group(1)) if m else legs
        except ValueError:
            pass
        guard = f"contains(fromJSON('{json.dumps(['all'] + list(LEGS), separators=(',', ':'))}'), inputs.only || 'all')"
        if guard not in str(job.get("if", "")):
            errors.append(f"{LEG_JOB}: its `if` must skip the job unless `only` is all or a smoke leg ({guard})")
    if not isinstance(legs, list) or sorted(legs) != sorted(LEGS) or len(legs) != len(set(legs)):
        errors.append(f"{LEG_JOB} matrix.leg is {legs}, LEGS has {sorted(LEGS)}")
        legs = list(LEGS)
    if strategy.get("fail-fast") is not False:
        errors.append(f"{LEG_JOB}: fail-fast must be false (a failed leg must not cancel the others' evidence)")
    if set((strategy.get("matrix") or {})) != {"leg"}:
        errors.append(f"{LEG_JOB}: the matrix may only have `leg` (another axis would multiply the legs)")
    steps = job.get("steps") or []
    by_name = {}
    for s in steps:
        by_name.setdefault(s.get("name", ""), []).append(s)
    suite_by_step = {SUITES[s]["step"]: s for s in SUITES}
    prereq_by_step = {v[0]: k for k, v in PREREQ.items()}
    prereq_by_step.update({v[0]: k for k, v in BUILD_ONCE.items()})
    leg_needs = job.get("needs") or []
    leg_needs = [leg_needs] if isinstance(leg_needs, str) else leg_needs
    checked_builds = set()
    for name, found in by_name.items():
        if name and len(found) > 1 and (name in suite_by_step or name in prereq_by_step):
            errors.append(f"{LEG_JOB}: step {name!r} appears {len(found)} times")
    for leg in legs:
        ran = []          # ("suite"|"prereq", key) in step order
        for s in steps:
            try:
                in_legs = step_legs(s, legs)
            except ValueError as e:
                errors.append(str(e))
                continue
            if leg not in in_legs:
                continue
            name, run = s.get("name", ""), _flat(s.get("run", ""))
            if name in suite_by_step:
                suite = suite_by_step[name]
                if COMMAND[suite] not in [line.strip() for line in run.splitlines()]:
                    errors.append(f"leg {leg}: step {name!r} no longer runs the serial job's command {COMMAND[suite]!r}")
                ran.append(("suite", suite))
            elif name in prereq_by_step:
                key = prereq_by_step[name]
                exact = key in ("fixtures", "grub-fixtures")
                fetch = BUILD_ONCE.get(key)
                if fetch and s.get("uses") == FETCH:
                    _, kind, job_id, _, _ = fetch
                    if s.get("with") != build_inputs(kind, job_id):
                        errors.append(f"leg {leg}: step {name!r} must use the recipe, artifact ID and SHA-256 "
                                      f"{job_id} published")
                    if job_id not in leg_needs:
                        errors.append(f"{LEG_JOB}: must need {job_id} (leg {leg} uses what it built)")
                    if key not in checked_builds:
                        checked_builds.add(key)
                        errors += check_build_job(jobs, key)
                    ran.append(("prereq", key))
                    ran.append(("fetched", key))
                    continue
                if (PREREQ[key][1] not in [line.strip() for line in run.splitlines()]) if exact else (PREREQ[key][1] not in run):
                    errors.append(f"leg {leg}: step {name!r} no longer runs {PREREQ[key][1]!r}")
                ran.append(("prereq", key))
            else:
                for suite, cmd in COMMAND.items():
                    if suite != "print" and cmd.split(" BOARD=")[0] in run:
                        errors.append(f"leg {leg}: step {name!r} runs {cmd.split(' BOARD=')[0]!r} outside its suite step")
        suites = [k for t, k in ran if t == "suite"]
        if suites != LEGS.get(leg, []):  # also catches a suite step that runs twice in one leg
            errors.append(f"leg {leg}: image.yml runs suites {suites}, LEGS says {LEGS.get(leg)}")
        for i, (t, k) in enumerate(ran):
            if t != "suite":
                continue
            need = SUITES[k]["needs"]
            before = [kk for tt, kk in ran[:i] if tt == "prereq"]
            fetched = {kk for tt, kk in ran[:i] if tt == "fetched"}
            # Fixtures built in the leg need the rootfs first; fixtures made once were checked against the rootfs by
            # their build job (check_build_job), so the leg needs only the tools image to run the harness.
            bases = ("rootfs",) if need == "rootfs" else (("tools",) if need in fetched else ("rootfs", "tools"))
            for base in bases:
                if base not in before:
                    errors.append(f"leg {leg}: {k} runs before {base}")
            if need in ("fixtures", "grub-fixtures"):
                last_fx = [kk for kk in before if kk in ("fixtures", "grub-fixtures")]
                if not last_fx or last_fx[-1] != need:
                    errors.append(f"leg {leg}: {k} needs {need} made last before it, found {last_fx}")
    gate = jobs.get(GATE_JOB)
    if not gate:
        errors.append(f"image.yml has no {GATE_JOB} job (check name `smoke`)")
    else:
        if gate.get("name") != "smoke":
            errors.append(f"{GATE_JOB} must be named `smoke` (the check name downstream knows)")
        needs = gate.get("needs")
        needs = [needs] if isinstance(needs, str) else needs
        if needs != ["scope", LEG_JOB]:
            errors.append(f"{GATE_JOB} must need exactly [scope, {LEG_JOB}], has {needs}")
        expected = ("${{ always() && !github.event.pull_request.draft && needs.scope.outputs.smoke == 'true'"
                    " && (inputs.only || 'all') == 'all' }}")
        if gate.get("if") != expected:
            errors.append(f"{GATE_JOB} must aggregate every full, non-draft smoke run with always()")
        if "always()" not in str(gate.get("if", "")):
            errors.append(f"{GATE_JOB} must run with always(), or a failed leg would turn the check into `skipped`")
        text = json.dumps(gate.get("steps") or [])
        for want in ("needs.smoke.result", "test/qemu/smoke_legs.py union", ARTIFACT_PREFIX):
            if want not in text:
                errors.append(f"{GATE_JOB} does not use {want!r}")
    return errors


def union(directory: Path) -> list[str]:
    """Check the legs' evidence: DIR/<ARTIFACT_PREFIX><leg>/smoke-leg.txt (the leg's name) and
    DIR/<ARTIFACT_PREFIX><leg>/<suite results dir>/results.json. Each leg wrote exactly
    the cases of its suites, the union is SUITES, nothing ran twice, no case failed."""
    errors = []
    seen: dict[str, str] = {}
    for leg, suites in LEGS.items():
        art = directory / f"{ARTIFACT_PREFIX}{leg}"
        if not art.is_dir():
            errors.append(f"leg {leg}: no evidence artifact {art.name}")
            continue
        marker = art / "smoke-leg.txt"
        if not marker.is_file() or marker.read_text(encoding="utf-8").strip() != leg:
            errors.append(f"leg {leg}: {art.name}/smoke-leg.txt missing or names another leg")
        for d in sorted(p.parent.name for p in art.glob("*/results.json")):
            if d not in {SUITES[s]["results"] for s in suites}:
                errors.append(f"leg {leg}: results from {d}, which is not one of its suites {suites}")
        for suite in suites:
            f = art / SUITES[suite]["results"] / "results.json"
            if not f.is_file():
                errors.append(f"leg {leg}: {suite} wrote no results.json")
                continue
            try:
                rows = json.loads(f.read_text(encoding="utf-8")).get("results") or []
            except (ValueError, AttributeError) as e:
                errors.append(f"leg {leg}: {suite} results.json unreadable: {e}")
                continue
            if not rows:
                errors.append(f"leg {leg}: {suite} ran no case")
            ids = [str(r.get("test")) for r in rows]
            for i in ids:
                if i in seen:
                    errors.append(f"case {i} ran twice ({seen[i]} and {leg}/{suite})")
                seen[i] = f"{leg}/{suite}"
            want = SUITES[suite]["cases"]
            lost = [c for c in want if c not in ids]
            new = [c for c in ids if c not in want]
            if lost:
                errors.append(f"leg {leg}: {suite} did not run {lost}")
            if new:
                errors.append(f"leg {leg}: {suite} ran cases not in SUITES {new} (add them to test/qemu/smoke_legs.py)")
            bad = [str(r.get("test")) for r in rows if r.get("verdict") != "PASS"]
            if bad:
                errors.append(f"leg {leg}: {suite} did not pass {bad}")
    lost = [c for c in all_cases() if c not in seen]
    if lost and not errors:
        errors.append(f"cases with no result: {lost}")
    return errors


def main(argv: list[str]) -> int:
    if len(argv) >= 1 and argv[0] == "check":
        errors = check_model() + check_workflow(Path(argv[1]) if len(argv) > 1 else WORKFLOW)
        ok = f"smoke legs: {len(all_cases())} cases in {len(SUITES)} suites over {len(LEGS)} legs, equal to the list"
    elif len(argv) == 2 and argv[0] == "union":
        errors = check_model() + union(Path(argv[1]))
        ok = f"smoke legs: every one of the {len(all_cases())} cases ran exactly once and passed"
    else:
        print(__doc__, file=sys.stderr)
        return 2
    for e in errors:
        print(f"::error::{e}" if "GITHUB_ACTIONS" in __import__("os").environ else f"ERROR {e}")
    if not errors:
        print(ok)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
