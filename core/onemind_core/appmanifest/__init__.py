# SPDX-License-Identifier: Apache-2.0
"""Read the packaged declarations into v1 for inspection, without registering any powers."""

import json
from dataclasses import dataclass
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator
from referencing import Registry, Resource

from .. import builtin_apps, builtins
from ..catalog import Catalog
from ..manifest_convert import CURRENT, convert_manifest
from ..systemlist import SystemList


@dataclass
class Inventory:
    native: dict[str, dict]
    market: dict[str, dict]
    # These descriptors convert, but the signed system list does not admit them.
    unlisted_descriptors: dict[str, dict]


def _launcher(entry: builtin_apps.BuiltinAppEntry) -> dict:
    spec = entry.model_dump(by_alias=True, exclude_none=True)
    metadata = {key: spec.pop(key) for key in ("id", "name", "icon", "color")}
    if "description" in spec:
        metadata["description"] = spec.pop("description")
        spec["launcherDescription"] = metadata["description"]
    spec["profile"] = "builtin"
    spec["events"] = spec.pop("nats_subjects")
    return {"apiVersion": CURRENT, "kind": "App", "metadata": metadata, "spec": spec}


def _market_profile(spec: dict) -> str:
    if spec.get("runtime") == "module":
        return "builtin"
    if "plugin" in spec:
        return "plugin"
    # Legacy Market validation permits runtime:none alongside a workload.
    # Preserve the runtime field and classify by what the app actually declares.
    if "manifests" in spec or "agent" in spec or spec.get("runtime") == "container":
        return "plugin" if "extensions" in spec else "container"
    if spec.get("runtime") == "none" or "extensions" in spec:
        return "declarative"
    # spec.desktop describes a streamed container, not a native desktop package.
    return "container"


def load(*, package_dir: Path, apps_dir: Path, schema_dir: Path, system: SystemList) -> Inventory:
    """Join by id within each source domain. Invalid input aborts this snapshot.

    Only descriptors whose ids are on the supplied signed list contribute to native
    declarations. Consumers must never use a declared profile as proof of identity.
    """
    app_schema = schema_dir / "onemind.app.schema.json"
    schema = json.loads(app_schema.read_text())
    descriptor_schema = json.loads((schema_dir / builtins.SCHEMA_NAME).read_text())
    thin_schema = json.loads(builtin_apps.schema_path(schema_dir).read_text())
    registry = Registry().with_resources(
        (doc["$id"], Resource.from_contents(doc)) for doc in (schema, thin_schema, descriptor_schema)
    )
    builtin_validator = Draft202012Validator(
        {"$ref": schema["$id"] + "#/$defs/builtinApp"}, registry=registry
    )
    legacy_validator = Draft202012Validator(descriptor_schema)

    launchers = builtin_apps.load_registry(schema_dir, package_dir / "builtin_apps")
    native = {app_id: _launcher(entry) for app_id, entry in launchers.items()}
    unlisted = {}
    listed_ids = system.ids()
    for path in sorted(package_dir.glob(f"*/{builtins.DESCRIPTOR}")):
        doc = yaml.safe_load(path.read_text())
        spec = doc.get("spec") if isinstance(doc, dict) else None
        if not isinstance(spec, dict) or "profile" not in spec:
            legacy_validator.validate(doc)
            doc["spec"]["profile"] = "builtin"
        builtin_validator.validate(doc)
        app_id = doc["metadata"]["id"]
        if app_id != path.parent.name:
            raise ValueError(f"descriptor id {app_id!r} does not match {path.parent.name!r}")
        if app_id not in listed_ids:
            unlisted[app_id] = doc
            continue
        if app_id in native:
            launcher = native[app_id]
            # Old launchers name NATS subjects; a full manifest can also declare
            # application events. Preserve both sets in declaration order.
            if "events" in doc["spec"]:
                doc["spec"]["events"] = list(dict.fromkeys(launcher["spec"]["events"] + doc["spec"]["events"]))
            for key in (doc["spec"].keys() & launcher["spec"].keys()) - {"events"}:
                if doc["spec"][key] != launcher["spec"][key]:
                    raise ValueError(f"{app_id}: conflicting spec.{key}")
            doc["metadata"] = launcher["metadata"] | doc["metadata"]
            doc["spec"] = launcher["spec"] | doc["spec"]
        native[app_id] = doc

    for doc in native.values():
        builtin_validator.validate(doc)

    catalog = Catalog(apps_dir, app_schema)
    catalog.system_ids = system.ids
    entries = catalog.load()
    if catalog.errors:
        raise ValueError(f"invalid Market declarations: {catalog.errors}")
    market = {}
    for app_id, entry in entries.items():
        doc, _ = convert_manifest(entry.manifest)
        spec = doc["spec"]
        spec.setdefault("profile", _market_profile(spec))
        errors = catalog.check_manifest(doc)
        if errors:
            raise ValueError(f"{app_id}: {errors}")
        market[app_id] = doc
    return Inventory(native=native, market=market, unlisted_descriptors=unlisted)
