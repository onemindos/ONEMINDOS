# SPDX-License-Identifier: Apache-2.0
"""Gate review #1458: image.yml and battery.yml jobs may run on the onemind-kvm pool (self-hosted, no sudo there:
deploy/ci/own-r530-output.sh gives root-owned output back through Docker instead). A `sudo` that runs whatever the
runner is fails those jobs. sudo is allowed only where the job is known to be GitHub-hosted: a step with
`if: runner.environment == 'github-hosted'`, or the non-self-hosted branch of `if [ "$RUNNER_ENVIRONMENT" = self-hosted ]`."""

import os
import re
import unittest

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WORKFLOWS = ("image.yml", "battery.yml")
SELF_HOSTED = '"$RUNNER_ENVIRONMENT" = self-hosted'


def jobs(name):
    with open(os.path.join(ROOT, ".github", "workflows", name), encoding="utf-8") as handle:
        return yaml.safe_load(handle)["jobs"]


def unguarded_sudo(script):
    """Lines of a run script whose sudo can run on a self-hosted runner."""
    bad = []
    hosted = []  # one entry per open `if`: None (not a runner check), False (self-hosted branch), True (hosted branch)
    for raw in script.splitlines():
        line = re.split(r"\s+#", raw.strip())[0]
        if not line or line.startswith("#"):
            continue
        if line.startswith("if ") and line.endswith("fi"):  # a one-line if
            head = line.partition("else")[0] if SELF_HOSTED in line else line
            if "sudo" in head and not any(hosted):
                bad.append(raw)
            continue
        if line.startswith("if "):
            hosted.append(False if SELF_HOSTED in line else None)
        elif line.startswith(("elif ", "else")) and hosted and hosted[-1] is False:
            hosted[-1] = True  # past the self-hosted branch
        elif line in ("fi", "fi;") and hosted:
            hosted.pop()
            continue
        if "sudo" in line and not any(hosted):
            bad.append(raw)
    return bad


class SudoOnlyOnHostedRunners(unittest.TestCase):
    def test_no_sudo_runs_on_the_self_hosted_pool(self):
        found, checked = [], set()
        for wf in WORKFLOWS:
            for job_id, job in jobs(wf).items():
                if "self-hosted" not in str(job.get("runs-on", "")):
                    continue
                checked.add(wf)
                for step in job.get("steps", []):
                    if "github-hosted" in str(step.get("if", "")):
                        continue
                    found += [f"{wf} {job_id} / {step.get('name')}: {line.strip()}"
                              for line in unguarded_sudo(step.get("run", ""))]
        self.assertEqual(checked, set(WORKFLOWS))  # both workflows really have jobs on the pool
        self.assertEqual(found, [])

    def test_the_checker_sees_an_unguarded_sudo(self):
        self.assertEqual(unguarded_sudo("make image\nsudo rm -f out/x.tar\n"), ["sudo rm -f out/x.tar"])
        self.assertEqual(unguarded_sudo(f'if [ {SELF_HOSTED} ]; then sudo a; else b; fi'), [f'if [ {SELF_HOSTED} ]; then sudo a; else b; fi'])
        self.assertEqual(unguarded_sudo(f'if [ {SELF_HOSTED} ]; then a; else sudo b; fi'), [])
        self.assertEqual(unguarded_sudo(f'if [ {SELF_HOSTED} ]; then\n  a\nelif [ -e /dev/kvm ]; then\n  sudo b\nfi\nsudo c'),
                         ["sudo c"])

    def test_the_rootfs_tar_is_removed_without_sudo(self):
        # The tar is written by the buildx client as the runner user into out/, which the runner made: unlinking it
        # needs no root on either kind of runner.
        for wf in ("image.yml", "security-nightly.yml"):
            with open(os.path.join(ROOT, ".github", "workflows", wf), encoding="utf-8") as handle:
                text = handle.read()
            self.assertNotRegex(text, r"sudo rm -f out/rootfs-[^\s]*\.tar", wf)


if __name__ == "__main__":
    unittest.main()
