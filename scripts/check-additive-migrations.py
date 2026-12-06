#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Database steps are additive only (founder learning note 20, section 4, gap 2; internal/datasnap).

Why: after an OS update the old version may run again on the newer data. An automatic rollback by the health
gate puts the pre-update data back (internal/datasnap), but an owner's go-back after a commit keeps the data, and
the old code must still read it. So a schema step in the gateway may add tables, columns and indexes and fill
them, and must never DROP or RENAME anything in the release whose code stops using it. Drop or rename a column
one release later, when no version the box can go back to still reads it.

What this checks: every function registered as a schema step with `<SCHEMA>.step(<n>, ...)` (core/onemind_core/
store.py FeatureSchema) under core/onemind_core. Its string constants (including f-string text), the module-level
constants it names and the module-level functions it calls (followed further, once each) must not contain the
word DROP or RENAME, and it must not call SQLAlchemy's drop_column/drop_table/drop_index/drop_constraint/
rename_table/drop(). A step that truly must (a column the code stopped reading a release earlier, a type
change done as add-copy-drop) carries, right above its decorator or inside it, a comment

    # additive-exception: <why the version before this one no longer reads it, at least 20 characters>

    python3 -I scripts/check-additive-migrations.py [ROOT]    exits 1 and lists every step that breaks the rule
"""
import ast
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CORE = os.path.join("core", "onemind_core")
WORD = re.compile(r"\b(DROP|RENAME)\b", re.I)
CALLS = {"drop_column", "drop_table", "drop_index", "drop_constraint", "rename_table", "drop"}
EXCEPTION = re.compile(r"#\s*additive-exception:\s*(.*)$")
MIN_REASON = 20


def _step_version(dec):
    """n when dec is `<X>.step(n, ...)` with X a name or attribute ending in SCHEMA, else None."""
    if not (isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute) and dec.func.attr == "step"):
        return None
    base = dec.func.value
    name = base.id if isinstance(base, ast.Name) else base.attr if isinstance(base, ast.Attribute) else ""
    if not name.upper().endswith("SCHEMA") or not dec.args:
        return None
    a = dec.args[0]
    return a.value if isinstance(a, ast.Constant) and isinstance(a.value, int) else None


def _strings(node):
    """Every string constant under node; an f-string's text with {} for each value."""
    out = []
    for n in ast.walk(node):
        if isinstance(n, ast.JoinedStr):
            out.append("".join(v.value if isinstance(v, ast.Constant) and isinstance(v.value, str) else "{}" for v in n.values))
        elif isinstance(n, ast.Constant) and isinstance(n.value, str):
            out.append(n.value)
    return out


def _findings(fn, consts, funcs):
    """Why the step `fn` is not additive (empty when it is), following named constants and called helpers."""
    found, seen, todo = [], set(), [fn]
    while todo:
        node = todo.pop()
        for s in _strings(node):
            m = WORD.search(s)
            if m:
                found.append(f"{m.group(1).upper()} in {s.strip()[:80]!r}")
        for n in ast.walk(node):
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in CALLS:
                found.append(f"calls .{n.func.attr}()")
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id not in seen:
                if n.id in consts:
                    seen.add(n.id)
                    todo.append(consts[n.id])
                elif n.id in funcs and funcs[n.id] is not fn:
                    seen.add(n.id)
                    todo.append(funcs[n.id])
    return found


def _exception(lines, fn):
    """The additive-exception reason written for the step, or None: in the comment lines right above its first
    decorator, or anywhere from that decorator to the step's last line."""
    first = min([d.lineno for d in fn.decorator_list] + [fn.lineno]) - 1   # 0-based index of the first decorator
    while first > 0 and lines[first - 1].strip().startswith("#"):
        first -= 1
    for line in lines[first:fn.end_lineno]:
        m = EXCEPTION.search(line)
        if m:
            return m.group(1).strip()
    return None


def scan_source(text, path="<source>"):
    """Problems in one module's schema steps, as 'path:line: ...' sentences."""
    tree = ast.parse(text, path)
    lines = text.splitlines()
    consts, funcs = {}, {}
    for node in tree.body:
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for t in targets:
                if isinstance(t, ast.Name) and node.value is not None:
                    consts[t.id] = node.value
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            funcs[node.name] = node
    out = []
    for fn in funcs.values():
        versions = [v for v in map(_step_version, fn.decorator_list) if v is not None]
        if not versions:
            continue
        found = _findings(fn, consts, funcs)
        if not found:
            continue
        reason = _exception(lines, fn)
        if reason is not None and len(reason) >= MIN_REASON:
            continue
        why = "; ".join(sorted(set(found)))
        if reason is not None:
            out.append(f"{path}:{fn.lineno}: step {versions[0]} ({fn.name}): additive-exception reason too short "
                       f"(at least {MIN_REASON} characters): {why}")
        else:
            out.append(f"{path}:{fn.lineno}: step {versions[0]} ({fn.name}) is not additive: {why}. Drop or rename "
                       f"one release later, or explain with '# additive-exception: <reason>' inside the step")
    return out


def scan_tree(root=ROOT):
    out = []
    base = os.path.join(root, CORE)
    for d, dirs, files in os.walk(base):
        dirs[:] = sorted(x for x in dirs if x not in ("tests", "__pycache__"))
        for f in sorted(files):
            if f.endswith(".py"):
                p = os.path.join(d, f)
                with open(p, encoding="utf-8") as fh:
                    out += scan_source(fh.read(), os.path.relpath(p, root))
    return out


def count_steps(root=ROOT):
    """How many schema steps the scan saw (the test checks it found the real ones)."""
    n = 0
    for d, dirs, files in os.walk(os.path.join(root, CORE)):
        dirs[:] = [x for x in dirs if x not in ("tests", "__pycache__")]
        for f in files:
            if f.endswith(".py"):
                with open(os.path.join(d, f), encoding="utf-8") as fh:
                    tree = ast.parse(fh.read())
                n += sum(1 for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                         and any(_step_version(dec) is not None for dec in node.decorator_list))
    return n


def main(argv):
    root = argv[1] if len(argv) > 1 else ROOT
    problems = scan_tree(root)
    for p in problems:
        print(p)
    if problems:
        print(f"{len(problems)} schema step(s) are not additive (scripts/check-additive-migrations.py)", file=sys.stderr)
        return 1
    print(f"additive migrations: {count_steps(root)} schema steps, all additive")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
