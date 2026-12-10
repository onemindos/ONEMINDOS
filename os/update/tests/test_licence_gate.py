# SPDX-License-Identifier: Apache-2.0
"""I29 and M1.7: package licences, archive areas, model and voice licences, and the SBOM."""
import contextlib, io, json, os, sys, tempfile, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _load import load  # noqa: E402

lg = load("licence-gate")
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

DEP5 = "Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/\nUpstream-Name: x\n\n"


def status_para(name, section="utils", version="1.0-1"):
    return f"Package: {name}\nStatus: install ok installed\nSection: {section}\nVersion: {version}\nArchitecture: amd64\n\n"


class Rootfs:
    """A tiny extracted image: dpkg status plus /usr/share/doc/<pkg>/copyright files."""

    def __init__(self, d):
        self.d = d
        self.status = []

    def add(self, name, copyright=None, section="utils"):
        self.status.append(status_para(name, section))
        if copyright is not None:
            doc = os.path.join(self.d, "usr/share/doc", name)
            os.makedirs(doc, exist_ok=True)
            with open(os.path.join(doc, "copyright"), "w") as f:
                f.write(copyright)
        return self

    def write(self, watch):
        os.makedirs(os.path.join(self.d, "var/lib/dpkg"), exist_ok=True)
        with open(os.path.join(self.d, "var/lib/dpkg/status"), "w") as f:
            f.write("".join(self.status))
        path = os.path.join(self.d, "watch.txt")
        with open(path, "w") as f:
            f.write("# test\n" + "\n".join(watch) + "\n")
        return path


def files(*licences):
    return DEP5 + "".join(f"Files: f{i}\nCopyright: someone\nLicense: {lic}\n\n" for i, lic in enumerate(licences))


def run(argv):
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        code = lg.main(argv)
    return code, err.getvalue()


class Classify(unittest.TestCase):
    def test_debian_short_names(self):
        for name in ("GPL-2+", "GPL-3.0+", "LGPL-2.1+", "BSD-3-clause", "BSD-2-clause", "Expat", "Apache-2.0",
                     "MPL-2.0", "ISC", "public-domain", "Artistic", "CC0-1.0", "CC-BY-SA-4.0", "Zlib", "BSL-1.0"):
            self.assertEqual(lg.classify(name), "open", name)
        for name in ("CC-BY-NC-SA-4.0", "CC-BY-NC-4.0", "CC-BY-ND-4.0", "non-free", "NPSL", "BUSL-1.1",
                     "Elastic-2.0", "SSPL-1.0", "llama-3.1-community", "proprietary"):
            self.assertEqual(lg.classify(name), "denied", name)
        self.assertEqual(lg.classify("LicenseRef-mystery"), "review")

    def test_expressions(self):
        self.assertEqual(lg.verdict_of(lg.expression("GPL-2+ with OpenSSL exception")), "open")
        self.assertEqual(lg.verdict_of(lg.expression("GPL-1+ or Artistic")), "open")
        self.assertEqual(lg.verdict_of(lg.expression("non-free or CC-BY-NC-4.0")), "denied")
        self.assertEqual(lg.verdict_of(lg.expression("non-free or GPL-2")), "open")  # an open choice exists
        self.assertEqual(lg.verdict_of(lg.expression("BSD-3-clause and CC-BY-NC-4.0")), "denied")
        self.assertEqual(lg.verdict_of(lg.expression("Expat and LicenseRef-x")), "review")


class Gate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.d = self.tmp.name
        self.out = os.path.join(self.d, "report.json")

    def report(self):
        with open(self.out) as f:
            return json.load(f)

    def test_fails_on_a_fixture_package_with_a_non_free_licence(self):
        r = Rootfs(self.d).add("good", files("GPL-2+", "BSD-3-clause")).add("nc-data", files("CC-BY-NC-SA-4.0"))
        code, err = run(["--rootfs", self.d, "--watch", r.write(["good", "nc-data"]), "--out", self.out])
        self.assertEqual(code, 1)
        self.assertIn("DENIED nc-data", err)
        rep = self.report()
        self.assertFalse(rep["ok"])
        self.assertEqual({p["name"]: p["verdict"] for p in rep["packages"]}, {"good": "open", "nc-data": "denied"})
        self.assertEqual(rep["packages"][0]["licences"], ["BSD-3-clause", "GPL-2+"])

    def test_a_non_free_archive_section_is_denied_whatever_the_copyright_says(self):
        r = Rootfs(self.d).add("blob", files("Expat"), section="non-free/net").add("other", files("MIT"), section="contrib/x")
        code, _ = run(["--rootfs", self.d, "--watch", r.write(["blob", "other"]), "--out", self.out])
        self.assertEqual(code, 1)
        self.assertEqual(self.report()["denied"], ["blob", "other"])

    def test_unwatched_installed_dependencies_are_subject_to_policy(self):
        r = Rootfs(self.d).add("unwatched-contrib", files("MIT"), section="contrib/utils")
        cases = ("CC-BY-NC-4.0", "SSPL-1.0", "BUSL-1.1", "LicenseRef-research-only", "Research Use Only")
        for i, licence in enumerate(cases):
            r.add(f"unwatched-{i}", files(f"GPL-2.0-or-later AND {licence}"))
        r.add("dual-licensed", files("CC-BY-NC-4.0 OR GPL-2.0-or-later"))
        r.status.append(status_para("removed", "non-free/utils").replace("install ok installed", "deinstall ok config-files"))
        code, err = run(["--rootfs", self.d, "--watch", r.write([]), "--board", "x86_64-efi", "--out", self.out])
        self.assertEqual(code, 1, err)
        self.assertEqual(self.report()["denied"], [f"unwatched-{i}" for i in range(len(cases))] + ["unwatched-contrib"])
        self.assertEqual(self.report()["summary"]["open"], 1)

    def test_the_nvidia_board_declares_restricted_areas_but_still_denies_research_only(self):
        r = (Rootfs(self.d).add("gpu-helper", files("MIT"), section="contrib/utils")
             .add("driver", files("proprietary"), section="non-free/video")
             .add("firmware", files("non-free"), section="non-free-firmware/kernel")
             .add("research", files("LicenseRef-research-only"), section="non-free/science"))
        code, err = run(["--rootfs", self.d, "--watch", r.write([]), "--board", "x86_64-efi-nvidia", "--out", self.out])
        self.assertEqual(code, 1, err)
        self.assertEqual(self.report()["denied"], ["research"])
        self.assertEqual(self.report()["summary"]["review"], 3)

    def test_dep5_and_has_precedence_over_or_except_after_a_comma(self):
        r = (Rootfs(self.d).add("choice", files("MIT or GPL-2+ and SSPL-1.0"))
             .add("required", files("MIT or GPL-2+, and SSPL-1.0")))
        code, err = run(["--rootfs", self.d, "--watch", r.write([]), "--out", self.out])
        self.assertEqual(code, 1, err)
        self.assertEqual(self.report()["denied"], ["required"])
        self.assertEqual(self.report()["summary"]["open"], 1)

    def test_unknown_exception_needs_review_and_does_not_override_a_denial(self):
        r = (Rootfs(self.d).add("unknown-exception", files("GPL-2+ with Board exception"))
             .add("standard-exception", files("GPL-2+ with OpenSSL exception"))
             .add("denied-exception", files("BUSL-1.1 with Board exception")))
        md = os.path.join(self.d, "licences.md")
        code, err = run(["--rootfs", self.d, "--watch", r.write([]), "--out", self.out, "--markdown", md])
        self.assertEqual(code, 1, err)
        rows = {row["name"]: row for row in self.report()["packages"]}
        self.assertEqual(rows["standard-exception"]["verdict"], "open")
        self.assertEqual(rows["unknown-exception"]["verdict"], "review")
        self.assertIn("unrecognised licence exception: GPL-2+ with Board exception", rows["unknown-exception"]["reason"])
        with open(md) as f:
            self.assertIn("UNVERIFIED (unrecognised licence exception: GPL-2+ with Board exception)", f.read())
        self.assertEqual(self.report()["denied"], ["denied-exception"])

    def test_incomplete_files_stanzas_stay_unverified_and_do_not_hide_denials(self):
        missing = "Files: missing\nCopyright: someone\n\nFiles: blank\nCopyright: someone\nLicense:\n\n"
        r = (Rootfs(self.d).add("partial", files("MIT") + missing)
             .add("partial-and-denied", files("MIT", "SSPL-1.0") + missing))
        code, err = run(["--rootfs", self.d, "--watch", r.write([]), "--out", self.out])
        self.assertEqual(code, 1, err)
        rows = {row["name"]: row for row in self.report()["packages"]}
        self.assertEqual(rows["partial"]["verdict"], "review")
        self.assertIn("2 DEP-5 Files stanzas lack a License short name", rows["partial"]["reason"])
        self.assertEqual(self.report()["denied"], ["partial-and-denied"])
        self.assertIn("SSPL-1.0", rows["partial-and-denied"]["reason"])
        self.assertIn("2 DEP-5 Files stanzas lack a License short name", rows["partial-and-denied"]["reason"])

    def test_agpl_dependency_is_listed_for_review_and_build_passes(self):
        r = Rootfs(self.d).add("ghostscript", files("AGPL-3+ with font exception", "AGPL-3.0-or-later AND FTL"))
        md = os.path.join(self.d, "licences.md")
        date = "2026-12-09T17:00:00Z"
        code, err = run(["--rootfs", self.d, "--watch", r.write([]), "--date", date, "--out", self.out, "--markdown", md])
        self.assertEqual(code, 0, err)
        row, = self.report()["packages"]
        self.assertEqual(row["verdict"], "review")
        self.assertIn("AGPL terms", row["reason"])
        self.assertEqual(row["review"], {"owner": "OneMind OS release owner", "date": date})
        with open(md) as f:
            self.assertIn(f"| REVIEW (AGPL terms require release review (AGPL-3+, AGPL-3.0-or-later). OneMind OS release owner, {date}) |",
                          f.read())
        self.assertEqual(lg.verdict_of(lg.expression("AGPL-3+")), "open")  # Kit-Forge flags AGPL itself.

    def test_open_packages_pass_and_unreadable_or_missing_ones_are_unverified_not_failed(self):
        r = (Rootfs(self.d).add("good", files("LGPL-2.1+"))
             .add("old-style", "This package was debianized by someone.\nIt is GPL.\n")
             .add("no-copyright", None))
        code, err = run(["--rootfs", self.d, "--watch", r.write(["good", "old-style", "no-copyright", "not-here"]),
                         "--out", self.out, "--markdown", os.path.join(self.d, "t.md")])
        self.assertEqual(code, 0, err)
        rep = self.report()
        self.assertTrue(rep["ok"])
        self.assertEqual(rep["summary"], {"open": 1, "review": 2, "denied": 0, "absent": 1})
        with open(os.path.join(self.d, "t.md")) as f:
            md = f.read()
        self.assertIn("| good | 1.0-1 | LGPL-2.1+ | checked |", md)
        self.assertRegex(md, r"\| old-style \| 1.0-1 \| - \| UNVERIFIED \(debian/copyright is not machine-readable")
        self.assertIn("Not in this image: not-here", md)

    def test_a_doc_folder_that_links_to_its_sibling_is_followed(self):
        r = Rootfs(self.d).add("espeak-ng-data", files("GPL-3+")).add("libespeak-ng1", None)
        os.symlink("espeak-ng-data", os.path.join(self.d, "usr/share/doc/libespeak-ng1"))
        code, _ = run(["--rootfs", self.d, "--watch", r.write(["libespeak-ng1"]), "--out", self.out])
        self.assertEqual(code, 0)
        self.assertEqual(self.report()["packages"][0]["licences"], ["GPL-3+"])

    def test_an_absolute_doc_link_is_resolved_inside_the_image(self):
        r = Rootfs(self.d).add("docs-owner", files("MIT")).add("docs-link")
        os.symlink("/usr/share/doc/docs-owner", os.path.join(self.d, "usr/share/doc/docs-link"))
        code, err = run(["--rootfs", self.d, "--watch", r.write([]), "--out", self.out])
        self.assertEqual(code, 0, err)
        self.assertEqual(self.report()["packages"][0]["licences"], ["MIT"])

    def test_model_and_voice_licences_must_be_open(self):
        r = Rootfs(self.d)
        models = os.path.join(self.d, "models.json")
        with open(models, "w") as f:
            json.dump({"models": [{"name": "qwen3-4b", "licence": "Apache-2.0", "sha256": "0" * 64},
                                  {"name": "nomic-embed", "license": "Apache-2.0"},
                                  {"name": "voice-x", "licence": "CC-BY-NC-SA-4.0"},
                                  {"name": "mystery", "licence": "OpenRAIL-M"}]}, f)
        code, _ = run(["--rootfs", self.d, "--watch", r.write([]), "--models", models, "--out", self.out])
        self.assertEqual(code, 1)
        self.assertEqual(self.report()["denied"], ["voice-x", "mystery"])  # an unknown model licence is not open

    def test_the_sbom_records_what_the_gate_read(self):
        r = Rootfs(self.d).add("ncdu", files("Expat")).add("wsdd2", files("GPL-3+ or LicenseRef-x"))
        sbom = os.path.join(self.d, "x.spdx.json")
        with open(sbom, "w") as f:
            json.dump({"spdxVersion": "SPDX-2.3", "packages": [
                {"name": "ncdu", "versionInfo": "1.0-1", "licenseConcluded": "NOASSERTION"},
                {"name": "wsdd2", "versionInfo": "1.0-1", "licenseConcluded": "NOASSERTION"},
                {"name": "bash", "versionInfo": "5.2", "licenseConcluded": "NOASSERTION"}]}, f)
        code, _ = run(["--rootfs", self.d, "--watch", r.write(["ncdu", "wsdd2"]), "--sbom", sbom,
                       "--date", "2026-12-02T00:00:00Z", "--out", self.out])
        self.assertEqual(code, 0)
        with open(sbom) as f:
            pkgs = {p["name"]: p for p in json.load(f)["packages"]}
        self.assertEqual(pkgs["ncdu"]["licenseConcluded"], "MIT")
        self.assertEqual(pkgs["ncdu"]["annotations"][0]["annotator"], "Tool: onemind-licence-gate")
        self.assertIn("verdict: open", pkgs["ncdu"]["annotations"][0]["comment"])
        self.assertEqual(pkgs["wsdd2"]["licenseConcluded"], "NOASSERTION")  # not every name maps to SPDX
        self.assertNotIn("annotations", pkgs["bash"])  # only the watched packages


class Wiring(unittest.TestCase):
    def read(self, *p):
        with open(os.path.join(ROOT, *p), encoding="utf-8") as f:
            return f.read()

    def test_every_image_build_runs_the_gate_and_debsecan_before_assembly(self):
        import yaml
        steps = yaml.safe_load(self.read(".github", "workflows", "image.yml"))["jobs"]["image"]["steps"]
        names = [s.get("name", "") for s in steps]
        i = next(i for i, n in enumerate(names) if n.startswith("Licence gate"))
        self.assertLess(names.index("Build tools image"), i)
        self.assertLess(i, next(j for j, n in enumerate(names) if n.startswith("Assemble")))
        run_ = steps[i]["run"]
        self.assertIn("os/update/licence-gate.py", run_)
        self.assertIn('--board "${{ matrix.board }}"', run_)
        self.assertIn("debsecan --suite trixie", run_)
        code = "\n".join(l for l in run_.splitlines() if not l.lstrip().startswith("#"))
        self.assertNotIn("sudo", code)  # the step also runs on the self-hosted pool
        self.assertIn("--network none", run_)  # the gate itself reads only the image

    def test_the_nightly_release_records_licences_in_the_sbom_and_attaches_debsecan(self):
        scan = self.read("os", "update", "scan-rootfs.sh")
        self.assertRegex(scan, r'licence-gate\.py" --rootfs "\$RF"[^\n]*--sbom "\$OUT/\$P\.spdx\.json"')
        self.assertIn('--board "$BOARD" || LICENCE=1', scan)
        self.assertLess(scan.index("syft"), scan.index("licence-gate.py"))
        self.assertIn("debsecan --suite trixie", scan)
        nightly = self.read(".github", "workflows", "security-nightly.yml")
        self.assertIn("./*.debsecan.txt", nightly)
        self.assertIn("./*.licences.json", nightly)

    def test_the_tools_image_carries_debsecan(self):
        c = self.read("os", "rootfs", "Containerfile")
        tools = c[c.index("FROM base AS tools"):]
        self.assertRegex(tools.split("&& rm -rf /var/lib/apt/lists/*")[0], r"\bdebsecan\b")

    def test_the_watch_list_names_real_package_names(self):
        names = [l.split("#")[0].strip() for l in self.read("os", "update", "licence-watch.txt").splitlines()]
        names = [n for n in names if n]
        self.assertGreaterEqual(len(names), 20)
        self.assertEqual(len(names), len(set(names)))
        for n in names:
            self.assertRegex(n, r"^[a-z0-9][a-z0-9+.-]+$")


if __name__ == "__main__":
    unittest.main()
