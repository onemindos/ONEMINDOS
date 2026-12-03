# SPDX-License-Identifier: Apache-2.0
"""MH-12: the app schema's spec.agent harness fields (harness, sessions, scopes, permissionMode), checked by the
JSON schema itself and by the gateway's catalogue, on the real Hermes manifest as the base."""
from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "core"))
from onemind_core.catalog import Catalog  # noqa: E402

SCHEMA_PATH = REPO / "sdk" / "schema" / "onemind.app.schema.json"
HERMES = yaml.safe_load((REPO / "apps" / "hermes-agent" / "onemind.app.yaml").read_text())


def with_agent(**fields) -> dict:
    doc = copy.deepcopy(HERMES)
    doc["spec"]["agent"] = {**doc["spec"]["agent"], **fields}
    return doc


class AgentHarnessSchemaTests(unittest.TestCase):
    def setUp(self):
        self.catalog = Catalog(REPO / "apps", SCHEMA_PATH)

    def test_the_shipped_hermes_manifest_still_validates(self):
        self.assertEqual(self.catalog.validate(HERMES), [])

    def test_a_harness_block_validates(self):
        for fields in (
            {"harness": "hermes"},
            {"harness": "claude-code", "sessions": "multi", "scopes": ["apps:read", "actions:request"],
             "permissionMode": "always_ask"},
        ):
            with self.subTest(fields):
                self.assertEqual(self.catalog.validate(with_agent(**fields)), [])

    def test_the_schema_refuses_what_the_gateway_refuses(self):
        bad = {
            "fields without a harness": {"sessions": "multi"},
            "reserved harness": {"harness": "lobby"},
            "dotted harness": {"harness": "a.b"},
            "unknown session mode": {"harness": "x", "sessions": "many"},
            "a manifest cannot loosen the permission mode": {"harness": "x", "permissionMode": "bypass"},
            "duplicate scopes": {"harness": "x", "scopes": ["apps:read", "apps:read"]},
            "unknown field": {"harness": "x", "shell": True},
        }
        for name, fields in bad.items():
            with self.subTest(name):
                self.assertTrue(self.catalog.validate(with_agent(**fields)), "accepted")

    def test_a_scope_an_agent_may_never_hold_is_refused_at_load(self):
        for scope in ("users:admin", "actions:approve", "tokens:self", "nope:read"):
            with self.subTest(scope):
                errs = self.catalog.check_manifest(with_agent(harness="x", scopes=[scope]))
                self.assertTrue(any("spec.agent.scopes" in e for e in errs), errs)


if __name__ == "__main__":
    unittest.main()
