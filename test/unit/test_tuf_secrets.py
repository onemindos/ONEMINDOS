# SPDX-License-Identifier: Apache-2.0
"""D-010: the online TUF keys are secrets of the GitHub Environment `tuf-signing`, and nothing else reads them.
Exactly two workflows may read them, each only in named jobs that declare that environment: the nightly (builds and
signs) and, since the founder's 2026-12-02 decision, release.yml's `tuf` job (promotes the same bytes to another
channel; docs/learning/founder/18-release-channels.md).
rv8 F3/F4: the RAUC signing secrets are secrets of the Environment `rauc-signing` (main only), read only by the jobs
`rauc-keys`, `build`, `bundle-x86_64-efi` (Lane S: RAUC-signs the x86_64-efi bundle after secureboot-sign signed its UKIs)
and (rv8 F17) `installer-sign`; `decide` refuses a publishing run unless rauc-keys found the RAUC CA as keyring.

Run: python3 -I -m unittest test/unit/test_tuf_secrets.py (stdlib only, runs on every PR).
"""
import os
import re
import subprocess
import tempfile
import textwrap
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WORKFLOWS = os.path.join(ROOT, ".github", "workflows")
NIGHTLY = "security-nightly.yml"
PROMOTE = "release.yml"
ENVIRONMENT = "tuf-signing"
TUF_SECRET = re.compile(r"ONEMIND_TUF_[A-Z_]*KEY")
RAUC_ENVIRONMENT = "rauc-signing"
RAUC_SECRET = re.compile(r"secrets\.ONEMIND_RAUC_[A-Z_]+")


def jobs(text):
    """{job id: its text} for a workflow file (two-space-indented keys under `jobs:`)."""
    body = text.split("\njobs:\n", 1)[1]
    parts = re.split(r"(?m)^  ([a-z][a-z0-9_-]*):\s*$", body)
    return dict(zip(parts[1::2], parts[2::2]))


class TufSecrets(unittest.TestCase):
    def test_no_workflow_but_the_nightly_and_the_promote_step_reads_the_tuf_keys(self):
        for name in sorted(os.listdir(WORKFLOWS)):
            if name in (NIGHTLY, PROMOTE) or not name.endswith((".yml", ".yaml")):
                continue
            with open(os.path.join(WORKFLOWS, name)) as f:
                hits = [i + 1 for i, line in enumerate(f) if TUF_SECRET.search(line)]
            self.assertEqual(hits, [], f"{name} mentions an online TUF key at line(s) {hits}: only {NIGHTLY} and "
                                       f"{PROMOTE} may, inside the {ENVIRONMENT} environment (D-010)")

    def test_the_promote_step_reads_the_tuf_keys_only_in_its_tuf_job_in_the_environment(self):
        with open(os.path.join(WORKFLOWS, PROMOTE)) as f:
            text = f.read()
        found = jobs(text)
        self.assertEqual({j for j, t in found.items() if TUF_SECRET.search(t)}, {"tuf"},
                         "a release.yml job started or stopped reading the TUF keys: review it")
        self.assertRegex(found["tuf"], rf"(?m)^    environment: {ENVIRONMENT}\b")
        self.assertNotIn("pull_request", text)
        # the keys reach the signing command only on a publishing run, never on a dry run
        for k in ("TK", "SK", "XK"):
            self.assertRegex(found["tuf"], rf"(?m)^          {k}: \$\{{\{{ inputs\.dry_run == false && "
                                           rf"vars\.ONEMIND_SECURITY_PUBLISH == 'true' && secrets\.ONEMIND_TUF_")

    def test_every_nightly_job_that_reads_a_tuf_key_is_in_the_environment(self):
        with open(os.path.join(WORKFLOWS, NIGHTLY)) as f:
            found = jobs(f.read())
        readers = {j for j, t in found.items() if re.search(r"secrets\.ONEMIND_TUF_[A-Z_]*KEY", t)}
        self.assertEqual(readers, {"decide", "tuf", "timestamp"}, "a job started or stopped reading the TUF keys: review it")
        for job in sorted(readers):
            self.assertRegex(found[job], rf"(?m)^    environment: {ENVIRONMENT}\b", f"job {job} reads the TUF keys outside {ENVIRONMENT}")

    def test_the_root_key_is_never_a_secret(self):
        for name in sorted(os.listdir(WORKFLOWS)):
            with open(os.path.join(WORKFLOWS, name)) as f:
                self.assertNotRegex(f.read().replace("**Deliberately", ""), r"secrets\.ONEMIND_TUF_ROOT", name)

    def test_the_job_splitter_finds_the_nightly_jobs(self):
        with open(os.path.join(WORKFLOWS, NIGHTLY)) as f:
            self.assertTrue({"first-checks", "rauc-keys", "decide", "build", "tuf", "publish", "timestamp"} <= set(jobs(f.read())))

    def test_the_rauc_secrets_are_read_only_in_the_rauc_environment(self):
        for name in sorted(os.listdir(WORKFLOWS)):
            if name == NIGHTLY or not name.endswith((".yml", ".yaml")):
                continue
            with open(os.path.join(WORKFLOWS, name)) as f:
                self.assertNotRegex(f.read(), RAUC_SECRET, f"{name} reads a RAUC signing secret: only {NIGHTLY} may (rv8 F3)")
        with open(os.path.join(WORKFLOWS, NIGHTLY)) as f:
            found = jobs(f.read())
        readers = {j for j, t in found.items() if RAUC_SECRET.search(t)}
        # installer-sign (rv8 F17) signs the release stick's checksums on publishing runs only. bundle-x86_64-efi (Lane S)
        # RAUC-signs the x86_64-efi bundle whose UKIs secureboot-sign signed: the db key and the signer never share a job.
        self.assertEqual(readers, {"rauc-keys", "build", "bundle-x86_64-efi", "installer-sign"},
                         "a job started or stopped reading the RAUC keys: review it")
        for job in sorted(readers):
            self.assertRegex(found[job], rf"(?m)^    environment: {RAUC_ENVIRONMENT}\b", f"job {job} reads the RAUC keys outside {RAUC_ENVIRONMENT}")
        self.assertIn("rauc-keys", re.search(r"(?m)^    needs: (.*)$", found["decide"]).group(1))


class RaucEnvironmentPolicy(unittest.TestCase):
    """Second review V-1611-4: before any step reads a RAUC secret, rauc-keys checks with the GitHub API that
    rauc-signing may deploy from main only (os/update/check-env-policy.py); otherwise no secret is read and the
    state is unsafe-environment, which decide refuses for a publishing run."""

    def steps(self):
        with open(os.path.join(WORKFLOWS, NIGHTLY)) as f:
            job = jobs(f.read())["rauc-keys"]
        return job, re.split(r"(?m)^      - ", job.split("\n    steps:\n", 1)[1])[1:]

    def test_the_policy_check_comes_before_every_secret(self):
        job, steps = self.steps()
        first_secret = next(i for i, st in enumerate(steps) if RAUC_SECRET.search(st))
        checks = [i for i, st in enumerate(steps) if "os/update/check-env-policy.py rauc-signing --branch main" in st]
        self.assertEqual(len(checks), 1, "rauc-keys must run the branch policy check once")
        self.assertLess(checks[0], first_secret, "the policy check must run before a RAUC secret is read")
        check = steps[checks[0]]
        self.assertRegex(check, r"(?m)^\s+id: policy$")
        self.assertNotRegex(check, r"secrets\.", "the policy check itself reads no secret")
        self.assertIn("GH_TOKEN: ${{ github.token }}", check)
        for st in steps[first_secret:]:
            if RAUC_SECRET.search(st):
                self.assertIn("if: steps.policy.outcome == 'success'", st, "a RAUC secret is read without the policy check")
        self.assertRegex(job, r"(?m)^      actions: read\b")                     # the token may read the environment
        self.assertIn("state: ${{ steps.k.outputs.state || 'unsafe-environment' }}", job)

    def test_build_reads_the_rauc_secrets_only_when_decide_publishes(self):
        with open(os.path.join(WORKFLOWS, NIGHTLY)) as f:
            found = jobs(f.read())
        for job in ("build", "bundle-x86_64-efi"):
            for st in re.split(r"(?m)^      - ", found[job])[1:]:
                if RAUC_SECRET.search(st):
                    self.assertIn("if: env.PUBLISH == 'true'", st, job)

    def test_unsafe_environment_refuses_publishing(self):
        r, out = PublishSwitch().switch("unsafe-environment")
        self.assertEqual(r.returncode, 1)
        self.assertIn("refusing to publish", r.stdout)
        r, out = PublishSwitch().switch("unsafe-environment", sw="")       # a dry nightly keeps going, publishes nothing
        self.assertEqual((r.returncode, out.strip()), (0, "publish=false"))


class PublishSwitch(unittest.TestCase):
    """decide's switch step, run as written in the workflow (bash), for each RAUC keys state (rv8 F4)."""

    def switch(self, rauc, sw="true", dry="false", keys="true", root=True):
        with open(os.path.join(WORKFLOWS, NIGHTLY)) as f:
            decide = jobs(f.read())["decide"]
        step = decide.split("        id: switch\n", 1)[1].split("        run: |\n", 1)[1]
        script = textwrap.dedent("".join(re.match(r"((?:(?: {10}.*)?\n)*)", step).group(1)))
        with tempfile.TemporaryDirectory() as d:
            if root:
                os.makedirs(os.path.join(d, "os/rootfs/layers/base/usr/lib/onemind/tuf/security"))
                with open(os.path.join(d, "os/rootfs/layers/base/usr/lib/onemind/tuf/security/root.json"), "w") as f:
                    f.write("{}")
            env = dict(os.environ, SW=sw, DRY=dry, KEYS=keys, RAUC=rauc, CHANNEL="security",
                       GITHUB_OUTPUT=os.path.join(d, "out"), GITHUB_STEP_SUMMARY=os.path.join(d, "summary"))
            r = subprocess.run(["bash", "-e", "-c", script], cwd=d, env=env, capture_output=True, text=True)
            out = ""
            if os.path.exists(env["GITHUB_OUTPUT"]):
                with open(env["GITHUB_OUTPUT"]) as f:
                    out = f.read()
        return r, out

    def test_the_step_is_found(self):
        r, _ = self.switch("ok")
        self.assertIn("committed_root=true", r.stdout)

    def test_publishes_only_with_the_ca_keyring(self):
        r, out = self.switch("ok")
        self.assertEqual((r.returncode, out.strip()), (0, "publish=true"), r.stdout + r.stderr)

    def test_a_publishing_run_refuses_a_missing_or_bad_keyring(self):
        for state in ("no-keyring", "bad", ""):
            r, out = self.switch(state)
            self.assertEqual(r.returncode, 1, state)
            self.assertIn("refusing to publish", r.stdout)
            self.assertNotIn("publish=true", out)

    def test_without_the_switch_or_on_a_dry_run_nothing_publishes_and_nothing_fails(self):
        for kw in ({"rauc": "absent"}, {"rauc": "no-keyring", "sw": ""}, {"rauc": "bad", "dry": "true"}, {"rauc": "ok", "root": False}):
            r, out = self.switch(**kw)
            self.assertEqual((r.returncode, out.strip()), (0, "publish=false"), kw)


if __name__ == "__main__":
    unittest.main()
