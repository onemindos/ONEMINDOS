# SPDX-License-Identifier: Apache-2.0
"""onemind_k3s_state: durable writes and k3s settle (VM 501 bug 1, CRITERIA-FIRSTBOOT.md F26), against a temp root. Standard library only, no Docker or VM."""
import hashlib, json, os, shutil, sys, tempfile, threading, time, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LIB = os.path.join(ROOT, "os", "rootfs", "layers", "onemind", "usr", "lib", "onemind")
sys.path.insert(0, LIB)
import onemind_k3s_state as ks  # noqa: E402

PEM = b"-----BEGIN CERTIFICATE-----\nMIIB\n-----END CERTIFICATE-----\n"


class Atomic(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "sub", "f.txt")

    def test_writes_content_mode_and_leaves_no_temp(self):
        ks.atomic_write(self.path, "hello\n", 0o640)
        self.assertEqual(open(self.path).read(), "hello\n")
        self.assertEqual(os.stat(self.path).st_mode & 0o7777, 0o640)
        self.assertEqual(os.listdir(os.path.dirname(self.path)), ["f.txt"])

    def test_accepts_bytes(self):
        ks.atomic_write(self.path, b"\x00\x01", 0o600)
        self.assertEqual(open(self.path, "rb").read(), b"\x00\x01")

    def test_order_is_file_fsync_then_rename_then_directory_fsync(self):
        import stat
        events = []
        real_fsync, real_replace = os.fsync, os.replace

        def fsync(fd):
            events.append("fsync-dir" if stat.S_ISDIR(os.fstat(fd).st_mode) else "fsync-file")
            real_fsync(fd)

        def replace(a, b):
            events.append("rename")
            real_replace(a, b)
        with mock.patch("os.fsync", side_effect=fsync), mock.patch("os.replace", side_effect=replace):
            ks.atomic_write(self.path, "x")
        self.assertEqual(events, ["fsync-file", "rename", "fsync-dir"])

    def test_failure_keeps_the_old_file_and_removes_the_temp(self):
        ks.atomic_write(self.path, "old")
        with mock.patch("os.replace", side_effect=OSError("disk gone")):
            with self.assertRaises(OSError):
                ks.atomic_write(self.path, "new")
        self.assertEqual(open(self.path).read(), "old")
        self.assertEqual(os.listdir(os.path.dirname(self.path)), ["f.txt"])

    def test_sync_fs_falls_back_to_sync(self):
        with mock.patch("ctypes.CDLL", side_effect=OSError("no libc")), mock.patch("os.sync") as s:
            self.assertTrue(ks.sync_fs(self.tmp.name))
        s.assert_called_once()

    def test_sync_fs_uses_syncfs_when_there(self):
        lib = mock.Mock()
        lib.syncfs.return_value = 0
        with mock.patch("ctypes.CDLL", return_value=lib), mock.patch("os.sync") as s:
            self.assertTrue(ks.sync_fs(self.tmp.name))
        lib.syncfs.assert_called_once()
        s.assert_not_called()


class Box(unittest.TestCase):
    """A fake /data with what k3s makes on its first start, plus the owner's data."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.p = ks.Paths(self.tmp.name)
        self.mk()
        for t in ("os.sync",):
            m = mock.patch(t)
            m.start()
            self.addCleanup(m.stop)

    def put(self, path, data):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data if isinstance(data, bytes) else data.encode())

    def mk(self):
        p = self.p
        self.put(os.path.join(p.server, "token"), "K10abc::server:def\n")
        self.put(os.path.join(p.server, "agent-token"), "K10abc::node:ghi\n")
        for n in ("server-ca.crt", "server-ca.key", "client-admin.crt", "client-admin.key"):
            self.put(os.path.join(p.server, "tls", n), PEM)
        self.put(os.path.join(p.server, "cred", "passwd"), "pw,admin,admin,system:masters\n")
        self.put(os.path.join(p.server, "cred", "encryption-config.json"), "{}\n")
        for n in ("client-kubelet.crt", "client-kubelet.key", "serving-kubelet.crt"):
            self.put(os.path.join(p.agent, n), PEM)
        self.put(os.path.join(p.agent, "kubelet.kubeconfig"), "apiVersion: v1\n")
        self.put(os.path.join(p.agent, "etc", "containerd", "config.toml"), "version = 2\n")
        self.put(p.node_password, "s3cret\n")
        self.put(os.path.join(p.server, "manifests", "coredns.yaml"), "kind: x\n")
        self.put(os.path.join(p.agent, "containerd", "blob"), "image layers\n")
        self.put(os.path.join(p.k3s, "storage", "pvc-1_apps_db", "data"), "the app's data\n")
        self.put(os.path.join(p.data, "onemind", "owner-file"), "owner data\n")
        self.put(os.path.join(p.data, "onemind", "gateway", "gateway.db"), "gateway database\n")
        self.put(p.role, "hub\n")

    def truncate(self, files):
        for f in files:
            open(f, "wb").close()

    def everything_k3s(self):
        return ks.k3s_files(self.p)


class Detect(Box):
    def test_a_healthy_box_is_not_damaged(self):
        self.assertEqual(ks.find_damaged(self.p), [])

    def test_files_cover_the_criteria_set(self):
        names = {os.path.relpath(f, self.p.data) for f in self.everything_k3s()}
        for want in ("k3s/server/token", "k3s/server/tls/server-ca.crt", "k3s/server/tls/server-ca.key",
                     "k3s/agent/client-kubelet.key", "k3s/agent/kubelet.kubeconfig", "state/etc-rancher-node/password",
                     "k3s/agent/etc/containerd/config.toml"):
            self.assertIn(want, names)
        self.assertNotIn("k3s/storage/pvc-1_apps_db/data", names)
        self.assertNotIn("k3s/server/manifests/coredns.yaml", names)

    def test_empty_and_torn_pem_are_damage(self):
        self.truncate([os.path.join(self.p.server, "token")])
        self.put(os.path.join(self.p.agent, "client-kubelet.crt"), b"-----BEG")
        why = dict((os.path.basename(f), w) for f, w in ks.find_damaged(self.p))
        self.assertEqual(why, {"token": "empty", "client-kubelet.crt": "not PEM"})


class Settle(Box):
    def go(self, **kw):
        syncs = []
        rc = ks.settle(self.p, sleep=lambda s: None, sync=lambda: syncs.append(1) or True, **kw)
        return rc, len(syncs)

    def test_syncs_while_waiting_then_marks_done_after_the_last_sync(self):
        answers = iter([False, False, True])
        order = []
        rc = ks.settle(self.p, sleep=lambda s: None, ready=lambda: next(answers),
                       sync=lambda: order.append("sync") or True)
        self.assertEqual(rc, 0)
        self.assertGreaterEqual(order.count("sync"), 4)     # every poll, plus the final one after k3s answered
        self.assertTrue(os.path.isfile(self.p.settled))

    def test_marker_only_after_final_sync(self):
        seen = []
        def sync():
            seen.append(os.path.exists(self.p.settled))
            return True
        ks.settle(self.p, sleep=lambda s: None, ready=lambda: True, sync=sync)
        self.assertEqual(seen, [False, False])
        self.assertTrue(os.path.exists(self.p.settled))

    def test_already_settled_does_nothing(self):
        self.put(self.p.settled, "x\n")
        rc, n = self.go(ready=lambda: True)
        self.assertEqual((rc, n), (0, 0))

    def test_not_a_hub_does_nothing(self):
        self.put(self.p.role, "leaf\n")
        rc, n = self.go(ready=lambda: True)
        self.assertEqual((rc, n), (0, 0))
        self.assertFalse(os.path.exists(self.p.settled))

    def test_timeout_syncs_and_does_not_mark(self):
        rc, n = self.go(ready=lambda: False, timeout=10)
        self.assertEqual(rc, 1)
        self.assertGreaterEqual(n, 5)
        self.assertFalse(os.path.exists(self.p.settled))

    def test_damaged_files_after_k3s_answers_are_not_marked_done(self):
        self.truncate([self.p.node_password])
        rc, _ = self.go(ready=lambda: True)
        self.assertEqual(rc, 1)
        self.assertFalse(os.path.exists(self.p.settled))


def pod(ns, phase="Running", ready=True, cid=None):
    status = {"phase": phase, "conditions": [{"type": "Ready", "status": "True" if ready else "False"}]}
    if cid:
        status["containerStatuses"] = [{"name": "c", "containerID": "containerd://" + cid}]
    return {"metadata": {"namespace": ns, "name": "x"}, "status": status}


TASKS = ("TASK    PID    STATUS    \n"
         + "a" * 64 + "    1201    RUNNING\n"
         + "b" * 64 + "    1202    STOPPED\n")


class FirstSetupDone(unittest.TestCase):
    """settle marks the first setup done only once the OS's own pods are up (their images unpacked and started):
    the VM 501 F13 runs (F26 now) showed coredns and helm crash with SIGSEGV after a cut that came after /readyz but before
    their images were on the disk."""

    def test_api_ready_but_system_pods_starting_is_not_done(self):
        self.assertFalse(ks.system_pods_ready({"items": []}))
        self.assertFalse(ks.system_pods_ready({"items": [pod("kube-system"), pod("kube-system", "Pending", False)]}))
        self.assertFalse(ks.system_pods_ready({"items": [pod("onemind-system", ready=False)]}))

    def test_ready_and_finished_system_pods_are_done_and_apps_never_count(self):
        items = [pod("kube-system"), pod("kube-system", "Succeeded", False), pod("onemind-system"),
                 pod("apps", "Pending", False), pod("apps", ready=False)]
        self.assertTrue(ks.system_pods_ready({"items": items}))
        self.assertFalse(ks.system_pods_ready({"items": [pod("apps")]}))     # only apps: the OS's own are missing

    def test_k3s_ready_needs_readyz_and_the_pods(self):
        with tempfile.TemporaryDirectory() as d:
            p = ks.Paths(d)
            self.assertFalse(ks.k3s_ready(p))                                # no kubeconfig on this boot yet
            os.makedirs(os.path.dirname(p.kubeconfig))
            open(p.kubeconfig, "w").close()
            ok = mock.Mock(returncode=0, stdout=json.dumps({"items": [pod("kube-system", cid="a" * 64)]}).encode())
            starting = mock.Mock(returncode=0, stdout=json.dumps({"items": [pod("kube-system", ready=False)]}).encode())
            tasks = mock.Mock(returncode=0, stdout=TASKS, stderr="")
            with mock.patch.object(ks.subprocess, "run", side_effect=[mock.Mock(returncode=1)]) as run:
                self.assertFalse(ks.k3s_ready(p))
                self.assertEqual(run.call_count, 1)                           # /readyz failed: pods not asked
            with mock.patch.object(ks.subprocess, "run", side_effect=[mock.Mock(returncode=0), starting]):
                self.assertFalse(ks.k3s_ready(p))
            with mock.patch.object(ks.subprocess, "run", side_effect=[mock.Mock(returncode=0), ok, tasks]) as run:
                self.assertTrue(ks.k3s_ready(p))
                self.assertIn("--raw=/readyz", run.call_args_list[0].args[0])
                self.assertEqual(run.call_args_list[1].args[0][-4:], ["pods", "-A", "-o", "json"])
                self.assertEqual(run.call_args_list[2].args[0][-2:], ["tasks", "ls"])

    def test_ready_from_before_a_power_cut_is_not_done(self):
        """F39 (#1649): after a cut the API serves the pods' last statuses (Ready=True) until the kubelet reports again;
        their containers are of the last boot and containerd runs none of them, so the first setup is not done."""
        stale = {"items": [pod("kube-system", cid="b" * 64), pod("kube-system", "Succeeded", False)]}
        fresh = {"items": [pod("kube-system", cid="a" * 64), pod("kube-system", "Succeeded", False)]}
        running = {"a" * 64}
        self.assertTrue(ks.system_pods_ready(stale))                         # the API alone cannot tell
        self.assertFalse(ks.system_pods_ready(stale, running))
        self.assertTrue(ks.system_pods_ready(fresh, running))
        self.assertFalse(ks.system_pods_ready({"items": [pod("kube-system")]}, running))   # no container named: not proven
        self.assertEqual(ks.running_containers(mock.Mock(return_value=mock.Mock(returncode=0, stdout=TASKS))), running)
        self.assertIsNone(ks.running_containers(mock.Mock(return_value=mock.Mock(returncode=1, stdout=""))))
        self.assertIsNone(ks.running_containers(mock.Mock(side_effect=FileNotFoundError(2, "no k3s"))))
        with tempfile.TemporaryDirectory() as d:
            p = ks.Paths(d)
            os.makedirs(os.path.dirname(p.kubeconfig))
            open(p.kubeconfig, "w").close()
            api = mock.Mock(returncode=0, stdout=json.dumps(stale).encode())
            tasks = mock.Mock(returncode=0, stdout=TASKS, stderr="")
            with mock.patch.object(ks.subprocess, "run", side_effect=[mock.Mock(returncode=0), api, tasks]):
                self.assertFalse(ks.k3s_ready(p))
            # containerd cannot be asked: the API alone decides, as before (never stuck because ctr failed)
            with mock.patch.object(ks.subprocess, "run", side_effect=[mock.Mock(returncode=0), api, mock.Mock(returncode=1, stdout="")]):
                self.assertTrue(ks.k3s_ready(p))


COREDNS = "docker.io/rancher/mirrored-coredns-coredns:1.13.1"
D1, D2, D3 = ("sha256:" + c * 64 for c in "abc")
CHECK_OUT = (
    "REF TYPE DIGEST STATUS SIZE UNPACKED \n"
    f"{COREDNS} application/vnd.oci.image.index.v1+json {D1} incomplete (2/3) 20.1 MiB/22.4 MiB true\n"
    f"docker.io/rancher/mirrored-coredns-coredns@{D1} application/vnd.oci.image.index.v1+json {D1} incomplete (2/3) 20.1 MiB/22.4 MiB true\n"
    f"docker.io/rancher/mirrored-pause:3.10.2 application/vnd.oci.image.index.v1+json {D2} complete (3/3) 300.0 KiB/300.0 KiB true\n"
    f"docker.io/rancher/local-path-provisioner:v0.0.32 application/vnd.oci.image.index.v1+json {D3} complete (4/4) 17.2 MiB/17.2 MiB false\n")
STUCK_MSG = ("failed to create containerd container: open /data/k3s/agent/containerd/io.containerd.snapshotter.v1."
             "overlayfs/snapshots/41/fs/etc/passwd: no such file or directory")


def stuck_pod(ns="kube-system", reason="CreateContainerError", msg=STUCK_MSG, image="rancher/mirrored-coredns-coredns:1.13.1",
              init=False):
    cs = {"name": "coredns", "image": image, "ready": False, "state": {"waiting": {"reason": reason, "message": msg}}}
    key = "initContainerStatuses" if init else "containerStatuses"
    return {"metadata": {"namespace": ns, "name": "coredns-577d995dff-hbfng"},
            "status": {"phase": "Pending", "conditions": [{"type": "Ready", "status": "False"}], key: [cs]}}


class FakeRun:
    """subprocess.run for k3s ctr and systemctl: records every call, answers from a table."""

    def __init__(self, check=CHECK_OUT, check_rc=0, check_err="", active="active", rm_ok=True, restart_rc=0, raises=None,
                 store=None):
        self.calls, self.check, self.check_rc, self.check_err = [], check, check_rc, check_err
        self.active, self.rm_ok, self.restart_rc, self.raises = active, rm_ok, restart_rc, raises
        self.store = store                      # a Store: containerd's content, snapshots, containers and tasks

    def __call__(self, cmd, **kw):
        self.calls.append(cmd)
        self.assert_bounded(kw)
        if self.raises and self.raises in cmd:
            raise FileNotFoundError(2, "No such file or directory", cmd[0])
        if cmd[:2] == ["systemctl", "is-active"]:
            return mock.Mock(returncode=0 if self.active == "active" else 3, stdout=self.active + "\n", stderr="")
        if cmd[:2] == ["systemctl", "restart"]:
            return mock.Mock(returncode=self.restart_rc, stdout="", stderr="")
        sub = cmd[cmd.index("k8s.io") + 1:]
        if sub[0] in ("content", "snapshots", "containers", "tasks"):
            if self.store is None:
                return mock.Mock(returncode=1, stdout="", stderr="ctr: not found")
            return self.store(sub)
        if sub[:2] == ["images", "check"]:
            return mock.Mock(returncode=self.check_rc, stdout=self.check, stderr=self.check_err)
        if sub[:2] == ["images", "rm"]:
            refs = [a for a in sub[2:] if not a.startswith("--")]
            return mock.Mock(returncode=0 if self.rm_ok else 1, stdout="\n".join(refs) + "\n" if self.rm_ok else "",
                             stderr="" if self.rm_ok else "ctr: permission denied")
        raise AssertionError(f"unexpected command {cmd}")

    @staticmethod
    def assert_bounded(kw):
        assert kw.get("timeout"), "every call needs a timeout"

    def removed(self):
        return [c for c in self.calls if "rm" in c and "images" in c]

    def restarts(self):
        return [c for c in self.calls if c[:2] == ["systemctl", "restart"]]

    def ctr(self, *words):
        return [c[c.index("k8s.io") + 1:] for c in self.calls if "k8s.io" in c and c[c.index("k8s.io") + 1:][:len(words)] == list(words)]


def chain_of(diffs):
    out = []
    for d in diffs:
        out.append(d if not out else "sha256:" + hashlib.sha256(f"{out[-1]} {d}".encode()).hexdigest())
    return out


class Store:
    """containerd as `k3s ctr` shows it: coredns's index D1 -> amd64 manifest -> config with three layers, unpacked
    as chain C0 <- C1 <- C2; a stopped container of the last boot whose snapshot hangs on C2; another image that
    shares C0; a running container on that other image."""
    LAYERS = ["sha256:" + c * 64 for c in "123"]

    def __init__(self, shared_top=False):
        self.chain = chain_of(self.LAYERS)
        c0, c1, c2 = self.chain
        man, cfg = "sha256:" + "4" * 64, "sha256:" + "5" * 64
        self.content = {D1: {"manifests": [{"digest": "sha256:" + "6" * 64, "platform": {"architecture": "arm64", "os": "linux"}},
                                           {"digest": man, "platform": {"architecture": "amd64", "os": "linux"}}]},
                        man: {"config": {"digest": cfg}}, cfg: {"rootfs": {"diff_ids": self.LAYERS}}}
        self.dead, self.live = "d" * 64, "e" * 64
        self.snaps = {c0: ("", "Committed"), c1: (c0, "Committed"), c2: (c1, "Committed"),
                      self.dead: (c2, "Active"), "other-top": (c0, "Committed"), self.live: ("other-top", "Active")}
        if shared_top:
            self.snaps["running-on-c2"] = (c2, "Active")
        self.containers = {self.dead: self.dead, self.live: self.live}
        self.running = {self.live} | ({"running-on-c2"} if shared_top else set())

    def ok(self, out=""):
        return mock.Mock(returncode=0, stdout=out, stderr="")

    def __call__(self, sub):
        if sub[:2] == ["content", "get"]:
            d = self.content.get(sub[2])
            return self.ok(json.dumps(d)) if d else mock.Mock(returncode=1, stdout="", stderr="not found")
        if sub[:2] == ["snapshots", "ls"]:
            rows = ["KEY PARENT KIND"] + [f"{k} {p} {kind}".replace("  ", " ") for k, (p, kind) in self.snaps.items()]
            return self.ok("\n".join(rows) + "\n")
        if sub[:2] == ["snapshots", "rm"]:
            if any(p == sub[2] for p, _ in self.snaps.values()):
                return mock.Mock(returncode=1, stdout="", stderr="cannot remove snapshot with child: failed precondition")
            self.snaps.pop(sub[2], None)
            return self.ok()
        if sub[:2] == ["tasks", "ls"]:
            return self.ok("TASK PID STATUS\n" + "".join(f"{t} 1 RUNNING\n" for t in self.running))
        if sub[:3] == ["containers", "ls", "-q"]:
            return self.ok("\n".join(self.containers) + "\n")
        if sub[:2] == ["containers", "info"]:
            return self.ok(json.dumps({"ID": sub[2], "SnapshotKey": self.containers[sub[2]]}))
        if sub[:2] == ["containers", "rm"]:
            self.snaps.pop(self.containers.pop(sub[2]), None)        # ctr removes the container with its snapshot
            return self.ok()
        raise AssertionError(f"unexpected ctr {sub}")


class ImageStore(Box):
    """#1649: a power cut while k3s unpacks its images left coredns in CreateContainerError for good (image run
    47159585455). settle repairs the image store once per boot: only damaged images k3s imports from its own archive."""

    def setUp(self):
        super().setUp()
        self.put(self.p.boot_id, "boot-1\n")
        self.console = mock.patch.object(ks, "console")
        self.console.start()
        self.addCleanup(self.console.stop)

    def last(self):
        with open(self.p.last) as f:
            return json.load(f)

    def stuck(self):
        return ks.stuck_image_pods({"items": [stuck_pod()]})

    def test_finds_only_the_os_pods_stuck_on_a_missing_store_file(self):
        found = self.stuck()
        self.assertEqual(len(found), 1)
        self.assertEqual((found[0]["pod"], found[0]["reason"]), ("kube-system/coredns-577d995dff-hbfng", "CreateContainerError"))
        self.assertEqual(len(ks.stuck_image_pods({"items": [stuck_pod(init=True)]})), 1)
        for reason in ("ErrImagePull", "ImageInspectError"):
            self.assertEqual(len(ks.stuck_image_pods({"items": [stuck_pod(reason=reason)]})), 1, reason)
        blob = "blob sha256:ab expected at /data/k3s/agent/containerd/io.containerd.content.v1.content/blobs/sha256/ab: not found"
        self.assertEqual(len(ks.stuck_image_pods({"items": [stuck_pod(msg=blob)]})), 1)
        # never an owner's app, never another reason or another error, never a healthy pod
        none = [stuck_pod(ns="apps"), stuck_pod(reason="CrashLoopBackOff"), stuck_pod(reason="ImagePullBackOff"),
                stuck_pod(msg="failed to create containerd container: context deadline exceeded"),
                stuck_pod(msg="open /data/onemind/x: no such file or directory"), pod("kube-system")]
        self.assertEqual(ks.stuck_image_pods({"items": none}), [])
        self.assertEqual(ks.stuck_image_pods(None), [])
        self.assertEqual(ks.stuck_image_pods({"items": [{"metadata": {"namespace": "kube-system"}}]}), [])

    def test_a_core_pod_crashing_on_a_torn_binary_counts(self):
        """Image run 47268429206, F26: after the first-minute power cut local-path-provisioner died with exit 139
        (SIGSEGV) in CrashLoopBackOff for 17 min; nothing named a missing file, so the repair never looked."""
        def crashing(code, ns="kube-system", reason="CrashLoopBackOff"):
            cs = {"name": "local-path-provisioner", "image": "rancher/local-path-provisioner:v0.0.32", "ready": False,
                  "state": {"waiting": {"reason": reason, "message": "back-off 5m0s restarting failed container"}},
                  "lastState": {"terminated": {"reason": "Error", "exitCode": code}}}
            return {"metadata": {"namespace": ns, "name": "local-path-provisioner-56c6584955-82cb4"},
                    "status": {"phase": "Running", "containerStatuses": [cs]}}
        for code, sig in ((139, "SIGSEGV"), (135, "SIGBUS"), (132, "SIGILL")):
            found = ks.stuck_image_pods({"items": [crashing(code)]})
            self.assertEqual(len(found), 1, code)
            self.assertEqual(found[0]["pod"], "kube-system/local-path-provisioner-56c6584955-82cb4")
            self.assertIn(sig, found[0]["message"])
        # an ordinary crash, an owner's app, or a segfault not (yet) in back-off: never
        for item in (crashing(1), crashing(2), crashing(137), crashing(139, ns="apps"), crashing(139, reason="ContainerCreating")):
            self.assertEqual(ks.stuck_image_pods({"items": [item]}), [])

    def test_the_stuck_pods_own_image_is_removed_even_when_another_is_incomplete(self):
        """A torn unpacked file does not show in images check: the crashing pod's own image is added to the ones the
        check finds incomplete, never only those (otherwise local-path would be left broken behind coredns)."""
        stuck = [{"pod": "kube-system/local-path-provisioner-x", "container": "c", "reason": "CrashLoopBackOff",
                  "image": "rancher/local-path-provisioner:v0.0.32", "message": "died of SIGSEGV (exit 139)"}]
        run = FakeRun()
        rec = ks.repair_image_store(self.p, stuck, run=run, now=0)
        self.assertEqual(rec["action"], "image-repaired")
        self.assertEqual(rec["found_by"], "images check and stuck pod's own image")
        self.assertIn("docker.io/rancher/local-path-provisioner:v0.0.32", rec["removed"])
        self.assertIn(COREDNS, rec["removed"])                                  # incomplete: still repaired
        self.assertFalse([r for r in rec["removed"] if "pause" in r])            # complete and not stuck: kept

    def test_parses_images_check(self):
        rows = ks.parse_images_check(CHECK_OUT)
        self.assertEqual([r["status"] for r in rows], ["incomplete", "incomplete", "complete", "complete"])
        self.assertEqual(rows[0]["ref"], COREDNS)
        self.assertEqual(rows[0]["digest"], D1)
        self.assertEqual(ks.parse_images_check("ctr: failed to dial\n"), [])
        self.assertEqual(ks.parse_images_check(f"busybox:1 x {D2} unavailable (0/?) 0 B/? false")[0]["status"], "unavailable")

    def test_normalize_ref(self):
        self.assertEqual(ks.normalize_ref("rancher/mirrored-coredns-coredns:1.13.1"), COREDNS)
        self.assertEqual(ks.normalize_ref("busybox:1"), "docker.io/library/busybox:1")
        self.assertEqual(ks.normalize_ref("registry.k8s.io/pause:3.10"), "registry.k8s.io/pause:3.10")
        self.assertEqual(ks.normalize_ref("localhost/x:1"), "localhost/x:1")
        self.assertEqual(ks.normalize_ref(""), "")

    def test_removes_only_the_incomplete_images_restarts_k3s_once_and_records_it(self):
        run = FakeRun()
        rec = ks.repair_image_store(self.p, self.stuck(), run=run, now=0)
        self.assertEqual(rec["action"], "image-repaired")
        want = sorted([COREDNS, f"docker.io/rancher/mirrored-coredns-coredns@{D1}"])
        self.assertEqual(rec["removed"], want)
        self.assertEqual(rec["failed"], [])
        rm = run.removed()
        self.assertEqual(len(rm), 1)
        self.assertIn("--sync", rm[0])
        self.assertFalse([a for a in rm[0] if "pause" in a or "local-path" in a])     # complete images are kept
        self.assertEqual(run.restarts(), [["systemctl", "restart", "--no-block", "k3s.service"]])
        check = [c for c in run.calls if "check" in c][0]
        self.assertIn(ks.K3S_PINNED, check)                                            # only images k3s imports again
        self.assertEqual(check[:2], [ks.K3S, "ctr"])
        last = self.last()
        self.assertEqual((last["action"], last["boot_id"], last["found_by"]), ("image-repaired", "boot-1", "images check"))
        self.assertEqual(last["removed"], want)
        self.assertEqual(last["stuck_pods"][0]["pod"], "kube-system/coredns-577d995dff-hbfng")
        self.assertTrue(last["restarted"])

    def test_drops_the_damaged_unpacked_layer_and_what_hangs_on_it_before_the_images(self):
        """Image run on bb3242f78 (F39): the repair removed the image and k3s imported it again, but a stopped container
        of the last boot kept its snapshot on the damaged top layer, so the layer stayed listed, was never unpacked
        again, and coredns kept failing with "failed to stat parent"."""
        store = Store()
        c0, c1, c2 = store.chain
        with mock.patch.object(ks.os, "uname", return_value=mock.Mock(machine="x86_64")):
            run = FakeRun(store=store)
            rec = ks.repair_image_store(self.p, self.stuck(), run=run, now=0)
        self.assertEqual(rec["action"], "image-repaired")
        got = rec["unpacked_removed"]
        self.assertEqual(got["chain_ids"], [c2])
        self.assertEqual(got["containers"], [store.dead])                        # the stopped one, never the running one
        self.assertEqual(got["snapshots"], [c2, c1])                             # top, then the unshared lower layer
        self.assertIn(c0, store.snaps)                                           # shared with another image: kept
        self.assertIn(store.live, store.snaps)
        self.assertIn(store.live, store.containers)
        first_rm = run.calls.index(run.removed()[0])
        self.assertTrue(all(run.calls.index(c) < first_rm for c in run.calls if "snapshots" in c and "rm" in c))
        self.assertEqual(self.last()["unpacked_removed"]["snapshots"], [c2, c1])

    def test_a_running_container_on_the_layer_keeps_it(self):
        store = Store(shared_top=True)
        with mock.patch.object(ks.os, "uname", return_value=mock.Mock(machine="x86_64")):
            rec = ks.repair_image_store(self.p, self.stuck(), run=FakeRun(store=store), now=0)
        self.assertEqual(rec["action"], "image-repaired")
        self.assertNotIn("running-on-c2", rec["unpacked_removed"]["snapshots"])
        self.assertIn(store.chain[2], store.snaps)                               # it still hangs there: not removed
        self.assertIn(store.chain[1], store.snaps)                               # nor anything below it

    def test_chain_ids_fold_like_containerd(self):
        store = Store()
        run = lambda cmd, **kw: store(cmd[cmd.index("k8s.io") + 1:])
        self.assertEqual(ks.image_chain_ids(run, D1, machine="x86_64"), store.chain)
        self.assertEqual(ks.image_chain_ids(run, D1, machine="riscv64"), [])
        self.assertEqual(ks.image_chain_ids(run, D2, machine="x86_64"), [])

    def test_ctr_trouble_with_the_layers_never_stops_the_repair(self):
        run = FakeRun()                                                          # every content/snapshot call fails
        rec = ks.repair_image_store(self.p, self.stuck(), run=run, now=0)
        self.assertEqual(rec["action"], "image-repaired")
        self.assertEqual(rec["unpacked_removed"], {"chain_ids": [], "containers": [], "snapshots": [], "errors": [],
                                                   "left": [], "listed": True})
        self.assertEqual(run.ctr("snapshots", "rm"), [])

    def test_never_touches_owner_data_or_k3s_state(self):
        def snapshot():
            out = {}
            for f in ks._walk(self.p.data):
                if "k3s-recovery" not in f:
                    with open(f, "rb") as fh:
                        out[f] = fh.read()
            return out
        before = snapshot()
        ks.repair_image_store(self.p, self.stuck(), run=FakeRun(), now=0)
        self.assertEqual(before, snapshot())
        self.assertEqual(os.listdir(self.p.recovery), ["last.json"])                 # no quarantine folder (F27/F28 count them)

    def test_one_attempt_per_boot(self):
        ks.repair_image_store(self.p, self.stuck(), run=FakeRun(), now=0)
        run = FakeRun()
        self.assertIsNone(ks.repair_image_store(self.p, self.stuck(), run=run, now=60))
        self.assertEqual(run.calls, [])
        self.put(self.p.boot_id, "boot-2\n")                                          # a new boot may try again
        self.assertEqual(ks.repair_image_store(self.p, self.stuck(), run=run, now=120)["action"], "image-repaired")

    def test_a_failed_attempt_still_counts_for_this_boot(self):
        rec = ks.repair_image_store(self.p, self.stuck(), run=FakeRun(rm_ok=False), now=0)
        self.assertEqual(rec["action"], "image-not-repaired")
        self.assertEqual(rec["removed"], [])
        run = FakeRun()
        self.assertIsNone(ks.repair_image_store(self.p, self.stuck(), run=run, now=60))
        self.assertEqual(run.calls, [])

    def test_ctr_unavailable_does_not_crash_and_removes_nothing(self):
        for run in (FakeRun(raises="ctr"), FakeRun(check="", check_rc=1, check_err="ctr: connection refused")):
            os.unlink(self.p.last) if os.path.exists(self.p.last) else None
            rec = ks.repair_image_store(self.p, self.stuck(), run=run, now=0)
            self.assertEqual(rec["action"], "image-not-repaired")
            self.assertIn("image check", rec["reason"])
            self.assertEqual(run.removed(), [])
            self.assertEqual(run.restarts(), [])
            self.assertEqual(self.last()["action"], "image-not-repaired")

    def test_k3s_binary_missing_does_not_crash(self):
        def run(cmd, **kw):
            raise FileNotFoundError(2, "No such file or directory", cmd[0])
        rec = ks.repair_image_store(self.p, self.stuck(), run=run, now=0)
        self.assertEqual(rec["action"], "image-not-repaired")

    def test_all_complete_falls_back_to_the_stuck_pods_own_image_only(self):
        """Unpacked files lost while containerd's records still list them: images check sees complete blobs, so the
        stuck pod's own image (one k3s imports) is the damaged one."""
        complete = CHECK_OUT.replace("incomplete (2/3)", "complete (3/3)")
        rec = ks.repair_image_store(self.p, self.stuck(), run=FakeRun(check=complete), now=0)
        self.assertEqual(rec["action"], "image-repaired")
        self.assertEqual(rec["found_by"], "stuck pod's own image")
        self.assertEqual(rec["removed"], sorted([COREDNS, f"docker.io/rancher/mirrored-coredns-coredns@{D1}"]))

    def test_image_k3s_does_not_import_is_never_removed(self):
        complete = CHECK_OUT.replace("incomplete (2/3)", "complete (3/3)")
        stuck = ks.stuck_image_pods({"items": [stuck_pod(image="ghcr.io/someone/else:1")]})
        run = FakeRun(check=complete)
        rec = ks.repair_image_store(self.p, stuck, run=run, now=0)
        self.assertEqual(rec["action"], "image-not-repaired")
        self.assertEqual(run.removed(), [])

    def test_nothing_removed_when_k3s_is_not_running_or_keeps_an_import_cache(self):
        run = FakeRun(active="inactive")
        self.assertEqual(ks.repair_image_store(self.p, self.stuck(), run=run, now=0)["action"], "image-not-repaired")
        self.assertEqual(run.removed(), [])
        self.put(self.p.boot_id, "boot-2\n")
        self.put(os.path.join(self.p.k3s_images, ".cache.json"), "{}")
        run = FakeRun()
        rec = ks.repair_image_store(self.p, self.stuck(), run=run, now=0)
        self.assertIn("import cache", rec["reason"])
        self.assertEqual(run.calls, [])

    def test_restart_failure_is_recorded(self):
        rec = ks.repair_image_store(self.p, self.stuck(), run=FakeRun(restart_rc=1), now=0)
        self.assertEqual(rec["action"], "image-not-repaired")
        self.assertFalse(rec["restarted"])
        self.assertTrue(rec["removed"])

    def test_no_record_no_repair(self):
        run = FakeRun()
        with mock.patch.object(ks, "_record", side_effect=OSError(30, "Read-only file system")):
            self.assertIsNone(ks.repair_image_store(self.p, self.stuck(), run=run, now=0))
        self.assertEqual(run.calls, [])

    def images(self):
        with open(self.p.images_last) as f:
            return json.load(f)

    def test_keeps_what_the_last_repair_was(self):
        """A state repair of an EARLIER boot: the image record replaces it in last.json and names it as previous."""
        ks._record(self.p, {"action": "repaired", "at": "2026-12-03T18:00:00Z", "boot_id": "boot-0"})
        ks.repair_image_store(self.p, self.stuck(), run=FakeRun(), now=0)
        self.assertEqual(self.last()["action"], "image-repaired")
        self.assertEqual(self.last()["previous"], {"action": "repaired", "at": "2026-12-03T18:00:00Z"})
        self.assertFalse(os.path.exists(self.p.images_last))

    def test_a_state_repair_of_this_boot_survives_an_image_repair(self):
        """Image run 47279017780, F33: recover repaired the agent's files (last.json: repaired, scope agent), then on
        the same boot settle repaired the image store and overwrote last.json, so F33 read moved=[]. The image record
        now goes to images.json when last.json holds a state repair of this boot; records carry the boot id."""
        agent = {"action": "repaired", "scope": "agent", "at": "2026-12-04T07:40:00Z", "moved": ["k3s/agent/client-ca.crt"]}
        ks._record(self.p, agent)                                               # recover's record: stamped boot-1
        self.assertEqual(self.last()["boot_id"], "boot-1")
        rec = ks.repair_image_store(self.p, self.stuck(), run=FakeRun(), now=0)
        self.assertEqual(rec["action"], "image-repaired")
        self.assertEqual({k: self.last()[k] for k in agent}, agent)            # untouched
        self.assertEqual(self.images()["action"], "image-repaired")
        self.assertEqual(self.images()["previous"]["action"], "repaired")
        run = FakeRun()                                                         # the bound reads images.json too
        self.assertIsNone(ks.repair_image_store(self.p, self.stuck(), run=run, now=60))
        self.assertEqual(run.calls, [])

    def test_a_pod_that_breaks_later_gets_its_own_repair_on_the_same_boot(self):
        """Image run 47279017780, F26: coredns crashed first and was repaired; local-path and helm crashed later on the
        same boot and the one-attempt-per-boot rule left them broken for 17 min. Each image once, at most
        IMAGE_REPAIRS_PER_BOOT attempts per boot."""
        complete = CHECK_OUT.replace("incomplete (2/3)", "complete (3/3)")
        first = ks.repair_image_store(self.p, self.stuck(), run=FakeRun(check=complete), now=0)
        self.assertEqual((first["action"], first["attempt"]), ("image-repaired", 1))
        lp = [{"pod": "kube-system/local-path-provisioner-x", "container": "c", "reason": "CrashLoopBackOff",
               "image": "rancher/local-path-provisioner:v0.0.32", "message": "died of SIGSEGV (exit 139)"}]
        run = FakeRun(check=complete)
        second = ks.repair_image_store(self.p, self.stuck() + lp, run=run, now=60)   # coredns again, plus local-path
        self.assertEqual((second["action"], second["attempt"]), ("image-repaired", 2))
        self.assertEqual(second["removed"], ["docker.io/rancher/local-path-provisioner:v0.0.32"])   # coredns not again
        self.assertEqual([s["pod"] for s in second["stuck_pods"]], ["kube-system/local-path-provisioner-x"])
        self.assertIn(COREDNS, second["tried_this_boot"])
        run = FakeRun(check=complete)
        self.assertIsNone(ks.repair_image_store(self.p, self.stuck() + lp, run=run, now=120))   # both tried: nothing
        self.assertEqual(run.calls, [])

    def test_the_per_boot_bound_holds(self):
        refs = [f"rancher/img{i}:1" for i in range(ks.IMAGE_REPAIRS_PER_BOOT + 2)]
        check = "".join(f"docker.io/{r} application/vnd.oci.image.index.v1+json sha256:{str(i) * 64} complete (1/1) 1 B/1 B true\n"
                        for i, r in enumerate(refs))
        done = []
        for i, r in enumerate(refs):
            stuck = [{"pod": f"kube-system/p{i}", "container": "c", "reason": "CrashLoopBackOff", "image": r, "message": "m"}]
            rec = ks.repair_image_store(self.p, stuck, run=FakeRun(check=check), now=i * 60)
            done.append(rec["action"] if rec else None)
        n = ks.IMAGE_REPAIRS_PER_BOOT
        self.assertEqual(done, ["image-repaired"] * n + [None] * 2)
        self.put(self.p.boot_id, "boot-2\n")                                   # a new boot starts again
        stuck = [{"pod": "kube-system/p0", "container": "c", "reason": "CrashLoopBackOff", "image": refs[0], "message": "m"}]
        self.assertEqual(ks.repair_image_store(self.p, stuck, run=FakeRun(check=check), now=999)["attempt"], 1)

    def test_get_pods_is_bounded_and_survives_errors(self):
        self.assertIsNone(ks.get_pods(self.p, run=mock.Mock()))                       # no kubeconfig: kubectl not called
        self.put(self.p.kubeconfig, "x")
        run = mock.Mock(return_value=mock.Mock(returncode=0, stdout=json.dumps({"items": [stuck_pod()]}).encode()))
        self.assertEqual(len(ks.get_pods(self.p, run=run)["items"]), 1)
        self.assertTrue(run.call_args.kwargs["timeout"])
        self.assertIsNone(ks.get_pods(self.p, run=mock.Mock(side_effect=ks.subprocess.TimeoutExpired("k3s", 30))))
        self.assertIsNone(ks.get_pods(self.p, run=mock.Mock(return_value=mock.Mock(returncode=0, stdout=b"not json"))))


class KubeletRace(Store):
    """The kubelet retries coredns every few seconds; containerd lists each attempt's snapshot as a child of the top
    layer for a moment before it rolls it back. The first `snapshots rm` of the top layer lands in that moment."""

    def __init__(self, races=1):
        super().__init__()
        self.races = races

    def __call__(self, sub):
        if sub[:2] == ["snapshots", "rm"] and sub[2] == self.chain[2] and self.races:
            self.races -= 1
            self.snaps["attempt"] = (self.chain[2], "Active")
            r = super().__call__(sub)                   # refused: it has a child right now
            self.snaps.pop("attempt")                   # the attempt failed and was rolled back
            return r
        return super().__call__(sub)


class StuckChild(Store):
    """Something no repair can remove hangs on the damaged top layer (neither a container nor a running task)."""

    def __init__(self):
        super().__init__()
        self.snaps["stuck-child"] = (self.chain[2], "Active")

    def __call__(self, sub):
        if sub[:3] == ["snapshots", "rm", "stuck-child"]:
            return mock.Mock(returncode=1, stdout="", stderr="ctr: failed to remove stuck-child: device or resource busy")
        return super().__call__(sub)


COMPLETE = CHECK_OUT.replace("incomplete (2/3)", "complete (3/3)")
WITHOUT_COREDNS = "".join(l + "\n" for l in CHECK_OUT.splitlines() if "coredns" not in l)


class ImageStoreTopLayerProvenGone(Box):
    """F-48 / F39 (CI run 47382456484, job 145217147090): about 1 run in 5 the repair recorded image-repaired with
    unpacked_removed.snapshots empty; the damaged top layer stayed listed, k3s's import skipped unpacking it, and
    coredns stayed in CreateContainerError "failed to stat parent" on the same snapshot. The repair must drop the
    layer in passes on a fresh listing, record ctr's refusals, and never claim repaired while the layer is listed."""

    last, stuck = ImageStore.last, ImageStore.stuck

    def setUp(self):
        super().setUp()
        self.put(self.p.boot_id, "boot-1\n")
        console = mock.patch.object(ks, "console")
        console.start()
        self.addCleanup(console.stop)

    def go(self, store, check=CHECK_OUT, **kw):
        sleeps = []
        me, real_sleep = threading.get_ident(), time.sleep

        def fake_sleep(s):
            # time.sleep is patched for the whole process: a daemon thread another test left running (a 5 s retry
            # loop) would land in `sleeps` and spin (CI job 147028563610). Record only this test's own calls.
            if threading.get_ident() == me:
                sleeps.append(s)
            else:
                real_sleep(s)

        with mock.patch.object(ks.os, "uname", return_value=mock.Mock(machine="x86_64")), \
                mock.patch.object(ks.time, "sleep", side_effect=fake_sleep):
            run = FakeRun(store=store, check=check)
            rec = ks.repair_image_store(self.p, self.stuck(), run=run, now=0, **kw)
        return rec, run, sleeps

    def test_happy_path_proves_the_top_layer_gone_and_restarts_once(self):
        store = Store()
        c0, c1, c2 = store.chain
        rec, run, sleeps = self.go(store)
        self.assertEqual(rec["action"], "image-repaired")
        self.assertEqual(rec["unpacked_removed"]["snapshots"], [c2, c1])
        self.assertEqual(rec["unpacked_removed"]["errors"], [])
        self.assertEqual(rec["unpacked_after_rm"]["left"], [])
        self.assertTrue(rec["unpacked_after_rm"]["listed"])
        self.assertEqual(rec["chains"], [store.chain])                          # kept for a second attempt
        self.assertNotIn(c2, store.snaps)
        self.assertEqual(len(run.restarts()), 1)
        self.assertEqual(sleeps, [])                                            # no retry needed
        rm_at = run.calls.index(run.removed()[0])
        relists = [i for i, c in enumerate(run.calls) if c[-2:] == ["snapshots", "ls"] and i > rm_at]
        self.assertTrue(relists and relists[0] < run.calls.index(run.restarts()[0]))   # looked again after images rm

    def test_a_refused_rm_with_child_is_recorded_and_retried_on_a_fresh_listing(self):
        store = KubeletRace()
        c0, c1, c2 = store.chain
        rec, run, sleeps = self.go(store)
        self.assertEqual(rec["action"], "image-repaired")
        got = rec["unpacked_removed"]
        self.assertEqual([e["key"] for e in got["errors"]], [c2])
        self.assertIn("cannot remove snapshot with child", got["errors"][0]["error"])
        self.assertIn(c2, got["snapshots"])                                     # the second pass removed it
        self.assertEqual(got["left"], [])
        self.assertNotIn(c2, store.snaps)
        self.assertEqual(sleeps, [ks.DROP_RETRY_S])
        self.assertEqual(len(run.restarts()), 1)

    def test_top_layer_still_listed_after_images_rm_is_not_repaired_and_k3s_not_restarted(self):
        store = StuckChild()
        c2 = store.chain[2]
        rec, run, sleeps = self.go(store)
        self.assertEqual(rec["action"], "image-not-repaired")
        self.assertEqual(run.restarts(), [])                                    # never claims repaired
        self.assertIn("still listed", rec["reason"])
        self.assertIn("stuck-child", rec["reason"])
        self.assertEqual(rec["blocked_by"]["key"], c2)
        self.assertEqual(rec["blocked_by"]["children"], ["stuck-child"])
        self.assertTrue(any("device or resource busy" in e for e in rec["blocked_by"]["errors"]))
        self.assertTrue(any("cannot remove snapshot with child" in e for e in rec["blocked_by"]["errors"]))
        self.assertEqual(rec["unpacked_after_rm"]["left"], [{"key": c2, "children": ["stuck-child"], "held_by_running": False}])
        self.assertEqual(len(sleeps), 2 * (ks.DROP_PASSES - 1))                 # both calls tried every pass
        self.assertTrue(rec["removed"])                                         # the image itself was removed
        last = self.last()
        self.assertEqual(last["action"], "image-not-repaired")
        self.assertEqual(last["blocked_by"]["key"], c2)

    def test_a_second_attempt_drops_the_recorded_chain_even_when_the_image_is_gone(self):
        """The first attempt removed the image but the layer stayed listed (not repaired, no restart). settle hands the
        image in again: the image is no longer in the store, so the chain comes from the earlier record."""
        store = StuckChild()
        c2 = store.chain[2]
        first, _, _ = self.go(store)
        self.assertEqual(first["action"], "image-not-repaired")
        del store.snaps["stuck-child"]                                          # whatever held it let go
        self.assertIsNone(self.go(store, check=WITHOUT_COREDNS)[0])             # not again without again=True
        rec, run, _ = self.go(store, check=WITHOUT_COREDNS, again=True)
        self.assertEqual((rec["action"], rec["attempt"]), ("image-repaired", 2))
        self.assertEqual(rec["found_by"], "the same unpacked snapshot after the repair")
        self.assertEqual(run.removed(), [])                                     # nothing left to remove
        self.assertIn(c2, rec["unpacked_removed"]["snapshots"])
        self.assertNotIn(c2, store.snaps)
        self.assertEqual(len(run.restarts()), 1)
        self.assertEqual(rec["retried_this_boot"], [COREDNS])
        run = FakeRun(store=store, check=WITHOUT_COREDNS)
        self.assertIsNone(ks.repair_image_store(self.p, self.stuck(), run=run, now=0, again=True))   # once only
        self.assertEqual(run.calls, [])

    def test_again_counts_inside_the_per_boot_bound(self):
        for i in range(ks.IMAGE_REPAIRS_PER_BOOT):
            ks._record(self.p, {"action": "image-repaired", "attempt": i + 1, "scope": "images",
                                "tried_this_boot": [COREDNS], "chains": [Store().chain]})
        run = FakeRun(store=Store(), check=COMPLETE)
        self.assertIsNone(ks.repair_image_store(self.p, self.stuck(), run=run, now=0, again=True))
        self.assertEqual(run.calls, [])

    def test_snapshot_named(self):
        self.assertEqual(ks.snapshot_named(STUCK_MSG), "41")
        self.assertEqual(ks.snapshot_named("failed to stat parent: stat /data/k3s/agent/containerd/"
                                           "io.containerd.snapshotter.v1.overlayfs/snapshots/29/fs: no such file"), "29")
        self.assertEqual(ks.snapshot_named("blob sha256:ab not found"), "")


class SettleRepairsTheImageStore(Box):
    def go(self, ready, stuck, timeout=120):
        calls = []
        rc = ks.settle(self.p, timeout=timeout, sleep=lambda s: None, ready=ready, sync=lambda: True, stuck=stuck,
                       repair=lambda pods: calls.append(pods))
        return rc, calls

    def test_healthy_is_a_no_op(self):
        rc, calls = self.go(ready=lambda: True, stuck=lambda: self.fail("not looked at once k3s is ready"))
        self.assertEqual((rc, calls), (0, []))
        rc, calls = self.go(ready=lambda: False, stuck=lambda: [], timeout=60)
        self.assertEqual(calls, [])

    def test_stuck_pod_is_repaired_once_after_it_stays_stuck(self):
        pods = ks.stuck_image_pods({"items": [stuck_pod()]})
        looks = []
        rc, calls = self.go(ready=lambda: False, stuck=lambda: looks.append(1) or pods, timeout=300)
        self.assertEqual(rc, 1)
        self.assertEqual(calls, [pods])                    # once, not every look
        self.assertGreaterEqual(len(looks), 1 + ks.IMAGE_STUCK_S // ks.IMAGE_CHECK_EVERY_S)

    def test_a_second_image_stuck_later_is_handed_to_the_repair_too(self):
        coredns = ks.stuck_image_pods({"items": [stuck_pod()]})
        lp = [{"pod": "kube-system/local-path-provisioner-x", "container": "c", "reason": "CrashLoopBackOff",
               "image": "rancher/local-path-provisioner:v0.0.32", "message": "died of SIGSEGV (exit 139)"}]
        looks = iter([coredns] * 6 + [coredns + lp] * 200)
        rc, calls = self.go(ready=lambda: False, stuck=lambda: next(looks), timeout=400)
        self.assertEqual(rc, 1)
        self.assertEqual(calls, [coredns, lp])             # each image once; coredns is not offered again

    def test_a_stuck_pod_that_recovers_by_itself_is_left_alone(self):
        answers = iter([[{"pod": "kube-system/x", "reason": "CreateContainerError", "message": "m"}]] + [[]] * 100)
        rc, calls = self.go(ready=lambda: False, stuck=lambda: next(answers), timeout=200)
        self.assertEqual(calls, [])

    def test_repaired_then_k3s_comes_back_and_settle_marks_done(self):
        pods = ks.stuck_image_pods({"items": [stuck_pod()]})
        state = {"repaired": False}
        calls = []

        def repair(p):
            calls.append(p)
            state["repaired"] = True
        rc = ks.settle(self.p, timeout=300, sleep=lambda s: None, sync=lambda: True,
                       ready=lambda: state["repaired"], stuck=lambda: pods, repair=repair)
        self.assertEqual((rc, len(calls)), (0, 1))
        self.assertTrue(os.path.isfile(self.p.settled))

    def test_errors_while_looking_or_repairing_never_end_the_wait(self):
        rc, _ = self.go(ready=lambda: False, stuck=mock.Mock(side_effect=RuntimeError("kubectl gone")), timeout=40)
        self.assertEqual(rc, 1)
        pods = ks.stuck_image_pods({"items": [stuck_pod()]})
        with mock.patch.object(ks, "console"):
            rc = ks.settle(self.p, timeout=100, sleep=lambda s: None, ready=lambda: False, sync=lambda: True,
                           stuck=lambda: pods, repair=mock.Mock(side_effect=OSError("boom")))
        self.assertEqual(rc, 1)

    def test_the_same_snapshot_after_the_repair_gets_one_more_attempt(self):
        """F-48: the pod still names the same snapshots/<N> long after its image was repaired: the stale layer
        survived. settle hands the image in once more (again=True), never a third time."""
        pods = ks.stuck_image_pods({"items": [stuck_pod()]})
        calls, again = [], []
        rc = ks.settle(self.p, timeout=900, sleep=lambda s: None, ready=lambda: False, sync=lambda: True,
                       stuck=lambda: pods, repair=calls.append, repair_again=again.append)
        self.assertEqual(rc, 1)
        self.assertEqual((calls, again), ([pods], [pods]))

    def test_a_new_snapshot_after_the_repair_is_not_tried_again(self):
        """After the restart the image is unpacked anew (a new snapshot number): a still stuck pod then has another
        problem; and the old status right after the restart (same number, too early) does not count."""
        first = ks.stuck_image_pods({"items": [stuck_pod()]})
        later = ks.stuck_image_pods({"items": [stuck_pod(msg=STUCK_MSG.replace("/41/", "/57/"))]})
        looks = iter([first] * 8 + [later] * 1000)       # one look every IMAGE_CHECK_EVERY_S
        calls, again = [], []
        ks.settle(self.p, timeout=900, sleep=lambda s: None, ready=lambda: False, sync=lambda: True,
                  stuck=lambda: next(looks), repair=calls.append, repair_again=again.append)
        self.assertEqual((calls, again), ([first], []))


class ImageStoreResetBeforeStart(Box):
    """Plan B for F26 (image run 47279017780): the power cut 25 s into k3s's very first start leaves any number of torn
    unpacked images. recover (k3s.service's ExecCondition) clears containerd's store before k3s starts when the first
    setup never completed, so k3s imports and unpacks everything again from the OS's own copy."""

    def setUp(self):
        super().setUp()
        self.put(self.p.boot_id, "boot-1\n")
        self.put(self.p.airgap, b"zstd archive")
        self.put(os.path.join(self.p.store, "io.containerd.snapshotter.v1.overlayfs", "snapshots", "28", "fs", "bin"), b"torn")
        self.console = mock.patch.object(ks, "console")
        self.console.start()
        self.addCleanup(self.console.stop)

    def files(self):
        out = {}
        for f in ks._walk(self.p.data):
            if "k3s-recovery" not in f and not f.startswith(self.p.store + os.sep):
                with open(f, "rb") as fh:
                    out[f] = fh.read()
        return out

    def last(self, path=None):
        with open(path or self.p.last) as f:
            return json.load(f)

    def test_cut_short_first_setup_clears_only_the_store(self):
        before = self.files()
        self.assertTrue(ks.first_setup_cut_short(self.p))
        rec = ks.reset_image_store(self.p, True, now=0)
        self.assertEqual(rec["action"], "image-store-reset")
        self.assertFalse(os.path.exists(self.p.store))                         # k3s makes a new one and imports again
        self.assertEqual([n for n in os.listdir(self.p.agent) if n.startswith("containerd")], [])   # nothing stale left
        self.assertEqual(before, self.files())                                  # server, storage, certs, images dir, owner data
        self.assertTrue(os.path.isfile(os.path.join(self.p.agent, "etc", "containerd", "config.toml")))
        self.assertTrue(os.path.isfile(os.path.join(self.p.k3s, "storage", "pvc-1_apps_db", "data")))
        last = self.last()
        self.assertEqual((last["action"], last["boot_id"], last["count"], last["removed"]),
                         ("image-store-reset", "boot-1", 1, ["k3s/agent/containerd"]))
        said = " ".join(c.args[1] for c in ks.console.call_args_list)
        self.assertIn("ONEMIND-K3S-IMAGES: cleared the image store", said)
        self.assertNotIn("ONEMIND-K3S-IMAGES: repaired", said)                 # F39's line stays the reactive repair's

    def test_very_first_boot_settled_or_settled_once_is_nothing(self):
        shutil.rmtree(self.p.store)
        self.assertFalse(ks.first_setup_cut_short(self.p))                      # k3s never started: no store
        os.makedirs(self.p.store)
        self.assertFalse(ks.first_setup_cut_short(self.p))                      # empty store
        self.put(os.path.join(self.p.store, "x"), "y")
        self.put(self.p.settled, "t\n")
        self.assertFalse(ks.first_setup_cut_short(self.p))
        os.unlink(self.p.settled)
        self.put(self.p.settled_once, "t\n")                                  # F39 / a state repair removed k3s-settled
        self.assertFalse(ks.first_setup_cut_short(self.p))
        self.assertIsNone(ks.reset_image_store(self.p, False, now=0))
        self.assertTrue(os.path.isdir(self.p.store))

    def test_worker_and_leaf_are_left_alone(self):
        for role in ("worker", "leaf"):
            self.put(self.p.role, role + "\n")
            if os.path.exists(self.p.store_checked):
                os.unlink(self.p.store_checked)
            self.assertIsNone(ks.reset_image_store(self.p, True, now=0))
            self.assertTrue(os.path.isdir(self.p.store))

    def test_refused_with_an_import_cache_a_missing_archive_or_owner_workloads(self):
        def fresh():
            if os.path.exists(self.p.store_checked):
                os.unlink(self.p.store_checked)
        self.put(os.path.join(self.p.k3s_images, ".cache.json"), "{}")
        self.assertIsNone(ks.reset_image_store(self.p, True, now=0))
        os.unlink(os.path.join(self.p.k3s_images, ".cache.json"))
        fresh()
        os.unlink(self.p.airgap)
        self.assertIsNone(ks.reset_image_store(self.p, True, now=0))
        self.put(self.p.airgap, b"zstd archive")
        for state in (("found", ["/registry/deployments/apps/db"]), ("unreadable", [])):
            fresh()
            with mock.patch.object(ks, "owner_workloads", return_value=state):
                self.assertIsNone(ks.reset_image_store(self.p, True, now=0))
        self.assertTrue(os.path.isdir(self.p.store))
        self.assertFalse(os.path.exists(self.p.last))

    def test_once_per_boot_only_at_the_first_start_and_bounded_across_boots(self):
        self.assertEqual(ks.reset_image_store(self.p, True, now=0)["count"], 1)
        self.put(os.path.join(self.p.store, "new"), "k3s started again")
        self.assertIsNone(ks.reset_image_store(self.p, True, now=10))          # a restart later this boot: never
        self.assertTrue(os.path.isdir(self.p.store))
        for boot, want in (("boot-2", 2), ("boot-3", None), ("boot-4", None)):
            self.put(self.p.boot_id, boot + "\n")
            os.unlink(self.p.store_checked)                                     # /run is empty on a new boot
            self.put(os.path.join(self.p.store, "new"), "x")
            rec = ks.reset_image_store(self.p, True, now=20)
            self.assertEqual(rec and rec["count"], want, boot)
        self.assertTrue(os.path.isdir(self.p.store))                            # after the bound the store is kept

    def test_a_state_repair_record_of_this_boot_is_kept(self):
        agent = {"action": "repaired", "scope": "agent", "at": "2026-12-04T07:40:00Z", "moved": ["k3s/agent/client-ca.crt"]}
        ks._record(self.p, agent)
        ks.reset_image_store(self.p, True, now=0)
        self.assertEqual({k: self.last()[k] for k in agent}, agent)
        self.assertEqual(self.last(self.p.images_last)["action"], "image-store-reset")

    def test_the_reactive_repair_still_counts_its_own_attempts_after_a_reset(self):
        ks.reset_image_store(self.p, True, now=0)
        self.assertEqual(ks.image_repairs_this_boot(self.p, "boot-1"), (0, set()))

    def test_recover_entry_resets_only_a_cut_short_first_setup(self):
        with mock.patch.object(ks, "recover", return_value=None):
            self.assertEqual(ks.main(["--root", self.tmp.name, "recover"]), 0)
        self.assertFalse(os.path.exists(self.p.store))
        self.assertEqual(self.last()["action"], "image-store-reset")

    def test_recover_entry_never_resets_after_a_state_repair_removed_k3s_settled(self):
        """F27: a settled box whose k3s files are emptied; recover repairs them and removes k3s-settled so settle runs
        again. The store must stay: the check reads the markers before recover runs."""
        self.put(self.p.settled, "t\n")

        def repair(p):
            os.unlink(p.settled)
            return {"action": "repaired"}
        with mock.patch.object(ks, "recover", side_effect=repair):
            self.assertEqual(ks.main(["--root", self.tmp.name, "recover"]), 0)
        self.assertTrue(os.path.isdir(self.p.store))
        self.assertTrue(os.path.isfile(self.p.settled_once))                   # remembered for every later boot

    def test_recover_entry_holding_for_the_owner_resets_nothing(self):
        with mock.patch.object(ks, "recover", return_value={"action": "needs-approval"}):
            self.assertEqual(ks.main(["--root", self.tmp.name, "recover"]), ks.HOLD)
        self.assertTrue(os.path.isdir(self.p.store))

    def test_settle_writes_settled_once_with_settled(self):
        rc = ks.settle(self.p, timeout=10, sleep=lambda s: None, ready=lambda: True, sync=lambda: True,
                       stuck=lambda: [], repair=lambda pods: None)
        self.assertEqual(rc, 0)
        self.assertTrue(os.path.isfile(self.p.settled_once))
        os.unlink(self.p.settled)
        self.assertFalse(ks.first_setup_cut_short(self.p))                      # F39 removes k3s-settled only


class SettleUnitMayWriteTheRecord(unittest.TestCase):
    def test_unit_and_tmpfiles(self):
        with open(os.path.join(ROOT, "os/rootfs/layers/onemind/usr/lib/systemd/system/onemind-k3s-settle.service")) as f:
            unit = f.read()
        rw = [l for l in unit.splitlines() if l.startswith("ReadWritePaths=")]
        self.assertEqual(rw, ["ReadWritePaths=/data/onemind/firstboot -/data/onemind/k3s-recovery"])
        with open(os.path.join(ROOT, "os/rootfs/layers/onemind/usr/lib/tmpfiles.d/onemind-k3s-recovery.conf")) as f:
            tmp = f.read()
        self.assertIn("d /data/onemind/k3s-recovery 0700 root root -", tmp)


class DataMountedWithoutDelayedAllocation(unittest.TestCase):
    """/data never uses delayed allocation: with it a power cut leaves files whose metadata reached the disk but whose
    data did not (0-byte certificates, torn image binaries; VM 501 bug 1). The ext4-only boards say nodelalloc in their
    fstab. The x86 and cloud /data line is "auto" (ext4 before #152, btrfs since): an option the filesystem does not
    know makes the mount fail, so data-durable sets nodelalloc (ext4) or flushoncommit (btrfs) once the type is known."""
    EXT4_FSTABS = ("os/boards/rpi5/rootfs/etc/fstab", "os/boards/jetson-orin/rootfs/etc/onemind/jetson-fstab")
    AUTO_FSTAB = "os/rootfs/layers/base/etc/fstab"
    SCRIPT = os.path.join(ROOT, "os", "rootfs", "layers", "base", "usr", "lib", "onemind", "data-durable")
    DROPIN = os.path.join(ROOT, "os", "rootfs", "layers", "base", "usr", "lib", "systemd", "system",
                          "onemind-data-layout.service.d", "20-durable.conf")

    @staticmethod
    def data_line(rel):
        lines = [l.split() for l in open(os.path.join(ROOT, rel)) if l.strip() and not l.startswith("#")]
        data = [f for f in lines if len(f) >= 4 and f[1] == "/data"]
        return data

    def test_ext4_boards_have_nodelalloc_in_fstab(self):
        for rel in self.EXT4_FSTABS:
            data = self.data_line(rel)
            self.assertEqual(len(data), 1, rel)
            self.assertEqual(data[0][2], "ext4", rel)
            opts = data[0][3].split(",")
            self.assertIn("nodelalloc", opts, rel)
            self.assertNotIn("delalloc", opts, rel)
            self.assertFalse([o for o in opts if o.startswith("data=") and o != "data=ordered"], rel)

    def test_the_btrfs_board_has_no_ext4_only_option(self):
        lines = [l.split() for l in open(os.path.join(ROOT, "os/rootfs/layers/base/etc/fstab")) if l.strip() and not l.startswith("#")]
        data = [f for f in lines if len(f) >= 4 and f[1] == "/data"]
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0][2], "auto")
        self.assertNotIn("nodelalloc", data[0][3].split(","))

    def test_auto_line_carries_no_filesystem_specific_option(self):
        data = self.data_line(self.AUTO_FSTAB)
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0][2], "auto")
        opts = data[0][3].split(",")
        # btrfs refuses nodelalloc and ext4 refuses flushoncommit: either would leave /data unmounted on the other
        for o in ("nodelalloc", "delalloc", "flushoncommit", "noflushoncommit", "notreelog", "treelog"):
            self.assertNotIn(o, opts)
        self.assertFalse([o for o in opts if o.startswith("data=")])

    def test_data_layout_runs_it_before_the_folders_and_never_fails_the_boot(self):
        text = open(self.DROPIN).read()
        self.assertIn("ExecStartPre=-/usr/lib/onemind/data-durable /data", text)
        self.assertTrue(os.access(self.SCRIPT, os.X_OK))

    def run_script(self, fstype, opts, mount_rc=0):
        """data-durable with fake findmnt and mount on PATH; returns (exit code, output, mount's arguments or None)."""
        import subprocess
        with tempfile.TemporaryDirectory() as d:
            log = os.path.join(d, "mount.args")
            with open(os.path.join(d, "findmnt"), "w") as f:
                f.write("#!/bin/sh\ncase \"$*\" in *FSTYPE*) printf '%s\\n' \"$FAKE_FSTYPE\" ;; *OPTIONS*) printf '%s\\n' "
                        "\"$FAKE_OPTS\" ;; esac\n[ -n \"$FAKE_FSTYPE\" ]\n")
            with open(os.path.join(d, "mount"), "w") as f:
                f.write(f"#!/bin/sh\necho \"$*\" > {log}\nexit {mount_rc}\n")
            for n in ("findmnt", "mount"):
                os.chmod(os.path.join(d, n), 0o755)
            env = dict(os.environ, PATH=d + os.pathsep + "/usr/bin:/bin", FAKE_FSTYPE=fstype, FAKE_OPTS=opts)
            r = subprocess.run(["/bin/sh", self.SCRIPT, "/data"], env=env, capture_output=True, text=True, check=False)
            args = None
            if os.path.exists(log):
                with open(log) as f:
                    args = f.read().strip()
            return r.returncode, r.stdout + r.stderr, args

    def test_ext4_is_remounted_with_nodelalloc(self):
        rc, out, args = self.run_script("ext4", "rw,noatime")
        self.assertEqual((rc, args), (0, "-o remount,nodelalloc /data"), out)

    def test_btrfs_is_remounted_with_flushoncommit_and_no_tree_log(self):
        rc, out, args = self.run_script("btrfs", "rw,noatime,ssd,space_cache=v2,subvolid=256,subvol=/@")
        self.assertEqual((rc, args), (0, "-o remount,flushoncommit,notreelog /data"), out)

    def test_btrfs_gets_only_the_missing_option(self):
        """A box already remounted with flushoncommit (every box before CI run 47688869796's log-replay failure)
        gets notreelog, so an fsync never leaves a tree log that a power cut could make unreplayable."""
        rc, out, args = self.run_script("btrfs", "rw,noatime,flushoncommit,space_cache=v2,subvol=/@")
        self.assertEqual((rc, args), (0, "-o remount,notreelog /data"), out)
        rc, out, args = self.run_script("btrfs", "rw,noatime,notreelog,space_cache=v2,subvol=/@")
        self.assertEqual((rc, args), (0, "-o remount,flushoncommit /data"), out)

    def test_nothing_to_do_when_the_option_is_there_or_data_is_not_mounted(self):
        self.assertIsNone(self.run_script("ext4", "rw,noatime,nodelalloc")[2])
        self.assertIsNone(self.run_script("btrfs", "rw,notreelog,flushoncommit,subvol=/@")[2])
        self.assertIsNone(self.run_script("", "")[2])
        self.assertIsNone(self.run_script("xfs", "rw")[2])

    def test_a_failed_remount_only_logs(self):
        rc, out, args = self.run_script("btrfs", "rw", mount_rc=32)
        self.assertEqual(rc, 0)
        self.assertIn("could not remount", out)


class FirstbootUsesIt(unittest.TestCase):
    def test_firstboot_write_is_durable_and_atomic(self):
        import onemind_firstboot as fb
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "etc", "role")
            with mock.patch.object(fb.durable, "atomic_write", wraps=fb.durable.atomic_write) as aw:
                self.assertTrue(fb.write(path, "hub\n", 0o644))
                self.assertFalse(fb.write(path, "hub\n", 0o644))     # unchanged: nothing written again
            aw.assert_called_once()
            self.assertEqual(open(path).read(), "hub\n")

    def test_hub_starts_the_settle_unit_on_every_boot(self):
        import onemind_firstboot as fb
        self.assertIn("onemind-k3s-settle.service", fb.ROLE_UNITS["hub"])
        self.assertIn("onemind-k3s-settle.service", fb.LEGACY_ROLE_UNITS["hub"])
        for role in ("worker", "leaf"):
            self.assertNotIn("onemind-k3s-settle.service", fb.ROLE_UNITS[role])


if __name__ == "__main__":
    unittest.main()
