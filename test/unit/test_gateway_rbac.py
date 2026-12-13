# SPDX-License-Identifier: Apache-2.0
"""The gateway's Kubernetes identity (hardening H-03; final review 2, C-01).

The image used to bind the gateway to the built-in `admin` ClusterRole cluster-wide (admin in
kube-system and onemind-system too) with a token Secret that never expired. These tests pin the
least-privilege set instead, on both installs: the image's k3s manifest must match
deploy/k8s/gateway-rbac.yaml, no binding may grant admin, edit or cluster-admin, the exact verbs and
resources are listed, and every kind an app may ship can be applied and removed. They also check
`onemind-firstboot kubeconfig`: a 24-hour bound token, the old identity removed, and app namespaces
made before the change bound to the per-app role.

Run: uv run --no-project --with pyyaml python -I -m unittest discover -s test/unit -p test_gateway_rbac.py
The live proof (the API server and the admission policy on a real k3s) is CI's golden-path and battery.
"""

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LIB = os.path.join(ROOT, "os", "rootfs", "layers", "onemind", "usr", "lib", "onemind")
IMAGE = os.path.join(LIB, "manifests", "onemind-gateway.yaml")
DEV = os.path.join(ROOT, "deploy", "k8s", "gateway-rbac.yaml")
RULES = os.path.join(ROOT, "sdk", "policy", "app-objects.yaml")
UNITS = os.path.join(ROOT, "os", "rootfs", "layers", "onemind", "usr", "lib", "systemd", "system")
GATEWAY = {"kind": "ServiceAccount", "name": "onemind-gateway", "namespace": "onemind-system"}
sys.path.insert(0, LIB)
import onemind_firstboot as fb  # noqa: E402


def docs(path):
    with open(path, encoding="utf-8") as f:
        return [d for d in yaml.safe_load_all(f) if d]


def slurp(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def find(ds, kind, name, namespace=None):
    hits = [d for d in ds if d["kind"] == kind and d["metadata"]["name"] == name
            and d["metadata"].get("namespace") == namespace]
    assert len(hits) == 1, (kind, name, namespace, len(hits))
    return hits[0]


def grants(role):
    """(apiGroup, resource, resourceName or '') -> verbs."""
    out = {}
    for rule in role["rules"]:
        for g in rule["apiGroups"]:
            for r in rule["resources"]:
                for n in rule.get("resourceNames") or [""]:
                    out.setdefault((g, r, n), set()).update(rule["verbs"])
    return out


RW = {"get", "list", "watch", "create", "update", "patch", "delete"}
RO = {"get", "list", "watch"}

# Everything the gateway may do, written out once. A change here is a security review.
CLUSTER_WIDE = {
    ("", "namespaces", ""): RW,
    ("rbac.authorization.k8s.io", "rolebindings", ""): {"get", "create", "update", "patch"},
    ("rbac.authorization.k8s.io", "clusterroles", "onemind-app-deployer"): {"bind"},
}
APP_DEPLOYER = {
    **{("", r, ""): RW for r in ("services", "configmaps", "secrets", "persistentvolumeclaims", "serviceaccounts")},
    **{("", r, ""): RO for r in ("pods", "pods/log", "events")},
    ("", "pods/exec", ""): {"create"},
    **{("apps", r, ""): RW for r in ("deployments", "statefulsets")},
    **{("apps", r, ""): {"get", "update", "patch"} for r in ("deployments/scale", "statefulsets/scale")},
    **{("apps", r, ""): RO for r in ("replicasets", "controllerrevisions")},
    **{("batch", r, ""): RW for r in ("jobs", "cronjobs")},
    ("policy", "poddisruptionbudgets", ""): RW,
    ("autoscaling", "horizontalpodautoscalers", ""): RW,
    ("networking.k8s.io", "networkpolicies", ""): RW,
    **{("rbac.authorization.k8s.io", r, ""): RW for r in ("roles", "rolebindings")},
}
IMAGE_SCAN = {
    ("batch", "jobs", ""): {"get", "list", "watch", "create", "delete"},
    ("networking.k8s.io", "networkpolicies", ""): {"get", "list", "watch", "create", "update", "patch"},
    ("", "persistentvolumeclaims", ""): {"get", "list", "watch", "create", "update", "patch"},
    ("", "configmaps", ""): {"get", "create", "update", "patch"},  # the VEX mirror (Market 3.0 task 7); no delete, no list
    ("", "pods", ""): RO,
    ("", "pods/log", ""): {"get"},
}
JOIN_TOKENS = {("", "secrets", ""): {"create", "delete"}}


class ImageMatchesTheHardenedInstall(unittest.TestCase):
    def test_image_manifest_is_the_dev_rbac_minus_the_namespace_core_owns(self):
        dev = [d for d in docs(DEV) if not (d["kind"] == "Namespace" and d["metadata"]["name"] == "onemind-system")]
        self.assertEqual(docs(IMAGE), dev)
        core = docs(os.path.join(ROOT, "os", "rootfs", "layers", "base", "usr", "lib", "onemind", "manifests",
                                 "onemind-core.yaml"))
        find(core, "Namespace", "onemind-system")   # one owner for it in k3s's auto-deploy

    def test_k3s_applies_the_image_manifest(self):
        with open(os.path.join(ROOT, "os", "rootfs", "layers", "base", "usr", "lib", "systemd", "system",
                               "k3s.service"), encoding="utf-8") as f:
            self.assertIn("cp /usr/lib/onemind/manifests/*.yaml /data/k3s/server/manifests/", f.read())


class NoBroadGrant(unittest.TestCase):
    def test_nothing_binds_a_built_in_role_or_hands_out_a_forever_token(self):
        for path in (IMAGE, DEV):
            for d in docs(path):
                if d["kind"] in ("ClusterRoleBinding", "RoleBinding"):
                    self.assertNotIn(d["roleRef"]["name"], ("admin", "edit", "cluster-admin", "view"), path)
                    self.assertNotIn("onemind-gateway-admin", d["metadata"]["name"], path)
                if d["kind"] == "Secret":
                    self.assertNotEqual(d.get("type"), "kubernetes.io/service-account-token", path)
                for rule in d.get("rules") or []:
                    for field in ("apiGroups", "resources", "verbs"):
                        self.assertNotIn("*", rule.get(field, []), (path, d["metadata"]["name"]))
                    self.assertNotIn("escalate", rule["verbs"])
                    self.assertNotIn("impersonate", rule["verbs"])
            sa = find(docs(path), "ServiceAccount", "onemind-gateway", "onemind-system")
            self.assertIs(sa["automountServiceAccountToken"], False)

    def test_cluster_wide_bindings_grant_only_namespace_management_and_care_inventory(self):
        ds = docs(IMAGE)
        crbs = [d for d in ds if d["kind"] == "ClusterRoleBinding"]
        expected = {
            "onemind-gateway-namespaces": CLUSTER_WIDE,
            "onemind-gateway-care-inventory": {
                (group, resource, ""): {"list"}
                for group, resources in (
                    ("", ("pods", "persistentvolumeclaims")),
                    ("apps", ("deployments", "statefulsets", "daemonsets", "replicasets")),
                    ("batch", ("jobs", "cronjobs")),
                )
                for resource in resources
            },
        }
        self.assertCountEqual([d["metadata"]["name"] for d in crbs], expected.keys())
        for name, rules in expected.items():
            binding = find(ds, "ClusterRoleBinding", name)
            self.assertEqual(binding["subjects"], [GATEWAY])
            self.assertEqual(binding["roleRef"], {
                "apiGroup": "rbac.authorization.k8s.io", "kind": "ClusterRole", "name": name,
            })
            self.assertEqual(grants(find(ds, "ClusterRole", name)), rules)

    def test_the_namespaced_roles_grant_exactly_this(self):
        ds = docs(IMAGE)
        self.assertEqual(grants(find(ds, "ClusterRole", "onemind-app-deployer")), APP_DEPLOYER)
        self.assertEqual(grants(find(ds, "Role", "onemind-gateway-image-scan", "onemind-scan")), IMAGE_SCAN)
        self.assertEqual(grants(find(ds, "Role", "onemind-gateway-join-tokens", "kube-system")), JOIN_TOKENS)
        for name, ns in (("onemind-gateway-image-scan", "onemind-scan"), ("onemind-gateway-join-tokens", "kube-system")):
            rb = find(ds, "RoleBinding", name, ns)
            self.assertEqual((rb["roleRef"]["kind"], rb["roleRef"]["name"], rb["subjects"]), ("Role", name, [GATEWAY]))
        # Nothing about nodes (nodes/proxy reaches every kubelet), no pods create, nothing in onemind-system.
        for d in ds:
            if d["kind"] in ("ClusterRole", "Role"):
                for (group, resource, _), verbs in grants(d).items():
                    self.assertFalse(resource.startswith("nodes"), d["metadata"]["name"])
                    self.assertFalse((group, resource) == ("", "pods") and verbs - RO, d["metadata"]["name"])
        self.assertFalse([d for d in ds if d["metadata"].get("namespace") == "onemind-system"
                          and d["kind"] in ("Role", "RoleBinding")])

    def test_the_fence_keeps_every_write_inside_app_namespaces(self):
        ds = docs(IMAGE)
        policy = find(ds, "ValidatingAdmissionPolicy", "onemind-gateway-fence")
        self.assertEqual(policy["spec"]["failurePolicy"], "Fail")
        self.assertEqual(policy["spec"]["matchConditions"][0]["expression"],
                         'request.userInfo.username == "system:serviceaccount:onemind-system:onemind-gateway"')
        first, labels, binds = (v["expression"] for v in policy["spec"]["validations"])
        self.assertIn('request.namespace.startsWith("app-")', first)
        self.assertNotIn("onemind-system", first)
        self.assertIn('["restricted", "baseline"]', labels)
        self.assertIn('object.roleRef.name == "onemind-app-deployer"', binds)
        binding = find(ds, "ValidatingAdmissionPolicyBinding", "onemind-gateway-fence")
        self.assertEqual((binding["spec"]["policyName"], binding["spec"]["validationActions"]),
                         ("onemind-gateway-fence", ["Deny"]))


class WhatTheGatewayDoesFits(unittest.TestCase):
    """Install, update, remove, stop and start, backups: what the executor calls is granted in app-<id>."""

    KINDS = {("apps", "Deployment"): "deployments", ("apps", "StatefulSet"): "statefulsets",
             ("batch", "Job"): "jobs", ("batch", "CronJob"): "cronjobs", ("", "Service"): "services",
             ("", "ConfigMap"): "configmaps", ("", "Secret"): "secrets",
             ("", "PersistentVolumeClaim"): "persistentvolumeclaims", ("", "ServiceAccount"): "serviceaccounts",
             ("policy", "PodDisruptionBudget"): "poddisruptionbudgets",
             ("autoscaling", "HorizontalPodAutoscaler"): "horizontalpodautoscalers",
             ("rbac.authorization.k8s.io", "Role"): "roles", ("rbac.authorization.k8s.io", "RoleBinding"): "rolebindings"}

    def test_every_kind_an_app_may_ship_can_be_applied_and_removed(self):
        with open(RULES, encoding="utf-8") as f:
            allow = yaml.safe_load(f)["allow"]
        g = grants(find(docs(IMAGE), "ClusterRole", "onemind-app-deployer"))
        for entry in allow:
            group = entry["apiVersion"].rpartition("/")[0]
            resource = self.KINDS[(group, entry["kind"])]
            self.assertLessEqual({"get", "create", "patch", "delete"}, g[(group, resource, "")], entry)
        # The gateway's own objects: default-deny NetworkPolicies and pods, logs and events to read.
        self.assertLessEqual({"create", "patch", "delete"}, g[("networking.k8s.io", "networkpolicies", "")])
        self.assertLessEqual({"get", "list"}, g[("", "pods/log", "")])

    def test_scale_rollout_undo_and_backup_hooks_are_granted(self):
        g = grants(find(docs(IMAGE), "ClusterRole", "onemind-app-deployer"))
        for sub in ("deployments/scale", "statefulsets/scale"):   # `kubectl scale`: stop, start, cold backups
            self.assertLessEqual({"get", "patch"}, g[("apps", sub, "")])
        for hist in ("replicasets", "controllerrevisions"):     # `kubectl rollout undo` reads them
            self.assertLessEqual({"list"}, g[("apps", hist, "")])
        self.assertEqual(g[("", "pods/exec", "")], {"create"})  # spec.backup hooks
        executors = slurp(os.path.join(ROOT, "core", "onemind_core", "executors.py"))
        self.assertIn('"scale", ref', executors)
        self.assertIn('"rollout", "undo"', executors)

    def test_the_image_gateway_binds_its_role_in_each_app_namespace(self):
        env = fb.gateway_env(fb.Paths("/x"), {"box": "b", "node_id": "n1", "name": "n"}, js_max_bytes=1 << 30)
        self.assertIn(f"ONEMIND_SANDBOX_GATEWAY_SA={fb.GATEWAY_SA}\n", env)
        self.assertEqual(fb.GATEWAY_SA, "/".join((GATEWAY["namespace"], GATEWAY["name"])))


class Run:
    """A fake subprocess.run for `k3s kubectl`, recording argv and stdin."""

    def __init__(self, namespaces, token_after=0):
        self.calls, self.namespaces, self.token_after = [], namespaces, token_after

    def __call__(self, argv, input=None, capture_output=True, text=True, **_):
        self.calls.append((argv, input))
        args = argv[argv.index("--request-timeout=30s") + 1:]
        out, rc = "", 0
        if args[2:4] == ["create", "token"]:
            if self.token_after > 0:
                self.token_after -= 1
                rc = 1
            else:
                out = "eyJ.fresh.token\n"
        elif args[:2] == ["get", "namespaces"]:
            out = json.dumps(self.namespaces)
        return subprocess.CompletedProcess(argv, rc, out, "")

    def args(self):
        return [a[a.index("--request-timeout=30s") + 1:] for a, _ in self.calls]


class Kubeconfig(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = fb.Paths(self.tmp.name)
        os.makedirs(os.path.join(self.tmp.name, "run", "k3s"))
        with open(os.path.join(self.tmp.name, "run", "k3s", "k3s.yaml"), "w") as f:
            f.write("clusters:\n- cluster:\n    certificate-authority-data: Q0FEQVRB\n    server: https://127.0.0.1:6443\n")
        self.ns = {"items": [
            {"metadata": {"name": "app-kolibri", "labels": {"onemind.io/app": "kolibri"}}},
            {"metadata": {"name": "onemind-scan", "labels": {"onemind.io/app": "onemind-image-scan"}}},
            {"metadata": {"name": "app-nolabel", "labels": {}}},
        ]}

    def tearDown(self):
        self.tmp.cleanup()

    def kubeconfig(self, run):
        return fb.kubeconfig(self.p, timeout=60, run=run, sleep=lambda _s: None)

    def test_writes_a_24_hour_bound_token_then_binds_old_apps_then_removes_the_old_identity(self):
        run = Run(self.ns, token_after=2)        # k3s has not applied the ServiceAccount yet: wait
        self.assertEqual(self.kubeconfig(run), 0)
        args = run.args()
        self.assertEqual(args[0], ["-n", "onemind-system", "create", "token", "onemind-gateway", "--duration=24h"])
        dst = os.path.join(self.p.gateway, "kubeconfig")
        text = slurp(dst)
        self.assertIn('token: "eyJ.fresh.token"', text)
        self.assertIn('certificate-authority-data: "Q0FEQVRB"', text)
        self.assertEqual(os.stat(dst).st_mode & 0o777, 0o600)
        apply = [(a, i) for a, i in run.calls if "apply" in a]
        self.assertEqual(len(apply), 1)
        items = json.loads(apply[0][1])["items"]
        self.assertEqual([(d["metadata"]["namespace"], d["roleRef"]["name"], d["subjects"]) for d in items],
                         [("app-kolibri", "onemind-app-deployer", [GATEWAY])])
        legacy = args[-2:]
        self.assertEqual(legacy, [list(a) for a in fb.LEGACY_RBAC])
        self.assertIn("onemind-gateway-admin", legacy[0])
        self.assertIn("onemind-gateway-token", legacy[1])
        for a in args:   # every call uses the root-only admin kubeconfig of this boot, never the gateway's own
            self.assertNotIn("kubeconfig", a)
        self.assertTrue(all(c[0][3].endswith("run/k3s/k3s.yaml") for c in run.calls))

    def test_runs_again_on_every_renewal_and_rewrites_the_token(self):
        self.assertEqual(self.kubeconfig(Run(self.ns)), 0)
        dst = os.path.join(self.p.gateway, "kubeconfig")
        with open(dst, "w") as f:
            f.write(slurp(dst).replace("eyJ.fresh.token", "old"))
        self.assertEqual(self.kubeconfig(Run({"items": []})), 0)
        self.assertIn("eyJ.fresh.token", slurp(dst))

    def test_gives_up_without_writing_when_k3s_never_answers(self):
        self.assertEqual(fb.kubeconfig(self.p, timeout=0, run=Run(self.ns, token_after=99), sleep=lambda _s: None), 1)
        self.assertFalse(os.path.exists(os.path.join(self.p.gateway, "kubeconfig")))

    def test_the_rolebinding_matches_the_one_the_executor_writes(self):
        sys.path.insert(0, os.path.join(ROOT, "core"))
        try:
            from onemind_core.executors import KubernetesExecutor
            from onemind_core.policy import SandboxSettings
        except ImportError:
            self.skipTest("needs onemind_core (core's venv)")
        ex = KubernetesExecutor(sandbox=SandboxSettings(gateway_sa=fb.GATEWAY_SA), rules=object())
        app = type("App", (), {"id": "kolibri"})()
        mine = json.loads(fb.app_rolebindings({"items": [self.ns["items"][0]]}))["items"][0]
        self.assertEqual(mine, json.loads(ex.rolebinding_doc(app)))


class Units(unittest.TestCase):
    def read(self, name):
        with open(os.path.join(UNITS, name), encoding="utf-8") as f:
            return f.read()

    def test_the_kubeconfig_runs_at_every_boot_and_every_6_hours(self):
        svc = self.read("onemind-gateway-kube.service")
        self.assertIn("ExecStart=/usr/lib/onemind/onemind-firstboot kubeconfig", svc)
        self.assertNotIn("ConditionPathExists=!", svc)   # it used to run once and keep the token forever
        timer = self.read("onemind-gateway-kube.timer")
        self.assertRegex(timer, r"(?m)^OnUnitActiveSec=6h$")
        self.assertEqual(fb.TOKEN_TTL, "24h")
        for units in (fb.ROLE_UNITS["hub"], fb.LEGACY_ROLE_UNITS["hub"]):
            self.assertIn("onemind-gateway-kube.timer", units)

    def test_a_box_set_up_before_gets_the_service_account_line_once(self):
        with tempfile.TemporaryDirectory() as d:
            p = fb.Paths(d)
            os.makedirs(p.etc)
            env = os.path.join(p.etc, "gateway.env")
            with open(env, "w") as f:
                f.write("ONEMIND_EXECUTOR=kubernetes\n")
            for _ in range(2):
                fb._append_missing(env, "ONEMIND_SANDBOX_GATEWAY_SA", fb.GATEWAY_SA_ENV)
            text = slurp(env)
            self.assertEqual(len(re.findall(r"(?m)^ONEMIND_SANDBOX_GATEWAY_SA=onemind-system/onemind-gateway$", text)), 1)
        src = slurp(fb.__file__)
        start = src[src.index("def start_units"):src.index("def apply(")]
        self.assertIn('_append_missing(os.path.join(p.etc, "gateway.env"), "ONEMIND_SANDBOX_GATEWAY_SA", GATEWAY_SA_ENV)',
                      start)


if __name__ == "__main__":
    unittest.main()
