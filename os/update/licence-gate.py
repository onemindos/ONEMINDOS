#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Licence gate for the Debian packages Lane I adds, and for the model and voice files kits pin (task I29).

For every package named in the watch list (os/update/licence-watch.txt) that the image holds, read its
debian/copyright as installed (/usr/share/doc/<package>/copyright, machine-readable DEP-5 format) and its
archive section from the dpkg status. Verdicts:
  open    every Files paragraph has at least one open licence (GPL, LGPL, BSD, MIT/Expat, Apache, MPL, ...)
  denied  a non-free or contrib section, or a paragraph whose every licence is non-open (non-free,
          non-commercial, no-derivatives, source-available): the gate fails
  review  the copyright file is missing or not machine-readable, or a licence name is not on either list:
          recorded as UNVERIFIED, the gate does not fail
  absent  the board does not install the package (the watch list covers every board)
Model and voice lists (I11 models.yaml, I14 whisper pins, I18 voices): any YAML or JSON mapping with a
`licence`/`license` field is checked against the same lists; an unknown model licence is denied, because a
model card has no Debian review behind it.

With --sbom, the SPDX JSON (syft) gets each checked package's licence as licenseConcluded (when every name
maps to an SPDX id) and a REVIEW annotation with the verdict, so the SBOM records what the gate saw.

  python3 -I os/update/licence-gate.py --rootfs <dir> [--watch os/update/licence-watch.txt]
      [--models file.yaml ...] [--sbom image.spdx.json] [--date 2026-12-02T00:00:00Z]
      [--out licences.json] [--markdown licences.md]
Exit 1 when anything is denied. Stdlib only, except PyYAML to read a .yaml model list.
"""
import argparse, datetime, importlib.util, json, os, re, sys

_spec = importlib.util.spec_from_file_location(
    "check_security", os.path.join(os.path.dirname(os.path.abspath(__file__)), "check-security.py"))
cs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cs)

SCHEMA = "onemind.licence-gate/v1"
WATCH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "licence-watch.txt")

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


def expression(text):
    """One DEP-5 License short name line -> list of AND-groups, each a list of OR-alternatives."""
    groups = []
    for conj in re.split(r",|\band\b", text, flags=re.I):
        alts = [re.split(r"\s+with\s+", a.strip(" ()"), flags=re.I)[0] for a in re.split(r"\bor\b|\|", conj, flags=re.I)]
        alts = [a for a in alts if a]
        if alts:
            groups.append(alts)
    return groups


def verdict_of(groups):
    """open if every group has an open alternative; denied if some group has only denied ones; else review."""
    worst = "open"
    for alts in groups:
        kinds = {classify(a) for a in alts}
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
                target = target.lstrip("/") if target.startswith("/") else os.path.normpath(os.path.join(base, target))
                path = "/".join([target, *parts[i:]]).strip("/")
                break
        else:
            return full
    return os.path.join(rootfs, path)


def check_package(rootfs, name, status):
    st = status.get(name)
    if st is None:
        return {"name": name, "verdict": "absent"}
    row = {"name": name, "version": st.get("Version", ""), "section": st.get("Section", ""), "licences": []}
    if row["section"].split("/")[0] in ("non-free", "contrib"):
        row.update(verdict="denied", reason=f"archive section {row['section']}")
        return row
    path = in_root(rootfs, f"usr/share/doc/{name}/copyright")
    if not os.path.isfile(path):
        row.update(verdict="review", reason="no /usr/share/doc copyright file")
        return row
    with open(path, encoding="utf-8", errors="replace") as handle:
        paras = cs.parse_deb822(handle.read())
    fmt = paras[0].get("Format", "").lower() if paras else ""
    if "copyright-format" not in fmt and "dep5" not in fmt:  # DEP-5 1.0, or its draft URLs
        row.update(verdict="review", reason="debian/copyright is not machine-readable (DEP-5)")
        return row
    groups = []
    for p in paras[1:]:
        if "Files" in p and p.get("License"):
            row["licences"].append(p["License"])
            groups += expression(p["License"])
    row["licences"] = sorted(set(row["licences"]))
    row["verdict"] = verdict_of(groups)
    if row["verdict"] != "open":
        unknown = sorted({a for g in groups for a in g if classify(a) != "open"})
        row["reason"] = ("non-open licence: " if row["verdict"] == "denied" else "not on the open list: ") + ", ".join(unknown)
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
        for alts in expression(lic):
            mapped = [SPDX.get(a.lower()) for a in alts]
            if not all(mapped):
                return None
            ids.append(mapped[0] if len(mapped) == 1 else "(" + " OR ".join(mapped) + ")")
    return " AND ".join(dict.fromkeys(ids)) or None


def annotate_sbom(path, rows, date):
    with open(path, encoding="utf-8") as handle:
        doc = json.load(handle)
    by = {r["name"]: r for r in rows if r["verdict"] != "absent"}
    for pkg in doc.get("packages", []):
        r = by.get(pkg.get("name"))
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
        out.append(f"| {r['name']} | {r.get('version', '')} | {lic} | {mark}{' (' + r['reason'] + ')' if r.get('reason') else ''} |")
    for m in report["models"]:
        out.append(f"| {m['name']} (model/voice) | - | {m['licence']} | {'checked' if m['verdict'] == 'open' else 'DENIED'} |")
    absent = [r["name"] for r in report["packages"] if r["verdict"] == "absent"]
    if absent:
        out.append(f"\nNot in this image: {', '.join(absent)}")
    return "\n".join(out) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--rootfs", required=True)
    ap.add_argument("--watch", default=WATCH)
    ap.add_argument("--models", action="append", default=[])
    ap.add_argument("--sbom")
    ap.add_argument("--date", default=os.environ.get("ONEMIND_LICENCE_DATE") or
                    datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
    ap.add_argument("--out")
    ap.add_argument("--markdown")
    a = ap.parse_args(argv)
    with open(os.path.join(a.rootfs, "var/lib/dpkg/status"), encoding="utf-8", errors="replace") as handle:
        status = {p["Package"]: p for p in cs.parse_deb822(handle.read())
                  if "Package" in p and p.get("Status", "install ok installed").split()[-1] == "installed"}
    with open(a.watch, encoding="utf-8") as handle:
        watch = [l.split("#")[0].strip() for l in handle if l.split("#")[0].strip()]
    rows = [check_package(a.rootfs, n, status) for n in watch]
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
        return 1
    print(f"licence gate: ok ({report['summary']})", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
