#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Render docs/map/features.json into docs/map/<area>.md tables and a summary.

Schema per row: area, feature, what, status, reach, proof, refs, gap.
status is one of works, partly, planned, missing.
The summary table is written between markers in docs/map/index.md.
"""
import json
import re
import sys
from pathlib import Path

STATUSES = ("works", "partly", "planned", "missing")
FIELDS = ("area", "feature", "what", "status", "reach", "proof", "refs", "gap")
START, END = "<!-- featuremap:summary -->", "<!-- /featuremap:summary -->"


def slug(area: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", area.lower()).strip("-")


def cell(text: str) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ") or "-"


def load(path: Path) -> list:
    rows = json.loads(path.read_text(encoding="utf-8"))["features"]
    for i, r in enumerate(rows):
        missing = [f for f in FIELDS if f not in r]
        if missing:
            raise ValueError(f"row {i}: missing {', '.join(missing)}")
        if r["status"] not in STATUSES:
            raise ValueError(f"row {i}: bad status {r['status']!r}")
        if not slug(r["area"]):
            raise ValueError(f"row {i}: empty area")
    return rows


def area_page(area: str, rows: list) -> str:
    out = [f"# {area}", "",
           "Generated from `docs/map/features.json` by `scripts/featuremap.py`. Do not edit by hand.", "",
           "| Feature | What | Status | Reach | Proof | Refs | Gap |", "|---|---|---|---|---|---|---|"]
    for r in rows:
        out.append("| " + " | ".join(cell(r[k]) for k in
                   ("feature", "what", "status", "reach", "proof", "refs", "gap")) + " |")
    return "\n".join(out) + "\n"


def summary(rows: list) -> str:
    areas = sorted({r["area"] for r in rows})
    out = ["| Area | " + " | ".join(STATUSES) + " | total |", "|---|" + "---|" * (len(STATUSES) + 1)]
    tot = dict.fromkeys(STATUSES, 0)
    for a in areas:
        rs = [r for r in rows if r["area"] == a]
        counts = {s: sum(r["status"] == s for r in rs) for s in STATUSES}
        for s in STATUSES:
            tot[s] += counts[s]
        out.append(f"| [{a}]({slug(a)}.md) | " + " | ".join(str(counts[s]) for s in STATUSES) + f" | {len(rs)} |")
    out.append("| **All** | " + " | ".join(str(tot[s]) for s in STATUSES) + f" | {len(rows)} |")
    return "\n".join(out)


def render(rows: list, outdir: Path) -> None:
    outdir.mkdir(parents=True, exist_ok=True)
    for a in sorted({r["area"] for r in rows}):
        (outdir / f"{slug(a)}.md").write_text(area_page(a, [r for r in rows if r["area"] == a]), encoding="utf-8")
    idx = outdir / "index.md"
    text = idx.read_text(encoding="utf-8")
    if START not in text or END not in text:
        raise ValueError("index.md lacks the featuremap summary markers")
    head, rest = text.split(START, 1)
    tail = rest.split(END, 1)[1]
    idx.write_text(f"{head}{START}\n{summary(rows)}\n{END}{tail}", encoding="utf-8")


def main(argv: list) -> int:
    root = Path(argv[1]) if len(argv) > 1 else Path(__file__).resolve().parent.parent / "docs" / "map"
    try:
        render(load(root / "features.json"), root)
    except (ValueError, KeyError, OSError) as e:
        print(f"featuremap: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
