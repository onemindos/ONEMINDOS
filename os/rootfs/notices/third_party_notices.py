# SPDX-License-Identifier: Apache-2.0
"""Write the image's third-party notices (final review 2, C-06) from what the image really holds.

Runs inside the image build (os/rootfs/Containerfile), after the package list exists, and writes
/usr/share/doc/onemind/THIRD-PARTY-NOTICES.txt. Inputs, all real data:
- the installed Debian packages (/usr/lib/onemind/packages.txt, from dpkg-query) and each package's
  /usr/share/doc/<package>/copyright (machine-readable "License:" fields when the file uses Debian's format);
- the upstream binaries OneMind fetches by pinned sha256 (os/versions.lock.yaml: k3s and the onemind_layer);
- the Go modules compiled into onemindd and onemind (go.mod);
- the Python packages in the gateway's virtual environment (each *.dist-info/METADATA);
- the JavaScript packages bundled into the dashboard (dashboard/package-lock.json, dev tools left out).
Nothing is guessed: a licence the input does not state is written as "not stated" with where to read it.
Output is sorted and has no time stamp, so two builds of one commit write the same file. Stdlib only.
"""
from __future__ import annotations

import argparse
import email.parser
import glob
import json
import os
import re
import sys

NOTICES_PATH = "/usr/share/doc/onemind/THIRD-PARTY-NOTICES.txt"
SOURCE_OFFER_PATH = "/usr/share/doc/onemind/SOURCE-OFFER.txt"
REPO_URL = "https://github.com/onemindos/ONEMINDOS"
COPYLEFT = re.compile(r"\b(A?GPL|LGPL)", re.I)

# Upstream licences of the binaries fetched by pinned hash (each project's LICENSE file at the pinned tag).
FETCHED = {
    "k3s": ("Apache-2.0", "https://github.com/k3s-io/k3s"),
    "nats_server": ("Apache-2.0", "https://github.com/nats-io/nats-server"),
    "tailscale": ("BSD-3-Clause", "https://github.com/tailscale/tailscale"),
    "restic": ("BSD-2-Clause", "https://github.com/restic/restic"),
    "headscale": ("BSD-3-Clause", "https://github.com/juanfont/headscale"),
}


def read(path: str) -> str | None:
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return None


def debian_licences(doc_root: str, pkg: str) -> str:
    text = read(os.path.join(doc_root, pkg, "copyright"))
    where = f"/usr/share/doc/{pkg}/copyright"
    if text is None:
        return f"not stated (no {where})"
    if not text.startswith("Format:"):
        return f"see {where}"
    seen: list[str] = []
    for m in re.finditer(r"(?m)^License:[ \t]*(\S[^\n]*)$", text):
        name = m.group(1).strip()
        if name not in seen:
            seen.append(name)
    return ", ".join(seen) if seen else f"see {where}"


def debian_packages(packages: str, doc_root: str) -> list[tuple[str, str, str, str]]:
    out = []
    for line in (read(packages) or "").splitlines():
        parts = line.split()
        if len(parts) >= 3:
            name, version, arch = parts[0], parts[1], parts[2]
            out.append((name.split(":")[0], version, arch, debian_licences(doc_root, name.split(":")[0])))
    return sorted(out)


def fetched_binaries(lock: str) -> list[tuple[str, str, str, str]]:
    text = read(lock) or ""
    out = []
    m = re.search(r"(?m)^k3s:\n  version: (\S+)", text)
    if m:
        out.append(("k3s", m.group(1), *FETCHED["k3s"]))
    layer = text[text.find("\nonemind_layer:"):] if "\nonemind_layer:" in text else ""
    for name in ("nats_server", "tailscale", "restic", "headscale"):
        m = re.search(rf"(?m)^  {name}:[^\n]*\n    version: (\S+)", layer)
        if m:
            out.append((name.replace("_", "-"), m.group(1), *FETCHED[name]))
    return sorted(out)


def go_modules(go_mod: str) -> list[tuple[str, str]]:
    out = []
    for m in re.finditer(r"(?m)^\t(\S+) (v\S+)", read(go_mod) or ""):
        out.append((m.group(1), m.group(2)))
    return sorted(set(out))


def python_packages(site: str) -> list[tuple[str, str, str]]:
    out = []
    for meta in glob.glob(os.path.join(site, "*.dist-info", "METADATA")):
        msg = email.parser.Parser().parsestr(read(meta) or "", headersonly=True)
        name, version = msg.get("Name"), msg.get("Version")
        if not name or not version:
            continue
        lic = msg.get("License-Expression") or ""
        if not lic:
            short = (msg.get("License") or "").strip()
            lic = short if short and "\n" not in short and len(short) <= 80 else ""
        if not lic:
            classes = [c.split("::")[-1].strip() for c in msg.get_all("Classifier") or [] if c.startswith("License ::")]
            lic = ", ".join(classes)
        out.append((name, version, lic or "not stated (see the package's METADATA)"))
    return sorted(set(out), key=lambda x: (x[0].lower(), x[1]))


def npm_packages(lock: str) -> list[tuple[str, str, str]]:
    try:
        data = json.loads(read(lock) or "{}")
    except ValueError:
        return []
    out = []
    for path, p in (data.get("packages") or {}).items():
        if not path or p.get("dev") or p.get("link") or "node_modules/" not in path:
            continue
        name = p.get("name") or path.rsplit("node_modules/", 1)[1]
        lic = p.get("license")
        out.append((name, p.get("version", "?"), lic if isinstance(lic, str) and lic else "not stated in package-lock.json"))
    return sorted(set(out))


def render(debs, fetched, gomods, pys, npms) -> str:
    lines = ["OneMind OS: third-party notices",
             "",
             "OneMind OS is Apache-2.0 (" + REPO_URL + "). The image also carries the third-party software below,",
             "each under its own licence. This file is written by os/rootfs/notices/third_party_notices.py during",
             "the image build from what is installed. Full licence texts of Debian packages are in",
             "/usr/share/doc/<package>/copyright. For the GPL and LGPL parts see " + SOURCE_OFFER_PATH + ".",
             ""]

    def section(title: str, rows: list[str]) -> None:
        lines.extend([f"== {title} ({len(rows)})", *rows, ""])

    section("Debian packages", [f"{n} {v} {a}: {lic}" for n, v, a, lic in debs])
    section("Upstream programs fetched by pinned sha256 (os/versions.lock.yaml)",
            [f"{n} {v}: {lic} ({src})" for n, v, lic, src in fetched])
    section("Go modules in onemindd and onemind (go.mod)",
            [f"{m} {v}: see https://pkg.go.dev/{m}@{v}?tab=licenses" for m, v in gomods])
    section("Python packages in the gateway (/usr/lib/onemind/gateway/venv)", [f"{n} {v}: {lic}" for n, v, lic in pys])
    section("JavaScript packages in the dashboard (dashboard/package-lock.json)", [f"{n} {v}: {lic}" for n, v, lic in npms])
    copyleft = sorted({n for n, _, _, lic in debs if COPYLEFT.search(lic)})
    section("Debian packages with GPL-family licences (source offer: " + SOURCE_OFFER_PATH + ")", copyleft)
    return "\n".join(lines).rstrip("\n") + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--packages", required=True, help="dpkg-query list: package version arch ...")
    ap.add_argument("--doc-root", default="/usr/share/doc")
    ap.add_argument("--versions-lock", required=True)
    ap.add_argument("--go-mod", required=True)
    ap.add_argument("--site-packages", required=True)
    ap.add_argument("--npm-lock", required=True)
    ap.add_argument("--out", default=NOTICES_PATH)
    a = ap.parse_args(argv)
    debs = debian_packages(a.packages, a.doc_root)
    if not debs:
        print(f"third_party_notices: no packages read from {a.packages}", file=sys.stderr)
        return 1
    text = render(debs, fetched_binaries(a.versions_lock), go_modules(a.go_mod), python_packages(a.site_packages),
                  npm_packages(a.npm_lock))
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as f:
        f.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
