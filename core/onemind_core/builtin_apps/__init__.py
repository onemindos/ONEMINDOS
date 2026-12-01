# SPDX-License-Identifier: Apache-2.0
"""The bundled app registry for dashboard, phone, CLI and agent surfaces."""

import json
from pathlib import Path
from typing import Literal

import yaml
from jsonschema import Draft202012Validator
from pydantic import BaseModel

HERE = Path(__file__).resolve().parent
SCHEMA = "onemind.builtin-app.schema.json"
Role = Literal["owner", "adult", "teen", "child", "guest"]
READ_SCOPE = "builtin-records:read"
REQUEST_SCOPE = "actions:request:builtin_record.change"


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


def load_registry(schema_root: Path | None, directory: Path = HERE) -> dict[str, BuiltinAppEntry]:
    from .records import managed_records, record_events

    schema = schema_root / SCHEMA if schema_root and (schema_root / SCHEMA).is_file() else HERE.parents[2] / "sdk" / "schema" / SCHEMA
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
