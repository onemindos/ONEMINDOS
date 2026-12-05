#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Is this pull request documentation only? The one place that decides the CI docs fast lane.

Founder go 2026-12-05: a PR whose changed files are all documentation text gets `lint` and `unit`
reported as success in seconds ("docs only: skipped") on a GitHub-hosted runner, with no droplet,
while `dco`, `hygiene` (gitleaks and the hygiene greps), the change-fragment check and `merge-gate`
still run for real. Any PR that touches even one other file runs everything exactly as before.

A path is documentation only if ALL of these hold (anything else, or any doubt, means full CI):
  1. It is on the allow-list:
     - docs/**                     .md .html .png .svg .jpg .jpeg .gif .webp  (rendered pages and pictures)
     - research-output/**, research/**, context/**   .md only (their .csv/.txt evidence is data tests read)
     - changes/*.md                change fragments (the `changes` job still validates them)
     - a top-level *.md            README.md, CLAUDE.md, AGENTS.md, CONTRIBUTING.md ... (agent and
                                   contributor instructions: text, no code)
     Never: anything under .github/, and .md files anywhere else (os/, test/, apps/, tips/, mobile/,
     lab-kits/ ...): unit tests read, hash or walk those (test/qemu/CRITERIA-*.md, tips/entries ...).
  2. It is a regular file (git mode 100644/100755): never a symlink or a submodule.
  3. No other file in the repository (anything that is not itself an allow-listed doc) mentions its
     path or its file name. Unit tests and lint read some docs (docs/design/TAXONOMY.md,
     docs/learning/mac-dev-loop.md, docs/leap/STATUS.md ...); a mention anywhere, even in a comment,
     sends the PR to full CI. A false alarm only costs a normal CI run; a miss could turn main red.

The workflow runs the copy of this script from the PR's BASE commit (the merge commit's first
parent), never the PR's own copy, so a PR cannot loosen the rule it is judged by.

Usage (in CI, from the checked-out pull_request merge commit):
  python3 -I docs_only.py [--base HEAD^1] [--head HEAD]
Prints one line per changed file and, when GITHUB_OUTPUT is set, writes docs_only=true|false.
Any error prints the reason and answers false (full CI); the script itself exits 0.
"""
from __future__ import annotations

import argparse
import os
import posixpath
import subprocess
import sys

DOCS_DIR_EXT = frozenset({".md", ".html", ".png", ".svg", ".jpg", ".jpeg", ".gif", ".webp"})
MD_ONLY_DIRS = ("research-output/", "research/", "context/")
REGULAR_MODES = frozenset({"100644", "100755"})


def is_doc_path(path: str) -> bool:
    """Rule 1: the allow-list, on the path alone."""
    if not path or path.startswith(("/", ".github/")) or "\\" in path or ".." in path.split("/"):
        return False
    ext = posixpath.splitext(path)[1]  # case-sensitive on purpose: README.MD is not on the list
    if path.startswith("docs/"):
        return ext in DOCS_DIR_EXT
    if path.startswith(MD_ONLY_DIRS):
        return ext == ".md"
    if path.startswith("changes/"):
        return ext == ".md" and path.count("/") == 1
    return ext == ".md" and "/" not in path


def classify(changes: list[tuple[str, str, str]], mentioned_by=lambda paths: {}) -> tuple[bool, list[str]]:
    """changes: (path, old mode, new mode) per changed file. mentioned_by(paths) returns
    {doc path: non-doc file that mentions it}. Returns (docs only?, report lines)."""
    if not changes:
        return False, ["no changed files found: full CI"]
    report, ok = [], True
    for path, old, new in changes:
        if not is_doc_path(path):
            report.append(f"FULL  {path}: not on the docs allow-list")
            ok = False
        elif any(m not in REGULAR_MODES and m != "000000" for m in (old, new)):
            report.append(f"FULL  {path}: not a regular file (mode {old} -> {new})")
            ok = False
        else:
            report.append(f"doc   {path}")
    if not ok:
        return False, report
    hits = mentioned_by([p for p, _, _ in changes])
    for doc, where in sorted(hits.items()):
        report.append(f"FULL  {doc}: mentioned by {where} (code or tests may read it)")
    return (not hits), report


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout


def changed(base: str, head: str) -> list[tuple[str, str, str]]:
    """Every path the merge adds, removes or edits; renames are listed as delete + add (both judged)."""
    out = _git("diff", "--raw", "--no-renames", "--no-ext-diff", "-z", base, head)
    fields = out.split("\0")
    rows = []
    for i in range(0, len(fields) - 1, 2):
        meta, path = fields[i], fields[i + 1]
        parts = meta.lstrip(":").split()
        rows.append((path, parts[0], parts[1]))
    return rows


def mentions(head: str):
    """Rule 3: which docs does some non-doc file at `head` name, by path or by file name?"""
    def find(paths: list[str]) -> dict[str, str]:
        needles = {}
        for p in paths:
            for n in (p, posixpath.basename(p)):
                needles.setdefault(n, set()).add(p)
        args = ["grep", "-I", "-F", "-o", "-z", "--full-name", "--no-color"]
        for n in needles:
            args += ["-e", n]
        r = subprocess.run(["git", *args, head, "--"], capture_output=True, text=True)
        if r.returncode not in (0, 1):  # 1 = no match
            raise RuntimeError(f"git grep failed: {r.stderr.strip()}")
        hits: dict[str, str] = {}
        prefix = f"{head}:"
        for line in r.stdout.splitlines():
            # -z: "<rev>:<file>\0<line>\0<match>"; split on NUL (file names may hold ':').
            parts = line.split("\0")
            if len(parts) < 2:
                continue
            where, match = parts[0], parts[-1]
            where = where[len(prefix):] if where.startswith(prefix) else where
            if is_doc_path(where):
                continue
            for doc in needles.get(match, ()):
                hits.setdefault(doc, where)
        return hits
    return find


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--base", default="HEAD^1")
    ap.add_argument("--head", default="HEAD")
    a = ap.parse_args(argv)
    try:
        ok, report = classify(changed(a.base, a.head), mentions(a.head))
    except Exception as exc:  # any doubt is full CI, never a skip
        ok, report = False, [f"classifier error ({exc}): full CI"]
    print("\n".join(report))
    print("docs only: lint and unit will be skipped" if ok else "not docs only: full CI")
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a", encoding="utf-8") as f:
            f.write(f"docs_only={'true' if ok else 'false'}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
