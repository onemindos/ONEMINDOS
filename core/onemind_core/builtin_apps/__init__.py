# SPDX-License-Identifier: Apache-2.0
"""The bundled app registry for dashboard, phone, CLI and agent surfaces."""

import json
from pathlib import Path
from typing import Literal

import yaml
from jsonschema import Draft202012Validator
from pydantic import BaseModel, ConfigDict, Field

HERE = Path(__file__).resolve().parent
SCHEMA = "onemind.builtin-app.schema.json"
REPO_SCHEMA = HERE.parents[2] / "sdk" / "schema" / SCHEMA
PACKAGED_SCHEMA = HERE / SCHEMA
Role = Literal["owner", "adult", "teen", "child", "guest"]
MomentClass = Literal["info", "timely", "attention"]
READ_SCOPE = "builtin-records:read"
REQUEST_SCOPE = "actions:request:builtin_record.change"


class MomentKind(BaseModel):
    """A moment an app may offer to OneMind (ONEMIND-EXPERIENCE §2.8): its kind, class and plain name."""
    model_config = ConfigDict(populate_by_name=True)
    kind: str
    class_: MomentClass = Field(alias="class")
    title: str


class BuiltinAppEntry(BaseModel):
    id: str
    name: str
    icon: str
    color: str
    route: str
    panels: list[str]
    cli_group: str
    state: Literal["records", "existing", "unavailable"]
    kinds: list[str]
    roles: list[Role]
    description: str | None = None
    mcp_tools: list[str]
    nats_subjects: list[str]
    moments: list[MomentKind] = []


def schema_path(schema_root: Path | None) -> Path:
    """The built-in app schema: next to the app manifest schema on the box, else the repo's
    sdk/schema (the source of truth), else the copy shipped inside this package.

    An installed gateway (a wheel in a venv) has no sdk/ folder beside it, so the packaged copy is
    what makes it start; tests keep that copy byte-identical to sdk/schema."""
    for path in ([schema_root / SCHEMA] if schema_root else []) + [REPO_SCHEMA]:
        if path.is_file():
            return path
    return PACKAGED_SCHEMA


def load_registry(schema_root: Path | None, directory: Path = HERE) -> dict[str, BuiltinAppEntry]:
    from .records import managed_records, record_events

    schema = schema_path(schema_root)
    validator = Draft202012Validator(json.loads(schema.read_text(encoding="utf-8")))
    apps = {}
    for path in sorted(directory.glob("*/manifest.yaml")):
        doc = yaml.safe_load(path.read_text(encoding="utf-8"))
        validator.validate(doc)
        app_id = path.parent.name
        if doc["id"] != app_id:
            raise ValueError(f"built-in id {doc['id']!r} does not match its directory")
        entry = BuiltinAppEntry(**({"mcp_tools": [], "nats_subjects": []} | doc))
        if entry.state == "records":
            verbs = ("list", "get") if managed_records(entry) else ("list", "get", "request")
            entry.mcp_tools = [f"{verb}_{app_id}_records" for verb in verbs]
            entry.nats_subjects = [f"onemind.event.{app_id}.{verb}" for verb in record_events(entry)]
        apps[app_id] = entry
    return apps
