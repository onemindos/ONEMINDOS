# SPDX-License-Identifier: Apache-2.0
"""Market 3.0 task 6: the provenance validator rules (sdk/tools/applib/provenance.py, validate-apps check 13) and
the signer app-gate checks. The karakeep case uses the real entry: its committed scan.json records that
Meilisearch publishes a signature, and its manifest pins the signer read from that signature's certificate."""
from __future__ import annotations

import json
import re
import sys
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))

import yaml  # noqa: E402
from jsonschema import Draft202012Validator  # noqa: E402

from applib import common, provenance  # noqa: E402

APPS = TOOLS.parents[1] / "apps"
SCHEMA = json.loads((TOOLS.parent / "schema" / "onemind.app.schema.json").read_text())
D = "@sha256:" + "ab" * 32
PIN = {"image": "docker.io/getmeili/meilisearch", "kind": "cosign", "issuer": provenance.GITHUB_ISSUER,
       "identity": "https://github.com/meilisearch/meilisearch/.github/workflows/publish-docker-images.yml@refs/tags/"}


def real(app: str) -> tuple[dict, list[str], dict]:
    """(spec, images, committed scan record) of a real catalogue app, read as data."""
    doc = yaml.safe_load((APPS / app / "onemind.app.yaml").read_text())
    objs = [o for p in sorted((APPS / app / "manifests").rglob("*.y*ml"))
            for o in yaml.safe_load_all(p.read_text()) if isinstance(o, dict)]
    return doc["spec"], common.images(objs), json.loads((APPS / app / "scan.json").read_text())


class RuleTests(unittest.TestCase):
    def test_bitnami_is_refused_under_every_name(self):
        for ref in ("docker.io/bitnami/redis:8.0", "bitnamilegacy/postgresql:17", "registry-1.docker.io/bitnamisecure/nginx:1",
                    "index.docker.io/bitnami/kafka:4"):
            self.assertIn("Bitnami", " ".join(provenance.problems({}, [ref + D], None)), ref)
        self.assertEqual(provenance.problems({}, ["docker.io/library/redis:8.0" + D, "ghcr.io/bitnamiish/x:1" + D], None), [])

    def test_a_pinned_signer_names_an_image_the_app_runs_once(self):
        refs = ["docker.io/getmeili/meilisearch:v1.41.0" + D]
        self.assertEqual(provenance.problems({"provenance": [PIN]}, refs, None), [])
        other = {**PIN, "image": "docker.io/getmeili/other"}
        self.assertIn("which the app does not run", provenance.problems({"provenance": [PIN, other]}, refs, None)[0])
        self.assertIn("more than once", provenance.problems({"provenance": [PIN, PIN]}, refs, None)[0])

    def test_real_signed_image_needs_its_signer_pinned(self):
        spec, refs, scan = real("karakeep")
        signed = [i["ref"] for i in scan["images"] if i["cosign"] in provenance.SIGNED]
        self.assertEqual([common.split_image(r)[0] for r in signed], ["docker.io/getmeili/meilisearch"])
        self.assertEqual(provenance.problems(spec, refs, scan), [])
        self.assertEqual(Draft202012Validator(SCHEMA).is_valid(yaml.safe_load((APPS / "karakeep/onemind.app.yaml").read_text())), True)
        unpinned = {k: v for k, v in spec.items() if k != "provenance"}
        self.assertEqual(provenance.problems(unpinned, refs, scan),
                         ["image docker.io/getmeili/meilisearch publishes a signature: pin who signs it in spec.provenance "
                          "(identity and issuer)"])

    def test_schema_takes_only_https_signers_and_bare_repositories(self):
        items = Draft202012Validator(SCHEMA["properties"]["spec"]["properties"]["provenance"])
        self.assertTrue(items.is_valid([PIN]))
        for bad in ({"identity": "http://github.com/x"}, {"issuer": "https://*"}, {"image": "docker.io/x:1"},
                    {"image": "docker.io/x" + D}, {"kind": "gpg"}):
            self.assertFalse(items.is_valid([{**PIN, **bad}]), bad)


class GateSignerTests(unittest.TestCase):
    def test_pinned_signer_is_checked_as_a_prefix_of_the_identity(self):
        args = provenance.verify_args(PIN, "karakeep-app")
        self.assertEqual(args[0], "verify")
        self.assertEqual(args[args.index("--certificate-oidc-issuer") + 1], provenance.GITHUB_ISSUER)
        rx = re.compile(args[args.index("--certificate-identity-regexp") + 1])
        # The SAN of the real signing certificate of the pinned digest (read 2026-12-02).
        self.assertTrue(rx.match(PIN["identity"] + "v1.41.0"))
        for other in ("https://github.com/meilisearch/meilisearch/.github/workflows/other.yml@refs/tags/v1",
                      "https://github.com/evil/meilisearch/.github/workflows/publish-docker-images.yml@refs/tags/v1",
                      "https://github.com/meilisearch/meilisearchXgithub/workflows/publish-docker-images.yml@refs/tags/v1"):
            self.assertIsNone(rx.match(other), other)
        att = provenance.verify_args({**PIN, "kind": "attestation"}, None)
        self.assertEqual(att[:3], ["verify-attestation", "--type", "slsaprovenance1"])

    def test_without_a_pin_the_gate_keeps_its_owner_check(self):
        args = provenance.verify_args(None, "karakeep-app")
        self.assertEqual(args[:3], ["verify", "--certificate-identity-regexp", r"^https://github\.com/karakeep\-app/"])


if __name__ == "__main__":
    unittest.main()
