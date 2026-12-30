#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""OneMind QEMU battery (brief 30 B13 item 1; D-B1.6). Port of
research-output/evidence/lab/rauc-1152/scripts/run-tests.py, parameterised by board.
Criteria: test/qemu/CRITERIA.md (pre-registered; never edited to make a result pass).

Boots the board's test disk under QEMU with user-mode networking (restrict=on: no route out; one
forwarded port to the guest's :8080 for the off-box check) and an i6300esb watchdog, drives the
serial console, runs T1..T11 (+ TC1 on cloud boards), then TD1..TD3 (test/qemu/CRITERIA-DATAFAIL.md)
when --upto is T5 or later; with the same condition TN0..TN2 (CRITERIA-NAS.md, nasmount.py) right after T1.
The fixtures' boot route (slotstate.py; GRUB, or the signed-UKI route of CRITERIA.md section 5) says where the slot
state is read and how many trial boots a new slot gets.
Power cut = SIGKILL of the QEMU process. Runs in the tools container (QEMU + firmware pinned):

  python3 -I run-tests.py --board x86_64-efi --fixtures DIR --log serial.log [--upto T5] [--results r.json]
                         [--datafail after|skip|only] [--release-leg updates|stale-ready|datafail]

--datafail (CRITERIA-DATAFAIL.md section 5): `after` (the default, section 1) runs TD1..TD3 after the last test the
run selected, on the same disk and VM. Only image.yml's pull_request and merge_group runs split them: `skip` there runs
everything except TD1..TD3, and `only`, the separate datafail leg, runs T0 and T1 and then TD1..TD3, nothing else.
"""
import argparse, importlib.util, json, os, platform, re, shutil, subprocess, sys, threading, time
import urllib.error, urllib.request

_ff = importlib.util.spec_from_file_location("failfast", os.path.join(os.path.dirname(os.path.abspath(__file__)), "failfast.py"))
failfast = importlib.util.module_from_spec(_ff)
_ff.loader.exec_module(failfast)
_nas = importlib.util.spec_from_file_location("nasmount", os.path.join(os.path.dirname(os.path.abspath(__file__)), "nasmount.py"))
nasmount = importlib.util.module_from_spec(_nas)
_nas.loader.exec_module(nasmount)
_ss = importlib.util.spec_from_file_location("slotstate", os.path.join(os.path.dirname(os.path.abspath(__file__)), "slotstate.py"))
slotstate = importlib.util.module_from_spec(_ss)
_ss.loader.exec_module(slotstate)

ANSI = re.compile(rb"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b\[[0-9;?]*[A-Za-z]|\x1b[()][0-9A-B]|\r")
# Escape sequences that can sit in front of a command's first output line on the serial console.
# Ubuntu 26.04's systemd (shell integration) emits an OSC 3008 context mark "ESC ] 3008;start=...;cwd=/root ESC \"
# right before the output, which put "rauc v1.15.2" behind it and broke every "^name" match (#283).
# Debian 13's systemd does not emit it, so the Debian leg is unchanged.
ESC_SEQ = re.compile(r"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b?\[\?[0-9;]*[A-Za-z]|\x1b\[[0-9;]*[A-Za-z]")


def strip_escapes(text):
    return ESC_SEQ.sub("", text)
# The version stops at whitespace or ";": the fell-back line reads "version=2; slot B (v2) marked bad ...".
GATE = r"HEALTH-GATE: \S+ RESULT (\S+) slot=(\w) version=([^\s;]+)([^\n]*)"
ENV = slotstate.GRUB.env_cmd      # GRUB route; harnesses read the fixtures' route with slot_env(vm)
# First boot shows the owner token and the boot menu password on the screen only, never on a serial console, unless
# the machine booted with this systemd credential (rv7 OS-03, CRITERIA-FIRSTBOOT.md section 34). The battery reads
# them from the serial log, so every test VM opts in; the image itself is booted unmodified.
SECRETS_SERIAL = ["-smbios", "type=11,value=io.systemd.credential:onemind.secrets-serial=yes"]
# Those secrets reach the harness (VM.buf, in memory) but never its log file: every line written to the serial log has
# them, and any secret the harness registered (VM.secret), replaced (issue #2384: the R530 lab runs keep serial.log raw;
# CI's trim-log.sh masks only the owner token line). The values a secret line shows are also masked wherever they recur,
# for example in a command the harness typed.
SECRET_LINE = re.compile(r"ONEMIND OWNER TOKEN: (\S+)|ONEMIND BOOT MENU PASSWORD \([^)]*\): (\S+)|ONEMIND SETUP CODE: (\S+)")
SECRET_MIN = 6           # shorter values are never masked (they would mask unrelated text)
PENDING_MAX = 65536      # a line longer than this without a newline is written (masked) as it is


def redact(line, known):
    """The line with every known secret, and every secret it shows itself (added to known), replaced."""
    for m in SECRET_LINE.finditer(line):
        known.update(v for v in m.groups() if v and len(v) >= SECRET_MIN)
    for v in sorted(known, key=len, reverse=True):
        line = line.replace(v, "<secret>")
    return line


# A block of data the harness reads but the log does not keep (firstboot.py: the compositor's picture, base64).
QUIET_BEGIN, QUIET_END = "== QUIET BEGIN", "== QUIET END"


def log_lines(pending, text, known, flush=False, quiet=None):
    """(text to write to the log, new pending): only whole lines are written, masked, so a secret split between two
    reads is still masked; the rest waits for its newline (or for flush, at the end). quiet ([bool], kept by the
    caller): lines from a QUIET_BEGIN line to its QUIET_END line are left out, with one line saying so."""
    quiet = [False] if quiet is None else quiet
    pending += text
    cut = pending.rfind("\n") + 1
    if flush or len(pending) - cut > PENDING_MAX:
        cut = len(pending)
    out = []
    for line in pending[:cut].splitlines(keepends=True):
        word = line.strip()
        if quiet[0]:
            if word == QUIET_END:
                quiet[0] = False
            continue
        if word == QUIET_BEGIN:
            quiet[0] = True
            out.append("<data block not logged>\n")
            continue
        out.append(redact(line, known))
    return "".join(out), pending[cut:]
B = "/run/onemind-test/bundles"
ORDER = ["T1", "TC1", "T2", "T11", "T3", "T4", "T5", "T6", "T7", "T8", "T9", "T10"]
DATAFAIL_MODES = ("after", "skip", "only")   # CRITERIA-DATAFAIL.md sections 1 and 5; `after` is section 1
DATAFAIL_CASES = ("TD1", "TD2", "TD3")


def plan(upto, datafail):
    """Which parts of the battery run: (want(test id), NAS step, data-failure tests). Section 1 order for `after`;
    section 5 for `skip` (no TD) and `only` (T0, T1, then TD1..TD3)."""
    if datafail not in DATAFAIL_MODES:
        raise ValueError(f"unknown --datafail {datafail!r}; one of {DATAFAIL_MODES}")
    u = ORDER.index(upto)
    to_t5 = u >= ORDER.index("T5")
    if datafail == "only":
        if not to_t5:
            raise ValueError("--datafail only needs --upto T5 or later (TD1..TD3 run only then)")
        return (lambda t: t == "T1"), False, True
    return (lambda t: ORDER.index(t) <= u), to_t5, to_t5 and datafail == "after"


# --release-leg (CRITERIA.md section 13): one of the three legs of the release run's battery. battery_legs.py RELEASE_LEGS
# names its cases; the leg fails unless it recorded exactly those, each once. Without it nothing changes.
_bl = importlib.util.spec_from_file_location("battery_legs", os.path.join(os.path.dirname(os.path.abspath(__file__)), "battery_legs.py"))
battery_legs = importlib.util.module_from_spec(_bl)
_bl.loader.exec_module(battery_legs)


def release_plan(leg, upto, datafail):
    """plan() for one leg of the release run (CRITERIA.md section 13), from its case list in battery_legs.py."""
    if (upto, datafail) != ("T5", "after"):
        raise ValueError("--release-leg needs --upto T5 and no --datafail split")
    cases = battery_legs.release_cases(leg)
    return (lambda t: t in cases), "TN0" in cases, "TD1" in cases


def datafail_complete(results):
    """Section 5: the datafail leg passes only when it recorded TD1, TD2 and TD3, each exactly once."""
    ids = [r["test"] for r in results]
    return all(ids.count(c) == 1 for c in DATAFAIL_CASES)
# Data disk failure (CRITERIA-DATAFAIL.md): the GPT name the box mounts /data by, and the renamed one.
DATA_LABEL, DETACHED = "onemind-data", "onemind-data-detached"
RECOV = r"ONEMIND-RECOVERY: entered slot=(\w) version=(\S+) reason=(\S+) decision=(\S+)"
FWD = int(os.environ.get("ONEMIND_QEMU_FWD_PORT", "18080"))   # host 127.0.0.1:FWD -> guest :8080

BOARDS = {  # QEMU settings per board (CRITERIA.md §3 item 6)
    "x86_64-efi": dict(qemu="qemu-system-x86_64", machine="q35", arch="x86_64", console="ttyS0",
                       code="/usr/share/OVMF/OVMF_CODE_4M.fd", vars="/usr/share/OVMF/OVMF_VARS_4M.fd"),
    "vm": dict(qemu="qemu-system-x86_64", machine="q35", arch="x86_64", console="ttyS0",
               code="/usr/share/OVMF/OVMF_CODE_4M.fd", vars="/usr/share/OVMF/OVMF_VARS_4M.fd"),
    "vm-do": dict(qemu="qemu-system-x86_64", machine="q35", arch="x86_64", console="ttyS0",
                  code=None, vars=None),   # SeaBIOS: QEMU's default firmware, no pflash
    "arm64-efi": dict(qemu="qemu-system-aarch64", machine="virt", arch="aarch64", console="ttyAMA0",
                      code="/usr/share/AAVMF/AAVMF_CODE.fd", vars="/usr/share/AAVMF/AAVMF_VARS.fd"),
}
BOARDS["x86_64-efi-rt"] = dict(BOARDS["x86_64-efi"], smp="4,sockets=1,cores=4,threads=1")


envkv = slotstate.grub_env      # GRUB-route reading, kept for callers that parse grubenv text themselves


def slot_env(vm):
    """The slot state of the running guest on the fixtures' route, as sorted KEY=VALUE lines (A_OK, A_TRY, B_OK,
    B_TRY, ORDER): grubenv on GRUB, firmware boot entries on the signed-UKI route (CRITERIA.md section 5)."""
    return vm.route.env(vm)


def accel_for(cfg):
    if os.environ.get("ONEMIND_QEMU_ACCEL"):      # local debugging only, e.g. "hvf" on a Mac
        return os.environ["ONEMIND_QEMU_ACCEL"], "host"
    host = {"x86_64": "x86_64", "amd64": "x86_64", "aarch64": "aarch64", "arm64": "aarch64"}.get(platform.machine())
    if host == cfg["arch"] and os.access("/dev/kvm", os.R_OK | os.W_OK):
        return "kvm", "host"
    return "tcg,thread=multi", "max"


class VM:
    def __init__(self, board, fx, log, workdir):
        self.cfg, self.fx, self.logf = dict(BOARDS[board]), fx, log
        self.board = board
        for k in ("code", "vars"):                 # local debugging only: firmware outside the container
            if os.environ.get(f"ONEMIND_FW_{k.upper()}"):
                self.cfg[k] = os.environ[f"ONEMIND_FW_{k.upper()}"]
        self.buf, self.pos, self.lock, self.proc = "", 0, threading.Lock(), None
        self.secrets, self._pending, self._quiet = set(), "", [False]   # never written to the log (redact)
        self.route = slotstate.for_fixtures(fx)   # where slot state lives and how many trial boots a slot gets
        self.accel, self.cpu = accel_for(self.cfg)
        # Opt-in fail-fast (failfast.py): the boot harnesses set it; the T-battery must not (T6/T7 panic on purpose).
        self.failfast, self._watch = False, failfast.Watch()
        self.vars = None
        self.fwd = FWD                  # host port forwarded to the guest :8080 (firewall.py runs two VMs)
        self.extra_args = []            # more QEMU arguments, passed once (firewall.py/wizard.py: a socket link NIC; dataenc.py: a TPM)
        self.nic_extra = ""             # appended to the user NIC's options (updatesigned.py: a guestfwd to the host's channel server)
        if self.cfg["vars"]:
            self.vars = os.path.join(workdir, "VARS.fd")
            shutil.copy(self.cfg["vars"], self.vars)

    def start(self):
        c = self.cfg
        cmd = [c["qemu"], "-machine", c["machine"], "-accel", self.accel, "-cpu", self.cpu,
               "-smp", c.get("smp", "4"), "-m", os.environ.get("ONEMIND_QEMU_MEM", "3072"),
               "-nodefaults", "-display", "none", "-vga", "none",
               "-nic", f"user,model=virtio-net-pci,restrict=on,hostfwd=tcp:127.0.0.1:{self.fwd}-:8080{self.nic_extra}",
               "-device", "i6300esb", "-action", "watchdog=reset"]
        cmd += self.extra_args + SECRETS_SERIAL
        if c["code"]:
            cmd += ["-drive", f"if=pflash,format=raw,readonly=on,file={c['code']}",
                    "-drive", f"if=pflash,format=raw,file={self.vars}"]
        cmd += ["-drive", f"if=virtio,format=raw,cache=writeback,file={self.fx}/disk.img",
                "-drive", f"if=virtio,format=raw,readonly=on,file={self.fx}/bundles.img"]
        if os.path.exists(f"{self.fx}/seed.img"):
            cmd += ["-drive", f"if=virtio,format=raw,readonly=on,file={self.fx}/seed.img"]
        cmd += ["-serial", "stdio", "-monitor", "none"]
        self.mark(f"QEMU START {' '.join(cmd)}")
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, bufsize=0)
        threading.Thread(target=self._reader, daemon=True).start()

    def secret(self, value):
        """A value the harness made (a password, a key) that the serial echo must never write to the log."""
        if value and len(value) >= SECRET_MIN:
            with self.lock:
                self.secrets.add(value)

    def _reader(self):
        while True:
            b = self.proc.stdout.read(4096)
            t = ANSI.sub(b"", b).decode("utf-8", "replace") if b else ""
            with self.lock:
                self.buf += t
                out, self._pending = log_lines(self._pending, t, self.secrets, flush=not b, quiet=self._quiet)
            self.logf.write(out); self.logf.flush()
            if not b:
                break

    def mark(self, msg):
        line = f"\n##### [{time.strftime('%H:%M:%S')}] {msg}\n"
        with self.lock:
            line = redact(line, self.secrets)
        self.logf.write(line); self.logf.flush(); print(line.strip(), flush=True)

    def here(self):
        with self.lock:
            return len(self.buf)

    def since(self, i):
        with self.lock:
            return self.buf[i:]

    def expect(self, pattern, timeout):
        rx, end = re.compile(pattern), time.time() + timeout
        while time.time() < end:
            with self.lock:
                m = rx.search(self.buf, self.pos)
                if m:
                    self.pos = m.end()
                    return m
                fatal = self._watch.check(self.buf) if self.failfast else None
            if fatal:
                raise RuntimeError(f"fatal sign on the console while waiting for {pattern!r}: {fatal}")
            if self.proc.poll() is not None:
                raise RuntimeError(f"QEMU exited (rc={self.proc.returncode}) while waiting for {pattern!r}")
            time.sleep(0.2)
        raise TimeoutError(f"timeout {timeout}s waiting for {pattern!r}")

    def send(self, s):
        self.proc.stdin.write((s + "\n").encode()); self.proc.stdin.flush()

    def run(self, cmd, timeout=180):
        start = self.here()
        self.send(f"{cmd}; echo __R''C=$?__")
        m = self.expect(r"__RC=(\d+)__", timeout)
        with self.lock:
            out = self.buf[start:m.start()]
        # Escape fragments split across serial reads survive ANSI stripping (lab deviation 4).
        return int(m.group(1)), strip_escapes(out)

    def expect_line(self, pattern, timeout, eol_timeout=30):
        """expect(), but only once the matched serial line is complete (#324).

        The reader hands over whatever the pipe holds, so a match can fire while its line is still
        arriving and a trailing group such as decision=(\\S+) is cut short ('fell-back' read as 'f').
        Wait for the newline after the match, then match the same pattern again from the same start."""
        m = self.expect(pattern, timeout)
        rx, end = re.compile(pattern), time.time() + eol_timeout
        while time.time() < end:
            with self.lock:
                if "\n" in self.buf[m.end():]:
                    break
            time.sleep(0.05)
        with self.lock:
            whole = rx.match(self.buf, m.start())
            if whole:
                self.pos = max(self.pos, whole.end())
        return whole or m

    def wait_gate(self, timeout=1800, since=None):
        """The next gate RESULT line. With since (a here() mark taken before the reboot), a RESULT line that is
        already complete anywhere after that mark counts: the gate and the first-boot "already configured" line
        start at the same time and print in either order, so a test that first waits for the second one must not
        then wait for a first one that has already gone by (found on F3 and B2, 2026-11-25)."""
        if since is not None:
            with self.lock:
                m = re.compile(GATE).search(self.buf, since)
                done = bool(m) and "\n" in self.buf[m.end():]
                if done:
                    self.pos = max(self.pos, m.end())
            if done:
                self.last_gate = m.group(0)
                return m.group(1), m.group(2), m.group(3)
        m = self.expect_line(GATE, timeout)
        self.last_gate = m.group(0)
        return m.group(1), m.group(2), m.group(3)

    def shell_ready(self):
        time.sleep(2); self.send("")
        # Any host name: F13 renames the box (P-05) and F3 then reboots into the new name.
        self.expect(r"root@[a-z0-9-]+:~# ", 300)
        self.run("bind 'set enable-bracketed-paste off' 2>/dev/null; stty cols 200; export SYSTEMD_PAGER= SYSTEMD_COLORS=0 KUBECONFIG=/run/k3s/k3s.yaml")
        self.run("mkdir -p /run/onemind-test && (mountpoint -q /run/onemind-test || "
                 "mount -o ro /dev/disk/by-label/onemind-test /run/onemind-test)")

    def kill(self):
        self.mark("POWER CUT: SIGKILL qemu")
        self.proc.kill(); self.proc.wait()

    def restart(self, tag):
        self.mark(tag); self.buf, self.pos = "", 0; self.start()

    def poweroff(self):
        self.send("systemctl poweroff")
        try:
            self.proc.wait(240)
        except subprocess.TimeoutExpired:
            self.proc.kill(); self.proc.wait()
        self.mark("QEMU EXIT (poweroff)")


RESULTS = []


def record(tid, ok, detail, reported_only=None):
    """reported_only: why this BLOCKED is reported without failing the exit status (CRITERIA.md section 7, T4d only)."""
    verdict = ok if isinstance(ok, str) else ("PASS" if ok else "FAIL")
    r = {"test": tid, "verdict": verdict, "detail": detail}
    if reported_only:
        assert verdict == "BLOCKED", "only a BLOCKED verdict can be reported without failing the battery"
        r["reported_only"] = reported_only
    RESULTS.append(r)
    print(f"===> {tid}: {verdict} {detail}" + (f" [reported only: {reported_only}]" if reported_only else ""), flush=True)


def exit_ok(results):
    """The battery's exit status (CRITERIA.md section 7): every verdict PASS or OBSERVED, or a BLOCKED marked reported-only."""
    return bool(results) and all(r["verdict"] in ("PASS", "OBSERVED") or (r["verdict"] == "BLOCKED" and r.get("reported_only"))
                                 for r in results)


def state(vm, tag):
    """Log the box's state for the record and return its slot state (slot_env)."""
    vm.run("echo '--- state:" + tag + "'; grep ONEMIND_VERSION /usr/lib/os-release; " + vm.route.env_cmd +
           "; rauc status 2>&1 | grep -E 'Booted from|boot status|rootfs\\.[01]'; "
           "cat /data/onemind/pending 2>/dev/null || echo 'pending: none'; "
           "k3s kubectl get pods -A --no-headers 2>&1 | head -8")
    return slot_env(vm)


def booted(vm):
    """(slot, version) the guest booted: rauc.slot= on the kernel command line (GRUB and the signed UKIs both set it)."""
    _, o = vm.run("echo \"SLOT=$(sed -n 's/.*rauc\\.slot=\\([AB]\\).*/\\1/p' /proc/cmdline)\"; . /usr/lib/os-release; echo \"VER=$ONEMIND_VERSION\"")
    return tag(o, "SLOT"), tag(o, "VER")


def install(vm, bundle, timeout=2400):
    t = time.time()
    rc, out = vm.run(f"rauc install {B}/{bundle} 2>&1 | tail -4; test ${{PIPESTATUS[0]}} -eq 0", timeout)
    vm.mark(f"install {bundle} rc={rc} in {time.time()-t:.0f}s")
    return rc, out


def wait_fresh(vm, timeout=1500):
    return vm.expect(r"K3S-FRESH (ok|ALERT)[^\n]*", timeout).group(0).strip()


def update_and_reboot(vm, bundle):
    rc, _ = install(vm, bundle)
    seg = vm.here()
    vm.send("systemctl reboot")
    return rc, seg


# T4d (CRITERIA.md section 6): the data comes back with T4's automatic rollback (internal/datasnap).
# Section 7: on a board whose shipped layout formats the data partition as ext4, the product keeps no local snapshot
# (internal/datasnap's skip reason below), so T4d is BLOCKED and reported there without failing the battery.
T4D_EXT4_SKIP = "the data disk is ext4, not btrfs"
REPO = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
T4D_REQ = "/data/onemind/update/local-snapshot-request.json"
T4D_RES = "/data/onemind/update/local-snapshot-result.json"


def t4d_marker(vm, path, name):
    """Write 32 random bytes to path and return their sha256."""
    _, o = vm.run(f"head -c32 /dev/urandom > {path} && sync {path}; echo \"{name}=$(sha256sum {path} | cut -c1-64)\"")
    return tag(o, name)


def t4d_before(vm, frm, to):
    """Ask for the local snapshot the way the update engine does before its install; write M1. -> dict."""
    m1 = t4d_marker(vm, "/data/onemind/t4d-old", "M1")
    rc, o = vm.run(f"mkdir -p /data/onemind/update && printf '{{\"from\":\"{frm}\",\"to\":\"{to}\",\"keep\":2}}\\n' > {T4D_REQ}; "
                   f"systemctl start onemind-data-snapshot.service; echo \"SNAPRC=$?\"; "
                   f"echo \"SNAP=$(sed -n 's/.*\"snapshot\": *\"\\([^\"]*\\)\".*/\\1/p' {T4D_RES})\"; "
                   f"echo \"SKIP=$(sed -n 's/.*\"skipped\": *\"\\([^\"]*\\)\".*/\\1/p' {T4D_RES} | tr ' ' '_')\"", 300)
    return {"m1": m1, "rc": tag(o, "SNAPRC"), "snap": tag(o, "SNAP") or "", "skip": (tag(o, "SKIP") or "").replace("_", " ")}


def t4d_trial(vm, ver, d):
    """On the trial boot of ver (before the gate's verdict): write M2 to t4d-new and M3 over t4d-old."""
    vm.expect(rf"HEALTH-GATE: \S+ start slot=A version={re.escape(ver)} mode=trial", 1500)
    vm.shell_ready()
    d["m2"] = t4d_marker(vm, "/data/onemind/t4d-new", "M2")
    d["m3"] = t4d_marker(vm, "/data/onemind/t4d-old", "M3")


def board_data_fs(board, repo=REPO):
    """The fs the board's shipped layout gives onemind-data (os/boards/<board>/board.yaml -> layout), or None if unknown."""
    bdir = os.path.join(repo, "os", "boards", board)
    try:
        m = re.search(r"^layout:\s*(\S+)", open(os.path.join(bdir, "board.yaml")).read(), re.M)
        layout = open(os.path.join(bdir, m.group(1) if m else "layout.yaml")).read()
    except OSError:
        return None
    m = re.search(r"label:\s*onemind-data\s*,[^}\n]*\bfs:\s*([\w-]+)", layout)
    return m.group(1) if m else None


def t4d_reported_only(board_fs, d):
    """Why a T4d BLOCKED is reported only (CRITERIA.md section 7), or None: then BLOCKED fails the battery as before.
    All of: the board ships an ext4 data partition, the snapshot service exited 0, named no snapshot, and skipped
    with internal/datasnap's ext4 reason."""
    if board_fs == "ext4" and d["rc"] == "0" and not d["snap"] and d["skip"].startswith(T4D_EXT4_SKIP):
        return "this board ships an ext4 data disk (its layout.yaml): no local snapshot by design, T4d does not apply"
    return None


def t4d_after(vm, back, frm, to, d):
    """After the rollback, on B: judge T4d. back = the console from the mark-bad line on."""
    i_restore = back.find("ONEMIND-DATA-ROLLBACK: restored")
    i_commit = back.find(f"RESULT committed-boot slot=B version={frm}")
    _, o = vm.run("echo \"OLD=$(sha256sum /data/onemind/t4d-old | cut -c1-64)\"; "
                  "echo \"NEWGONE=$(test -e /data/onemind/t4d-new && echo no || echo yes)\"; "
                  f"echo \"BAD=$(grep -c 'version={to} verdict=image-bad' /data/onemind/bad-releases)\"; "
                  "echo \"DEF=$(btrfs subvolume get-default /data | awk '{print $NF}')\"; "
                  "mkdir -p /run/t4d && mount -t btrfs -o subvolid=5 /dev/disk/by-partlabel/onemind-data /run/t4d; "
                  f"P=$(ls -d /run/t4d/onemind-update-snapshots/*_post-update_{frm}_to_{to} 2>/dev/null); "
                  "echo \"NPOST=$(printf '%s' \"$P\" | grep -c .)\"; "
                  "echo \"RO=$(btrfs property get -ts \"$P\" ro 2>/dev/null | sed 's/^ro=//')\"; "
                  "echo \"PNEW=$(sha256sum \"$P/onemind/t4d-new\" 2>/dev/null | cut -c1-64)\"; "
                  "echo \"POLD=$(sha256sum \"$P/onemind/t4d-old\" 2>/dev/null | cut -c1-64)\"; "
                  "umount /run/t4d")
    if d["rc"] == "0" and not d["snap"] and d["skip"]:
        record("T4d", "BLOCKED", f"no local snapshot on this fixture: {d['skip']}",
               reported_only=t4d_reported_only(board_data_fs(vm.board), d))
        return
    old, newgone, bad, default = tag(o, "OLD"), tag(o, "NEWGONE"), tag(o, "BAD"), tag(o, "DEF")
    npost, ro, pnew, pold = tag(o, "NPOST"), tag(o, "RO"), tag(o, "PNEW"), tag(o, "POLD")
    ok = (d["rc"] == "0" and bool(d["snap"]) and 0 <= i_restore < i_commit and old == d["m1"] and newgone == "yes"
          and (bad or "0") != "0" and default == "@" and npost == "1" and ro == "true"
          and pnew == d.get("m2") and pold == d.get("m3"))
    record("T4d", ok, f"snapshot_rc={d['rc']} snapshot={d['snap']} restore_line_before_commit={0 <= i_restore < i_commit} "
                      f"old_is_M1={old == d['m1']} new_gone={newgone} verdict_kept={bad} default={default} "
                      f"post_snapshots={npost} post_ro={ro} post_has_M2={pnew == d.get('m2')} post_has_M3={pold == d.get('m3')}")


def data_partition(fx, name):
    out = subprocess.run(["sgdisk", "-p", f"{fx}/disk.img"], capture_output=True, text=True, check=True).stdout
    for line in out.splitlines():
        m = re.match(r"\s*(\d+)\s+\d+\s+\d+\s.*\s(\S+)\s*$", line)
        if m and m.group(2) == name:
            return m.group(1)
    raise RuntimeError(f"no GPT partition named {name} in {fx}/disk.img")


def set_data(vm, attached):
    """Detach or restore the data disk: rename its GPT partition (QEMU must be stopped)."""
    frm, to = (DETACHED, DATA_LABEL) if attached else (DATA_LABEL, DETACHED)
    n = data_partition(vm.fx, frm)
    subprocess.run(["sgdisk", "-c", f"{n}:{to}", f"{vm.fx}/disk.img"], check=True, capture_output=True)
    vm.mark(f"DATA DISK {'RESTORED' if attached else 'DETACHED'}: GPT partition {n} {frm} -> {to}")


def host_get(path):
    """The off-box client: the host, through QEMU's forwarded port."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{FWD}{path}", timeout=10) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")
    except OSError as e:
        return None, str(e)


def tag(out, name):
    """Value of a NAME=value line the guest printed (the echoed command shows NAME=$(...), never a value)."""
    vals = re.findall(rf"^{re.escape(name)}=([^\s$]*)", out, re.M)
    real = [v for v in vals if v]
    return real[-1] if real else (vals[-1] if vals else None)


# The guest's first global IPv4 address, waiting up to 60 s for the DHCP lease (#955): on a loaded host the lease
# arrives after the shell prompt, and an empty address sent the guest-side curl to http://:8080/ and failed TD1/TD2.
# Recovery still has to get an address and serve the 503 page; only the moment we read it moved.
IP_WAIT_CMD = ("IPADDR=; for i in $(seq 60); do "
               "IPADDR=$(ip -4 -o addr show scope global | awk '{print $4}' | cut -d/ -f1 | head -n1); "
               "[ -n \"$IPADDR\" ] && break; sleep 1; done; echo \"IP=$IPADDR\"")


def recovery_check(vm, full=True):
    """One recovery boot: the console line, then (full) the recovery state and reachability (§1)."""
    m = vm.expect_line(RECOV, 600)
    slot, ver, reason, decision = m.groups()
    vm.shell_ready()
    d = {"slot": slot, "version": ver, "reason": reason, "decision": decision}
    if not full:
        return d
    _, o = vm.run("for u in onemind-recovery.target emergency.target rescue.target; do echo \"ACT_${u%%.*}=$(systemctl is-active $u)\"; done; "
                  "for u in onemind-health-gate k3s; do echo \"RAN_$u=$(systemctl show -p InactiveExitTimestampMonotonic --value $u.service)\"; done; "
                  + IP_WAIT_CMD, 120)
    d["recovery_active"] = tag(o, "ACT_onemind-recovery") == "active"
    d["no_emergency"] = tag(o, "ACT_emergency") != "active" and tag(o, "ACT_rescue") != "active"
    d["gate_k3s_never_started"] = tag(o, "RAN_onemind-health-gate") == "0" and tag(o, "RAN_k3s") == "0"
    ip = tag(o, "IP") or ""
    d["ip"] = bool(ip)
    _, o = vm.run(f"for i in $(seq 60); do c=$(curl -s -o /dev/null -w '%{{http_code}}' http://{ip}:8080/); [ \"$c\" = 503 ] && break; sleep 2; done; "
                  f"echo \"CODE=$c\"; echo \"HITS=$(curl -s http://{ip}:8080/ | grep -c 'data disk')\"", 300)
    d["guest_page"] = tag(o, "CODE") == "503" and (tag(o, "HITS") or "0") != "0"

    def host_ok():
        code, body = host_get("/")
        jcode, js = host_get("/status.json")
        try:
            state = json.loads(js).get("state")
        except ValueError:
            state = None
        return code == 503 and "data disk" in body and jcode == 503 and state == "recovery"
    d["host_page"] = host_ok()
    time.sleep(60)
    d["host_page_after_60s"] = host_ok()
    rc, _ = vm.run("true", 60)
    d["shell_after_60s"] = rc == 0
    _, o = vm.run(f"echo \"NOTE=$(grep -c ' slot={slot} version={ver} ' /boot/efi/onemind/data-failed)\"; "
                  f"echo \"MARKER=$(cat /boot/efi/onemind/pending 2>/dev/null | tr ' ' :)\"")
    d["esp_note"] = (tag(o, "NOTE") or "0") != "0"
    d["esp_marker"] = tag(o, "MARKER") or ""
    d["env"] = slot_env(vm)
    return d


def reachable(d):
    return all(d[k] for k in ("recovery_active", "no_emergency", "gate_k3s_never_started", "ip",
                              "guest_page", "host_page", "host_page_after_60s", "shell_after_60s"))


UKI_FLOOR = "/data/onemind/uki-floor"            # os/gate/onemind-uki-check (STATE_DIR, Lane S part S-E)
ROLLBACK_REQUESTED = "/data/onemind/rollback-requested"   # internal/host/rollback.go RollbackRequested in GateDir


def uki_floor(vm):
    """The anti-downgrade floor the gate keeps on the signed-UKI route ('' if none)."""
    _, o = vm.run(f"echo \"FLOOR=$(cat {UKI_FLOOR} 2>/dev/null)\"")
    return tag(o, "FLOOR")


def write_rollback_requested(vm, version):
    """The owner's approved rollback, written as internal/host/rollback.go writeMarker does: '<RFC3339 UTC> version=N',
    to a .tmp file, synced, then renamed into place."""
    vm.run(f"printf '%s version={version}\\n' \"$(date -u +%Y-%m-%dT%H:%M:%SZ)\" > {ROLLBACK_REQUESTED}.tmp && "
           f"sync {ROLLBACK_REQUESTED}.tmp && mv {ROLLBACK_REQUESTED}.tmp {ROLLBACK_REQUESTED} && sync; "
           f"cat {ROLLBACK_REQUESTED}")


def rollback_marker_present(vm):
    _, o = vm.run(f"echo \"MARKER=$(test -e {ROLLBACK_REQUESTED} && echo yes || echo no)\"")
    return tag(o, "MARKER") != "no"


def other(slot):
    return "B" if slot == "A" else "A"


BAD_LINES = ("echo \"IMG2=$(grep -c 'version=2 verdict=image-bad' /data/onemind/bad-releases 2>/dev/null)\"; "
             "echo \"ENV2=$(grep -c 'version=2 verdict=environment-bad' /data/onemind/bad-releases 2>/dev/null)\"")


def bad_lines(vm):
    """(image-bad, environment-bad) line counts for version 2 in bad-releases."""
    _, o = vm.run(BAD_LINES)
    return int(tag(o, "IMG2") or 0), int(tag(o, "ENV2") or 0)


def datafail(vm):
    """TD1-TD3 (CRITERIA-DATAFAIL.md), from whatever committed state the earlier tests left. On the signed-UKI route
    (section 4) a new slot gets one trial boot, so TD2 and TD3 end in the gate's fell-back mode."""
    efi = vm.route.name == "efi"
    S, V = booted(vm)

    vm.mark(f"TD1 data disk detached, committed slot {S} v{V}")
    vm.poweroff(); set_data(vm, False); vm.restart("TD1 boot with the data disk detached")
    d = recovery_check(vm)
    vm.poweroff(); set_data(vm, True); vm.restart("TD1 boot with the data disk restored")
    g = vm.wait_gate(); vm.shell_ready()
    _, o = vm.run(f"echo \"ESPNOTE=$(ls /boot/efi/onemind/data-failed 2>/dev/null | wc -l)\"; "
                  f"echo \"MOVED=$(grep -c ' slot={S} version={V} decision=committed ' /data/onemind/data-failures.log)\"")
    moved = tag(o, "ESPNOTE") == "0" and (tag(o, "MOVED") or "0") != "0"
    record("TD1", d["slot"] == S and d["decision"] == "committed" and d["reason"] == "missing" and reachable(d)
           and d["esp_note"] and f"{S}_OK=1" in d["env"] and f"{S}_TRY=0" in d["env"]
           and g == ("committed-boot", S, V) and moved,
           f"recovery={ {k: v for k, v in d.items() if k != 'env'} } env={d['env']} restored={g} note_moved={moved}")

    T = other(S)
    vm.mark(f"TD2 good -> {T}, data disk detached for the trial boot")
    # Count v2 bad-release lines before: in the nightly, T8 (power cut while v2 installs) has already
    # recorded one legitimately. TD2 only asks that this trial adds none (#226).
    _, o = vm.run("echo \"BAD2=$(cat /data/onemind/bad-releases 2>/dev/null | grep -c 'version=2 ')\"")
    bad2_before = int(tag(o, "BAD2") or 0)
    lines_before = bad_lines(vm)
    rc, _ = install(vm, "good.raucb")
    vm.poweroff(); set_data(vm, False); vm.restart("TD2 trial boot with the data disk detached")
    d = recovery_check(vm)
    vm.poweroff(); set_data(vm, True); vm.restart("TD2 trial boot with the data disk restored")
    g = vm.wait_gate(); line = vm.last_gate; vm.shell_ready()
    _, o = vm.run("echo \"BAD2=$(cat /data/onemind/bad-releases 2>/dev/null | grep -c 'version=2 ')\"")
    lines_after = bad_lines(vm)
    detail = (f"rc={rc} route={vm.route.name} recovery={ {k: v for k, v in d.items() if k != 'env'} } env={d['env']} "
              f"restored={g} bad_v2_lines={bad2_before}->{tag(o, 'BAD2')} image_bad,env_bad={lines_before}->{lines_after}")
    trial_ok = rc == 0 and d["slot"] == T and d["decision"] == "trial" and reachable(d) and d["esp_marker"] == f"{T}:2"
    if efi:   # the trial used its one boot in recovery: back on S, verdict environment-bad (section 4)
        record("TD2", trial_ok and f"{S}_OK=1" in d["env"] and g == ("fell-back", S, V)
               and "verdict=environment-bad" in line
               and lines_after == (lines_before[0], lines_before[1] + 1), detail)
    else:
        record("TD2", trial_ok and f"{T}_OK=1" in d["env"]
               and g == ("mark-good", T, "2") and int(tag(o, "BAD2") or 0) == bad2_before, detail)

    # The slot committed now: T after TD2 on GRUB, still S on the UKI route.
    T2, O = other(g[1]), g[1]
    O_ver = V if efi else "2"
    vm.mark(f"TD3 good -> {T2}, data disk detached for the whole trial")
    lines_before = bad_lines(vm)
    rc, _ = install(vm, "good.raucb")
    vm.poweroff(); set_data(vm, False); vm.restart("TD3 trial boots with the data disk detached")
    want = slotstate.td3_boots(vm.route, T2, O)
    seen = []
    for i in range(len(want)):
        d = recovery_check(vm, full=False)
        seen.append((d["slot"], d["decision"]))
        if i < len(want) - 1:
            vm.send("systemctl reboot")
    vm.poweroff(); set_data(vm, True); vm.restart("TD3 boot with the data disk restored")
    g = vm.wait_gate(); line = vm.last_gate; vm.shell_ready()
    _, o = vm.run("echo \"LAST_BAD=$(tail -n1 /data/onemind/bad-releases | cut -d' ' -f2- | tr ' ' :)\"")
    lines_after = bad_lines(vm)
    verdict = re.search(r"verdict=(\S+)", line)
    # UKI route: TD2 already wrote an environment-bad v2 line, so TD3 must add one more (section 4).
    added = lines_after[1] == lines_before[1] + 1 if efi else True
    record("TD3", rc == 0 and seen == want and g == ("fell-back", O, O_ver) and "verdict=environment-bad" in line
           and tag(o, "LAST_BAD") == "version=2:verdict=environment-bad" and added,
           f"rc={rc} route={vm.route.name} boots={seen} want={want} restored={g} verdict={verdict.group(1) if verdict else None} "
           f"last_bad={tag(o, 'LAST_BAD')} image_bad,env_bad={lines_before}->{lines_after}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--board", required=True, choices=sorted(BOARDS))
    ap.add_argument("--fixtures", required=True)
    ap.add_argument("--log", required=True)
    ap.add_argument("--upto", default="T5", choices=ORDER)
    ap.add_argument("--results")
    ap.add_argument("--datafail", default="after", choices=DATAFAIL_MODES)
    ap.add_argument("--release-leg", default="", choices=["", *battery_legs.RELEASE_LEGS])
    a = ap.parse_args()
    try:
        want, nas, run_datafail = (release_plan(a.release_leg, a.upto, a.datafail) if a.release_leg
                                   else plan(a.upto, a.datafail))
    except ValueError as e:
        ap.error(str(e))
    logf = open(a.log, "w")
    t0 = time.time()
    vm = VM(a.board, a.fixtures, logf, os.path.dirname(os.path.abspath(a.log)))
    env_info = {"board": a.board, "accel": vm.accel, "cpu": vm.cpu, "host_cpus": os.cpu_count(),
                "host_machine": platform.machine(), "upto": a.upto, "datafail": a.datafail, **({"release_leg": a.release_leg} if a.release_leg else {})}
    print(f"ENV {json.dumps(env_info)}", flush=True)

    # T0 build: checks made by mkfixtures.sh on the build it just did.
    t0r = json.load(open(os.path.join(a.fixtures, "t0.json")))
    record("T0", t0r["pass"], " ".join(f"{k}={v}" for k, v in t0r["checks"].items()))

    # T1 first boot: committed slot A v1, k3s passes the fresh check
    vm.mark("T1 first boot"); vm.start()
    try:
        g = vm.wait_gate()
        f = wait_fresh(vm)
        vm.shell_ready(); state(vm, "T1")
        _, apps = vm.run("k3s kubectl -n apps get pods --no-headers")
        _, ver = vm.run("rauc --version; grep bundle-formats /etc/rauc/system.conf; dpkg-query -W rauc 2>&1 | tail -1")
        v1152 = re.search(r"^rauc v?1\.15\.2\s*$", ver, re.M) is not None
        verity = "bundle-formats=verity" in ver
        record("T1", g == ("committed-boot", "A", "1") and f.startswith("K3S-FRESH ok") and "0/1" in apps and v1152 and verity,
               f"gate={g} {f[:90]} apps_not_ready={'0/1' in apps} rauc_1.15.2={v1152} verity_policy={verity} t={time.time()-t0:.0f}s")
    except (TimeoutError, RuntimeError) as e:
        record("T1", False, f"first boot did not complete: {e}")
        finish(vm, a, env_info, t0, logf, alive=False)
        return 1

    if want("TC1") and os.path.exists(os.path.join(a.fixtures, "seed.img")):
        vm.mark("TC1 cloud first boot (NoCloud seed)")
        _, st = vm.run("cloud-init status --wait --long 2>&1 | head -12", 900)
        _, keys = vm.run("grep -c onemind-tc1 /home/admin/.ssh/authorized_keys")
        _, ssh = vm.run("systemctl is-active ssh.service")
        _, hk = vm.run("ls /data/onemind/ssh/ssh_host_ed25519_key; echo SLOTKEYS=$(ls /etc/ssh/ssh_host_* 2>/dev/null | wc -l)")
        done = re.search(r"^status: done", st, re.M) is not None
        key = re.search(r"^1\s*$", keys, re.M) is not None
        active = re.search(r"^active\s*$", ssh, re.M) is not None
        hostkeys = "/data/onemind/ssh/ssh_host_ed25519_key" in hk and "SLOTKEYS=0" in hk
        record("TC1", done and key and active and hostkeys,
               f"cloud_init_done={done} key_installed={key} sshd_active={active} hostkeys_on_data_only={hostkeys}")

    if nas:   # NAS client step, TN0-TN2 (CRITERIA-NAS.md, #871), whenever --upto is T5 or later
        try:
            nasmount.run(vm, record, tag, a.board)
        except (TimeoutError, RuntimeError, ValueError, OSError) as e:
            record("TN", False, f"NAS client step aborted: {e}")

    if want("T2"):
        vm.mark("T2 wrong-key bundle")
        before = slot_env(vm)
        rc, out = install(vm, "wrong-key.raucb", 900)
        after = slot_env(vm)
        sig = re.search(r"(?i)signature|verif|certificate", out) is not None
        _, pend = vm.run("cat /data/onemind/pending 2>/dev/null || echo none")
        record("T2", rc != 0 and sig and before == after != [] and "none" in pend,
               f"rc={rc} sig_error={sig} env_unchanged={before == after != []} env={after} marker_written={'none' not in pend}")

    if want("T11"):
        vm.mark("T11 plain-format bundle, valid signature, verity-only policy")
        before = slot_env(vm)
        rc, out = install(vm, "plain-good.raucb", 900)
        after = slot_env(vm)
        fmt = "Bundle format 'plain' not allowed" in out
        _, pend = vm.run("cat /data/onemind/pending 2>/dev/null || echo none")
        record("T11", rc != 0 and fmt and before == after != [] and "none" in pend,
               f"rc={rc} format_error={fmt} env_unchanged={before == after != []} marker_written={'none' not in pend}")

    try:
        if want("T3"):
            vm.mark("T3 good update -> B")
            rc, seg = update_and_reboot(vm, "good.raucb")
            g = vm.wait_gate(); s = vm.since(seg)
            passes = len(re.findall(r"CHECK pass \d/3", s)); fails = re.findall(r"CHECK fail at \d+s: ([^\n]*)", s)
            apps = re.search(r"APPS \(excluded from gate\): ([^\n]*)", s)
            vm.shell_ready(); state(vm, "T3-after-commit")
            vm.send("systemctl reboot")
            g2 = vm.wait_gate(); vm.shell_ready(); state(vm, "T3-second-reboot")
            apps_s = apps.group(1) if apps else ""
            record("T3", rc == 0 and g == ("mark-good", "B", "2") and passes >= 3 and "0/1" in apps_s
                   and g2 == ("committed-boot", "B", "2"),
                   f"rc={rc} trial={g} passes={passes} first_fails={fails[:2]} apps='{apps_s[:60]}' reboot={g2}")

        for tid, bundle, ver in (("T4", "bad-k3s.raucb", "3"), ("T5", "bad-noagent.raucb", "4")):
            if not want(tid):
                continue
            vm.mark(f"{tid} {bundle} -> A")
            t4d = t4d_before(vm, "2", ver) if tid == "T4" else None   # CRITERIA.md section 6
            rc, seg = update_and_reboot(vm, bundle)
            ts = time.time()
            if t4d is not None:
                t4d_trial(vm, ver, t4d)
            g1 = vm.wait_gate(); line1 = vm.last_gate; dt = time.time() - ts
            after_bad = vm.here()
            s = vm.since(seg); last = re.findall(r"CHECK fail at \d+s: ([^\n]*)", s)
            g2 = vm.wait_gate(); f = wait_fresh(vm)
            vm.shell_ready(); env = state(vm, f"{tid}-end")
            if t4d is not None:
                t4d_after(vm, vm.since(after_bad), "2", ver, t4d)
            record(tid, rc == 0 and g1 == ("mark-bad", "A", ver) and g2 == ("committed-boot", "B", "2")
                   and "A_OK=0" in env and f.startswith("K3S-FRESH ok"),
                   f"rc={rc} trial={g1} decided_after~{dt:.0f}s(since reboot) last_fail='{last[-1] if last else ''}' then={g2} {f[:40]}")
            verdict = re.search(r"verdict=(\S+)", line1)
            record(tid + "v", verdict is not None and verdict.group(1) == "image-bad",
                   f"verdict={verdict.group(1) if verdict else None}")

        for tid, bundle, mark in (("T6", "bad-boot.raucb", "BAD-BOOT: broken init exiting"),
                                  ("T7", "bad-hang.raucb", "BAD-HANG: arming watchdog")):
            if not want(tid):
                continue
            vm.mark(f"{tid} {bundle} -> A")
            rc, seg = update_and_reboot(vm, bundle)
            ts = time.time()
            g = vm.wait_gate(3000); s = vm.since(seg)
            attempts = s.count(mark)
            boot = re.findall(vm.route.boot_line, s) if vm.route.boot_line else []
            vm.shell_ready(); env = state(vm, f"{tid}-end")
            seg2 = vm.here(); vm.send("systemctl reboot")
            g2 = vm.wait_gate(); s2 = vm.since(seg2)
            retried = mark in s2
            vm.shell_ready()
            # GRUB tries a new slot 3 times; the firmware's BootNext gives it one boot (CRITERIA.md section 5).
            record(tid, rc == 0 and attempts == vm.route.trial_boots and g == ("fell-back", "B", "2") and "A_OK=0" in env
                   and not retried and g2 == ("committed-boot", "B", "2"),
                   f"rc={rc} route={vm.route.name} attempts={attempts}/{vm.route.trial_boots} in {time.time()-ts:.0f}s "
                   f"boot_line={boot[-1] if boot else ''} env={env} result={g} retried_next_boot={retried}")

        if want("T8"):
            vm.mark("T8 power cut during write (target A)")
            vm.send("journalctl -f -n0 -o cat -u rauc.service > /dev/console 2>&1 &")
            time.sleep(2)
            vm.send(f"rauc install {B}/good.raucb")
            vm.expect(r"trial marker slot=A", 900)
            vm.expect(r"Marking target slot rootfs\.0 as non-bootable", 900)
            vm.expect(r"Copying image|writing data to device", 900)
            time.sleep(6)
            pct = re.findall(r"(\d+)% Copying image", vm.since(0))
            activated = "as bootable (active/primary)" in vm.since(vm.pos)
            vm.kill()
            vm.restart("T8 restart after power cut")
            g = vm.wait_gate(); vm.shell_ready(); env = state(vm, "T8-after-cut")
            _, pend = vm.run("cat /data/onemind/pending 2>/dev/null || echo none")
            rc2, seg = update_and_reboot(vm, "good.raucb")
            g2 = vm.wait_gate(); vm.shell_ready(); state(vm, "T8-after-reinstall")
            record("T8", not activated and g == ("fell-back", "B", "2") and "A_OK=0" in env and "none" in pend
                   and rc2 == 0 and g2 == ("mark-good", "A", "2"),
                   f"cut_at={pct[-1] if pct else '?'}% activated_before_cut={activated} after_cut={g} "
                   f"marker_cleared={'none' in pend} reinstall_rc={rc2} then={g2}")

        if want("T9"):
            vm.mark("T9 power cut in commit window (target B)")
            c_slot, c_ver = booted(vm)          # the committed slot before the install (UKI route: where it lands)
            rc, seg = update_and_reboot(vm, "good.raucb")
            vm.expect(r"HEALTH-GATE: \S+ start slot=B version=2 mode=trial", 1500)
            vm.expect(r"CHECK (pass|fail)", 900)
            committed_before = "RESULT mark-good" in vm.since(seg)
            vm.kill()
            vm.restart("T9 restart")
            if vm.route.name == "grub":
                grub = vm.expect(r"GRUB-RAUC: [^\n]*", 300).group(0)
                g = vm.wait_gate(); vm.shell_ready(); state(vm, "T9-end")
                record("T9", rc == 0 and not committed_before and "B_TRY=2" in grub and g == ("mark-good", "B", "2"),
                       f"rc={rc} killed_before_commit={not committed_before} next_boot='{grub.strip()}' result={g}")
            else:
                # One trial boot (CRITERIA.md section 5): the cut ends it, the firmware boots the committed slot.
                g = vm.wait_gate(); vm.shell_ready(); env = state(vm, "T9-end")
                b_again = re.search(r"HEALTH-GATE: \S+ start slot=B ", vm.since(0)) is not None
                record("T9", rc == 0 and not committed_before and g == ("fell-back", c_slot, c_ver) and not b_again
                       and "B_OK=0" in env,
                       f"rc={rc} killed_before_commit={not committed_before} committed_before_install={c_slot}/v{c_ver} "
                       f"result={g} b_started_again={b_again} env={env} gate='{vm.last_gate.strip()[:160]}'")

        if want("T10"):
            vm.mark("T10 naive gate observation (target A)")
            rc, seg = update_and_reboot(vm, "naive-noagent.raucb")
            g = vm.wait_gate(); s = vm.since(seg)
            npass = re.findall(r"CHECK pass \d/3 at (\d+)s: ([^\n]*)", s)
            record("T10", "OBSERVED", f"naive gate result={g} passes={[p[0] for p in npass]} "
                   f"=> {'COMMITTED A BROKEN SYSTEM' if g[0] == 'mark-good' else 'did not commit'}")
            if g[0] == "mark-bad":
                g = vm.wait_gate()
            vm.shell_ready(); state(vm, "T10-after")
            tgt = "B" if g[1] == "A" else "A"
            if vm.route.name == "efi":
                # CRITERIA.md section 10: on the signed-UKI route version 2 is older than the committed floor (the
                # naive version, 7). T10g first, the boot proof SB10 of CRITERIA-SECUREBOOT.md: without the owner's
                # rollback marker the gate must refuse it (G9) and the box must go back to the naive slot.
                floor0 = uki_floor(vm)
                rc0, _ = update_and_reboot(vm, "good.raucb")
                g0 = vm.wait_gate(); refused = vm.last_gate.strip()
                g0b = vm.wait_gate(); vm.shell_ready(); state(vm, "T10g-end")
                floor1 = uki_floor(vm)
                g9 = f"fail G9: version 2 is older than the committed floor {g[2]} " in refused
                record("T10g", rc0 == 0 and g0 == ("mark-bad", tgt, "2") and g9 and g0b == ("committed-boot", g[1], g[2])
                       and floor0 == g[2] and floor1 == g[2],
                       f"install rc={rc0} result={g0} g9={g9} then={g0b} floor_before={floor0} floor_after={floor1} "
                       f"gate='{refused[:200]}'")
                # Then the owner's approved rollback: the marker as internal/host/rollback.go writes it.
                write_rollback_requested(vm, "2")
            rc2, seg2 = update_and_reboot(vm, "good.raucb")
            g2 = vm.wait_gate(); vm.shell_ready(); state(vm, "T10r-end")
            record("T10r", rc2 == 0 and g2 == ("mark-good", tgt, "2"), f"recovery install rc={rc2} result={g2}")
            if vm.route.name == "efi":
                marker_left, floor2 = rollback_marker_present(vm), uki_floor(vm)
                record("T10m", not marker_left and floor2 == "2",
                       f"rollback marker used up={not marker_left} uki-floor={floor2}")

        if run_datafail:
            datafail(vm)
    except (TimeoutError, RuntimeError) as e:
        record("HARNESS", False, f"aborted: {e}")
        finish(vm, a, env_info, t0, logf, alive=False)
        return 1
    return finish(vm, a, env_info, t0, logf, alive=True)


def finish(vm, a, env_info, t0, logf, alive):
    if a.datafail == "only" and not datafail_complete(RESULTS):
        record("TD", False, "datafail leg ended without TD1, TD2 and TD3 each recorded once (CRITERIA-DATAFAIL.md section 5)")
    if a.release_leg:
        wrong = battery_legs.release_leg_errors(a.release_leg, [r["test"] for r in RESULTS])
        if wrong:
            record("LEG", False, f"release leg {a.release_leg} (CRITERIA.md section 13): " + "; ".join(wrong))
    if alive:
        vm.run("echo '--- gate log'; cut -c1-220 /data/onemind/gate.log; echo '--- bad-releases'; cat /data/onemind/bad-releases 2>/dev/null")
        vm.poweroff()
    elif vm.proc and vm.proc.poll() is None:
        vm.kill()
    total = (time.time() - t0) / 60
    print("\nSUMMARY (total %.0f min, accel=%s)" % (total, env_info["accel"]))
    for r in RESULTS:
        print(" | ".join((r["test"], r["verdict"] + (" (reported only)" if r.get("reported_only") else ""), r["detail"])))
    logf.close()
    if a.results:
        json.dump({"env": env_info, "minutes": round(total, 1), "results": RESULTS}, open(a.results, "w"), indent=2)
    return 0 if exit_ok(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
