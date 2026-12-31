# SPDX-License-Identifier: Apache-2.0
"""Every case a smoke harness records is listed in test/qemu/smoke_legs.py SUITES (the cheap guard).

The aggregate `smoke` check (smoke_legs.py union) fails when a leg writes a case id SUITES does not list. That is the
right rule, but it is found only after a leg's full run: on 2026-12-03 two unlisted cases (F39 in powercut.py, FB1 in
firstboot.py) each cost a two-hour smoke run. This test reads the harness sources instead (Python's ast, nothing
runs) and finds every `record("<id>", ...)` a smoke suite can write, so the `ci` unit job catches the gap in seconds.

What counts as recorded by a suite:
  * a `record("<id>", ...)` call anywhere in the suite's harness file (module level or any function);
  * a `record(<param>, ...)` call inside a function whose `<param>` is filled with a string literal by a caller in
    the same file (f16_after(vm, "F16r", ...), f24(vm, "F24b") and the like), resolved until nothing new appears;
  * a `record("<id>", ...)` call inside a helper-module function the harness calls with its own `record` passed in
    (netcheck.nw1(vm, record), netset.ns1(vm, record)).
"HARNESS" is the abort marker, not a case: the union check reports it as an unknown case on purpose.

EXEMPT lists the ids a smoke harness can record but that provably never run in the smoke legs, each with the reason;
a test below re-checks every reason against the code, so an exemption cannot outlive it.
"""
import ast
import importlib.util
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
Q = ROOT / "test" / "qemu"
spec = importlib.util.spec_from_file_location("smoke_legs", Q / "smoke_legs.py")
sl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sl)

# The harness file of each smoke suite that writes its own results.json (print writes a marker; checked below).
HARNESS = {"firstboot": "firstboot.py", "rollback": "rollback.py", "powercut": "powercut.py", "bootlock": "bootlock.py"}
# Helper modules each harness loads (spec_from_file_location): alias in the harness -> file. A harness that starts
# loading another file fails test_every_loaded_helper_is_known, so its cases cannot slip past this guard.
HELPERS = {
    "firstboot": {"battery": "run-tests.py", "netcheck": "netcheck.py", "netset": "netset.py",
                  "recoveryconsole": "recoveryconsole.py", "screen_browser": "screen_browser.py",
                  "twoscreens": "twoscreens.py", "screenbar": "screenbar.py"},
    "rollback": {"fb": "firstboot.py"},
    "powercut": {"fb": "firstboot.py"},
    "bootlock": {"fb": "firstboot.py"},
}
NOT_A_CASE = {"HARNESS"}
# id -> (suite, reason). Each reason is proven by test_exemptions_still_hold.
EXEMPT = {
    # F36 (CRITERIA-FIRSTBOOT.md section 32) is recorded only by f36(), which only desktop_firstboot() calls, and
    # main() takes that path only with --desktop (make firstboot FDESKTOP=1, its own run into
    # out/firstboot-desktop-<board>). The smoke leg runs `make firstboot BOARD=x86_64-efi FUPTO=F4 ...` without
    # FDESKTOP, so F36 never runs there (and in --desktop mode none of the smoke's firstboot cases run).
    "F36": ("firstboot", "desktop-only: needs --desktop (make FDESKTOP=1), which the smoke command never passes"),
    # F44 (section 41) is the same: recorded only by f44() and desktop_firstboot(), on the --desktop run after F36.
    "F44": ("firstboot", "desktop-only: needs --desktop (make FDESKTOP=1), which the smoke command never passes"),
    # F67 (section 50) is the same: recorded only by f67() and desktop_firstboot(), on the --desktop run after F44.
    "F67": ("firstboot", "desktop-only: needs --desktop (make FDESKTOP=1), which the smoke command never passes"),
    # F68 (section 49) is the same: recorded only by f68() and desktop_firstboot(), on the --desktop run after F44.
    "F68": ("firstboot", "desktop-only: needs --desktop (make FDESKTOP=1), which the smoke command never passes"),
    # F81-F83 (section 55, #2384/#2385) are the same: recorded only by f81_to_f83() (F83 also by desktop_firstboot()
    # when that aborts), which only desktop_firstboot() calls, last on the --desktop run.
    "F81": ("firstboot", "desktop-only: needs --desktop (make FDESKTOP=1), which the smoke command never passes"),
    "F82": ("firstboot", "desktop-only: needs --desktop (make FDESKTOP=1), which the smoke command never passes"),
    "F83": ("firstboot", "desktop-only: needs --desktop (make FDESKTOP=1), which the smoke command never passes"),
    # F84 (section 56): recorded only by f84(), which only desktop_firstboot() calls, after F83.
    "F84": ("firstboot", "desktop-only: needs --desktop (make FDESKTOP=1), which the smoke command never passes"),
    # F85 (section 57): recorded only by f85(), which only desktop_firstboot() calls, first on the --desktop run.
    "F85": ("firstboot", "desktop-only: needs --desktop (make FDESKTOP=1), which the smoke command never passes"),
    # F86 (section 67): recorded only by f86(), which only desktop_firstboot() calls, after F84.
    "F86": ("firstboot", "desktop-only: needs --desktop (make FDESKTOP=1), which the smoke command never passes"),
    # F90 and F91 (section 71): recorded only by f90() and f91(), which only desktop_firstboot() calls, before F81.
    "F90": ("firstboot", "desktop-only: needs --desktop (make FDESKTOP=1), which the smoke command never passes"),
    "F91": ("firstboot", "desktop-only: needs --desktop (make FDESKTOP=1), which the smoke command never passes"),
    # F92 to F95 (section 72): recorded only by f92() to f95(), which only desktop_firstboot() calls.
    "F92": ("firstboot", "desktop-only: needs --desktop (make FDESKTOP=1), which the smoke command never passes"),
    "F93": ("firstboot", "desktop-only: needs --desktop (make FDESKTOP=1), which the smoke command never passes"),
    "F94": ("firstboot", "desktop-only: needs --desktop (make FDESKTOP=1), which the smoke command never passes"),
    "F95": ("firstboot", "desktop-only: needs --desktop (make FDESKTOP=1), which the smoke command never passes"),
    # F96 (section 74): recorded only by f96(), which only desktop_firstboot() calls, last on the --desktop run.
    "F96": ("firstboot", "desktop-only: needs --desktop (make FDESKTOP=1), which the smoke command never passes"),

    # F87 (section 70) is the same as F68: recorded only by f87() and desktop_firstboot(), on the --desktop run after F68.
    "F87": ("firstboot", "desktop-only: needs --desktop (make FDESKTOP=1), which the smoke command never passes"),
    # F97 and F98 (CRITERIA-TWO-SCREENS.md): recorded only by twoscreens.run(), which only desktop_firstboot() calls.
    "F97": ("firstboot", "desktop-only: needs --desktop (make FDESKTOP=1), which the smoke command never passes"),
    "F98": ("firstboot", "desktop-only: needs --desktop (make FDESKTOP=1), which the smoke command never passes"),
    # F99 (section 78): recorded only by screenbar.run(), which only desktop_firstboot() calls, last on the --desktop run.
    "F99": ("firstboot", "desktop-only: needs --desktop (make FDESKTOP=1), which the smoke command never passes"),
}


def _parse(fn):
    return ast.parse((Q / fn).read_text(encoding="utf-8"), filename=fn)


def _is_record(call):
    return isinstance(call, ast.Call) and isinstance(call.func, ast.Name) and call.func.id == "record" and call.args


def _literal(node):
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def harness_cases(fn):
    """The case ids one harness file records itself (literal and resolved-parameter record calls)."""
    tree = _parse(fn)
    funcs = {n.name: n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    ids = {_literal(c.args[0]) for c in ast.walk(tree) if _is_record(c)} - {None}
    # Functions that record one of their own parameters: name -> {param index}.
    relay = {}
    for name, f in funcs.items():
        params = [a.arg for a in f.args.args]
        for c in ast.walk(f):
            if _is_record(c) and isinstance(c.args[0], ast.Name) and c.args[0].id in params:
                relay.setdefault(name, set()).add(params.index(c.args[0].id))
    changed = True
    while changed:      # a relay function may pass its parameter on to another relay function
        changed = False
        for name, f in funcs.items():
            params = [a.arg for a in f.args.args]
            for c in ast.walk(f):
                if not (isinstance(c, ast.Call) and isinstance(c.func, ast.Name) and c.func.id in relay):
                    continue
                for i in relay[c.func.id]:
                    if i < len(c.args) and isinstance(c.args[i], ast.Name) and c.args[i].id in params:
                        j = params.index(c.args[i].id)
                        if j not in relay.setdefault(name, set()):
                            relay[name].add(j)
                            changed = True
    for c in ast.walk(tree):
        if isinstance(c, ast.Call) and isinstance(c.func, ast.Name) and c.func.id in relay:
            target = funcs[c.func.id]
            names = [a.arg for a in target.args.args]
            defaults = dict(zip(range(len(names) - len(target.args.defaults), len(names)), target.args.defaults))
            for i in relay[c.func.id]:
                given = [k.value for k in c.keywords if k.arg == names[i]]
                if i < len(c.args):
                    v = _literal(c.args[i])
                elif given:
                    v = _literal(given[0])
                else:       # left out: the parameter's default (f34(vm, board) records tid="F34")
                    v = _literal(defaults.get(i))
                if v is not None:
                    ids.add(v)
    return ids


def helper_cases(fn, helpers):
    """The ids recorded by helper-module functions the harness calls with its `record` passed in."""
    tree = _parse(fn)
    called = {}
    for c in ast.walk(tree):
        if (isinstance(c, ast.Call) and isinstance(c.func, ast.Attribute) and isinstance(c.func.value, ast.Name)
                and c.func.value.id in helpers
                and any(isinstance(a, ast.Name) and a.id == "record" for a in list(c.args) + [k.value for k in c.keywords])):
            called.setdefault(helpers[c.func.value.id], set()).add(c.func.attr)
    ids = set()
    for hfn, names in called.items():
        for f in ast.walk(_parse(hfn)):
            if isinstance(f, ast.FunctionDef) and f.name in names:
                ids |= {_literal(c.args[0]) for c in ast.walk(f) if _is_record(c)} - {None}
    return ids


def suite_cases(suite):
    fn = HARNESS[suite]
    return (harness_cases(fn) | helper_cases(fn, HELPERS[suite])) - NOT_A_CASE


class SmokeCasesListed(unittest.TestCase):
    def test_every_recorded_case_is_listed(self):
        for suite in HARNESS:
            with self.subTest(suite=suite):
                listed = set(sl.SUITES[suite]["cases"])
                exempt = {i for i, (s, _) in EXEMPT.items() if s == suite}
                missing = sorted(suite_cases(suite) - listed - exempt)
                self.assertEqual(missing, [], f"{HARNESS[suite]} records {missing}, which test/qemu/smoke_legs.py "
                                              f"SUITES[{suite!r}] does not list: the smoke gate would fail after the "
                                              f"whole leg ran. Add them to SUITES (and SERIAL_SMOKE in "
                                              f"test/unit/test_smoke_legs.py), or to EXEMPT here with the proof.")

    def test_every_listed_case_is_recorded(self):
        """The other direction: a listed id no harness records would fail the gate as "did not run"."""
        for suite in HARNESS:
            with self.subTest(suite=suite):
                self.assertEqual(sorted(set(sl.SUITES[suite]["cases"]) - suite_cases(suite)), [])

    def test_exempt_cases_are_not_also_listed(self):
        for i, (suite, _) in EXEMPT.items():
            self.assertNotIn(i, sl.SUITES[suite]["cases"])
            self.assertIn(i, suite_cases(suite), f"{i} is no longer recorded by {HARNESS[suite]}: drop the exemption")

    def test_exemptions_still_hold(self):
        # F36: recorded only in f36(); f36() called only from desktop_firstboot(); that only behind `a.desktop`;
        # and the smoke command does not ask for the desktop run.
        tree = _parse("firstboot.py")
        funcs = {n.name: n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
        owners = {name for name, f in funcs.items()
                  for c in ast.walk(f) if _is_record(c) and _literal(c.args[0]) == "F36"}
        self.assertEqual(owners, {"f36", "desktop_firstboot"})   # desktop_firstboot records F36 when f36() aborts
        callers = lambda fn: {name for name, f in funcs.items() for c in ast.walk(f)
                              if isinstance(c, ast.Call) and isinstance(c.func, ast.Name) and c.func.id == fn}
        self.assertEqual(callers("f36"), {"desktop_firstboot"})
        # F44: the same proof (recorded in f44() or by desktop_firstboot() when f44() aborts; only the desktop run).
        owners = {name for name, f in funcs.items()
                  for c in ast.walk(f) if _is_record(c) and _literal(c.args[0]) == "F44"}
        self.assertEqual(owners, {"f44", "desktop_firstboot"})
        self.assertEqual(callers("f44"), {"desktop_firstboot"})
        # F67: the same proof again (the box screen's launcher, after F44 on the desktop run).
        owners = {name for name, f in funcs.items()
                  for c in ast.walk(f) if _is_record(c) and _literal(c.args[0]) == "F67"}
        self.assertEqual(owners, {"f67", "desktop_firstboot"})
        self.assertEqual(callers("f67"), {"desktop_firstboot"})
        # F68: the same proof (recorded in f68() or by desktop_firstboot() when f68() aborts; only the desktop run).
        owners = {name for name, f in funcs.items()
                  for c in ast.walk(f) if _is_record(c) and _literal(c.args[0]) == "F68"}
        self.assertEqual(owners, {"f68", "desktop_firstboot"})
        self.assertEqual(callers("f68"), {"desktop_firstboot"})
        # F87: the same proof (recorded in f87() or by desktop_firstboot() when f87() aborts; only the desktop run).
        owners = {name for name, f in funcs.items()
                  for c in ast.walk(f) if _is_record(c) and _literal(c.args[0]) == "F87"}
        self.assertEqual(owners, {"f87", "desktop_firstboot"})
        self.assertEqual(callers("f87"), {"desktop_firstboot"})
        # F81-F83: the same proof (section 55; recorded in f81_to_f83(), F83 also by desktop_firstboot()).
        for tid, want in (("F81", {"f81_to_f83"}), ("F82", {"f81_to_f83"}), ("F83", {"f81_to_f83", "desktop_firstboot"}),
                          ("F84", {"f84"}), ("F85", {"f85"}), ("F86", {"f86"}), ("F90", {"f90"}), ("F91", {"f91"}),
                          ("F92", {"f92"}), ("F93", {"f93"}), ("F94", {"f94"}), ("F95", {"f95"}), ("F96", {"f96"})):
            owners = {name for name, f in funcs.items()
                      for c in ast.walk(f) if _is_record(c) and _literal(c.args[0]) == tid}
            self.assertEqual(owners, want, tid)
        self.assertEqual(callers("f81_to_f83"), {"desktop_firstboot"})
        self.assertEqual(callers("f84"), {"desktop_firstboot"})
        self.assertEqual(callers("f85"), {"desktop_firstboot"})
        self.assertEqual(callers("f86"), {"desktop_firstboot"})
        self.assertEqual(callers("f90"), {"desktop_firstboot"})
        self.assertEqual(callers("f91"), {"desktop_firstboot"})
        for name in ("f92", "f93", "f94", "f95"):
            self.assertEqual(callers(name), {"desktop_firstboot"})
        self.assertEqual(callers("f96"), {"desktop_firstboot"})
        self.assertEqual({name for name, f in funcs.items() for c in ast.walk(f)
                          if isinstance(c, ast.Call) and ast.unparse(c.func) == "twoscreens.run"}, {"desktop_firstboot"})
        self.assertEqual({name for name, f in funcs.items() for c in ast.walk(f)
                          if isinstance(c, ast.Call) and ast.unparse(c.func) == "screenbar.run"}, {"desktop_firstboot"})
        self.assertEqual(callers("desktop_firstboot"), {"main"})
        src = ast.get_source_segment((Q / "firstboot.py").read_text(encoding="utf-8"), funcs["main"])
        self.assertRegex(src, r"if a\.desktop:\s*\n\s*return desktop_firstboot\(")
        self.assertNotIn("FDESKTOP", sl.COMMAND["firstboot"])
        self.assertNotIn("--desktop", sl.COMMAND["firstboot"])

    def test_every_loaded_helper_is_known(self):
        for suite, fn in HARNESS.items():
            with self.subTest(suite=suite):
                src = (Q / fn).read_text(encoding="utf-8")
                loaded = set(re.findall(r"""spec_from_file_location\([^)]*?["']([\w.-]+\.py)["']""", src))
                loaded |= set(re.findall(r"""_load\(\s*["'][\w.-]+["']\s*,\s*["']([\w.-]+\.py)["']""", src))
                self.assertTrue(loaded, f"{fn}: no helper load found; the pattern above no longer reads it")
                self.assertEqual(loaded - set(HELPERS[suite].values()), set(),
                                 f"{fn} loads a helper this guard does not read; add it to HELPERS")

    def test_print_marker_is_the_listed_case(self):
        self.assertEqual(sl.SUITES["print"]["cases"], ["PRINT"])
        wf = (ROOT / ".github" / "workflows" / "image.yml").read_text(encoding="utf-8")
        self.assertIn('"results": [{"test": "PRINT"', wf)

    def test_the_guard_catches_an_unlisted_case(self):
        """Mutation: drop a listed case from a copy of SUITES and the guard names it."""
        listed = set(sl.SUITES["powercut"]["cases"]) - {"F39"}
        self.assertEqual(sorted(suite_cases("powercut") - listed), ["F39"])
        listed = set(sl.SUITES["firstboot"]["cases"]) - {"FB1", "F16r"}
        self.assertEqual(sorted(suite_cases("firstboot") - listed - {"F36", "F44", "F67", "F68", "F81", "F82", "F83", "F84", "F85", "F86", "F87", "F90", "F91",
                                                                     "F92", "F93", "F94", "F95", "F96", "F97", "F98", "F99"}), ["F16r", "FB1"])


if __name__ == "__main__":
    unittest.main()
