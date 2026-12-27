# SPDX-License-Identifier: Apache-2.0
"""k3s state that survives a power cut (VM 501 test 2026-11-25, bug 1; CRITERIA-FIRSTBOOT.md F26-F28 and F33; Refs #234).

What went wrong: k3s writes its first-start files (agent keys and certificates, the node password, the
server token, the containerd config) to /data without fsync (a call that forces data onto the disk). A power
cut in the first minute left them 0 bytes, k3s never started again, and on a committed slot the health gate
only alerts. Two fixes live here, both stdlib-only:

  settle   (onemind-k3s-settle.service, hub, first boot) keeps syncing /data while k3s starts, waits until
           k3s answers, syncs once more and records that the first setup is on disk (k3s-settled marker).
  recover  (ExecCondition of k3s.service, every start, hub only) finds damaged k3s state (empty or non-PEM
           certificates and keys, empty tokens, node password or config). The damaged state is moved aside,
           never deleted, and k3s makes it again. If only the agent's own files are damaged (its certificates,
           keys and kubeconfigs, which k3s asks its server for again at every start, and agent/etc), only those
           move and the cluster is kept. Owner data, apps' volumes (/data/k3s/storage, and /data/storage on
           btrfs), the image store (/data/k3s/agent/containerd) and the gateway's database (/data/onemind) are
           never touched. If the cluster state itself must be rebuilt and the datastore holds the owner's own
           workloads, or cannot be read (so nobody can say it holds none), nothing is moved: it logs, alerts,
           keeps k3s from starting (exit 3: systemd skips k3s, does not fail or restart it), so nothing opens
           or writes the old datastore, and waits for the owner to approve "Reset k3s state" in the rescue
           console (reset). A datastore that cannot be read is also copied into the quarantine folder first.
           Apps are not installed again by the reset: the owner installs them again, and their old volumes
           stay on the disk.

  settle   also repairs one thing recover never touches: the image store. A power cut while k3s unpacks its images
           can leave containerd's records naming a file that never reached the disk, and the OS's own pods (coredns)
           then stay in CreateContainerError for good (image run 47159585455, #1649). When a pod in the OS's own
           namespaces is stuck that way (or keeps dying of SIGSEGV, SIGBUS or SIGILL in CrashLoopBackOff: a binary the
           cut left half-written), settle removes ONLY the damaged images that k3s imports from its own
           read-only archive on the OS partition (/usr/lib/onemind/k3s-airgap-images.tar.zst, linked into
           /data/k3s/agent/images; such images carry k3s's pinned label) and restarts k3s once, which imports them
           again. Each image at most once per boot and at most 3 attempts per boot, recorded in last.json (or in
           images.json when last.json holds a k3s state repair of the same boot), never the whole store, never an image k3s cannot import again,
           never owner data or apps' volumes.
           Before removing the images it removes the damaged image's unpacked top layer from containerd's records,
           with the stopped containers and snapshots that hang on it: they would keep it listed, so the import would
           skip unpacking it again and the container would still fail ("failed to stat parent").
           The first setup counts as done only when the OS's pods are Ready with containers containerd runs now:
           after a power cut the API serves the pods' statuses from before the cut until the kubelet reports again.

  recover  (k3s.service's ExecCondition) also clears the image store once, before k3s's first start of a boot, on a
           hub whose first setup never completed (no k3s-settled and no k3s-settled-once, read before recover runs)
           although k3s did start before: a power cut in k3s's very first start can tear any number of unpacked
           images, and k3s imports and unpacks them all again from the OS's own copy. Only /data/k3s/agent/containerd;
           only with no owner workloads, no import cache and the OS's copy present; at most twice in all.

On the ext4 boards (rpi5, Jetson) /data is also mounted with nodelalloc (etc/fstab), so a file's data is on
the disk before the metadata that names it; x86's /data line is "auto" (btrfs, or ext4 from before it), and
data-durable remounts it with nodelalloc (ext4) or flushoncommit (btrfs) once the type is known. Repairing state
that is already damaged is a separate step (recover, rescue console).

  server   (ExecCondition of k3s.service) and
  agent    (ExecCondition of k3s-agent.service) pick the one k3s service this machine runs. The agent runs only on
           a worker that has /data/onemind/etc/k3s-agent.yaml; the server runs everywhere else (a leaf skips it by its
           own drop-in). Before the agent's first start, agent moves the worker's old server folder and the
           certificates that server signed to /data/onemind/k3s-recovery/. If an app lives in the old server, or
           nobody can tell, nothing is moved, neither service starts and the console says why.

  onemind-k3s-state settle | recover | reset | server | agent
"""
from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import os
import re
import shutil
import sqlite3
import stat
import subprocess
import sys
import tempfile
import time
import urllib.parse

# Namespaces the OS itself owns. A workload in any other namespace belongs to the owner (apps).
SYSTEM_NAMESPACES = frozenset({"kube-system", "kube-public", "kube-node-lease", "default", "onemind-system"})
WORKLOAD_KINDS = ("deployments", "statefulsets", "daemonsets", "cronjobs", "jobs", "persistentvolumeclaims")
SETTLE_TIMEOUT_S = 900
SETTLE_POLL_S = 2
SETTLE_GRACE_S = 5          # k3s keeps writing for a moment after its first setup looks done
REPEAT_LIMIT = 3            # automatic repairs inside REPEAT_WINDOW_S before the owner must decide
REPEAT_WINDOW_S = 3600
HOLD = 3                    # recover's exit code while it waits for the owner: ExecCondition skips k3s (not failed, no restart)
ROLES = ("hub", "worker", "leaf")
AGENT_FILES = (".crt", ".key", ".kubeconfig")   # directly under /data/k3s/agent: k3s asks its server for them at every start
COPY_SUFFIX = "-datastore-copy"                 # a copy of a datastore that could not be read; not a repair

# The image store (#1649). Only these waiting reasons, only with a message that names a missing file in the store.
IMAGE_STORE = "/data/k3s/agent/containerd/"
IMAGE_STUCK_REASONS = ("CreateContainerError", "ErrImagePull", "ImageInspectError")
IMAGE_MISSING_WORDS = ("no such file", "not found")
# A container of the OS's own that keeps dying of one of these signals right after a power cut in the first setup ran a
# torn binary: its unpacked image holds files the cut left half-written (VM 501 F13: coredns and helm SIGSEGV; image run
# 47268429206 F26: local-path-provisioner exit 139 in CrashLoopBackOff for 17 min). exit code = 128 + signal.
IMAGE_CRASH_CODES = {132: "SIGILL", 135: "SIGBUS", 139: "SIGSEGV"}
IMAGE_CHECK_EVERY_S = 10    # settle looks for stuck pods this often while it waits
IMAGE_STUCK_S = 30          # a pod must stay stuck this long (two looks) before the store is repaired
CTR_TIMEOUT_S = 60          # each `k3s ctr` call
RM_TIMEOUT_S = 180          # `images rm --sync` waits for containerd's garbage collection
# F-48 / F39 (CI run 47382456484): about 1 run in 5 the damaged top layer stayed listed after the repair (a snapshot
# rm refused while something still hung on it, for instance the kubelet's next container attempt, which containerd
# lists as a child for a moment before it rolls it back), k3s's import then skipped unpacking it and coredns kept
# failing with "failed to stat parent" while the record said repaired. The layers are dropped in a few passes, each
# on a fresh listing, and the repair never claims repaired while the top layer is still listed.
DROP_PASSES = 3
DROP_RETRY_S = 2
# settle hands an image a second time (once) when its pod still names the same unpacked snapshot this long after the
# first repair: k3s restarts and imports in that time, so the same snapshot then means the stale layer survived.
IMAGE_AGAIN_S = 120
_SNAPSHOT_NO = re.compile(r"snapshotter\.v1\.overlayfs/snapshots/(\d+)/")
K3S = "/usr/local/bin/k3s"
CONTAINERD_SOCK = "/run/k3s/containerd/containerd.sock"
K3S_PINNED = 'labels."io.cattle.k3s.pinned"==pinned'   # images k3s imported from its images folder (it re-imports them at every start)
IMAGE_ACTIONS = ("image-repairing", "image-repaired", "image-not-repaired")
# Bound on image repairs per boot. Each image is tried at most once per boot (damage found later in ANOTHER image, as
# in image run 47279017780 where coredns crashed first and local-path and helm later, still gets its turn), and at
# most this many attempts in all: k3s imports only a handful of images, every attempt restarts k3s once, and a boot
# that needs more than this has a problem a repair will not fix. It cannot loop: an image already tried this boot
# is never tried again, and the count only grows until the next boot.
IMAGE_REPAIRS_PER_BOOT = 3
# The image store reset before k3s starts (recover): a hub whose first setup was cut short (F26: the power cut 25 s
# into k3s's very first start, while it imports and unpacks its images) cannot trust any unpacked image, and waiting
# for each torn one to crash in turn does not fit the first setup's time. At most this many resets ever, until the
# first setup completes once; after that the reactive repair is the only one.
IMAGE_STORE_RESETS = 2
IMAGE_STORE_RESET = "image-store-reset"


class Paths:
    """Every path touched, under one root (tests point it at a temp dir)."""

    def __init__(self, root: str = "/"):
        j = lambda *p: os.path.join(root, *p)
        self.root = root
        self.k3s = j("data", "k3s")
        self.server = j("data", "k3s", "server")
        self.agent = j("data", "k3s", "agent")
        self.db = j("data", "k3s", "server", "db", "state.db")
        self.node_dir = j("data", "state", "etc-rancher-node")      # bind-mounted at /etc/rancher/node
        self.node_password = j("data", "state", "etc-rancher-node", "password")
        self.recovery = j("data", "onemind", "k3s-recovery")
        self.last = j("data", "onemind", "k3s-recovery", "last.json")
        # The image repair's record when last.json already holds a k3s state repair of this same boot (keeps it).
        self.images_last = j("data", "onemind", "k3s-recovery", "images.json")
        self.settled = j("data", "onemind", "firstboot", "k3s-settled")
        # Written with k3s-settled and never removed: the first setup completed at least once on this box. (A state
        # repair or F39 removes k3s-settled to make settle run again; this one stays.)
        self.settled_once = j("data", "onemind", "firstboot", "k3s-settled-once")
        self.store = j("data", "k3s", "agent", "containerd")           # containerd's root: images, snapshots, CRI state
        self.store_resets = j("data", "onemind", "k3s-recovery", "image-store-resets.json")
        self.airgap = j("usr", "lib", "onemind", "k3s-airgap-images.tar.zst")   # the OS's own copy (read-only slot)
        self.store_checked = j("run", "onemind", "k3s-store-checked")  # tmpfs: the check ran on this boot
        self.role = j("data", "onemind", "etc", "role")
        self.agent_config = j("data", "onemind", "etc", "k3s-agent.yaml")
        self.state = j("data", "onemind", "firstboot", "state.json")   # first boot's "done" mark; it names the role too
        self.kubeconfig = j("run", "k3s", "k3s.yaml")
        self.gw_kubeconfig = j("data", "onemind", "gateway", "kubeconfig")   # the gateway's ServiceAccount token for THIS cluster
        self.console = j("dev", "console")
        self.k3s_images = j("data", "k3s", "agent", "images")          # k3s imports every archive here at every start
        self.boot_id = j("proc", "sys", "kernel", "random", "boot_id")
        self.data = j("data")


# ------------------------------------------------------------------ durable writes
def fsync_dir(path: str) -> None:
    """fsync a directory: a rename or a new file is in the directory, which the file's own fsync does not cover."""
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def atomic_write(path: str, data: str | bytes, mode: int = 0o600, owner: tuple[int, int] | None = None) -> None:
    """Temp file in the same directory, fsync, rename over the target, fsync the directory. A power cut leaves
    the old file or the whole new one, and once this returns the new one is on the disk."""
    d = os.path.dirname(path) or "."
    os.makedirs(d, exist_ok=True)
    raw = data.encode("utf-8") if isinstance(data, str) else data
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".tmp-")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, mode)
        if owner:
            os.chown(tmp, *owner)
        os.replace(tmp, path)
        fsync_dir(d)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def sync_fs(path: str) -> bool:
    """syncfs(2) on the filesystem holding path: every dirty page of it, whoever wrote it (k3s included).
    Falls back to sync(2) (all filesystems) when syncfs is not available. Returns False if neither worked."""
    try:
        fd = os.open(path, os.O_RDONLY)
    except OSError:
        fd = -1
    try:
        if fd >= 0:
            libc = ctypes.CDLL(None, use_errno=True)
            if hasattr(libc, "syncfs") and libc.syncfs(fd) == 0:
                return True
    except (OSError, AttributeError):
        pass
    finally:
        if fd >= 0:
            os.close(fd)
    try:
        os.sync()
        return True
    except OSError:
        return False


# ------------------------------------------------------------------ what is k3s state
def _walk(top: str):
    for root, _dirs, files in os.walk(top):
        for f in files:
            yield os.path.join(root, f)


def k3s_files(p: Paths) -> list[str]:
    """The files k3s makes on its first start and needs to start again (the F26 definition, plus the rest of
    its credentials): tokens, certificates and keys, the credentials folder, the agent's kubeconfigs and
    config, and the node password."""
    out = [os.path.join(p.server, "token"), os.path.join(p.server, "agent-token")]
    for top in (os.path.join(p.server, "tls"), os.path.join(p.server, "cred"), os.path.join(p.agent, "etc")):
        out += sorted(_walk(top))
    try:
        for f in sorted(os.listdir(p.agent)):
            if f.endswith((".crt", ".key", ".kubeconfig")):
                out.append(os.path.join(p.agent, f))
    except OSError:
        pass
    out.append(p.node_password)
    return [f for f in out if os.path.isfile(f)]


def damaged(path: str) -> str | None:
    """Why this file is damaged, or None. Empty is the power-cut signature; a certificate or key that is not
    PEM text is a torn write."""
    try:
        size = os.path.getsize(path)
        if size == 0:
            return "empty"
        if path.endswith((".crt", ".key")):
            with open(path, "rb") as f:
                if f.read(11) != b"-----BEGIN ":
                    return "not PEM"
    except OSError as exc:
        return f"unreadable ({exc.strerror or exc})"
    return None


def find_damaged(p: Paths) -> list[tuple[str, str]]:
    return [(f, why) for f in k3s_files(p) if (why := damaged(f))]


def _size(path: str) -> int:
    try:
        return os.path.getsize(path)
    except OSError:
        return 0


def owner_workloads(p: Paths) -> tuple[str, list[str]]:
    """Does the datastore hold workloads the owner made (apps)? Returns ("none"|"found"|"unreadable", names).
    "none" only when there is nothing to read: no datastore, or an empty one with no write-ahead log (kine runs
    sqlite in WAL mode, so after a power cut the newest data can sit in state.db-wal while state.db is still
    empty). "unreadable" (sqlite could not open or query it, which after a power cut is not always corruption)
    means nobody can say there are no apps, so recover treats it like "found" and waits for the owner.
    Reads kine's table (k3s's sqlite store: one row per revision of each key; the newest row of a key decides
    whether it exists); read-only."""
    if not os.path.isfile(p.db) or (_size(p.db) == 0 and _size(p.db + "-wal") == 0):
        return "none", []
    if _size(p.db) == 0:
        # Never let sqlite open this one: opening an empty database with a write-ahead log, even read-only,
        # deletes the log (seen with Python's sqlite3), and the log is where the data is.
        return "unreadable", []
    likes = " OR ".join("name LIKE ?" for _ in WORKLOAD_KINDS)
    sql = (f"SELECT k.name FROM kine k JOIN (SELECT name, max(id) AS mid FROM kine WHERE {likes} GROUP BY name) m "
           "ON k.id = m.mid WHERE k.deleted = 0")
    try:
        con = sqlite3.connect("file:" + urllib.parse.quote(p.db) + "?mode=ro", uri=True, timeout=5)
        try:
            rows = [r[0] for r in con.execute(sql, [f"/registry/{k}/%" for k in WORKLOAD_KINDS])]
        finally:
            con.close()
    except sqlite3.Error:
        return "unreadable", []
    found = []
    for name in rows:
        parts = name.split("/")                        # "", "registry", kind, namespace, object
        if len(parts) >= 5 and parts[3] not in SYSTEM_NAMESPACES:
            found.append(name)
    return ("found" if found else "none"), sorted(found)


def _rel(p: Paths, path: str) -> str:
    return os.path.relpath(path, p.data)


def _agent_files(p: Paths) -> list[str]:
    try:
        return [os.path.join(p.agent, f) for f in sorted(os.listdir(p.agent)) if f.endswith(AGENT_FILES)]
    except OSError:
        return []


def agent_scope(p: Paths, bad: list[tuple[str, str]]) -> bool:
    """Is all the damage in the agent's own files? Those are agent/etc (k3s writes it again at every start) and the
    certificates, keys and kubeconfigs directly under /data/k3s/agent: at every start k3s's agent asks its own
    server for its certificates and the CA files again and rewrites the kubeconfigs, and makes a key that is missing
    (k3s pkg/agent/config: getHostFile, getKubeletClientCert, LoadOrGenerateKeyFile). The server's CA, tokens,
    node password and datastore are not among them, so the cluster is kept."""
    etc = os.path.join(p.agent, "etc")
    return bool(bad) and all(f.startswith(etc + os.sep) or (os.path.dirname(f) == p.agent and f.endswith(AGENT_FILES))
                             for f, _ in bad)


def move_set(p: Paths, bad: list[tuple[str, str]], force: bool) -> list[str]:
    """What to move aside. When all the damage is in the agent's own files (agent_scope), only the damaged part
    of them: agent/etc if a file in it is damaged, and the agent's certificates, keys and kubeconfigs together if
    one of them is (a new key needs new certificates; k3s asks for them again anyway). Anything else damaged
    (the server's certificates, tokens, the node password, credentials) means the whole generated state: they
    belong together (the certificates are signed by one CA, the node password is remembered by the datastore),
    so the PKI, credentials, tokens, node password and datastore all go. Never /data/k3s/storage (apps'
    volumes), /data/k3s/agent/containerd (image store), /data/k3s/data (k3s's own binaries), manifests (the unit
    copies them in at every start) or the gateway's database and the rest of /data/onemind. The one file taken
    from the gateway's folder is its kubeconfig: it holds a token and CA of the cluster that is being replaced,
    and onemind-gateway-kube.service writes a new one once k3s is back."""
    etc = os.path.join(p.agent, "etc")
    if not force and agent_scope(p, bad):
        paths = [etc] if any(f.startswith(etc + os.sep) for f, _ in bad) else []
        if any(not f.startswith(etc + os.sep) for f, _ in bad):
            paths += _agent_files(p)
        return [x for x in paths if os.path.lexists(x)]
    paths = [etc]
    paths += [os.path.join(p.server, d) for d in ("tls", "cred", "db")]
    paths += [os.path.join(p.server, f) for f in ("token", "agent-token")]
    paths += _agent_files(p)
    paths.append(p.node_password)
    paths.append(p.gw_kubeconfig)         # a credential of the old cluster, not the gateway's database: made again below
    return [x for x in paths if os.path.lexists(x)]


# ------------------------------------------------------------------ messages
def log(msg: str) -> None:
    print(f"onemind-k3s-state: {msg}", flush=True)


def console(p: Paths, msg: str) -> None:
    try:
        with open(p.console, "a") as c:
            c.write(msg + "\n")
    except OSError:
        pass


def say(p: Paths, msg: str) -> None:
    """Journal and console: this is the alert (the rescue console shows last.json as well)."""
    log(msg)
    console(p, msg)


def _record(p: Paths, rec: dict, path: str | None = None) -> None:
    """Write a record (last.json unless `path`), stamped with this boot's id so later steps of the same boot know it."""
    os.makedirs(p.recovery, mode=0o700, exist_ok=True)
    if "boot_id" not in rec:
        rec = {**rec, "boot_id": _boot_id(p)}
    atomic_write(path or p.last, json.dumps(rec, indent=2) + "\n", 0o600)


def _record_quietly(p: Paths, rec: dict, path: str | None = None) -> None:
    """For a decision to wait: a record that cannot be written (a full disk) must not turn "hold k3s" into an error,
    which would let k3s start on the state the owner has to decide about."""
    try:
        _record(p, rec, path)
    except OSError as exc:
        log(f"could not record the decision ({exc}); still waiting for the owner")


def _already(p: Paths, action: str, reason: str) -> bool:
    """recover runs at every k3s start (every boot, and every manual start): say a waiting state once, not every time."""
    try:
        with open(p.last, encoding="utf-8") as f:
            last = json.load(f)
    except (OSError, ValueError, UnicodeDecodeError):
        return False
    return isinstance(last, dict) and last.get("action") == action and last.get("reason") == reason


def _already_waiting(p: Paths, reason: str) -> bool:
    return _already(p, "needs-approval", reason)


def _recent_repairs(p: Paths, now: float) -> int:
    n = 0
    try:
        for d in os.listdir(p.recovery):
            full = os.path.join(p.recovery, d)
            if d.endswith(COPY_SUFFIX):                # a copy made while waiting for the owner, not a repair
                continue
            if os.path.isdir(full) and now - os.path.getmtime(full) < REPEAT_WINDOW_S:
                n += 1
    except OSError:
        pass
    return n


# ------------------------------------------------------------------ recover / reset
def _new_quarantine(p: Paths, stamp: str) -> str:
    """A folder of its own for this repair: two repairs in the same second never share (or rename into) one."""
    os.makedirs(p.recovery, mode=0o700, exist_ok=True)
    for n in range(100):
        qdir = os.path.join(p.recovery, stamp if n == 0 else f"{stamp}-{n}")
        try:
            os.mkdir(qdir, 0o700)
            return qdir
        except FileExistsError:
            continue
    raise OSError(f"no free quarantine folder for {stamp}")


def _read_role(path: str) -> str | None:
    try:
        with open(path, encoding="utf-8") as f:
            role = f.read().strip()
    except (OSError, UnicodeDecodeError):
        return None
    return role if role in ROLES else None


def _state_role(p: Paths) -> tuple[bool, str | None]:
    """(is the box configured, the role state.json names). state.json is first boot's "done" mark."""
    try:
        with open(p.state, encoding="utf-8") as f:
            st = json.load(f)
    except FileNotFoundError:
        return False, None
    except (OSError, ValueError, UnicodeDecodeError):
        return True, None                              # there, but damaged: the box was configured
    role = st.get("role") if isinstance(st, dict) else None
    return True, (role if role in ROLES else None)


def box_role(p: Paths) -> tuple[str | None, str]:
    """The box's role and where it came from: the role file, else state.json (a power cut can damage the role
    file too, and the box would then get no repair). ("", "unknown") when a configured box names no role
    anywhere; (None, "unconfigured") before first boot has configured the box (k3s runs then, with no role yet)."""
    role = _read_role(p.role)
    if role:
        return role, "role file"
    configured, role = _state_role(p)
    if role:
        return role, "state.json"
    return ("", "unknown") if configured else (None, "unconfigured")


def is_hub(p: Paths) -> bool:
    """Only a hub holds k3s's server state (datastore, PKI, tokens); workers and leaves are left alone."""
    return box_role(p)[0] == "hub"


def _role_unknown(p: Paths, now: float) -> None:
    """A configured box whose role file and state.json both name no role: nothing is checked, and that is said
    (once, not on every k3s start) so the owner learns why a damaged k3s is not repaired."""
    bad = find_damaged(p)
    reason = "the box's role could not be read (role file and state.json), so k3s state was not checked"
    log(f"{reason}; {len(bad)} damaged k3s file(s)")
    if _already(p, "not-checked", reason):
        return
    rec = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now)), "action": "not-checked", "reason": reason,
           "damaged": [{"file": _rel(p, f), "why": why} for f, why in bad]}
    try:
        _record(p, rec)
    except OSError as exc:
        log(f"could not record it: {exc}")
    console(p, f"ONEMIND-K3S-RECOVERY: NOT checked: {reason} ({len(bad)} damaged k3s file(s)). Restore "
               "/data/onemind/etc/role (hub, worker or leaf), or open the rescue console (port 7443)")


def copy_datastore(p: Paths, stamp: str) -> str | None:
    """Copy (never move) the datastore files (state.db, -wal, -shm) into a folder of their own under the quarantine,
    fsynced. Used when sqlite cannot read the datastore: whatever happens to the original before the owner decides,
    the copy keeps it as it was. Returns the folder relative to /data, or None if it could not be made (it is then
    removed again, so a full disk is not made fuller by half a copy)."""
    src_dir = os.path.dirname(p.db)
    names = [n for n in ("state.db", "state.db-wal", "state.db-shm") if os.path.isfile(os.path.join(src_dir, n))]
    if not names:
        return None
    qdir = None
    try:
        qdir = _new_quarantine(p, stamp + COPY_SUFFIX)
        dst_dir = os.path.join(qdir, _rel(p, src_dir))
        os.makedirs(dst_dir, mode=0o700)
        for n in names:
            dst = os.path.join(dst_dir, n)
            shutil.copyfile(os.path.join(src_dir, n), dst)
            os.chmod(dst, 0o600)
            fd = os.open(dst, os.O_RDONLY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        for d in (dst_dir, os.path.dirname(dst_dir), qdir, p.recovery):
            fsync_dir(d)
    except OSError as exc:
        log(f"could not copy the datastore into the quarantine folder: {exc}")
        if qdir:
            shutil.rmtree(qdir, ignore_errors=True)
        return None
    return _rel(p, qdir)


def start_followups(p: Paths) -> None:
    """After a repair k3s makes its state again: have settle sync it (its marker was removed) and have the
    gateway's kubeconfig made again if it was moved. Real box only."""
    if p.root == "/":
        for unit in ("onemind-k3s-settle.service", "onemind-gateway-kube.service"):
            subprocess.run(["systemctl", "start", "--no-block", unit], check=False)


def recover(p: Paths, force: bool = False, now: float | None = None) -> dict | None:
    """Repair damaged k3s state (see the module doc). Returns the record written, or None when nothing is
    damaged. force (the owner approved "Reset k3s state") moves the whole generated state even if nothing is
    detectably damaged or the owner has workloads in the datastore."""
    now = time.time() if now is None else now
    role, source = box_role(p)
    if role == "":
        _role_unknown(p, now)
        return None
    if role != "hub":
        return None
    bad = find_damaged(p)
    if not bad and not force:
        return None
    if source != "role file":
        log(f"the role file is missing or damaged; {source} says this box is a hub")
    scope = "agent" if not force and agent_scope(p, bad) else "cluster"
    # The datastore is only read when the cluster state would be rebuilt: an agent-only repair never touches it.
    wl_state, wl = owner_workloads(p) if scope == "cluster" else ("not needed", [])
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(now))
    rec = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now)),
           "damaged": [{"file": _rel(p, f), "why": why} for f, why in bad],
           "scope": scope, "datastore": wl_state, "owner_workloads": wl[:20]}
    moves = move_set(p, bad, force)
    held = "k3s is held (not started) until the owner decides, so nothing opens or writes the old datastore"
    if scope == "cluster" and not force and wl_state in ("found", "unreadable"):
        if wl_state == "found":
            reason = "the datastore holds the owner's apps, so the cluster state is not rebuilt automatically"
            why = "the owner's apps are in the cluster"
        else:
            reason = ("the datastore could not be read, so it may hold the owner's apps; the cluster state is not "
                      "rebuilt automatically")
            why = "the datastore could not be read to check for the owner's apps"
        rec.update(action="needs-approval", reason=reason)
        log(f"NOT repaired: {reason}; {held}")
        if _already_waiting(p, rec["reason"]):
            return rec
        if wl_state == "unreadable":
            copy = copy_datastore(p, stamp)            # never moved; the copy keeps it as it is now, whatever happens
            if copy:
                rec["datastore_copy"] = copy
        _record_quietly(p, rec)
        say(p, f"ONEMIND-K3S-RECOVERY: NOT repaired: {len(bad)} damaged k3s file(s) and {why}; {held}. Open the "
               "rescue console (port 7443) and approve \"Reset k3s state\"")
        return rec
    if not force and _recent_repairs(p, now) >= REPEAT_LIMIT:
        rec.update(action="needs-approval", reason=f"repaired {REPEAT_LIMIT} times in the last hour; something keeps "
                   "damaging the disk, so it waits for the owner")
        log(f"NOT repaired: {rec['reason']}; {held}")
        if _already_waiting(p, rec["reason"]):
            return rec
        _record_quietly(p, rec)
        say(p, f"ONEMIND-K3S-RECOVERY: NOT repaired: it was repaired several times in the last hour; {held}. Check "
               "the disk, then approve \"Reset k3s state\" in the rescue console (port 7443)")
        return rec
    qdir = _new_quarantine(p, stamp)
    moved = []
    # Written before the first move: a power cut or an error in the middle leaves a record of what was planned.
    rec.update(action="moving", quarantine=_rel(p, qdir), planned=[_rel(p, m) for m in moves], moved=moved)
    _record(p, rec)
    try:
        for src in moves:
            dst = os.path.join(qdir, _rel(p, src))
            os.makedirs(os.path.dirname(dst), mode=0o700, exist_ok=True)
            os.rename(src, dst)                       # same filesystem (/data): atomic, nothing is copied or lost
            moved.append(_rel(p, src))
    except OSError as exc:
        rec.update(action="partial", error=str(exc))
        _record(p, rec)
        sync_fs(p.data)
        say(p, f"ONEMIND-K3S-RECOVERY: repair stopped half-way ({exc}): {len(moved)} of {len(moves)} item(s) moved "
               f"to /data/{_rel(p, qdir)}; nothing was deleted. Approve \"Reset k3s state\" in the rescue console "
               "(port 7443) to finish it")
        return rec
    rec.pop("planned", None)
    try:
        os.unlink(p.settled)                           # settle must run again and sync what k3s writes next
    except OSError:
        pass
    for d in {os.path.dirname(x) for x in moves} | {qdir, p.recovery}:
        try:
            fsync_dir(d)
        except OSError:
            pass
    rec.update(action="reset" if force else "repaired", quarantine=_rel(p, qdir), moved=moved)
    _record(p, rec)
    sync_fs(p.data)
    start_followups(p)
    verb = "reset (owner approved)" if force else "repaired"
    what = "k3s state (the agent's own files only; the cluster and its apps are kept)" if scope == "agent" else "k3s state"
    apps = (" Apps that ran in k3s must be installed again; their old volumes stay in /data/k3s/storage."
            if force else "")
    say(p, f"ONEMIND-K3S-RECOVERY: {verb} {what}: {len(moved)} item(s) moved to /data/{_rel(p, qdir)}; k3s makes them "
           f"again. The owner's data, the apps' volumes and the gateway database were not touched.{apps}")
    return rec


# ------------------------------------------------------------------ settle
def _fresh(status: dict, running: set[str]) -> bool:
    """The pod's containers run in containerd now (on this boot): every container status names a container ID whose
    task containerd lists as RUNNING. A Ready=True left in the datastore from before a power cut names containers
    of the last boot, whose tasks are gone, until the kubelet reports again."""
    ids = [(cs or {}).get("containerID") or "" for cs in status.get("containerStatuses") or []]
    return bool(ids) and all(i and i.split("://", 1)[-1] in running for i in ids)


def system_pods_ready(pods: dict, running: set[str] | None = None) -> bool:
    """k3s's first setup is done when the OS's own pods (coredns, local-path, onemind-core, the helm jobs) have
    started: at least one of them, every one either Ready or finished (Succeeded). Owners' apps never count.
    With `running` (the IDs of the containers containerd runs now), a Ready pod counts only when its containers
    are among them: after a power cut the API serves the pods' statuses from before the cut (Ready=True) until the
    kubelet reports again, and a pod stuck on a damaged image store must not count as started (F39, #1649)."""
    seen = 0
    for pod in pods.get("items", []):
        if pod.get("metadata", {}).get("namespace") not in SYSTEM_NAMESPACES:
            continue
        seen += 1
        status = pod.get("status", {})
        if status.get("phase") == "Succeeded":
            continue
        if not any(c.get("type") == "Ready" and c.get("status") == "True" for c in status.get("conditions", [])):
            return False
        if running is not None and not _fresh(status, running):
            return False
    return seen > 0


def running_containers(run=None) -> set[str] | None:
    """IDs of the containers whose task containerd runs now (`k3s ctr -n k8s.io tasks ls`, STATUS RUNNING); None
    when containerd cannot be asked. Tasks do not survive a reboot, so these all started on this boot."""
    r = _ctr(run or subprocess.run, ["tasks", "ls"], CTR_TIMEOUT_S)
    if r is None or r.returncode != 0:
        return None
    out = r.stdout if isinstance(r.stdout, str) else (r.stdout or b"").decode("utf-8", "replace")
    return {parts[0] for parts in (line.split() for line in out.splitlines()[1:]) if len(parts) >= 3 and parts[2] == "RUNNING"}


def k3s_ready(p: Paths) -> bool:
    """k3s answers and its first setup has finished: the API is ready and the OS's own pods are up (their images are
    unpacked and started, which is the last thing k3s writes in bulk on a new box). Read-only."""
    if not os.path.exists(p.kubeconfig):
        return False
    k = ["/usr/local/bin/k3s", "kubectl", "--kubeconfig", p.kubeconfig, "--request-timeout=5s"]
    if subprocess.run(k + ["get", "--raw=/readyz"], capture_output=True, check=False).returncode != 0:
        return False
    r = subprocess.run(k + ["get", "pods", "-A", "-o", "json"], capture_output=True, check=False)
    if r.returncode != 0:
        return False
    try:
        pods = json.loads(r.stdout)
    except ValueError:
        return False
    if not system_pods_ready(pods):
        return False
    running = running_containers()
    if running is None:
        # containerd cannot be asked: judge by the API alone, as before (never stricter than k3s can show)
        log("first setup: containerd's task list could not be read; judging by the pods' statuses alone")
        return True
    return system_pods_ready(pods, running)


# ------------------------------------------------------------------ image store (#1649)
def get_pods(p: Paths, run=subprocess.run) -> dict | None:
    """Every pod as kubectl's JSON, or None when k3s does not answer. Read-only, bounded."""
    if not os.path.exists(p.kubeconfig):
        return None
    try:
        r = run([K3S, "kubectl", "--kubeconfig", p.kubeconfig, "--request-timeout=10s", "get", "pods", "-A", "-o", "json"],
                capture_output=True, check=False, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode != 0:
        return None
    try:
        pods = json.loads(r.stdout)
    except (ValueError, TypeError):
        return None
    return pods if isinstance(pods, dict) else None


def stuck_image_pods(pods: dict | None) -> list[dict]:
    """Containers of the OS's own pods stuck on a damaged image store: waiting with CreateContainerError (or
    ErrImagePull, ImageInspectError) and a message naming a missing file under /data/k3s/agent/containerd; or in
    CrashLoopBackOff after dying of SIGSEGV, SIGBUS or SIGILL (a torn binary in the unpacked image). Owners' apps never
    count, and neither does any other error or exit code. settle only looks during the first setup, and the repair
    only ever removes images k3s imports again from the OS's own copy."""
    out = []
    for pod in (pods or {}).get("items", []) or []:
        meta = pod.get("metadata", {}) or {}
        ns = meta.get("namespace")
        if ns not in SYSTEM_NAMESPACES:
            continue
        status = pod.get("status", {}) or {}
        for cs in (status.get("initContainerStatuses") or []) + (status.get("containerStatuses") or []):
            waiting = ((cs or {}).get("state") or {}).get("waiting") or {}
            reason, msg = waiting.get("reason") or "", waiting.get("message") or ""
            last = (((cs or {}).get("lastState") or {}).get("terminated") or {})
            code = last.get("exitCode")
            missing = (reason in IMAGE_STUCK_REASONS and IMAGE_STORE in msg
                       and any(w in msg.lower() for w in IMAGE_MISSING_WORDS))
            torn = reason == "CrashLoopBackOff" and code in IMAGE_CRASH_CODES
            if torn:
                msg = f"died of {IMAGE_CRASH_CODES[code]} (exit {code}) again and again: {msg}"
            if missing or torn:
                out.append({"pod": f"{ns}/{meta.get('name', '?')}", "container": cs.get("name", "?"),
                            "image": cs.get("image", ""), "reason": reason, "message": msg[:300]})
    return out


def normalize_ref(image: str) -> str:
    """A pod's image as containerd names it: rancher/x:1 -> docker.io/rancher/x:1, busybox -> docker.io/library/busybox."""
    if not image:
        return ""
    first, _, rest = image.partition("/")
    if not rest:
        return "docker.io/library/" + image
    if "." in first or ":" in first or first == "localhost":
        return image
    return "docker.io/" + image


_CHECK_ROW = re.compile(r"^(\S+)\s+(\S+)\s+(sha256:[0-9a-f]{64})\s+(complete|incomplete|unavailable|error)\b(.*)$")


def parse_images_check(out: str) -> list[dict]:
    """Rows of `ctr images check`: REF TYPE DIGEST STATUS SIZE UNPACKED, where STATUS is "complete (n/m)",
    "incomplete (n/m)", "unavailable (n/?)" or "error". "Not unpacked" is normal for an imported image (containerd
    unpacks it when a container first needs it), so only STATUS decides."""
    rows = []
    for line in (out or "").splitlines():
        m = _CHECK_ROW.match(line.strip())
        if m:
            rows.append({"ref": m.group(1), "digest": m.group(3), "status": m.group(4),
                         "detail": m.group(5).strip()[:80]})
    return rows


def _ctr(run, args: list[str], timeout: int):
    """`k3s ctr` in containerd's k8s.io namespace (where k3s and the kubelet keep their images); None if it could not run."""
    try:
        return run([K3S, "ctr", "--address", CONTAINERD_SOCK, "-n", "k8s.io", *args],
                   capture_output=True, text=True, check=False, timeout=timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        log(f"image store: k3s ctr {' '.join(args[:2])} could not run: {exc}")
        return None


def _json_of(r) -> dict:
    """A ctr call's JSON output as a dict ({} when it failed or printed something else)."""
    if r is None or r.returncode != 0:
        return {}
    try:
        d = json.loads(r.stdout)
    except (ValueError, TypeError):
        return {}
    return d if isinstance(d, dict) else {}


def _content(run, digest: str) -> dict:
    return _json_of(_ctr(run, ["content", "get", digest], CTR_TIMEOUT_S)) if digest else {}


def image_chain_ids(run, digest: str, machine: str | None = None) -> list[str]:
    """The chain IDs of an image's layers, bottom first (the keys of its unpacked snapshots), from the image's index
    or manifest `digest`: the config's rootfs.diff_ids folded as containerd does (chain = sha256(chain + " " + id))."""
    m = _content(run, digest)
    if m and "manifests" in m:
        arch = {"x86_64": "amd64", "aarch64": "arm64"}.get(machine or os.uname().machine, "")
        pick = [x.get("digest") for x in m.get("manifests") or []
                if (x.get("platform") or {}).get("architecture") == arch and (x.get("platform") or {}).get("os") == "linux"]
        m = _content(run, pick[0] or "") if pick else {}
    cfg = _content(run, (m.get("config") or {}).get("digest") or "")
    diffs = (cfg.get("rootfs") or {}).get("diff_ids") or []
    chains = []
    for d in diffs:
        chains.append(d if not chains else "sha256:" + hashlib.sha256(f"{chains[-1]} {d}".encode()).hexdigest())
    return chains


def _snapshot_tree(run) -> dict[str, list[str]] | None:
    """children of every snapshot (`ctr snapshots ls`: KEY PARENT KIND; a base layer has no PARENT)."""
    r = _ctr(run, ["snapshots", "ls"], CTR_TIMEOUT_S)
    if r is None or r.returncode != 0:
        return None
    kids: dict[str, list[str]] = {}
    for line in (r.stdout or "").splitlines()[1:]:
        parts = line.split()
        if len(parts) == 3:
            kids.setdefault(parts[1], []).append(parts[0])
        if len(parts) in (2, 3):
            kids.setdefault(parts[0], [])
    return kids


def _below(kids: dict[str, list[str]], top: str) -> list[str]:
    """`top` and every snapshot that hangs on it, leaves first (a snapshot with children cannot be removed)."""
    order, todo = [], [top]
    while todo:
        k = todo.pop()
        order.append(k)
        todo.extend(kids.get(k, []))
    return order[::-1]


def image_chains(run, digests: set[str]) -> list[list[str]]:
    """The unpacked chain (base first) of each image digest that containerd can still describe."""
    return [c for c in (image_chain_ids(run, d) for d in sorted(digests)) if c]


def _err(r) -> str:
    return "could not run" if r is None else ((r.stderr or r.stdout or "").strip()[:160] or f"exit {r.returncode}")


def drop_unpacked(run, chains: list[list[str]], sleep=None) -> dict:
    """Remove the damaged images' unpacked top layer from containerd's records, with whatever hangs on it.

    The power cut (or F39) leaves containerd's records listing a snapshot whose folder is gone. Removing the image
    is not enough (image run on bb3242f78): the stopped containers of an earlier boot keep snapshots whose parent is
    that layer, so garbage collection keeps it, k3s's import sees the layer as unpacked and skips it, and creating
    the container fails again with "failed to stat parent". So: the containers whose snapshot hangs on the layer
    and have no running task are removed (`ctr containers rm`, with their own snapshot), then the snapshots left
    on it and the layer itself (`ctr snapshots rm`, leaves first). Then the image's lower layers, top down, while
    nothing else hangs on them (the folder lost may be a lower one); the first layer another image shares stops it
    (containerd refuses to remove a snapshot with children). Never a running container or its snapshot.

    `chains` are the images' chain ids (image_chains), passed in so a second call after `images rm` still knows
    them. Up to DROP_PASSES passes, each on a fresh listing (F-48: a refused rm left the top layer listed). Returns
    what was removed, every refusal (`errors`, with ctr's own words) and the top layers still listed afterwards
    (`left`, with what hangs on them; `held_by_running` when a running container keeps it, which proves its folder
    is there). `listed` is False when the snapshot list could not be read at the end."""
    sleep = sleep or time.sleep
    out = {"chain_ids": [], "containers": [], "snapshots": [], "errors": [], "left": [], "listed": True}
    chains = [c for c in chains if c]
    tops = [c[-1] for c in chains]
    kids = _snapshot_tree(run) if tops else None
    if not tops or kids is None:
        log(f"image store: unpacked layers not looked at (chain ids {tops}, snapshot list {'ok' if kids else 'missing'})")
        out["listed"] = kids is not None or not tops
        return out
    out["chain_ids"] = [t for t in tops if t in kids]
    running = running_containers(run) or set()

    def error(op: str, key: str, why: str) -> None:
        log(f"image store: ctr {op} {key[:24]}: {why}")
        if len(out["errors"]) < 20:
            out["errors"].append({"op": op, "key": key, "error": why})

    def rm_snapshot(k: str) -> bool:
        if k in running:
            error("snapshots rm", k, "kept: a running container's snapshot")
            return False
        rm = _ctr(run, ["snapshots", "rm", k], CTR_TIMEOUT_S)
        if rm is not None and rm.returncode == 0:
            out["snapshots"].append(k)
            return True
        why = _err(rm)
        if "not found" in why.lower():          # gone already (garbage collection, or a rolled back attempt)
            return True
        error("snapshots rm", k, why)
        return False

    for n in range(DROP_PASSES):
        present = [t for t in tops if t in kids]
        if not present:
            break
        doomed = {k for t in present for k in _below(kids, t)}
        r = _ctr(run, ["containers", "ls", "-q"], CTR_TIMEOUT_S)
        for cid in ((r.stdout or "").split() if r is not None and r.returncode == 0 else []):
            if cid in running or cid in out["containers"]:
                continue
            info = _json_of(_ctr(run, ["containers", "info", cid], CTR_TIMEOUT_S))
            if info.get("SnapshotKey") in doomed:
                rm = _ctr(run, ["containers", "rm", cid], CTR_TIMEOUT_S)
                if rm is not None and rm.returncode == 0:
                    out["containers"].append(cid)
                else:
                    error("containers rm", cid, _err(rm))
        kids = _snapshot_tree(run) or kids      # the containers took their own snapshots with them
        for chain in chains:
            if chain[-1] not in kids:
                continue
            if not all([rm_snapshot(k) for k in _below(kids, chain[-1])]):
                continue                        # something still hangs on the top layer: leave the lower ones
            for k in reversed(chain[:-1]):
                if k not in kids or [c for c in kids[k] if c not in out["snapshots"]] or not rm_snapshot(k):
                    break                       # another image shares it from here down: kept
        after = _snapshot_tree(run)
        if after is None:
            out["listed"] = False
            log("image store: the snapshot list could not be read after removing the unpacked layers")
            break
        kids = after
        left = [t for t in tops if t in kids]
        if not left or all(set(_below(kids, t)) & running for t in left):
            break                               # clean, or kept by a running container (its folder is there)
        if n + 1 < DROP_PASSES:
            log(f"image store: {len(left)} damaged top layer(s) still listed after pass {n + 1}; trying again")
            sleep(DROP_RETRY_S)
    if out["listed"]:
        out["left"] = [{"key": t, "children": kids.get(t, [])[:10], "held_by_running": bool(set(_below(kids, t)) & running)}
                       for t in tops if t in kids]
    return out


def _boot_id(p: Paths) -> str:
    try:
        with open(p.boot_id, encoding="utf-8") as f:
            return f.read().strip()
    except (OSError, UnicodeDecodeError):
        return ""


def _last_record(p: Paths) -> dict:
    try:
        with open(p.last, encoding="utf-8") as f:
            last = json.load(f)
    except (OSError, ValueError, UnicodeDecodeError):
        return {}
    return last if isinstance(last, dict) else {}


def _read_record(path: str) -> dict:
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError, UnicodeDecodeError):
        return {}
    return d if isinstance(d, dict) else {}


def _image_record_this_boot(p: Paths, boot: str) -> dict:
    """The latest image record of this boot in last.json or images.json ({} if none). Each record carries the
    boot's running totals."""
    best: dict = {}
    for path in (p.last, p.images_last):
        r = _read_record(path)
        if boot and r.get("boot_id") == boot and r.get("action") in IMAGE_ACTIONS:
            if int(r.get("attempt") or 1) >= int(best.get("attempt") or 0):
                best = r
    return best


def image_repairs_this_boot(p: Paths, boot: str) -> tuple[int, set[str]]:
    """(attempts so far on this boot, image references already tried on this boot), from the latest image record of
    this boot in last.json or images.json. Each record carries the boot's running totals."""
    best = _image_record_this_boot(p, boot)
    if not best:
        return 0, set()
    tried = set(best.get("tried_this_boot") or []) | set(best.get("removed") or []) | set(best.get("planned") or [])
    return int(best.get("attempt") or 1), tried


def image_repair_tried_this_boot(p: Paths, boot: str) -> bool:
    """The per-boot bound is used up (IMAGE_REPAIRS_PER_BOOT attempts)."""
    return image_repairs_this_boot(p, boot)[0] >= IMAGE_REPAIRS_PER_BOOT


def repair_image_store(p: Paths, stuck: list[dict], run=subprocess.run, now: float | None = None,
                       again: bool = False) -> dict | None:
    """Remove the damaged images among those k3s imports from its own archive, and restart k3s so it imports them
    again. Each image at most once per boot, at most IMAGE_REPAIRS_PER_BOOT attempts per boot. Returns the record
    written, or None when the stuck pods' images were all tried on this boot already or the bound is used up.
    The record goes to last.json, or to images.json when last.json holds a k3s state repair of this same boot (so
    that record, which the owner and F33 read, is not overwritten).

    Damaged means `ctr images check` says the image is not complete (a blob its records name is gone). If every image
    checks complete but a stuck pod's own image is one k3s imports, that image is the damaged one (its unpacked files
    are gone, which images check does not see). Nothing is removed when the check cannot run, when k3s keeps an
    import cache (it would then not import the image again), or when the image is not one k3s imports itself.

    k3s is restarted only when the damaged images' unpacked top layers are proven gone from containerd's records
    after the image is removed (F-48): a top layer still listed would be skipped by the import, so the record then
    says image-not-repaired and names what holds the layer. again=True (settle, when a pod still names the same
    unpacked snapshot after its image was repaired): images already tried on this boot get one more attempt each,
    with the chains the earlier attempt recorded, inside the same per-boot bound."""
    now = time.time() if now is None else now
    boot = _boot_id(p)
    attempts, tried = image_repairs_this_boot(p, boot)
    earlier = _image_record_this_boot(p, boot)
    retried = set(earlier.get("retried_this_boot") or [])
    if attempts >= IMAGE_REPAIRS_PER_BOOT:
        log(f"image store: {attempts} repairs on this boot already; not again (at most {IMAGE_REPAIRS_PER_BOOT} per boot)")
        return None
    if again:
        stuck = [s for s in stuck if normalize_ref(s.get("image", "")) in tried - retried]
        if not stuck:
            log("image store: the stuck pods' images were not repaired on this boot or were tried again already")
            return None
    else:
        stuck = [s for s in stuck if normalize_ref(s.get("image", "")) not in tried]
        if not stuck:
            log("image store: the stuck pods' images were already repaired on this boot; not again (once per image)")
            return None
    prev = _last_record(p)
    state_this_boot = (bool(boot) and prev.get("boot_id") == boot
                       and prev.get("action") not in (None, IMAGE_STORE_RESET, *IMAGE_ACTIONS))
    target = p.images_last if state_this_boot else p.last
    rec = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now)), "action": "image-repairing", "boot_id": boot,
           "scope": "images", "attempt": attempts + 1, "tried_this_boot": sorted(tried), "stuck_pods": stuck[:10]}
    again_refs = ({normalize_ref(s.get("image", "")) for s in stuck} - {""}) if again else set()
    if retried or again_refs:
        rec["retried_this_boot"] = sorted(retried | again_refs)
    if prev.get("action"):
        rec["previous"] = {"action": prev.get("action"), "at": prev.get("at")}

    def save(quiet: bool = True) -> None:
        (_record_quietly if quiet else _record)(p, rec, target)

    def not_repaired(reason: str) -> dict:
        rec.update(action="image-not-repaired", reason=reason)
        save()
        say(p, f"ONEMIND-K3S-IMAGES: NOT repaired: {reason}. Stuck: {', '.join(s['pod'] for s in stuck[:3])}")
        return rec

    # Written before anything else: a crash or a power cut in the middle still counts as this boot's attempt.
    try:
        save(quiet=False)
    except OSError as exc:
        log(f"image store: could not write the record ({exc}); nothing is removed without one")
        return None
    cache = os.path.join(p.k3s_images, ".cache.json")
    if _size(cache) > 0:
        return not_repaired("k3s keeps an image import cache (/data/k3s/agent/images/.cache.json), so it would not "
                            "import a removed image again")
    r = _ctr(run, ["images", "check", K3S_PINNED], CTR_TIMEOUT_S)
    rows = parse_images_check(r.stdout if r is not None else "")
    if r is None or (not rows and r.returncode != 0):
        why = "could not run" if r is None else f"failed ({(r.stderr or '').strip()[:160]})"
        return not_repaired(f"containerd's image check {why}; the image store is left as it is")
    by_digest: dict[str, list[str]] = {}
    for row in rows:
        by_digest.setdefault(row["digest"], []).append(row["ref"])
    bad = {row["digest"] for row in rows if row["status"] != "complete"}
    found_by = "images check"
    # The stuck pods' own images (only those k3s imports) too: a torn unpacked file or a lost snapshot folder is
    # invisible to images check, so another image being incomplete must not hide the stuck pod's own.
    wanted = {normalize_ref(s.get("image", "")) for s in stuck} - {""}
    own = {row["digest"] for row in rows if row["ref"] in wanted} - bad
    if own:
        found_by = "images check and stuck pod's own image" if bad else "stuck pod's own image"
        bad |= own
    prior: list[list[str]] = []
    if again:
        # Only the images handed in again (one more time each), and the chains the earlier attempt recorded: the
        # image itself may be gone already (removed, not imported again yet), its stale top layer still listed.
        bad = {row["digest"] for row in rows if row["ref"] in again_refs}
        prior = [c for c in (earlier.get("chains") or []) if isinstance(c, list) and c]
        found_by = "the same unpacked snapshot after the repair"
    else:
        bad = {d for d in bad if not set(by_digest.get(d, [])) & tried}   # once per image per boot
    rec["incomplete"] = [{"ref": row["ref"], "status": f"{row['status']} {row['detail']}".strip()}
                         for row in rows if row["status"] != "complete"][:20]
    if not bad and not prior:
        if again:
            return not_repaired("the image tried again is neither in the image store nor in the earlier record")
        return not_repaired("every image k3s imports checks complete and the stuck pods' images are not among them")
    refs = sorted(ref for d in bad for ref in by_digest.get(d, []))
    # k3s must come back to import them again: check that systemd answers before removing anything.
    try:
        ok = run(["systemctl", "is-active", "k3s.service"], capture_output=True, text=True, check=False, timeout=30)
    except (OSError, subprocess.SubprocessError) as exc:
        ok = None
        log(f"image store: systemctl could not run: {exc}")
    if ok is None or (ok.stdout or "").strip() not in ("active", "activating", "reloading"):
        return not_repaired("k3s could not be confirmed running, so it could not be restarted to import the images again")
    chains = image_chains(run, bad)
    chains += [c for c in prior if c not in chains]
    rec.update(found_by=found_by, planned=refs, tried_this_boot=sorted(tried | set(refs)), chains=chains[:10])
    save()
    rec["unpacked_removed"] = drop_unpacked(run, chains)
    removed: list[str] = []
    rm = None
    if refs:
        rm = _ctr(run, ["images", "rm", "--sync", *refs], RM_TIMEOUT_S)
        printed = set((rm.stdout if rm is not None else "").split())
        removed = [ref for ref in refs if ref in printed]
    rec.pop("planned", None)
    rec.update(removed=removed, failed=[ref for ref in refs if ref not in removed])
    if refs and not removed:
        why = "could not run" if rm is None else (rm.stderr or "").strip()[:160]
        return not_repaired(f"could not remove the damaged image(s) {', '.join(refs[:3])} ({why})")
    # Again after the image is gone (F-48): garbage collection or a refused rm may have left the top layer listed,
    # and k3s's import would skip unpacking a layer it finds listed. Never restart (and claim repaired) while it is.
    after = drop_unpacked(run, chains)
    rec["unpacked_after_rm"] = after
    held = [x for x in after["left"] if not x["held_by_running"]]
    if held:
        x = held[0]
        errs = [e["error"] for e in rec["unpacked_removed"]["errors"] + after["errors"]
                if e["key"] in (x["key"], *x["children"])]
        rec["blocked_by"] = {"key": x["key"], "children": x["children"], "errors": errs[:5]}
        return not_repaired(f"the damaged unpacked layer {x['key'][:19]} is still listed after removing the image "
                            f"(held by {', '.join(c[:19] for c in x['children'][:3]) or 'nothing listed'}"
                            f"{'; ' + errs[-1] if errs else ''}), so k3s would not unpack it again; k3s not restarted")
    try:
        rs = run(["systemctl", "restart", "--no-block", "k3s.service"], capture_output=True, text=True, check=False,
                 timeout=30)
        restarted = rs.returncode == 0
    except (OSError, subprocess.SubprocessError) as exc:
        restarted = False
        log(f"image store: systemctl restart could not run: {exc}")
    rec.update(action="image-repaired" if restarted else "image-not-repaired", restarted=restarted)
    if not restarted:
        rec["reason"] = "the damaged images were removed but k3s did not restart; restart it to import them again"
    save()
    names = ", ".join(removed[:3]) + (f" and {len(removed) - 3} more" if len(removed) > 3 else "")
    names = names or "none left to remove; their stale unpacked layers were dropped"
    if restarted:
        say(p, f"ONEMIND-K3S-IMAGES: repaired the image store: removed {len(removed)} damaged image(s) ({names}, found by "
               f"{found_by}); k3s restarted to import them again from the OS's own copy. The owner's data and the "
               "apps' volumes were not touched")
    else:
        say(p, f"ONEMIND-K3S-IMAGES: NOT repaired: removed {names} but k3s did not restart; run systemctl restart k3s")
    return rec


def snapshot_named(msg: str) -> str:
    """The overlayfs snapshot number a stuck container's message names ("" if none): .../snapshots/<N>/..."""
    m = _SNAPSHOT_NO.search(msg or "")
    return m.group(1) if m else ""


def settle(p: Paths, timeout: int = SETTLE_TIMEOUT_S, sleep=time.sleep, ready=None, sync=None, stuck=None,
           repair=None, repair_again=None) -> int:
    """First boot's last step for k3s. Hub only, once: sync /data every few seconds while k3s starts (so a power
    cut loses seconds of its work, not the whole first start), wait until its first setup is done (API ready and
    the OS's own pods up), sync again, check its files, and only then write the marker that says the first setup
    is on the disk. While it waits, an OS pod that stays stuck on a missing image-store file gets the image store
    repaired (repair_image_store: each image once per boot, a few attempts at most). If a repaired image's pod
    still names the same unpacked snapshot IMAGE_AGAIN_S later (F-48: the stale layer survived), the image is
    handed in once more (repair_image_store again=True), still inside the per-boot bound."""
    ready = ready or (lambda: k3s_ready(p))
    sync = sync or (lambda: sync_fs(p.data))
    stuck = stuck or (lambda: stuck_image_pods(get_pods(p)))
    repair = repair or (lambda pods: repair_image_store(p, pods))
    repair_again = repair_again or (lambda pods: repair_image_store(p, pods, again=True))
    if os.path.exists(p.settled):
        return 0
    if not is_hub(p):
        return 0
    waited = 0
    stuck_since = None
    offered: set[str] = set()   # images handed to the repair by this settle run: each once (the repair bounds the boot)
    offered_at: dict[str, tuple[int, str]] = {}   # image -> (when it was handed in, the snapshot its pod named then)
    again_done: set[str] = set()                  # images handed in a second time: at most once each
    while waited < timeout:
        sync()
        if ready():
            sleep(SETTLE_GRACE_S)
            sync()
            bad = find_damaged(p)
            if bad:
                say(p, f"ONEMIND-FIRSTBOOT: k3s is up but {len(bad)} of its files are damaged ({_rel(p, bad[0][0])}: "
                       f"{bad[0][1]}); the next start repairs them")
                return 1
            stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()) + "\n"
            atomic_write(p.settled, stamp, 0o644)
            if not os.path.exists(p.settled_once):
                atomic_write(p.settled_once, stamp, 0o644)
            say(p, "ONEMIND-FIRSTBOOT: k3s finished its first setup and /data is synced (a power cut is safe now)")
            return 0
        if waited % IMAGE_CHECK_EVERY_S == 0:
            ref = lambda s: normalize_ref(s.get("image", ""))   # noqa: E731
            try:
                seen = stuck()
                pods = [s for s in seen if ref(s) not in offered]
                again = [s for s in seen if ref(s) in offered_at and ref(s) not in again_done
                         and waited - offered_at[ref(s)][0] >= IMAGE_AGAIN_S
                         and snapshot_named(s.get("message", "")) == offered_at[ref(s)][1] != ""]
            except Exception as exc:  # noqa: BLE001  (looking must never end the wait)
                log(f"image store: could not look at the pods: {exc}")
                pods, again = [], []
            cand = pods + again
            if not cand:
                stuck_since = None
            elif stuck_since is None:
                stuck_since = waited
                log(f"image store: {cand[0]['pod']} is stuck ({cand[0]['reason']}: {cand[0]['message'][:160]}); "
                    f"repairing if it still is in {IMAGE_STUCK_S} s")
            elif waited - stuck_since >= IMAGE_STUCK_S:
                for s in pods:
                    offered_at.setdefault(ref(s), (waited, snapshot_named(s.get("message", ""))))
                offered |= {ref(s) for s in pods}
                again_done |= {ref(s) for s in again}
                stuck_since = None
                for fn, group in ((repair, pods), (repair_again, again)):
                    if not group:
                        continue
                    try:
                        fn(group)
                    except Exception as exc:  # noqa: BLE001  (a repair that fails must not end the wait)
                        say(p, f"ONEMIND-K3S-IMAGES: could not repair the image store: {exc}")
        sleep(SETTLE_POLL_S)
        waited += SETTLE_POLL_S
    sync()
    say(p, f"ONEMIND-FIRSTBOOT: k3s did not finish its first setup within {timeout} s; /data is synced, first setup "
           "not marked done")
    return 1


# ------------------------------------------------------------------ reset (owner approved)
def reset(p: Paths) -> int:
    """The rescue console's approved "Reset k3s state": stop k3s, move the whole generated state aside, start it."""
    subprocess.run(["systemctl", "stop", "k3s.service"], check=False)
    try:
        rec = recover(p, force=True)
    finally:
        subprocess.run(["systemctl", "start", "--no-block", "k3s.service"], check=False)
    return 0 if rec else 1


# ------------------------------------------------------------------ image store reset (first setup cut short)
def _dir_has_entries(path: str) -> bool:
    try:
        with os.scandir(path) as it:
            return any(True for _ in it)
    except OSError:
        return False


def first_setup_cut_short(p: Paths) -> bool:
    """The first setup never completed on this box (no k3s-settled, no k3s-settled-once) and k3s did start before
    (its containerd store is there and not empty). Read before recover runs: recover itself may remove k3s-settled."""
    if os.path.exists(p.settled_once):
        return False
    if os.path.exists(p.settled):
        return False
    return _dir_has_entries(p.store)


def remember_settled(p: Paths) -> None:
    """Boxes that completed their first setup before k3s-settled-once existed: k3s-settled proves it."""
    if os.path.exists(p.settled) and not os.path.exists(p.settled_once):
        try:
            atomic_write(p.settled_once, "from k3s-settled\n", 0o644)
        except OSError as exc:
            log(f"could not write k3s-settled-once: {exc}")


def reset_image_store(p: Paths, cut_short: bool, now: float | None = None) -> dict | None:
    """Before k3s's first start on this boot, on a hub whose first setup was cut short: move containerd's store
    (/data/k3s/agent/containerd: images, unpacked layers, containers, the CRI's sandbox state; nothing else) aside
    and delete it, so k3s imports and unpacks every image again from the OS's own copy. Returns the record, or None.

    Only: a hub; once per boot, and only at the boot's first k3s start (a marker in /run; a k3s restart later in the
    boot, such as the image repair's, never resets); the first setup never completed (cut_short, read before
    recover); no owner workloads in the datastore ("none", not "found" or "unreadable"); k3s keeps no import cache
    and the OS's copy is there (else k3s could not import again); at most IMAGE_STORE_RESETS times in all. Never
    /data/k3s/server (datastore, token), /data/k3s/storage (volumes), the agent's certificates and kubeconfigs,
    /data/k3s/agent/images, the node identity or owner data."""
    now = time.time() if now is None else now
    try:
        if os.path.exists(p.store_checked):
            return None
        os.makedirs(os.path.dirname(p.store_checked), exist_ok=True)
        with open(p.store_checked, "w", encoding="ascii") as f:
            f.write("1\n")
    except OSError as exc:
        log(f"image store reset: no per-boot marker ({exc}); not resetting")
        return None
    if not cut_short or not is_hub(p):
        return None
    why = None
    workloads, names = owner_workloads(p)
    if workloads != "none":
        why = f"the datastore's owner workloads are {workloads} ({', '.join(names[:3])})"
    elif _size(os.path.join(p.k3s_images, ".cache.json")) > 0:
        why = "k3s keeps an image import cache, so it would not import the images again"
    elif _size(p.airgap) <= 0:
        why = "the OS's own copy of the images is missing"
    prior = _read_record(p.store_resets)
    count = int(prior.get("count") or 0)
    if why is None and count >= IMAGE_STORE_RESETS:
        why = f"already reset {count} times without the first setup completing"
    if why is not None:
        log(f"image store reset: not done: {why}")
        return None
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(now))
    aside = f"{p.store}.stale-{stamp}"
    boot = _boot_id(p)
    rec = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now)), "action": IMAGE_STORE_RESET, "boot_id": boot,
           "scope": "images", "reason": "the first setup was cut short before it completed; unpacked images cannot be "
           "trusted", "removed": [_rel(p, p.store)], "count": count + 1}
    prev = _last_record(p)
    if prev.get("action"):
        rec["previous"] = {"action": prev.get("action"), "at": prev.get("at")}
    state_this_boot = bool(boot) and prev.get("boot_id") == boot and prev.get("action") not in (None, IMAGE_STORE_RESET, *IMAGE_ACTIONS)
    target = p.images_last if state_this_boot else p.last
    try:
        os.makedirs(p.recovery, mode=0o700, exist_ok=True)
        atomic_write(p.store_resets, json.dumps({"count": count + 1, "last": rec["at"]}) + "\n", 0o600)
        _record(p, rec, target)
        os.rename(p.store, aside)                    # one step: a cut now leaves a clean start, not half a store
        fsync_dir(os.path.dirname(p.store))
    except OSError as exc:
        log(f"image store reset: could not move the store aside: {exc}")
        return None
    for d in [aside] + [os.path.join(p.agent, n) for n in os.listdir(p.agent) if n.startswith("containerd.stale-")]:
        shutil.rmtree(d, ignore_errors=True)
    say(p, "ONEMIND-K3S-IMAGES: cleared the image store before k3s starts: the first setup was cut short, so k3s imports "
           "and unpacks its images again from the OS's own copy. The cluster, the owner's data and the apps' volumes "
           "were not touched")
    return rec


CONFIG_UID = 0


def _mode(path: str) -> int:
    """Only absence means absent. Permission and disk errors must hold the switch."""
    try:
        return os.lstat(path).st_mode
    except FileNotFoundError:
        return 0


def retire_server(p: Paths) -> None:
    """The server directory is the last rename, so its presence means work remains.
    Each retry records and moves just what is left. Never resume from paths in a record."""
    for path in (p.k3s, p.server, os.path.dirname(p.db), p.agent, p.recovery):
        mode = _mode(path)
        if mode and not stat.S_ISDIR(mode):
            raise ValueError("unexpected directory layout")
    if not _mode(p.server):
        return
    if _mode(p.kubeconfig):
        raise ValueError("the server ran this boot, restart the machine")
    for path in (p.db, p.db + "-wal", p.db + "-shm"):
        mode = _mode(path)
        if mode and not stat.S_ISREG(mode):
            raise ValueError("unreadable datastore")
    if not _mode(p.db) and _mode(p.db + "-wal"):
        raise ValueError("unreadable datastore with an orphan write-ahead log")
    state, _ = owner_workloads(p)
    if state != "none":
        raise ValueError("the server holds apps" if state == "found" else "unreadable datastore")

    # Same generated credentials as move_set, but keep the node password and
    # move the whole server. A failed directory listing must never mean empty.
    names = sorted(os.listdir(p.agent)) if _mode(p.agent) else []
    moves = [os.path.join(p.agent, n) for n in names if n.endswith(AGENT_FILES) or n == "etc"]
    moves.append(p.server)
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    qdir = _new_quarantine(p, stamp)
    rec = {"action": "worker-changeover", "at": stamp, "quarantine": _rel(p, qdir),
           "planned": [_rel(p, src) for src in moves]}
    _record(p, rec, os.path.join(qdir, "record.json"))
    _record(p, rec)
    fsync_dir(os.path.dirname(p.recovery))
    for src in moves:
        dst = os.path.join(qdir, _rel(p, src))
        os.makedirs(os.path.dirname(dst), mode=0o700, exist_ok=True)
        os.rename(src, dst)
        fsync_dir(os.path.dirname(dst))
        fsync_dir(os.path.dirname(src))
        fsync_dir(os.path.join(qdir, "k3s"))
        fsync_dir(qdir)


def select_k3s(p: Paths, agent: bool) -> int:
    """Both ExecConditions consult the same switch. Unsafe settings start neither."""
    try:
        selected = _read_role(p.role) == "worker" and bool(_mode(p.agent_config))
        if not agent:
            return HOLD if selected else 0
        if not selected:
            return HOLD
        cfg = os.lstat(p.agent_config)
        if (not stat.S_ISREG(cfg.st_mode) or cfg.st_uid != CONFIG_UID or
                stat.S_IMODE(cfg.st_mode) != 0o600 or not cfg.st_size):
            raise ValueError("expected a nonempty root-owned 0600 agent file")
        retire_server(p)
        return 0
    except (OSError, ValueError) as exc:
        say(p, f"ONEMIND-K3S: not started: {exc}")
        return HOLD


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="onemind-k3s-state", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=os.environ.get("ONEMIND_FIRSTBOOT_ROOT", "/"))
    ap.add_argument("cmd", choices=("settle", "recover", "reset", "server", "agent"))
    a = ap.parse_args(argv)
    p = Paths(a.root)
    if a.cmd in ("server", "agent"):
        return select_k3s(p, a.cmd == "agent")
    if a.cmd == "recover":
        # ExecCondition of k3s.service: 0 starts k3s, HOLD (3) skips it while the owner decides. Anything that goes
        # wrong here returns 0: a repair that could not run must never keep k3s down by itself.
        try:
            remember_settled(p)
            cut_short = first_setup_cut_short(p)      # before recover, which may remove k3s-settled
        except Exception:  # noqa: BLE001
            cut_short = False
        try:
            rec = recover(p)
        except Exception as exc:  # noqa: BLE001
            try:
                say(p, f"ONEMIND-K3S-RECOVERY: could not repair: {exc}")
            except Exception:  # noqa: BLE001
                pass
            return 0
        if rec and rec.get("action") == "needs-approval":
            return HOLD
        try:
            reset_image_store(p, cut_short)
        except Exception as exc:  # noqa: BLE001  (never keeps k3s down)
            log(f"image store reset: could not run: {exc}")
        return 0
    return {"settle": settle, "reset": reset}[a.cmd](p)


if __name__ == "__main__":
    sys.exit(main())
