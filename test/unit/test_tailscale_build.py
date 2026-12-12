# SPDX-License-Identifier: Apache-2.0
"""D-044 point 1 (issue #1648 step 5): our own hardened Tailscale client, built from source.
Static checks that the build script, the lock file, the toolchain pin, the image and CI agree, plus the company
hostname check run on small synthetic files (the real binaries are built and checked in CI, tailscale-build.yml).
Stdlib only."""
import os, re, subprocess, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BUILD = "os/rootfs/build-tailscale.sh"
CHECK = os.path.join(ROOT, "os", "rootfs", "check-tailscale-hosts.sh")
PATCH = "os/rootfs/tailscale/onemind-hardening.patch"
# Each upstream feature that dials a Tailscale company server; dropping one from the build must fail here.
REQUIRED_TAGS = {"ts_omit_logtail", "ts_omit_netlog", "ts_omit_clientupdate", "ts_omit_captiveportal",
                 "ts_omit_useproxy", "ts_omit_flashappliance", "ts_omit_oauthkey", "ts_omit_identityfederation"}


def rd(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as f:
        return f.read().replace("\r\n", "\n")


def var(text, name):
    m = re.search(r"(?m)^%s=(\S+)$" % name, text)
    assert m, name
    return m.group(1)


def lock_block(name):
    m = re.search(r"^  %s:.*?(?=^  \w[\w-]*:|^\w)" % name, rd("os", "versions.lock.yaml"), re.M | re.S)
    assert m, name
    return m.group(0)


def lock_field(block, key):
    m = re.search(r"(?m)^    %s: (\S+)" % key, block)
    assert m, key
    return m.group(1)


class Pins(unittest.TestCase):
    def setUp(self):
        self.s, self.lock = rd(BUILD), lock_block("tailscale_source")

    def test_tag_commit_and_version_agree_everywhere(self):
        v = re.search(r'(?m)^TAILSCALE_VERSION="([^"]+)"', rd("deploy", "pins.env")).group(1)
        self.assertEqual(var(self.s, "TAILSCALE_VERSION"), v)
        self.assertEqual(var(self.s, "TAILSCALE_TAG"), "v" + v)
        self.assertEqual(lock_field(self.lock, "tag"), "v" + v)
        commit = var(self.s, "TAILSCALE_COMMIT")
        self.assertRegex(commit, r"^[0-9a-f]{40}$")
        self.assertEqual(lock_field(self.lock, "commit"), commit)
        self.assertEqual(var(self.s, "TAILSCALE_REPO"), "https://github.com/tailscale/tailscale.git")

    def test_build_tags_drop_every_company_feature(self):
        tags = var(self.s, "TAILSCALE_TAGS")
        self.assertEqual(lock_field(self.lock, "tags"), tags)
        got = set(tags.split(","))
        self.assertTrue(REQUIRED_TAGS <= got, REQUIRED_TAGS - got)
        for t in got:
            self.assertRegex(t, r"^ts_omit_[a-z0-9]+$")
        # both binaries get the same tags
        self.assertEqual(self.s.count('-tags "$TAILSCALE_TAGS"'), 2)

    def test_digests_agree_with_the_lock(self):
        for arch in ("amd64", "arm64"):
            m = re.search(r"(?m)^%s\) TAILSCALE_SHA=(\w+); TAILSCALED_SHA=(\w+);" % arch, self.s)
            self.assertTrue(m, arch)
            lm = re.search(r"%s: \{tailscale: (\w+), tailscaled: (\w+)\}" % arch, self.lock)
            self.assertTrue(lm, arch)
            self.assertEqual(m.groups(), lm.groups())
            for h in m.groups():
                self.assertRegex(h, r"^[0-9a-f]{64}$")

    def test_go_toolchain_is_pinned(self):
        fetch = rd("os/rootfs/fetch-onemind.sh")
        v = var(self.s, "GO_TAILSCALE_VERSION")
        self.assertIn("GO_TAILSCALE_VERSION=%s\n" % v, fetch)
        self.assertEqual(lock_field(self.lock, "go"), v)
        for arch in ("amd64", "arm64"):
            self.assertRegex(fetch, r"(?m)^go-tailscale-%s\) URL=https://go\.dev/dl/go\$GO_TAILSCALE_VERSION\.linux-%s\.tar\.gz; SHA=[0-9a-f]{64} ;;$"
                             % (arch, arch))
        self.assertIn('"$GO" version | grep -q "go$GO_TAILSCALE_VERSION "', self.s)


class Reproducible(unittest.TestCase):
    def test_fixed_flags(self):
        s = rd(BUILD)
        for needle in ("CGO_ENABLED=0", "GOTOOLCHAIN=local", "GOFLAGS=-mod=readonly", "GOENV=off", "GOWORK=off",
                       "-trimpath", "-buildvcs=false", "-buildid=", '"$GO" mod verify', "LEVEL=GOAMD64; LEVEL_VALUE=v1", "LEVEL=GOARM64; LEVEL_VALUE=v8.0", 'export "$LEVEL=$LEVEL_VALUE"'):
            self.assertIn(needle, s)
        self.assertEqual(s.count("-trimpath -buildvcs=false"), 2)

    def test_source_is_the_pinned_commit_and_gets_the_patch(self):
        s = rd(BUILD)
        self.assertIn('--branch "$TAILSCALE_TAG" "$TAILSCALE_REPO"', s)
        self.assertIn('[ "$got" = "$TAILSCALE_COMMIT" ]', s)
        self.assertIn('git -C "$T/src" apply --whitespace=nowarn "$HERE/tailscale/onemind-hardening.patch"', s)

    def test_check_and_digests_gate_the_output(self):
        s = rd(BUILD)
        check = s.index('sh "$HERE/check-tailscale-hosts.sh" "$T/out/tailscale" "$T/out/tailscaled"')
        verify = s.index('sha256sum -c -')
        install = s.index('install -m 0755 "$T/out/tailscale" "$T/out/tailscaled" "$DEST/"')
        self.assertLess(check, install)
        self.assertLess(verify, install)
        self.assertTrue(s.startswith("#!/bin/sh") and "\nset -eu\n" in s)


class DeployClient(unittest.TestCase):
    def test_offline_or_staged_client_must_match_image_pins(self):
        import hashlib
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)
            for name in ("tailscale", "tailscaled"):
                (path / name).write_bytes(name.encode())
            # Exercise the production verification code with two small fixture digests.
            script = rd(BUILD)
            for variable, name in (("TAILSCALE_SHA", "tailscale"), ("TAILSCALED_SHA", "tailscaled")):
                digest = hashlib.sha256(name.encode()).hexdigest()
                script = re.sub(rf"{variable}=[a-f0-9]{{64}};", f"{variable}={digest};", script, count=1)
            (path / "verify.sh").write_text(script)
            cmd = ["sh", str(path / "verify.sh"), "amd64", d, "--verify-only"]
            self.assertEqual(subprocess.run(cmd, capture_output=True).returncode, 0)
            (path / "tailscaled").write_bytes(b"upstream daemon of the same version")
            # A colocated checksum file cannot authorize different bytes.
            (path / "SHA256SUMS").write_text(hashlib.sha256((path / "tailscaled").read_bytes()).hexdigest() + "  tailscaled\n")
            self.assertNotEqual(subprocess.run(cmd, capture_output=True, env={**os.environ, "TS_VERIFY": "0"}).returncode, 0)

    def test_deploy_installs_the_verified_pair_and_offline_bundle_packs_it(self):
        install = rd("deploy", "install.sh").split("tailscale_install() {", 1)[1].split("\nhs()", 1)[0]
        check = install.index('sh "$builder" "$ARCH" "$client" --verify-only || die')
        self.assertLess(check, install.index('install -m0755 "$client/tailscaled" /usr/sbin/tailscaled'))
        self.assertLess(check, install.index('install -m0755 "$client/tailscale" /usr/bin/tailscale'))
        self.assertIn('TMPDIR="$CACHE/mesh-build" TS_VERIFY=1 sh "$builder" "$ARCH" "$client"', install)
        self.assertIn('systemctl try-restart tailscaled', install)
        self.assertNotIn('install -m0755 "$d/', install)
        self.assertIn('client="$BUNDLE/src/out/tailscale-$ARCH"', install)
        self.assertIn('"$OUT/src/out/tailscale-$ARCH"', rd("deploy", "bundle.sh"))


class Patch(unittest.TestCase):
    def test_patch_touches_only_the_three_files_and_explains_each_hunk(self):
        p = rd(PATCH)
        files = re.findall(r"(?m)^diff --git a/(\S+) b/", p)
        self.assertEqual(files, ["ipn/prefs.go", "net/dnsfallback/dnsfallback.go", "net/netmon/state.go"])
        self.assertGreaterEqual(p.count("+// OneMind (D-044)") + p.count("+\t// OneMind (D-044)"), 4)

    def test_patch_effects(self):
        p = rd(PATCH)
        self.assertIn('+const DefaultControlURL = "https://controlplane.invalid"', p)
        self.assertIn('-const DefaultControlURL = "https://controlplane.tailscale.com"', p)
        self.assertIn("+\t\treturn nil, dnscache.ErrNoFallback", p)
        self.assertIn("-//go:embed dns-fallback-servers.json", p)
        self.assertIn('+var LoginEndpointForProxyDetermination = "https://controlplane.invalid/"', p)


class Image(unittest.TestCase):
    def test_default_is_our_build_and_download_is_only_a_fallback(self):
        c = rd("os/rootfs/Containerfile")
        self.assertIn("\nARG TAILSCALE_SOURCE=build\n", c[:c.index("\nFROM ")])
        self.assertIn("FROM tailscale-${TAILSCALE_SOURCE} AS tailscale-bin", c)
        for b, dst in (("tailscale", "/usr/bin/tailscale"), ("tailscaled", "/usr/sbin/tailscaled")):
            self.assertIn("COPY --from=tailscale-bin /opt/tailscale/%s %s" % (b, dst), c)
        build = c[c.index("AS tailscale-build\n"):c.index("# tailscale-download")]
        self.assertIn('fetch-onemind go-tailscale "$BUILDARCH" /opt/go-tailscale', build)
        self.assertIn('GO=/opt/go-tailscale/bin/go sh /usr/local/lib/onemind-tailscale/build-tailscale.sh "$TARGETARCH" /opt/tailscale', build)
        self.assertIn("COPY os/rootfs/tailscale/onemind-hardening.patch /usr/local/lib/onemind-tailscale/tailscale/", build)
        self.assertNotIn("pkgs.tailscale.com", build)
        # the release download happens only in its own stage, which the default never runs
        self.assertEqual(c.count('fetch-onemind tailscale "$TARGETARCH"'), 1)
        fetch_stage = c[c.index("AS onemind-fetch\n"):c.index("AS tailscale-build\n")]
        self.assertNotIn("fetch-onemind tailscale ", fetch_stage)


class Workflow(unittest.TestCase):
    def test_ci_builds_both_arches_and_proves_the_check_can_fail(self):
        w = rd(".github/workflows/tailscale-build.yml")
        self.assertIn("arch: [amd64, arm64]", w)
        self.assertIn('sh os/rootfs/build-tailscale.sh "${{ matrix.arch }}"', w)
        self.assertIn("check-can-fail:", w)
        self.assertIn('if sh os/rootfs/check-tailscale-hosts.sh "rel-$arch/$b"; then', w)
        guard = re.search(r"(?m)^    runs-on: (.+)$", rd(".github/workflows/image.yml")).group(1)
        # Exactly these jobs run, each on the reviewed runner guard: the two client builds (build, check-can-fail)
        # and the desktop app's built-in mesh client from the same pin (meshd, cmd/onemind-meshd/build-meshd.sh).
        jobs = re.findall(r"(?m)^  ([a-z][a-z0-9-]*):\n((?:    .*\n|\n)*)", w[w.index("\njobs:\n"):])
        self.assertEqual([name for name, _ in jobs], ["build", "check-can-fail", "meshd"])
        for name, body in jobs:
            self.assertIn("    runs-on: " + guard + "\n", body, name)
        self.assertEqual(w.count("runs-on: "), 3)
        meshd = dict(jobs)["meshd"]
        self.assertIn('sh cmd/onemind-meshd/build-meshd.sh "$os" "$arch"', meshd)
        self.assertIn("target: [linux/amd64, linux/arm64, darwin/arm64, darwin/amd64, windows/amd64]", meshd)
        self.assertIn("onemind-meshd --selftest", meshd)
        self.assertIn("'cmd/onemind-meshd/**'", w)
        for path in (BUILD, "os/rootfs/check-tailscale-hosts.sh", "os/rootfs/tailscale/**"):
            self.assertIn("'%s'" % path, w)


class HostCheck(unittest.TestCase):
    """check-tailscale-hosts.sh on synthetic 'binaries': Go string data has no separators, so the samples are
    glued together with binary junk the way they sit in a real binary's rodata."""
    MARKER = b"https://controlplane.invalid"
    # Strings our own build really contains (seen in the 1.106.3 build) that must NOT fail the check.
    HARMLESS = [b"tailscale.com/ipn/ipnlocal.(*LocalBackend).Start", b"https://login.tailscale.com",
                b"https://controlplane.tailscale.com", b"controlplane.tailscale.com", b"log.tailscale.com",
                b".tailscale.io", b"https://tailscale.com/cap/is-admin", b"https://tailscale.com/kb/1226/tailnet-lock",
                b"fetch and print the latest upstream release version from pkgs.tailscale.com",
                b"http://%s/generate_204?t=%d", b"https://controlplane.invalid/derpmap/default"]
    # One string per FORBIDDEN pattern, each taken from Tailscale's 1.106.3 release binaries.
    FORBIDDEN = [b"derp10.tailscale.com", b"derp12b.tailscale.com", b"/bootstrap-dns?q=", b"tailnode.log.tailscale.io",
                 b"https://pkgs.tailscale.com", b"http://controlplane.tailscale.com/generate_204", b"api.tailscale.com"]

    def run_check(self, *blobs):
        with tempfile.TemporaryDirectory() as d:
            paths = []
            for i, blob in enumerate(blobs):
                p = os.path.join(d, "bin%d" % i)
                with open(p, "wb") as f:
                    f.write(b"\x7fELF\x02\x01\x01\x00" + blob + b"\x00\xff\xfe")
                paths.append(p)
            return subprocess.run(["sh", CHECK, *paths], capture_output=True, text=True)

    def body(self, *extra):
        return b"\x00\x01".join(self.HARMLESS + list(extra) + [self.MARKER])

    def test_our_kind_of_binary_passes(self):
        r = self.run_check(self.body())
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("no Tailscale company endpoint compiled in", r.stdout)

    def test_each_company_endpoint_fails(self):
        for s in self.FORBIDDEN:
            with self.subTest(s=s):
                r = self.run_check(self.body(s))
                self.assertEqual(r.returncode, 1, s)
                self.assertEqual(r.stdout.count("FAIL"), 1, r.stdout)

    def test_glued_to_neighbours_still_fails(self):
        r = self.run_check(self.body(b"backend not readyderp9c.tailscale.comSearchDomains"))
        self.assertEqual(r.returncode, 1)
        self.assertIn("derp9c.tailscale.com", r.stdout)

    def test_missing_marker_fails(self):
        r = self.run_check(b"\x00".join(h for h in self.HARMLESS if self.MARKER not in h))
        self.assertEqual(r.returncode, 1)
        self.assertIn("lacks https://controlplane", r.stdout)

    def test_one_bad_binary_among_good_ones_fails(self):
        r = self.run_check(self.body(), self.body(b"https://pkgs.tailscale.com"))
        self.assertEqual(r.returncode, 1)
        self.assertEqual(r.stdout.count("ok   "), 1)

    def test_missing_file_is_an_error_not_a_pass(self):
        r = subprocess.run(["sh", CHECK, os.path.join(ROOT, "no-such-binary")], capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)
        r = subprocess.run(["sh", CHECK], capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)


if __name__ == "__main__":
    unittest.main()
