#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Resolve a kit's direct packages against the signed, frozen Debian indexes."""

import argparse
import json
import os
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

import apt_pkg
import yaml

from validate import ROOT, licence_review, load_named_kit

COMPONENTS = ("contrib", "non-free", "non-free-firmware")
BASE_SUITES = ("trixie", "trixie-updates", "trixie-security")
apt_pkg.init_system()


def load_index(index, path, arch, suite, component, names):
    """Record the newest binary per name within an authenticated APT target."""
    with path.open("rb") as source:
        for row in apt_pkg.TagFile(source):
            name = row["Package"]
            if name not in names or row["Architecture"] not in (arch, "all"):
                continue
            key = (arch, suite, component, name)
            version = row["Version"]
            if key in index and apt_pkg.version_compare(version, index[key]["version"]) <= 0:
                continue
            index[key] = {
                "name": name,
                "version": version,
                "suite": suite,
                "section": component,
                "description": row["Description"].splitlines()[0],
                "download_bytes": int(row["Size"]),
                "installed_kib": int(row["Installed-Size"]),
            }


def snapshot_index(root, snapshot, archs, suites, names):
    archive = "https://snapshot.debian.org/archive"
    keyring = "/usr/share/keyrings/debian-archive-keyring.gpg"
    sources = root / "snapshot.list"
    sources.write_text(
        "".join(
            f"deb [arch={','.join(archs)} signed-by={keyring} check-valid-until=no] "
            f"{archive}/debian{'-security' if suite == 'trixie-security' else ''}/{snapshot} "
            f"{suite} main {' '.join(COMPONENTS)}\n"
            for suite in suites
        ),
        encoding="utf-8",
    )
    # Use disposable state and bypass host APT configuration, including any update hooks.
    (root / "lists").mkdir()
    (root / "apt.conf.d").mkdir()
    config = root / "apt.conf"
    config.write_text(f'Dir::Etc::Main "/dev/null";\nDir::Etc::Parts "{root / "apt.conf.d"}";\n', encoding="utf-8")
    env = {**os.environ, "APT_CONFIG": str(config)}
    apt = [
        "apt-get",
        "-o", f"Dir::Etc::SourceList={sources}",
        "-o", "Dir::Etc::SourceParts=-",
        "-o", f"Dir::State::Lists={root / 'lists'}",
        "-o", f"Dir::Cache={root / 'cache'}",
        "-o", "Acquire::Languages=none",
        "-o", "Acquire::GzipIndexes=false",
        "-o", "Acquire::Retries=3",
        "-o", "Acquire::https::Timeout=45",
        "-o", "APT::Update::Error-Mode=any",
    ]
    for arch in archs:
        apt.extend(["-o", f"APT::Architectures::={arch}"])
    subprocess.run([*apt, "update"], check=True, stdout=sys.stderr, env=env)
    targets = subprocess.check_output([*apt, "indextargets", "Created-By: Packages"], text=True, env=env)
    if not targets.strip():
        raise ValueError("APT returned no Debian package indexes")
    index = {}
    for stanza in targets.strip().split("\n\n"):
        target = apt_pkg.TagSection(stanza + "\n")
        arch = target["Architecture"]
        if arch in archs:
            path = Path(target["Filename"])
            if target["Trusted"] != "yes":
                raise ValueError(f"untrusted APT target: {path.name}")
            load_index(index, path, arch, target["Codename"], target["Component"], names)
    return index


def resolve(kit, index, arch, allowed=("main",)):
    packages = []
    for package in kit["packages"]:
        name, component = package["name"], package["section"]
        suite = package.get("suite", "trixie")
        suites = BASE_SUITES if suite == "trixie" else (suite,)
        candidates = [
            index[arch, pocket, component, name]
            for pocket in suites if (arch, pocket, component, name) in index
        ]
        if component not in allowed:
            raise ValueError(f"{name}: {component} requires an explicit board component flag")
        if not candidates:
            raise ValueError(f"{name}: no binary in {suite}/{component} for {arch}")
        chosen = candidates[0]
        for candidate in candidates[1:]:
            if apt_pkg.version_compare(candidate["version"], chosen["version"]) > 0:
                chosen = candidate
        if "min" in package and apt_pkg.version_compare(chosen["version"], package["min"]) < 0:
            raise ValueError(f"{name}: {chosen['version']} is below minimum {package['min']}")
        if package["description_contains"].strip().casefold() not in chosen["description"].casefold():
            raise ValueError(f"{name}: description mismatch (Debian: {chosen['description']})")
        packages.append({**chosen, "needs_internet": package.get("needs_internet", False)})
    return packages


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-component", action="append", choices=COMPONENTS, default=[],
                        help="enable an archive component explicitly allowed by the target board")
    parser.add_argument("manifests", type=Path, nargs="+")
    args = parser.parse_args()
    try:
        kits = [load_named_kit(path) for path in args.manifests]
        archs = sorted({arch for kit in kits for arch in kit["hardware"]["arch"]})
        entries = [package for kit in kits for package in kit["packages"]]
        names = {entry["name"] for entry in entries}
        suites = BASE_SUITES
        if any(entry.get("suite") == "trixie-backports" for entry in entries):
            suites += ("trixie-backports",)
        snapshot = yaml.safe_load((ROOT / "os/versions.lock.yaml").read_text())["base"]["debian"]["snapshot"]
        if not isinstance(snapshot, str) or not re.fullmatch(r"[0-9]{8}T[0-9]{6}Z", snapshot):
            raise ValueError("invalid Debian timestamp in os/versions.lock.yaml")
        index = {}
        if names:
            with TemporaryDirectory(prefix="onemind-kit-index-") as temp:
                temp = Path(temp)
                temp.chmod(0o755)  # APT's unprivileged download user needs access.
                index = snapshot_index(temp, snapshot, archs, suites, names)
        report = defaultdict(dict)
        for kit in kits:
            for arch in kit["hardware"]["arch"]:
                try:
                    packages = resolve(kit, index, arch, ("main", *args.allow_component))
                except ValueError as exc:
                    raise ValueError(f"{kit['id']} ({arch}): {exc}") from exc
                report[kit["id"]][arch] = {
                    "packages": packages,
                    "download_bytes": sum(pkg["download_bytes"] for pkg in packages),
                    "installed_kib": sum(pkg["installed_kib"] for pkg in packages),
                    "licence_review": licence_review(kit["licences"]),
                }
        print(json.dumps({"snapshot": snapshot, "kits": report}, indent=2))
    except (OSError, ValueError, KeyError, SystemError, subprocess.SubprocessError) as exc:
        sys.exit(f"kit resolver: {exc}")


if __name__ == "__main__":
    main()
