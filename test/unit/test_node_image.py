# SPDX-License-Identifier: Apache-2.0
"""The node image, board x86_64-efi-node (founder 2026-12-07 call 3 and 2026-12-08): plumbing only.

The board is x86_64-efi without the screen stack and the hub's data, for a worker or a leaf. It must build on demand
(`make image BOARD=x86_64-efi-node`) and must NOT be released, published or offered by the installer. The role guard
itself (first boot, the setup page and its helper refuse hub) is in test_firstboot.py, class NodeImageRoles.
"""
import glob, json, os, re, shutil, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "os", "assemble"))
import assemble  # noqa: E402

NODE, PC = "x86_64-efi-node", "x86_64-efi"
BOARD = os.path.join(ROOT, "os", "boards", NODE)
POST = os.path.join(BOARD, "post-install.sh")
# Programs of the screen stack post-install.sh must refuse, and the hub's data it must remove.
SCREEN = ("usr/bin/labwc", "usr/bin/cage", "usr/bin/chromium", "usr/sbin/greetd", "usr/bin/pipewire",
          "usr/libexec/bluetooth/bluetoothd", "usr/bin/espeak-ng", "usr/lib/onemind/onemind-desktop")
HUB_DATA = ("maps", "dashboard", "starter-images")
# What a worker or a leaf starts (onemind_firstboot.ROLE_UNITS) plus updates, the gate and the text status screen.
NEEDS = ("usr/bin/onemindd", "usr/bin/onemind", "usr/bin/nats-server", "usr/sbin/tailscaled", "usr/bin/tailscale",
         "usr/bin/rauc", "usr/local/bin/k3s", "usr/lib/onemind/restic", "usr/lib/onemind/onemind-firstboot",
         "usr/lib/onemind/onemind-screen", "usr/lib/onemind/onemind-health-gate", "usr/lib/onemind/onemind-leaf-check")
UNITS = ("onemind-firstboot", "onemind-setup", "onemind-fabric-join", "onemind-nats-leaf", "onemindd", "tailscaled",
         "k3s", "onemind-update", "onemind-health-gate", "onemind-screen")
# Packages only a hub's services use; they are in the shared lists today (README.md, follow-ups), never added here.
HUB_ONLY = {"headscale", "coturn", "samba", "radicale", "cups"}


def rd(*parts):
    with open(os.path.join(ROOT, *parts)) as f:
        return f.read()


def words(*parts):
    return {w for line in rd(*parts).splitlines() for w in line.split("#", 1)[0].split()}


class Definition(unittest.TestCase):
    def test_it_is_the_pc_board_with_its_own_rauc_compatibles(self):
        node, pc = assemble.load_board(NODE), assemble.load_board(PC)
        for key in ("arch", "route", "boot", "rauc_bootloader", "grub_target", "efi_binary", "console", "outputs",
                    "network", "layout_data"):
            self.assertEqual(node[key], pc[key], key)
        self.assertNotIn("kernel", node)                                   # the stock Debian kernel, as the PC board
        self.assertFalse(os.path.exists(os.path.join(BOARD, "layout.yaml")))   # the PC board's own file, no copy
        self.assertEqual(assemble.default_boot(node), "efi")
        self.assertEqual((node["compatible"], node["efi_compatible"]),
                         ("onemind-x86_64-efi-node", "onemind-x86_64-efi-node-uki"))
        for route, key in (("grub", "compatible"), ("efi", "efi_compatible")):
            self.assertIn(f"compatible={node[key]}\n", assemble.render_rauc_conf(node, route))
            self.assertNotIn(node[key], (pc["compatible"], pc["efi_compatible"]))   # a PC box never takes a node bundle

    @unittest.skipUnless(shutil.which("make"), "needs make")
    def test_make_image_resolves_on_the_signed_uki_route(self):
        out = tempfile.mkdtemp()
        try:
            r = subprocess.run(["make", "-n", "-C", ROOT, f"OUT={out}", "TOOLS=t", "image", f"BOARD={NODE}"],
                               env={"PATH": os.environ["PATH"], "HOME": os.environ.get("HOME", "/tmp")},
                               capture_output=True, text=True)
        finally:
            shutil.rmtree(out, ignore_errors=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        for want in (f"--build-arg BOARD={NODE} ", f" -e BOARD={NODE} -e SECUREBOOT=1 ", f"dev-image.sh /out/image-{NODE}"):
            self.assertIn(want, r.stdout)
        self.assertIn(f"make image   BOARD={NODE} ", rd("Makefile"))       # listed by `make help`

    def test_the_dev_image_script_follows_the_boards_boot_route(self):
        def run(board):
            env = dict(os.environ, SECUREBOOT="1", BOARD=board, ROOTFS="/nonexistent", VERSION="0")
            out = tempfile.mkdtemp()
            try:
                return subprocess.run(["sh", os.path.join(ROOT, "os", "assemble", "dev-image.sh"), out], env=env,
                                      capture_output=True, text=True)
            finally:
                shutil.rmtree(out, ignore_errors=True)
        refused = run("x86_64-efi-rt")                                      # no `boot: efi` line: GRUB only
        self.assertEqual(refused.returncode, 2, refused.stderr)
        self.assertIn("only for BOARD=x86_64-efi", refused.stderr)
        passed = run(NODE)                                                  # past the guard; then no rootfs to read
        self.assertNotEqual(passed.returncode, 0)
        self.assertNotIn("SECUREBOOT=1 is only for", passed.stderr)


class Cuts(unittest.TestCase):
    def test_the_package_lists_add_no_screen_and_no_hub_package(self):
        lists = glob.glob(os.path.join(BOARD, "packages-*.txt")) + glob.glob(os.path.join(BOARD, "*-amd64.txt"))
        self.assertIn(os.path.join(BOARD, "packages-debian.txt"), lists)
        screen = words("os", "boards", PC, "packages-debian.txt") | words("os", "boards", PC, "packages-ubuntu.txt")
        self.assertTrue({"labwc", "greetd", "chromium", "cage", "pipewire", "bluez", "espeak-ng"} <= screen)
        for path in lists:
            got = words(os.path.relpath(path, ROOT))
            self.assertFalse(got & screen, f"{path}: screen packages {sorted(got & screen)}")
            self.assertFalse(got & HUB_ONLY, f"{path}: hub-only packages {sorted(got & HUB_ONLY)}")

    def test_the_board_never_copies_the_desktop_layer_or_ships_screen_files(self):
        post = rd("os", "boards", NODE, "post-install.sh")
        self.assertIn("cp -a /tmp/onemind/desktop-pc/. /", rd("os", "boards", PC, "post-install.sh"))
        for never in ("/tmp/onemind/desktop-pc", "systemctl enable", "bluetooth.service"):
            self.assertNotIn(never, post)
        shipped = [os.path.relpath(os.path.join(d, f), BOARD) for d, _, fs in os.walk(os.path.join(BOARD, "rootfs")) for f in fs]
        self.assertEqual(shipped, ["rootfs/usr/lib/onemind/image-roles"])

    def tree(self, root, skip=()):
        for rel in NEEDS + tuple(f"usr/lib/systemd/system/{u}.service" for u in UNITS):
            if rel in skip:
                continue
            path = os.path.join(root, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            open(path, "w").close()
            os.chmod(path, 0o755 if rel in NEEDS else 0o644)
        wants = os.path.join(root, "usr/lib/systemd/system/multi-user.target.wants")
        os.makedirs(wants)
        os.symlink("../onemind-screen.service", os.path.join(wants, "onemind-screen.service"))
        shutil.copy(os.path.join(BOARD, "rootfs/usr/lib/onemind/image-roles"), os.path.join(root, "usr/lib/onemind/"))
        for d in HUB_DATA:
            os.makedirs(os.path.join(root, "usr/lib/onemind", d, "sub"))
            open(os.path.join(root, "usr/lib/onemind", d, "sub", "file"), "w").close()

    def post_install(self, root):
        return subprocess.run(["sh", POST], env=dict(os.environ, NODE_ROOT=root), capture_output=True, text=True)

    def test_post_install_is_run_by_the_build_and_removes_the_hubs_data(self):
        self.assertTrue(os.access(POST, os.X_OK))          # the Containerfile runs it only when it is executable
        self.assertIn("if [ -x /tmp/onemind/board/post-install.sh ]", rd("os", "rootfs", "Containerfile"))
        with tempfile.TemporaryDirectory() as root:
            self.tree(root)
            r = self.post_install(root)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("roles: leaf worker", r.stdout)
            for d in HUB_DATA:
                self.assertFalse(os.path.exists(os.path.join(root, "usr/lib/onemind", d)), d)
            self.assertTrue(os.path.exists(os.path.join(root, "usr/bin/onemindd")))

    def test_post_install_stops_the_build_on_a_screen_program_a_missing_part_or_a_hub_role(self):
        for rel in SCREEN:
            with self.subTest(present=rel), tempfile.TemporaryDirectory() as root:
                self.tree(root)
                os.makedirs(os.path.dirname(os.path.join(root, rel)), exist_ok=True)
                open(os.path.join(root, rel), "w").close()
                r = self.post_install(root)
                self.assertEqual(r.returncode, 1, r.stdout)
                self.assertIn(f"/{rel} is in the image", r.stderr)
        for rel in NEEDS + tuple(f"usr/lib/systemd/system/{u}.service" for u in UNITS):
            with self.subTest(missing=rel), tempfile.TemporaryDirectory() as root:
                self.tree(root, skip=(rel,))
                r = self.post_install(root)
                self.assertEqual(r.returncode, 1, r.stdout)
                self.assertIn("is missing", r.stderr)
        for roles in ("hub\nworker\nleaf\n", "worker\n", ""):
            with self.subTest(roles=roles), tempfile.TemporaryDirectory() as root:
                self.tree(root)
                with open(os.path.join(root, "usr/lib/onemind/image-roles"), "w") as f:
                    f.write(roles)
                r = self.post_install(root)
                self.assertEqual(r.returncode, 1, r.stdout)
                self.assertIn("image-roles must name worker and leaf only", r.stderr)


class NotReleased(unittest.TestCase):
    """On demand only: the weekly tier 2 lane (boards-weekly.yml: a schedule and a hand-started build) is the one
    workflow that builds it. No release, per-PR or nightly workflow names it, no channel carries it, no installer
    offers it."""

    def test_only_the_weekly_on_demand_lane_builds_it(self):
        flows = {name: rd(".github", "workflows", name) for name in os.listdir(os.path.join(ROOT, ".github", "workflows"))}
        self.assertIn(f"board: {PC},", flows["security-nightly.yml"])       # the files read are the ones that build boards
        self.assertIn(f'"board":"{PC}"', flows["image.yml"])
        self.assertIn("release.yml", flows)
        self.assertEqual(sorted(name for name, text in flows.items() if NODE in text), ["boards-weekly.yml"])
        weekly = flows["boards-weekly.yml"]
        self.assertIsNone(re.search(r"(?m)^\s+(pull_request|pull_request_target|push|release):", weekly))
        self.assertRegex(weekly, rf"(?m)^\s+options: \[all, .*\b{NODE}\b.*\]$")        # one board on demand, by hand
        r = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "scripts", "ci-tier2-boards.py"), "matrix",
                            "--board", NODE], capture_output=True, text=True)
        self.assertEqual(json.loads(r.stdout.split("=", 1)[1]), [{"board": NODE, "runner": "ubuntu-24.04", "kind": "image"}])

    def test_no_update_channel_trial_image_or_release_script_carries_it(self):
        self.assertNotIn(NODE, json.loads(rd("os", "update", "channel.json"))["boards"])
        self.assertIn(PC, json.loads(rd("os", "update", "channel.json"))["boards"])
        for path in [os.path.join(ROOT, "os", "assemble", "trial-images.py")] + \
                glob.glob(os.path.join(ROOT, "os", "update", "*")) + glob.glob(os.path.join(ROOT, "scripts", "release", "*")):
            if os.path.isfile(path):
                with open(path, errors="replace") as f:
                    self.assertNotIn(NODE, f.read(), path)

    def test_the_installer_does_not_offer_it(self):
        installer = os.path.join(ROOT, "os", "boards", "installer-x86_64")
        self.assertEqual(assemble.load_yaml(os.path.join(installer, "board.yaml"))["target_board"], PC)
        for d, _, files in os.walk(installer):
            for f in files:
                with open(os.path.join(d, f), errors="replace") as fh:
                    self.assertNotIn(NODE, fh.read(), os.path.join(d, f))


class Words(unittest.TestCase):
    def test_readme_says_what_it_is_how_to_build_it_and_that_it_is_not_released(self):
        t = rd("os", "boards", NODE, "README.md")
        for want in (f"make image BOARD={NODE}", "worker", "leaf", "not released", "CRITERIA-EDGE.md"):
            self.assertIn(want, t)

    def test_the_criteria_are_a_pre_registered_note_without_a_harness(self):
        t = rd("test", "qemu", "CRITERIA-EDGE.md")
        section = t[t.index("## 5. Node image (board `x86_64-efi-node`)"):]
        self.assertIn("pre-registered, harness not implemented yet", section)
        for i in range(9):
            self.assertIn(f"| ND{i} |", section)
        for i in range(1, 8):                                             # sections 1 to 4 keep judging the leaf
            self.assertIn(f"| EG{i} |", t[:t.index("## 5. Node image")])


if __name__ == "__main__":
    unittest.main()
