# SPDX-License-Identifier: Apache-2.0
"""W0-4 reads the declarations offline. The signed list still decides descriptor admission."""

import json
from pathlib import Path

import pytest
import yaml
from jsonschema import ValidationError

from onemind_core import builtin_apps, builtins, systemlist
from onemind_core.appmanifest import load
from onemind_core.catalog import Catalog
from onemind_core.manifest_convert import CURRENT

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = ROOT / "core/onemind_core"
SCHEMAS = ROOT / "sdk/schema"
MARKET = ROOT / "apps"
FIXTURE = SCHEMAS / "testdata/app-manifest/native.yaml"
SYSTEM = systemlist.load(systemlist.REPO_FILE)


def snapshot(package=PACKAGE, market=MARKET, system=SYSTEM):
    return load(package_dir=package, apps_dir=market, schema_dir=SCHEMAS, system=system)


def write(path, doc):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(doc))


def encoded(doc):
    return json.dumps(doc, sort_keys=True, separators=(",", ":")).encode()


def test_all_sources_convert_without_changing_legacy_declarations():
    result = snapshot()
    signed, errors = builtins.load(SYSTEM)
    assert not errors
    thin = builtin_apps.load_registry(SCHEMAS)
    assert result.native.keys() == thin.keys() | signed.keys()
    assert set(result.unlisted_descriptors) == {"messages", "reminders"}
    for path in PACKAGE.glob("*/onemind.app.yaml"):
        app = path.parent.name
        legacy = yaml.safe_load(path.read_text())
        if app in signed:
            current = result.native[app]
        else:
            current = result.unlisted_descriptors[app]
            assert "actions" not in result.native.get(app, {}).get("spec", {})
            assert "routes" not in result.native.get(app, {}).get("spec", {})
        spec = current["spec"]
        assert spec["profile"] == "builtin"
        assert encoded({key: spec[key] for key in legacy["spec"]}) == encoded(legacy["spec"])
        assert "operations" not in spec  # no inferred approval types or effects
    for app, launcher in thin.items():
        current = result.native[app]
        assert current["apiVersion"] == CURRENT
        assert current["metadata"]["icon"] == launcher.icon
        spec = current["spec"]
        assert spec["roles"] == launcher.roles
        assert spec["mcp_tools"] == launcher.mcp_tools
        assert spec["events"] == launcher.nats_subjects

    paths = list(MARKET.glob("*/onemind.app.yaml")) + list(MARKET.glob("_system/*/onemind.app.yaml"))
    assert result.market.keys() == {p.parent.name for p in paths}
    for path in paths:
        legacy = yaml.safe_load(path.read_text())
        current = result.market[path.parent.name]
        assert current["apiVersion"] == CURRENT
        assert current["metadata"] == legacy["metadata"]
        assert encoded({k: current["spec"][k] for k in legacy["spec"]}) == encoded(legacy["spec"])


def test_empty_signed_list_admits_no_descriptor():
    result = snapshot(system=systemlist.EMPTY)
    assert set(result.unlisted_descriptors) == {p.parent.name for p in PACKAGE.glob("*/onemind.app.yaml")}
    assert all("routes" not in doc["spec"] for doc in result.native.values())


def test_native_v1_reads_the_planned_files_manifest(tmp_path):
    doc = yaml.safe_load(FIXTURE.read_text())
    write(tmp_path / "files/onemind.app.yaml", doc)
    assert snapshot(tmp_path, tmp_path / "apps").native == {"files": doc}


@pytest.mark.parametrize("field,value", [
    ("id", ""),
    ("capability", ""),
    ("effect", "automatic"),
    ("mcp", "read"),  # sensitive operation requires a person
])
def test_invalid_operation_is_refused(tmp_path, field, value):
    doc = yaml.safe_load(FIXTURE.read_text())
    doc["spec"]["operations"][1][field] = value
    write(tmp_path / "files/onemind.app.yaml", doc)
    with pytest.raises(ValidationError):
        snapshot(tmp_path, tmp_path / "apps")


@pytest.mark.parametrize("update", [
    {"screens": [{"id": "screen", "kind": "script", "places": ["launcher"]}]},
    {"engines": [{"id": "tool", "pinned": "1.0", "adapter": "host:tool"}]},
    {"events": [""]},
    {"requires": {"kits": ["../outside"]}},
    {"export": {"formats": []}},
    {"tests": ["../outside"]},
])
def test_invalid_native_declarations_are_refused(tmp_path, update):
    doc = yaml.safe_load(FIXTURE.read_text())
    doc["spec"].update(update)
    write(tmp_path / "files/onemind.app.yaml", doc)
    with pytest.raises(ValidationError):
        snapshot(tmp_path, tmp_path / "apps")


def test_market_aliases_preserve_the_principal_and_extensions(tmp_path):
    doc = yaml.safe_load((MARKET / "ntfy/onemind.app.yaml").read_text())
    spec = doc["spec"]
    spec["extensions"] = {"settings": {"schema": "settings.schema.json"}}
    spec["compat"] = {"onemind": ">=1.0"}
    spec["plugin"] = {"principal": True, "secret": "plugin-principal"}
    path = tmp_path / "apps/ntfy/onemind.app.yaml"
    write(path, doc)
    result = snapshot(tmp_path, path.parents[1]).market["ntfy"]
    assert result["apiVersion"] == CURRENT
    assert result["spec"] == spec | {"profile": "plugin"}
    del spec["manifests"], spec["plugin"]
    write(path, doc)
    assert snapshot(tmp_path, path.parents[1]).market["ntfy"]["spec"] == spec | {"profile": "declarative"}


def test_market_manifest_cannot_claim_builtin_profile(tmp_path):
    doc = yaml.safe_load((MARKET / "ntfy/onemind.app.yaml").read_text())
    doc["spec"]["profile"] = "builtin"
    write(tmp_path / "apps/ntfy/onemind.app.yaml", doc)
    with pytest.raises(ValueError, match="invalid Market declarations"):
        snapshot(tmp_path, tmp_path / "apps")


@pytest.mark.parametrize("extensions,profile", [(False, "container"), (True, "plugin")])
def test_legacy_none_runtime_with_workload_keeps_workload(tmp_path, extensions, profile):
    doc = yaml.safe_load((MARKET / "ntfy/onemind.app.yaml").read_text())
    spec = doc["spec"]
    spec["runtime"] = "none"
    if extensions:
        spec["extensions"] = {"settings": {"schema": "settings.schema.json"}}
        spec["compat"] = {"onemind": ">=1.0"}
    path = tmp_path / "apps/ntfy/onemind.app.yaml"
    write(path, doc)
    assert not Catalog(path.parents[1], SCHEMAS / "onemind.app.schema.json").check_manifest(doc)
    result = snapshot(tmp_path, path.parents[1]).market["ntfy"]
    assert result["spec"] == spec | {"profile": profile}


def test_migrating_a_signed_app_preserves_launcher_events(tmp_path):
    doc = yaml.safe_load(FIXTURE.read_text())
    thin = yaml.safe_load((PACKAGE / "builtin_apps/files/manifest.yaml").read_text())
    thin["nats_subjects"] = ["onemind.event.files.changed"]
    doc["spec"]["roles"] = thin["roles"]
    write(tmp_path / "builtin_apps/files/manifest.yaml", thin)
    write(tmp_path / "files/onemind.app.yaml", doc)
    result = snapshot(tmp_path, tmp_path / "apps")
    spec = result.native["files"]["spec"]
    assert spec["events"] == thin["nats_subjects"] + doc["spec"]["events"]
    assert spec["operations"] == doc["spec"]["operations"]
    assert spec["roles"] == thin["roles"]


def test_market_v1_fields_do_not_replace_existing_market_checks(tmp_path):
    doc = yaml.safe_load((MARKET / "ntfy/onemind.app.yaml").read_text())
    native = yaml.safe_load(FIXTURE.read_text())
    doc.update(apiVersion=CURRENT, extends=native["extends"])
    for field in ("operations", "events", "screens"):
        doc["spec"][field] = native["spec"][field]
    shared_fixture = SCHEMAS.parent / "testdata/manifest-v1/base.yaml"
    doc["spec"]["engines"] = yaml.safe_load(shared_fixture.read_text())["spec"]["engines"]
    doc["spec"]["profile"] = "container"
    path = tmp_path / "apps/ntfy/onemind.app.yaml"
    write(path, doc)
    assert snapshot(tmp_path, path.parents[1]).market["ntfy"] == doc
    del doc["metadata"]["license"]
    write(path, doc)
    with pytest.raises(ValueError, match="license"):
        snapshot(tmp_path, path.parents[1])


def test_profile_cannot_hide_plugin_principal(tmp_path):
    doc = yaml.safe_load((MARKET / "ntfy/onemind.app.yaml").read_text())
    doc["spec"].update(profile="container", plugin={"principal": True, "secret": "plugin-principal"})
    path = tmp_path / "apps/ntfy/onemind.app.yaml"
    write(path, doc)
    with pytest.raises(ValueError, match="invalid Market declarations"):
        snapshot(tmp_path, path.parents[1])
