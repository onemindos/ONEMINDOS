# SPDX-License-Identifier: Apache-2.0
"""CI-09 (issue 298): drafts run only the cheap checks; superseded PR runs are cancelled, nothing else is.

Reads every .github/workflows/*.yml and checks the rules that keep CI capacity free, so a new workflow
that forgets them fails here instead of silently queueing jobs nobody needs.
"""
import re
import unittest
from pathlib import Path

import yaml

WF = Path(__file__).resolve().parents[2] / ".github" / "workflows"
# The jobs a draft PR still runs: the required checks and the change-fragment check beside them.
# docs-classify (docs fast lane, scripts/docs_only.py) is a few seconds on GitHub-hosted and those cheap jobs need its answer.
CHEAP = {
    "ci.yml": {"docs-classify", "lint", "unit", "changes", "dco"},
    "hygiene.yml": {"docs-classify", "hygiene"},
    "gate.yml": {"merge-gate"},
}
# Own, hand-written concurrency: the gate keys on the PR number, security-nightly serialises channel writes.
OWN_CONCURRENCY = {"gate.yml", "security-nightly.yml"}


def load():
    for p in sorted(WF.glob("*.yml")):
        d = yaml.safe_load(p.read_text())
        on = d.get(True) or d.get("on")  # PyYAML reads the bare key `on` as True
        yield p.name, d, (on if isinstance(on, dict) else {})


class DraftPolicy(unittest.TestCase):
    def test_pr_workflows_listen_to_draft_and_ready_transitions(self):
        for name, d, on in load():
            if "pull_request" in on:
                types = (on["pull_request"] or {}).get("types", [])
                self.assertIn("converted_to_draft", types, name)
                self.assertIn("ready_for_review", types, name)
                self.assertIn("synchronize", types, name)

    def test_heavy_jobs_skip_on_drafts(self):
        for name, d, on in load():
            if "pull_request" not in on:
                continue
            for job, spec in d["jobs"].items():
                if job in CHEAP.get(name, ()):
                    self.assertNotIn("pull_request.draft", str(spec.get("if", "")), f"{name}:{job} is cheap")
                    self.assertNotIn("matrix", spec.get("strategy", {}), f"{name}:{job} runs on drafts")
                    continue
                cond = str(spec.get("if", ""))
                # A job that only `needs` a guarded job is skipped with it, unless its own condition
                # (always(), !cancelled()) would run it anyway.
                inherits = spec.get("needs") and not any(k in cond for k in ("always()", "cancelled()"))
                never_on_pr = ("github.event.schedule ==" in cond or "event_name != 'pull_request'" in cond
                               # a merge-queue-only job (api-fuzz.yml:changes), exactly this condition
                               or re.fullmatch(r"\$\{\{\s*github\.event_name == 'merge_group'\s*\}\}", cond.strip())
                               # a last conjunct that admits only the nightly and manual runs (api-fuzz.yml:report)
                               or re.search(r"&& \(github\.event_name == 'schedule' \|\| "
                                            r"github\.event_name == 'workflow_dispatch'\) \}\}$", cond.strip()))
                self.assertTrue("pull_request.draft" in cond or inherits or never_on_pr,
                                f"{name}:{job} runs on drafts")

    def test_gate_job_always_reports_on_drafts(self):
        d = yaml.safe_load((WF / "gate.yml").read_text())
        self.assertNotIn("if", d["jobs"]["merge-gate"])  # always reports (a skipped check would pass); on a draft it passes at once
        self.assertIn("merge_group", d.get(True) or d["on"])


class Concurrency(unittest.TestCase):
    def test_every_pr_workflow_cancels_only_superseded_pr_runs(self):
        for name, d, on in load():
            if "pull_request" not in on:
                continue
            c = d.get("concurrency")
            self.assertIsNotNone(c, f"{name} has no concurrency group")
            cancel = str(c["cancel-in-progress"])
            self.assertIn("github.event_name == 'pull_request'", cancel, name)
            if name not in OWN_CONCURRENCY:
                # Non-PR runs (main, merge_group, nightly, manual) get a group of their own: nothing cancels them.
                self.assertIn("github.run_id", c["group"], name)

    def test_gate_concurrency_is_per_pr_or_per_queue_entry(self):
        c = yaml.safe_load((WF / "gate.yml").read_text())["concurrency"]
        self.assertIn("pull_request.number", c["group"])
        self.assertIn("github.sha", c["group"])

    def test_security_prs_cancel_only_their_own_runs_and_keep_channel_writes_serial(self):
        c = yaml.safe_load((WF / "security-nightly.yml").read_text())["concurrency"]
        self.assertEqual(c["group"],
                         "${{ github.event_name == 'pull_request' && format('security-pr-{0}', github.ref)"
                         " || 'security-channel' }}")
        self.assertEqual(c["cancel-in-progress"], "${{ github.event_name == 'pull_request' }}")

    def test_nothing_cancels_unconditionally(self):
        for name, d, on in load():
            c = d.get("concurrency") or {}
            self.assertIsNot(c.get("cancel-in-progress"), True, f"{name} cancels main/merge_group runs too")


# CI-11 (issue 298): the informational workflows (scripts/ci-gate.py INFORMATIONAL) never decide a merge,
# so a PR runs one only when it changes the workflow's own harness. Everything else they watch is covered
# by the schedule, a push to main and a manual run. Value: the paths a PR may match.
INFORMATIONAL_PR_PATHS = {
    "api-fuzz.yml": {"core/tests/api_fuzz_check.py", ".github/workflows/api-fuzz.yml"},
    "go-fuzz.yml": {"internal/**/*fuzz*_test.go", ".github/workflows/go-fuzz.yml"},
    "perf-smoke.yml": {"test/perf/**", ".github/workflows/perf-smoke.yml"},
    "net-2vm.yml": {"test/net/**", ".github/workflows/net-2vm.yml"},
    "restore-drill.yml": {"test/restore-drill/**", ".github/workflows/restore-drill.yml"},
    "security-nightly.yml": {"os/update/**", "scripts/tuf-bootstrap-root.sh", "scripts/rauc-ca.sh",
                             "scripts/ceremony-offline.sh", "scripts/ceremony-guide.py",
                             ".github/workflows/security-nightly.yml"},
    "apps-gate-all.yml": {"sdk/tools/ci/**", ".github/workflows/apps-gate-all.yml"},
    # Founder decision 2026-12-02: the Market app gates report but no longer hold OS merges (an upstream
    # image with an unfixed CVE is a catalogue problem). ci-apps keeps its own path list: the catalogue,
    # the gate's tools and the gateway modules the manifest check loads. It must not grow beyond it.
    "ci-apps.yml": {
        "apps/**",
        "sdk/tools/**",
        "sdk/schema/**",
        "test/gui/**",
        "test/backup-wire/backup-probe/**",
        "core/onemind_core/__init__.py",
        "core/onemind_core/catalog.py",
        "core/onemind_core/manifest_convert.py",
        "core/onemind_core/manifest_rules.py",
        "core/onemind_core/machine_needs.py",
        "core/onemind_core/filesig.py",
        "core/onemind_core/systemlist.py",
        "core/onemind_core/ai_policy.py",
        "core/onemind_core/scan.py",
        "core/onemind_core/appsecrets/__init__.py",
        "core/onemind_core/appsecrets/spec.py",
        "core/onemind_core/hostgrants/__init__.py",
        "core/onemind_core/hostgrants/kinds.py",
        # catalog.py's spec.agent.scopes check (MH-12) reads the scope grammar and the harness names.
        "core/onemind_core/scope_rules.py",
        "core/onemind_core/natsconf.py",
        "core/onemind_core/policy.py",
        "core/onemind_core/sections.py",
        "sdk/policy/app-objects.yaml",
        "sdk/policy/host-ports.yaml",
        "os/rootfs/layers/onemind/usr/lib/onemind/system-apps.json",
        ".github/actions/sdk-gen/**",
        "cmd/onemind/**",
        "internal/plugin/**",
        "go.mod",
        "go.sum",
        "research-output/evidence/license-matrix.csv",
        "renovate.json",
        ".github/workflows/ci-apps.yml",
    },
}


# Founder decision 2026-12-03 (D-044, #1648): net-mesh is a BLOCKING check (not in scripts/ci-gate.py INFORMATIONAL):
# its M-5 and M-9 checks prove no packet reaches Tailscale company servers. It still runs on a PR only when the PR
# touches the mesh, its install path or its image files, so its PR paths stay limited to this list.
REQUIRED_PATH_LIMITED = {
    # Issue #1648 step 6 (D-044): the standing "no packet to Tailscale Inc" check (M-5, M-9) runs on every PR that
    # changes the mesh, its install path or its image files, not only its harness. Same list as its push trigger.
    "net-mesh.yml": {"test/net/**", ".github/workflows/net-mesh.yml", "deploy/install.sh", "deploy/pins.env", "deploy/bundle.sh",
                     "deploy/systemd/onemind-headscale.service", "os/rootfs/layers/onemind/usr/lib/onemind/onemind_firstboot.py",
                     "os/rootfs/layers/onemind/usr/lib/onemind/mesh-*.nft",
                     "os/rootfs/layers/onemind/usr/lib/systemd/system/tailscaled.service",
                     "os/rootfs/layers/onemind/usr/lib/systemd/system/tailscaled.service.d/**",
                     "os/rootfs/layers/onemind/usr/lib/systemd/system/onemind-headscale.service",
                     "scripts/tailscale-inc-addrs.py", "internal/mesh/**", "internal/fabric/**", "core/onemind_core/mesh.py",
                     "core/onemind_core/mesh_devices.py", "core/onemind_core/routers/net.py"},
}


class InformationalWorkflows(unittest.TestCase):
    def test_list_matches_the_gate(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("ci_gate", WF.parents[1] / "scripts" / "ci-gate.py")
        gate = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(gate)
        names = {d["name"] for _, d, _ in load()}
        self.assertEqual({n.removesuffix(".yml") for n in INFORMATIONAL_PR_PATHS}, set(gate.INFORMATIONAL))
        self.assertTrue(set(gate.INFORMATIONAL) <= names)

    def test_pull_requests_run_them_only_for_their_own_files(self):
        by_name = {n: on for n, _, on in load()}
        for name, allowed in INFORMATIONAL_PR_PATHS.items():
            pr = by_name[name].get("pull_request")
            if pr is None:
                continue
            paths = set(pr.get("paths") or [])
            self.assertTrue(paths, f"{name}: pull_request without a paths filter runs on every PR")
            self.assertLessEqual(paths, allowed, f"{name}: PR paths are broader than the harness")

    def test_they_still_run_on_schedule_main_or_by_hand(self):
        for name, on in {n: on for n, _, on in load()}.items():
            if name in INFORMATIONAL_PR_PATHS:
                self.assertTrue({"workflow_dispatch"} <= set(on), f"{name}: no manual run")
                self.assertTrue({"schedule", "push"} & set(on), f"{name}: no schedule or push to main")

    def test_net_mesh_blocks_merges(self):
        """D-044 (founder, 2026-12-03): the gate waits for net-mesh like any required workflow."""
        import importlib.util
        spec = importlib.util.spec_from_file_location("ci_gate", WF.parents[1] / "scripts" / "ci-gate.py")
        gate = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(gate)
        self.assertNotIn("net-mesh", gate.INFORMATIONAL)
        self.assertNotIn("net-mesh.yml", INFORMATIONAL_PR_PATHS)

    def test_required_path_limited_workflows_keep_their_own_files(self):
        by_name = {n: on for n, _, on in load()}
        for name, allowed in REQUIRED_PATH_LIMITED.items():
            on = by_name[name]
            pr = on.get("pull_request")
            self.assertIsNotNone(pr, f"{name}: a blocking check must run on pull requests")
            paths = set(pr.get("paths") or [])
            self.assertTrue(paths, f"{name}: pull_request without a paths filter")
            self.assertLessEqual(paths, allowed, f"{name}: PR paths are broader than its harness")
            self.assertTrue({"workflow_dispatch"} <= set(on), f"{name}: no manual run")
            self.assertTrue({"schedule", "push"} & set(on), f"{name}: no schedule or push to main")

    def test_net_mesh_is_exactly_as_strict_as_net_2vm(self):
        """The mesh suite (test/net/CRITERIA-MESH.md) keeps net-2vm's strictness: every ONEMIND_NET_STRICT it sets is
        the very expression net-2vm uses, which the test below evaluates for every event."""
        def strict_exprs(name):
            d = {n: d for n, d, _ in load()}[name]
            return {step["env"]["ONEMIND_NET_STRICT"] for job in d["jobs"].values() for step in job.get("steps", [])
                    if "ONEMIND_NET_STRICT" in (step.get("env") or {})}
        self.assertEqual(len(strict_exprs("net-2vm.yml")), 1)
        self.assertEqual(strict_exprs("net-mesh.yml"), strict_exprs("net-2vm.yml"))

    def test_net_2vm_is_strict_on_every_automatic_event(self):
        """Nothing is counted as passed that did not run: pushes to main are the only automatic
        coverage of the code net-2vm watches, so they must be strict like a pull request."""
        import re
        by_name = {n: (d, on) for n, d, on in load()}
        d, on = by_name["net-2vm.yml"]
        expr = None
        for job in d["jobs"].values():
            for step in job.get("steps", []):
                if "ONEMIND_NET_STRICT" in (step.get("env") or {}):
                    expr = step["env"]["ONEMIND_NET_STRICT"]
        self.assertIsNotNone(expr, "no ONEMIND_NET_STRICT env found")
        m = re.fullmatch(r"\$\{\{(.*)\}\}", expr.strip())
        self.assertIsNotNone(m, f"not a single expression: {expr}")

        def evaluate(body, event, strict_input):
            tokens = re.findall(r"github\.event_name|github\.event\.inputs\.strict|'[^']*'|==|!=|&&|\|\||\(|\)", body)
            rest = re.sub(r"github\.event_name|github\.event\.inputs\.strict|'[^']*'|==|!=|&&|\|\||\(|\)|\s+", "", body)
            self.assertEqual(rest, "", f"evaluator does not understand: {rest!r} in {body!r}")
            py = []
            for t in tokens:
                py.append({"github.event_name": repr(event), "github.event.inputs.strict": repr(strict_input),
                           "&&": " and ", "||": " or "}.get(t, t))
            return eval("".join(py), {"__builtins__": {}}, {})  # noqa: S307 (tokens validated above)

        events = set(on)
        self.assertIn("workflow_dispatch", events)
        for event in sorted(events - {"workflow_dispatch"}):
            self.assertEqual(evaluate(m.group(1), event, ""), "1", f"{event} must run strict")
        self.assertEqual(evaluate(m.group(1), "workflow_dispatch", ""), "0")
        self.assertEqual(evaluate(m.group(1), "workflow_dispatch", "true"), "1")


if __name__ == "__main__":
    unittest.main()
