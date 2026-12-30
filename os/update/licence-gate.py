#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Licence gate for installed Debian packages and the model and voice files kits pin (I29, M1.7).

For every installed package, read its
debian/copyright as installed (/usr/share/doc/<package>/copyright, machine-readable DEP-5 format) and its
archive section from the dpkg status. Verdicts:
  open    every Files paragraph has at least one open licence (GPL, LGPL, BSD, MIT/Expat, Apache, MPL, ...)
  denied  an undeclared non-free or contrib section, or a Files paragraph with only denied licences
  review  a policy flag (such as AGPL), a permitted restricted archive area, or unverified licence metadata
  absent  a package on the watch list is not installed on this board
Model and voice lists (I11 models.yaml, I14 whisper pins, I18 voices): any YAML or JSON mapping with a
`licence`/`license` field is checked by the model and voice gate, where an unknown licence is denied.

With --sbom, the SPDX JSON (syft) gets each checked package's licence as licenseConcluded (when every name
maps to an SPDX id) and a REVIEW annotation with the verdict, so the SBOM records what the gate saw.

  python3 -I os/update/licence-gate.py --rootfs <dir> [--board <name>] [--watch os/update/licence-watch.txt]
      [--models file.yaml ...] [--sbom image.spdx.json] [--date 2026-12-02T00:00:00Z]
      [--out licences.json] [--markdown licences.md]
Exit 1 when anything is denied. Requires PyYAML to read the package policy and board declaration.
"""
import argparse, datetime, importlib.util, json, os, re, sys

_spec = importlib.util.spec_from_file_location(
    "check_security", os.path.join(os.path.dirname(os.path.abspath(__file__)), "check-security.py"))
cs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cs)

SCHEMA = "onemind.licence-gate/v1"
HERE = os.path.dirname(os.path.abspath(__file__))
WATCH = os.path.join(HERE, "licence-watch.txt")
POLICY = os.path.join(HERE, "licence-policy.yaml")
RESTRICTED_AREAS = ("contrib", "non-free")

# Licence families, matched after lower-casing and removing versions and "+"/"-or-later"/"-only".
OPEN = {
    "0bsd", "afl", "agpl", "apache", "artistic", "boost", "bsl", "bsd", "bsd-2-clause", "bsd-3-clause",
    "bsd-4-clause", "bzip2", "cc-by", "cc-by-sa", "cc0", "cddl", "cpl", "curl", "ecl", "epl", "eupl", "expat",
    "ftl", "gfdl", "gfdl-niv", "gpl", "hpnd", "icu", "ijg", "imagemagick", "isc", "lgpl", "libpng", "libtiff",
    "lppl", "mit", "mpl", "ms-pl", "ncsa", "ofl", "openssl", "perl", "postgresql", "psf", "public-domain",
    "python", "ruby", "sil-ofl", "sleepycat", "ssleay", "tcl", "unicode", "unicode-dfs", "unlicense", "vim",
    "w3c", "wtfpl", "x11", "zlib", "zope", "zpl",
}
DENIED = {
    "all-rights-reserved", "busl", "business-source", "cc-by-nc", "cc-by-nc-nd", "cc-by-nc-sa", "cc-by-nd",
    "commons-clause", "elastic", "gemma", "llama", "non-commercial", "noncommercial", "non-free", "nonfree",
    "npsl", "proprietary", "sspl", "unredistributable",
}
SPDX = {"expat": "MIT", "public-domain": None, "bsd-2-clause": "BSD-2-Clause", "bsd-3-clause": "BSD-3-Clause",
        "gpl-2": "GPL-2.0-only", "gpl-2+": "GPL-2.0-or-later", "gpl-3": "GPL-3.0-only", "gpl-3+": "GPL-3.0-or-later",
        "lgpl-2.1": "LGPL-2.1-only", "lgpl-2.1+": "LGPL-2.1-or-later", "lgpl-3": "LGPL-3.0-only",
        "lgpl-3+": "LGPL-3.0-or-later", "apache-2.0": "Apache-2.0", "isc": "ISC", "zlib": "Zlib", "mit": "MIT",
        "mpl-2.0": "MPL-2.0", "cc0-1.0": "CC0-1.0", "artistic": "Artistic-1.0-Perl"}


def family(name):
    """'GPL-2+' -> 'gpl', 'CC-BY-NC-SA-4.0' -> 'cc-by-nc-sa', 'BSD-3-clause' -> 'bsd-3-clause'."""
    n = name.strip().lower().replace(" ", "-")
    n = re.sub(r"(-or-later|-only|\+)$", "", n)
    n = re.sub(r"[-_]?v?\d+(\.\d+)*$", "", n)  # trailing version
    return n


def classify(name):
    f = family(name)
    if f in DENIED or any(f.startswith(d + "-") for d in DENIED):
        return "denied"
    if f in OPEN or f.split("-")[0] in {"bsd", "gpl", "lgpl", "mit", "apache", "mpl", "cc0"}:
        return "open"
    return "review"


def parse_expression(text, conjunction, alternative):
    groups = []
    for conj in re.split(conjunction, text, flags=re.I):
        alts = [re.split(r"\s+with\s+", a.strip(" ()"), flags=re.I)[0] for a in re.split(alternative, conj, flags=re.I)]
        alts = [a for a in alts if a]
        if alts:
            groups.append(alts)
    return groups


def expression(text):
    """Legacy AND-groups of OR-alternatives used by the kit and model validators."""
    return parse_expression(text, r",|\band\b", r"\bor\b|\|")


def package_expression(text):
    """Read DEP-5 §7.2 clauses, then licence choices and terms within each choice."""
    # A or B and C is A or (B and C). A comma before 'and' reverses that precedence.
    clauses = []
    for clause in re.split(r",\s*(?:and\s+)?", text, flags=re.I):
        choices = []
        for choice in re.split(r"\s+or\s+|\|", clause, flags=re.I):
            terms = [term.strip(" ()\t") for term in re.split(r"\s+and\s+", choice, flags=re.I) if term.strip(" ()\t")]
            if terms:
                choices.append(terms)
        if choices:
            clauses.append(choices)
    return clauses


def verdict_of(groups, classify_licence=classify):
    """open if every group has an open alternative; denied if some group has only denied ones; else review."""
    worst = "open"
    for alts in groups:
        kinds = {classify_licence(a) for a in alts}
        if "open" in kinds:
            continue
        if kinds == {"denied"}:
            return "denied"
        worst = "review"
    return worst if groups else "review"


def in_root(rootfs, rel):
    """Resolve rel inside rootfs, following symlinks as the image would (a doc dir may link to a sibling)."""
    path = rel.strip("/")
    for _ in range(16):
        full = os.path.join(rootfs, path)
        parts = path.split("/")
        for i in range(1, len(parts) + 1):
            here = os.path.join(rootfs, *parts[:i])
            if os.path.islink(here):
                target = os.readlink(here)
                base = "/".join(parts[:i - 1])
                target = os.path.join("/", base, target)
                path = os.path.normpath("/" + os.path.join(target, *parts[i:]).lstrip("/")).lstrip("/")
                break
        else:
            return full
    return None


def board_areas(board):
    if board is None:
        return set()
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", board):
        raise ValueError(f"invalid board name: {board}")
    import yaml
    with open(os.path.join(HERE, "..", "boards", board, "board.yaml"), encoding="utf-8") as handle:
        spec = yaml.safe_load(handle)
    if not isinstance(spec, dict) or spec.get("name") != board:
        raise ValueError(f"board declaration must name {board}")
    areas = spec.get("allowed_debian_areas", [])
    if not isinstance(areas, list) or any(area not in RESTRICTED_AREAS for area in areas):
        raise ValueError(f"invalid Debian archive area declaration for {board}")
    return set(areas)


def policy_matches(licence, rule):
    name = licence.strip().lower().removeprefix("licenseref-").replace(" ", "-")
    return name == rule or name.startswith(rule + "-") or family(name) == rule


def split_exception(term):
    parts = re.split(r"\s+with(?:\s+|$)", term, maxsplit=1, flags=re.I)
    return parts[0], " ".join(parts[1].lower().split()) if len(parts) == 2 else None


def package_licences(rootfs, name):
    path = in_root(rootfs, f"usr/share/doc/{name}/copyright")
    if not path or not os.path.isfile(path):
        return [], "no /usr/share/doc copyright file"
    with open(path, encoding="utf-8", errors="replace") as handle:
        paras = cs.parse_deb822(handle.read())
    fmt = paras[0].get("Format", "").lower() if paras else ""
    if "copyright-format" not in fmt and "dep5" not in fmt:  # DEP-5 1.0, or its draft URLs
        return [], "debian/copyright is not machine-readable (DEP-5)"
    files = [p for p in paras[1:] if "Files" in p]
    licences = sorted({p["License"] for p in files if p.get("License")})
    missing = sum(not p.get("License") for p in files)
    if missing:
        stanzas = "stanza lacks" if missing == 1 else "stanzas lack"
        return licences, f"{missing} DEP-5 Files {stanzas} a License short name"
    return licences, "" if licences else "no licence in the DEP-5 Files stanzas"


def check_package(rootfs, st, allowed_areas, policy, date):
    name = st["Package"]
    if not re.fullmatch(r"[a-z0-9][a-z0-9+.-]+", name):
        raise ValueError(f"invalid package name in dpkg status: {name!r}")
    row = {"name": name, "version": st.get("Version", ""), "section": st.get("Section", ""), "licences": []}
    area = row["section"].partition("/")[0]
    if area in RESTRICTED_AREAS and area not in allowed_areas:
        row.update(verdict="denied", reason=f"undeclared archive section {row['section']}")
        return row
    reviewed_area = area in allowed_areas or area == "non-free-firmware"
    reasons = [f"archive section {row['section']}"] if reviewed_area else []
    row["licences"], metadata_note = package_licences(rootfs, name)
    notes = [metadata_note] if metadata_note else []

    clauses = [clause for lic in row["licences"] for clause in package_expression(lic)]
    terms = {term: split_exception(term) for clause in clauses for choice in clause for term in choice}
    unknown_exceptions = {
        term for term, (name, exception) in terms.items()
        if exception is not None and family(name) not in policy["exceptions"].get(exception, [])
    }
    if unknown_exceptions:
        notes.append("unrecognised licence exception: " + ", ".join(sorted(unknown_exceptions)))

    def package_kind(term):
        licence, _ = terms[term]
        if any(policy_matches(licence, rule) for rule in policy["deny"]):
            return "denied"
        kind = classify(licence)
        # The existing board and firmware build steps require a licence row for closed packages.
        if area in {"non-free", "non-free-firmware"} and family(licence) in {"non-free", "nonfree", "proprietary"}:
            kind = "open"
        return "review" if kind != "denied" and term in unknown_exceptions else kind

    def choice_verdict(choice):
        return verdict_of([[licence] for licence in choice], package_kind)

    verdict = verdict_of(clauses, choice_verdict)
    if verdict == "denied":
        denied = sorted(term for term in terms if package_kind(term) == "denied")
        row.update(verdict="denied", reason="; ".join(["non-open licence: " + ", ".join(denied), *notes]))
        return row
    for rule, reason in policy["review"].items():
        found = sorted({name for name, _ in terms.values() if policy_matches(name, rule)})
        if found:
            reasons.append(f"{reason} ({', '.join(found)})")
    if verdict == "review":
        unknown = sorted(term for term in terms.keys() - unknown_exceptions if package_kind(term) != "open")
        if unknown:
            notes.append("not on the open list: " + ", ".join(unknown))
    if reasons:
        row["review"] = {"owner": policy["review_owner"], "date": date}
    row["verdict"] = "review" if reasons or notes else verdict
    if reasons or notes:
        row["reason"] = "; ".join(reasons + notes)
    return row


def model_entries(doc, where=""):
    """Every mapping with a licence field in a YAML/JSON model or voice list."""
    if isinstance(doc, dict):
        lic = doc.get("licence", doc.get("license"))
        if isinstance(lic, str):
            yield {"name": str(doc.get("name") or doc.get("id") or doc.get("file") or where), "licence": lic}
        for k, v in doc.items():
            yield from model_entries(v, f"{where}/{k}" if where else str(k))
    elif isinstance(doc, list):
        for i, v in enumerate(doc):
            yield from model_entries(v, f"{where}[{i}]")


def check_models(path):
    with open(path, encoding="utf-8") as handle:
        if path.endswith((".yaml", ".yml")):
            import yaml  # PyYAML: the tools image and the hosted runners have it
            doc = yaml.safe_load(handle)
        else:
            doc = json.load(handle)
    rows = []
    for e in model_entries(doc):
        v = verdict_of(expression(e["licence"]))
        rows.append({**e, "file": path, "verdict": "open" if v == "open" else "denied",
                     **({} if v == "open" else {"reason": "a model or voice licence must be on the open list"})})
    return rows


def spdx_of(licences):
    ids = []
    for lic in licences:
        if re.search(r"\s+with\s+", lic, re.I):
            return None  # Preserve exception text in the annotation and leave the SPDX conclusion alone.
        for clause in package_expression(lic):
            choices = []
            for terms in clause:
                mapped = [SPDX.get(term.lower()) for term in terms]
                if not all(mapped):
                    return None
                choices.append(mapped[0] if len(mapped) == 1 else "(" + " AND ".join(mapped) + ")")
            ids.append(choices[0] if len(choices) == 1 else "(" + " OR ".join(choices) + ")")
    return " AND ".join(dict.fromkeys(ids)) or None


def annotate_sbom(path, rows, date):
    with open(path, encoding="utf-8") as handle:
        doc = json.load(handle)
    by = {(r["name"], r["version"]): r for r in rows if r["verdict"] != "absent"}
    for pkg in doc.get("packages", []):
        r = by.get((pkg.get("name"), pkg.get("versionInfo")))
        if r is None:
            continue
        expr = spdx_of(r.get("licences", []))
        if expr and r["verdict"] == "open":
            pkg["licenseConcluded"] = expr
        pkg.setdefault("annotations", []).append({
            "annotator": "Tool: onemind-licence-gate", "annotationDate": date, "annotationType": "REVIEW",
            "comment": f"debian/copyright: {'; '.join(r.get('licences', [])) or 'none read'}; verdict: {r['verdict']}"
                       + (f" ({r['reason']})" if r.get("reason") else "")})
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(doc, handle, indent=1, sort_keys=True)
        handle.write("\n")


def markdown(report):
    out = ["| Package | Version | Licence (debian/copyright) | Gate |", "|---|---|---|---|"]
    for r in report["packages"]:
        if r["verdict"] == "absent":
            continue
        lic = "; ".join(r.get("licences", [])) or "-"
        mark = {"open": "checked", "review": "UNVERIFIED", "denied": "DENIED"}[r["verdict"]]
        reason = r.get("reason", "")
        if "review" in r:
            mark = "REVIEW"
            reason += f". {r['review']['owner']}, {r['review']['date']}"
        gate = f"{mark} ({reason})" if reason else mark
        out.append(f"| {r['name']} | {r.get('version', '')} | {lic.replace('|', '&#124;')} | {gate.replace('|', '&#124;')} |")
    for m in report["models"]:
        out.append(f"| {m['name']} (model/voice) | - | {m['licence']} | {'checked' if m['verdict'] == 'open' else 'DENIED'} |")
    absent = [r["name"] for r in report["packages"] if r["verdict"] == "absent"]
    if absent:
        out.append(f"\nNot in this image: {', '.join(absent)}")
    return "\n".join(out) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--rootfs", required=True)
    ap.add_argument("--board", help="board name for archive area declarations; default permits no contrib/non-free")
    ap.add_argument("--watch", default=WATCH)
    ap.add_argument("--models", action="append", default=[])
    ap.add_argument("--sbom")
    ap.add_argument("--date", default=os.environ.get("ONEMIND_LICENCE_DATE") or
                    datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
    ap.add_argument("--out")
    ap.add_argument("--markdown")
    a = ap.parse_args(argv)
    import yaml
    with open(POLICY, encoding="utf-8") as handle:
        policy = yaml.safe_load(handle)
    try:
        allowed_areas = board_areas(a.board)
    except (OSError, ValueError, yaml.YAMLError) as exc:
        ap.error(str(exc))
    with open(os.path.join(a.rootfs, "var/lib/dpkg/status"), encoding="utf-8", errors="replace") as handle:
        status = [p for p in cs.parse_deb822(handle.read())
                  if "Package" in p and p.get("Status", "").endswith(" installed")]
    with open(a.watch, encoding="utf-8") as handle:
        watch = [l.split("#")[0].strip() for l in handle if l.split("#")[0].strip()]
    rows = [check_package(a.rootfs, p, allowed_areas, policy, a.date)
            for p in sorted(status, key=lambda p: (p["Package"], p.get("Architecture", "")))]
    rows += [{"name": name, "verdict": "absent"} for name in sorted(set(watch) - {p["Package"] for p in status})]
    models = [m for path in a.models for m in check_models(path)]
    denied = [r["name"] for r in rows + models if r["verdict"] == "denied"]
    report = {"schema": SCHEMA, "ok": not denied, "denied": denied, "packages": rows, "models": models,
              "summary": {v: sum(r["verdict"] == v for r in rows) for v in ("open", "review", "denied", "absent")}}
    if a.sbom:
        annotate_sbom(a.sbom, rows, a.date)
    text = json.dumps(report, indent=1, sort_keys=True) + "\n"
    if a.out:
        with open(a.out, "w", encoding="utf-8") as handle:
            handle.write(text)
    else:
        sys.stdout.write(text)
    if a.markdown:
        with open(a.markdown, "w", encoding="utf-8") as handle:
            handle.write(markdown(report))
    if denied:
        print("licence gate: DENIED " + ", ".join(denied), file=sys.stderr)
        for row in rows + models:
            if row["verdict"] == "denied":
                print(f"  {row['name']}: {row['reason']}", file=sys.stderr)
        return 1
    print(f"licence gate: ok ({report['summary']})", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
