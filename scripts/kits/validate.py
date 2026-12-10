#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Validate a Debian software kit manifest for W0-3 (D-041)."""

import argparse
import importlib.util
import json
import re
import sys
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = ROOT / "sdk/schema/onemind.kit.schema.json"
MAX_BYTES = 64 * 1024
PARKED = {"robot-brain-ros1", "robot-eyes-3d", "factory-floor"}
REMOVED = {"gnome-weather", "xinput-calibrator"}
INTERNET = {
    "metar", "python3-forecast-solar", "geoclue-2.0", "python3-openai", "debgpt", "python3-aiosolaredge",
}
licence_spec = importlib.util.spec_from_file_location("licence_gate", ROOT / "os/update/licence-gate.py")
licence_gate = importlib.util.module_from_spec(licence_spec)
licence_spec.loader.exec_module(licence_gate)


class ManifestLoader(yaml.SafeLoader):
    def compose_node(self, parent, index):
        if self.check_event(yaml.AliasEvent):
            raise yaml.YAMLError("YAML aliases are not allowed")
        return super().compose_node(parent, index)

    def construct_mapping(self, node, deep=False):
        mapping = super().construct_mapping(node, deep=deep)
        if len(mapping) != len(node.value) or any(not isinstance(key, str) for key in mapping):
            raise yaml.YAMLError("mapping keys must be unique strings")
        return mapping


def licence_review(licences):
    return [
        licence for licence in licences
        if licence_gate.verdict_of(licence_gate.expression(licence)) == "review"
        or re.search(r"\bagpl", licence, re.IGNORECASE)
    ]


def validate(kit, image_packages=None):
    validator = Draft202012Validator(json.loads(SCHEMA.read_text(encoding="utf-8")))
    error = next(validator.iter_errors(kit), None)
    if error:
        raise ValueError(f"{error.json_path}: {error.message}")
    kit_id = kit["id"]
    if kit_id == "power-desktop":
        raise ValueError("power-desktop was dropped under D-041")
    if kit_id in PARKED and kit.get("status") != "parked":
        raise ValueError(f"{kit_id} must declare status: parked")
    if kit_id in kit.get("requires", []):
        raise ValueError(f"{kit_id} cannot require itself")
    already_in_image = set(kit.get("already_in_image", []))
    seen = set()
    for package in kit["packages"]:
        name = package["name"]
        if name in already_in_image:
            raise ValueError(f"{name} is already in the image and must be removed from packages")
        if name in seen:
            raise ValueError(f"{name} is listed more than once")
        if name in REMOVED:
            raise ValueError(f"{name} was dropped from the kit catalogue")
        if name in INTERNET and not package.get("needs_internet"):
            raise ValueError(f"{name} must declare needs_internet: true")
        seen.add(name)
    if image_packages is not None:
        if missing := already_in_image - image_packages:
            raise ValueError(f"missing from a target image inventory: {', '.join(sorted(missing))}")
        if included := seen & image_packages:
            raise ValueError(f"move packages present in every target image to already_in_image: {', '.join(sorted(included))}")
    for licence in kit["licences"]:
        if licence_gate.verdict_of(licence_gate.expression(licence)) == "denied":
            raise ValueError(f"denied licence: {licence}")
    return kit


def load(path, image_packages=None):
    with path.open("rb") as manifest:
        data = manifest.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError(f"manifest exceeds {MAX_BYTES} bytes")
    try:
        return validate(yaml.load(data, Loader=ManifestLoader), image_packages)
    except (yaml.YAMLError, RecursionError) as exc:
        raise ValueError(f"invalid YAML: {exc}") from exc


def load_named_kit(path, image_packages=None):
    kit = load(path, image_packages)
    if path.stem != kit["id"]:
        raise ValueError(f"expected filename {kit['id']}.yaml")
    return kit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image-packages", action="append", default=[], type=Path,
                        help="packages.txt from an assembled or released board image (repeat per target board)")
    parser.add_argument("manifests", type=Path, nargs="+")
    args = parser.parse_args()
    inventories = []
    for path in args.image_packages:
        try:
            names = set(licence_gate.cs.parse_packages_txt(path.read_text(encoding="utf-8")))
        except (OSError, ValueError) as exc:
            sys.exit(f"{path}: {exc}")
        if not names:
            sys.exit(f"{path}: empty image package inventory")
        inventories.append(names)
    image_packages = set.intersection(*inventories) if inventories else None
    for path in args.manifests:
        try:
            kit = load_named_kit(path, image_packages)
        except (OSError, ValueError) as exc:
            sys.exit(f"{path}: {exc}")
        review = licence_review(kit["licences"])
        message = f"{path}: valid"
        if review:
            message += f" (licence review: {', '.join(review)})"
        print(message)


if __name__ == "__main__":
    main()
