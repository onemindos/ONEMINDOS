# SPDX-License-Identifier: Apache-2.0
"""The TAK raster tile kit must stay LAN-only: no route to the internet in either direction (founder call 5, I5)."""
import ipaddress
import os
import re
import unittest

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
KIT = os.path.join(ROOT, "tools", "maps", "tak-raster-kit")


def docs():
    out = {}
    for name in os.listdir(KIT):
        if name.endswith(".yaml") and name != "kustomization.yaml":
            with open(os.path.join(KIT, name)) as f:
                doc = yaml.safe_load(f)
            out[doc["kind"]] = doc
    return out


class KitFirewall(unittest.TestCase):
    def setUp(self):
        self.d = docs()

    def test_kit_has_the_expected_objects_and_no_public_entry(self):
        self.assertEqual(set(self.d), {"PersistentVolumeClaim", "Deployment", "Service", "NetworkPolicy"})
        self.assertNotIn("Ingress", self.d)
        service = self.d["Service"]["spec"]
        self.assertEqual(service["type"], "NodePort")
        self.assertNotEqual(service["type"], "LoadBalancer")
        self.assertEqual(service["externalTrafficPolicy"], "Local")

    def test_pod_has_no_host_access_and_a_pinned_image(self):
        pod = self.d["Deployment"]["spec"]["template"]["spec"]
        self.assertFalse(pod.get("hostNetwork", False))
        self.assertFalse(pod.get("hostPID", False))
        self.assertFalse(pod["automountServiceAccountToken"])
        self.assertTrue(pod["securityContext"]["runAsNonRoot"])
        for container in pod["containers"]:
            self.assertRegex(container["image"], r"@sha256:[0-9a-f]{64}$")
            self.assertTrue(all("hostPort" not in p for p in container.get("ports", [])))
            self.assertTrue(container["securityContext"]["readOnlyRootFilesystem"])
            self.assertEqual(container["securityContext"]["capabilities"]["drop"], ["ALL"])
        self.assertTrue(all("hostPath" not in v for v in pod["volumes"]))

    def test_network_policy_allows_only_private_sources_and_no_egress(self):
        policy = self.d["NetworkPolicy"]["spec"]
        self.assertEqual(sorted(policy["policyTypes"]), ["Egress", "Ingress"])
        self.assertEqual(policy["egress"], [])
        sources = [peer["ipBlock"]["cidr"] for rule in policy["ingress"] for peer in rule["from"]]
        self.assertTrue(sources)
        for cidr in sources:
            net = ipaddress.ip_network(cidr)
            self.assertTrue(net.is_private, f"{cidr} is not a private range")
            self.assertNotIn(net.prefixlen, (0,), "an all-addresses rule would open the kit to the internet")
        self.assertFalse(any("ipBlock" in peer and "except" in peer["ipBlock"] for rule in policy["ingress"] for peer in rule["from"]))

    def test_policy_selects_the_kit_pod(self):
        labels = self.d["Deployment"]["spec"]["template"]["metadata"]["labels"]
        selector = self.d["NetworkPolicy"]["spec"]["podSelector"]["matchLabels"]
        self.assertTrue(selector.items() <= labels.items())
        self.assertTrue(self.d["Service"]["spec"]["selector"].items() <= labels.items())

    def test_image_is_the_digest_from_the_dive(self):
        image = self.d["Deployment"]["spec"]["template"]["spec"]["containers"][0]["image"]
        self.assertTrue(re.search(r"tileserver-gl:v5\.7\.0@sha256:24d0364e1d40da0ae3fb3269f617c26e36a883ad4b7454e5c4064a8795bfc807$", image))


if __name__ == "__main__":
    unittest.main()
