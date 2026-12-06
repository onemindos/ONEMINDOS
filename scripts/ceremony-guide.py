#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""A guided, plain-language walk through the root-key ceremony (REL-01, #153; D-010 sticks, D-031 YubiKeys).

It wraps os/update/CEREMONY.md, CEREMONY-CHECKLIST.md, scripts/tuf-bootstrap-root.sh and scripts/rauc-ca.sh. It does
no cryptography itself: it checks each condition, tells you what to plug in and what to do, runs the existing ceremony
scripts for you, verifies each result before moving on, and prints the paper sheet.

THE FIRST CEREMONY (D-031, three YubiKeys, the founder the sole holder, no spare): CEREMONY-CHECKLIST.md part Y.
    python3 scripts/ceremony-guide.py --yubikey --rehearsal
        the whole of part Y (Y0 to Y13) on throwaway SoftHSM tokens with stand-ins for ykman and gh, through the SAME
        code; ends with REHEARSAL PASSED
    python3 scripts/ceremony-guide.py --yubikey [--work DIR]
        the offline part, Y0 to Y9, on the Debian live laptop with the network off (resume: the same --work DIR)
    python3 scripts/ceremony-guide.py --yubikey --online <transfer drive> [--work DIR]
        the online part, Y10 to Y13, on the Mac: checks, the root PR files, the environment checks, the secrets, the wipe
The checklist stays the source of truth and the paper sheet; the guide runs its steps in its order.

THE OLDER STICK CEREMONY (D-010): python3 scripts/ceremony-guide.py [--rehearsal] [--work DIR]. THREE holders, three
encrypted sticks, any 2 of the 3 sign. If one person must do it alone, pass --solo-differs-from-d010: the keys are the
same, but custody is NOT what D-010 asks for and the founder has to decide whether to accept it.

Secrets: every PIN, PUK and passphrase is typed only into the tools' own no-echo prompts. This program never reads,
prints, logs, stores or passes one (a throwaway one is used only in a rehearsal, and for the two throwaway file keys of
the YubiKey trial, which are deleted at once). The log it keeps (<work>/guide.log) holds only its own messages and
public values.
"""
import argparse, datetime, hashlib, json, os, plistlib, pty, re, secrets, select, shutil, signal, subprocess, sys, \
    tempfile, termios, time, tty

REPO = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
SCRIPT = os.path.join(REPO, "scripts", "tuf-bootstrap-root.sh")
PASSPHRASE_ENV = "ONEMIND_TUF_PASSPHRASE"
REHEARSAL_PASS = "rehearsal-throwaway-passphrase"
SOLO_FLAG = "--solo-differs-from-d010"
HOLDERS = ("A", "B", "C")
STATE_VERSION = 1
PIN_ENV = "ONEMIND_TUF_PIN"
REHEARSAL_PIN = "123456"          # throwaway SoftHSM PIN, rehearsal only
YUBIKEY_FLAG = "--yubikey"

NEEDS = """\
WHAT YOU NEED AND HOW LONG IT TAKES  (one page, read it before you start)

  Time      About 60 to 90 minutes the first time. Rehearsal: about 2 minutes.
  People    Three key holders in one room (you and two people you trust). Only two of them sign,
            but all three make a key. D-010 requires three different holders.
  Things    - 3 USB sticks, one per holder, each ALREADY ENCRYPTED (CEREMONY.md step 3:
              Mac "APFS (Encrypted)", Linux "LUKS"). Plug in only the one asked for. (Signing: the
              two signers' sticks must be plugged in TOGETHER, and the guide says when.)
            - 1 more stick (the "transfer stick"). It carries root.json (public) to the online
              computer. The three online PRIVATE keys ride on it too, only for the GitHub step
              (CEREMONY.md step 9); it is wiped after that. It is never a holder's stick.
            - This computer with the network OFF: Wi-Fi, Bluetooth, cable. Ideally a Debian
              live USB, which forgets everything at shutdown.
            - Paper and a printer for the final sheet (or a pen to copy the numbers).
            - The python-tuf tools, installed BEFORE going offline (CEREMONY.md, step 0).
  Each holder  picks their own passphrase (12+ characters, a few random words is good) and types it
            at a prompt that shows nothing. Nobody else sees it. A lost passphrase cannot be
            recovered, so each holder keeps it safe (a password manager, or paper in a safe).
  The sheet at the end has the numbers all three holders read aloud and sign.
  You can stop at any time (Ctrl+C) and continue later with the same --work folder.
"""

SOLO_WARNING = """\
!! SOLO MODE: this is NOT the ceremony D-010 requires.
!! D-010 says three DIFFERENT holders, each with their own stick and passphrase. Here one person
!! does all three parts, so one person (or one stolen laptop plus the notes) could reach two keys.
!! The keys and the 2-of-3 rule are the same; the custody is weaker. The founder has to decide
!! whether to accept that before this root is used for real. The final sheet repeats this.
"""

YUBIKEY_DIFFERS = "D-031 (2026-11-25): the first ceremony runs on the founder's three YubiKeys."

D010 = ("D-010 requires: three root keys, each held by a different person on their own encrypted "
        "stick, and any 2 of the 3 must sign. One lost or stolen stick changes nothing by itself.")


class Stop(Exception):
    """A refusal or a failed check: the message says what to do. Nothing unsafe has happened."""


class Io:
    """All talking goes through here so the transcript is logged and tests can script the answers."""

    def __init__(self, log_path=None, auto=False, answers=None):
        self.log_path, self.auto, self.answers = log_path, auto, list(answers or [])
        self.log_file = None

    def open_log(self, path):
        self.log_path = path
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        self.log_file = os.fdopen(fd, "a")

    def say(self, text="", err=False):
        print(text, file=sys.stderr if err else sys.stdout, flush=True)
        if self.log_file:
            self.log_file.write(text + "\n"); self.log_file.flush()

    def ask(self, prompt, auto=None):
        """Ask for a plain (echoed) answer: a name, a folder, a confirmation. Never a passphrase."""
        if self.answers:
            a = self.answers.pop(0)
        elif self.auto:
            a = auto if auto is not None else ""
        else:
            a = input(prompt + " ")
        if self.log_file:
            self.log_file.write(f"{prompt} -> {a}\n"); self.log_file.flush()
        return a.strip()

    def pause(self, prompt="Press Enter to continue"):
        if not (self.auto or self.answers):
            self.ask(prompt)

    def confirm_word(self, prompt, word):
        a = self.ask(f"{prompt} Type {word} to confirm:", auto=word)
        if a != word:
            raise Stop(f"you did not type {word}; stopping here. Nothing was changed. Run the guide again to continue.")


def _probe(cmd):
    """Run one routing-table probe. Returns (ran_ok, stdout, stderr); ran_ok is False if it could not run."""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return False, "", ""
    return r.returncode == 0, r.stdout, r.stderr


_ROUTE_REASON = None    # why the last default_route() answered True (for the message), else None


def default_route():
    """True when this machine may be online. Deny by default: True also means "could not prove it is offline".

    Checks IPv4 and IPv6 default routes. If a probe cannot run or gives no usable answer, the
    answer is True (refuse), so a minimal system without iproute2 never passes as offline.
    """
    global _ROUTE_REASON
    _ROUTE_REASON = None
    if os.environ.get("ONEMIND_GUIDE_TEST_ROUTE") == "present":   # test hook; can only make it stricter
        return True
    if sys.platform == "darwin":
        for fam in ("-inet", "-inet6"):
            ok, _out, err = _probe(["route", "-n", "get", fam, "default"])
            if ok:
                return True
            if "not in table" not in err:      # failed for some other reason: unknown, so refuse
                return True
        return False
    for fam in ("-4", "-6"):
        ok, out, _err = _probe(["ip", fam, "route", "show", "default"])
        if not ok:
            if fam == "-6" and not os.path.exists("/proc/net/if_inet6"):
                _ROUTE_REASON = ("IPv6 is switched off in this computer's kernel, so the IPv6 half of the network check "
                                 "cannot run and the guide cannot prove the machine is offline. It refuses to be safe. "
                                 "Boot with IPv6 enabled (remove ipv6.disable=1 from the boot options, or use the "
                                 "standard Debian live USB), then run this again.")
            return True                        # cannot tell (no ip binary, or ip failed): refuse
        if any(l.split()[:1] == ["default"] for l in out.splitlines()):
            return True
    return False


def stick_identity(p):
    """A volume identifier for the stick holding folder p, or None where the platform gives none.

    Two sticks can share a label and a mount path, so the path alone cannot tell them apart. macOS:
    diskutil's VolumeUUID; Linux: the filesystem UUID from findmnt. Returns (id_or_None, note); the
    note says what could not be done on which platform."""
    try:
        if sys.platform == "darwin":
            ok, out, _e = _probe(["diskutil", "info", "-plist", p])
            if ok:
                info = plistlib.loads(out.encode())
                v = info.get("VolumeUUID") or info.get("DiskUUID")
                if v:
                    return str(v), None
        elif sys.platform.startswith("linux"):
            ok, out, _e = _probe(["findmnt", "-n", "-o", "UUID", "-T", p])
            if ok and out.strip():
                return out.strip(), None
    except Exception:
        pass
    tool = "diskutil" if sys.platform == "darwin" else "findmnt"
    return None, (f"could not read a volume identifier for that stick on {sys.platform} (this needs {tool}); "
                  "comparing mount folders only, so check by eye that each holder has a different stick")


def git(repo, *args):
    try:
        r = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True)
    except FileNotFoundError:
        # The Debian live image has no git (checked on debian-live-13.8.0-amd64-gnome.iso.packages, 2026-12-06).
        raise Stop("git is not installed on this computer, so the guide cannot check the reviewed commit. Install it "
                   "while still online (`sudo apt-get install git`, or run scripts/ceremony-live-prepare.sh), then "
                   "run this again.")
    if r.returncode:
        raise Stop(f"git {' '.join(args)} failed: {r.stderr.strip()}")
    return r.stdout.strip()


def inside(path, root):
    path, root = os.path.realpath(path), os.path.realpath(root)
    return path == root or path.startswith(root + os.sep)


def sha256_file(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


class Guide:
    NEEDS = NEEDS
    MODE = "sticks"

    def __init__(self, io, work, repo=REPO, rehearsal=False, solo=False, channels=("security",),
                 expect_commit=None, stop_after=None, python=None):
        self.io, self.work, self.repo = io, os.path.abspath(work), repo
        self.rehearsal, self.solo, self.channels = rehearsal, solo, tuple(channels)
        self.expect_commit, self.stop_after = expect_commit, stop_after
        self.python = python or os.environ.get("PYTHON") or "python3"
        self.state_path = os.path.join(self.work, "state.json")
        self.state = {"v": STATE_VERSION, "done": [], "holders": {}, "signers": [], "channels": list(self.channels),
                      "rehearsal": rehearsal, "solo": solo, "mode": self.MODE}

    # ---- state ----
    def load_state(self):
        if os.path.exists(self.state_path):
            s = json.load(open(self.state_path))
            if (s.get("v") != STATE_VERSION or s.get("rehearsal") != self.rehearsal or s.get("solo") != self.solo
                    or s.get("mode", "sticks") != self.MODE):
                raise Stop("the work folder holds a ceremony started in a different mode; use a new --work folder")
            self.state = s
            self.channels = tuple(s["channels"])
            return True
        return False

    def save(self):
        tmp = self.state_path + ".tmp"
        with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
            json.dump(self.state, f, indent=1)
        os.replace(tmp, self.state_path)

    def step(self, name, fn):
        if name in self.state["done"]:
            self.io.say(f"[skip] {name}: already done earlier")
            return
        fn()
        self.state["done"].append(name)
        self.save()
        if self.stop_after == name:
            raise Stop(f"stopped after {name} as asked (--stop-after); run again with the same --work to resume")

    # ---- running the real ceremony script ----
    def env(self):
        env = {k: v for k, v in os.environ.items() if k != PASSPHRASE_ENV}
        env["PYTHON"] = self.python
        if self.rehearsal:
            env[PASSPHRASE_ENV] = REHEARSAL_PASS     # throwaway, rehearsal only
        return env

    def run_script(self, *args, capture=False, quiet=False):
        """Run scripts/tuf-bootstrap-root.sh. Not captured: it inherits the terminal so its own
        no-echo prompts work (and this program never sees what is typed)."""
        if capture:
            r = subprocess.run(["sh", SCRIPT, *args], env=self.env(), capture_output=True, text=True)
            if not quiet:
                self.io.say((r.stdout + r.stderr).rstrip())
            return r.returncode
        return subprocess.run(["sh", SCRIPT, *args], env=self.env()).returncode

    # ---- steps ----
    def preflight(self):
        io = self.io
        io.say("STEP 1 of 7: safety checks")
        if os.environ.get("CI") or os.environ.get("GITHUB_ACTIONS"):
            raise Stop("refusing: a root key is made by people, offline, never in CI.")
        if default_route():
            msg = ("this computer can reach a network (it has a default route). A real root must be made on a "
                   "computer with NO network: switch off Wi-Fi and Bluetooth, unplug the cable, then run this again.")
            if _ROUTE_REASON:
                msg = _ROUTE_REASON + " (A real root must be made on a computer with NO network.)"
            if not self.rehearsal:
                raise Stop("refusing: " + msg)
            io.say("note (rehearsal only): " + msg)
        else:
            io.say("ok: no network route.")
        if inside(self.work, self.repo):
            raise Stop("--work must be OUTSIDE the repository (the repo has to stay clean). Pick a folder elsewhere.")
        commit = git(self.repo, "rev-parse", "HEAD")
        dirty = git(self.repo, "status", "--porcelain")
        if dirty and not self.rehearsal:
            raise Stop("the repository has uncommitted changes. The ceremony must run from a clean, reviewed commit. "
                       "Run `git status`, undo or commit the changes, then start again.")
        if dirty:
            io.say("note (rehearsal only): the working tree is not clean.")
        io.say(f"repository commit: {commit}")
        if not self.rehearsal:
            want = self.expect_commit or io.ask("Type the first 12 characters of the commit hash written on your checklist:")
            if not want or len(want) < 12 or not commit.startswith(want.lower()):
                raise Stop("that does not match the commit on this computer. Check out the commit on your checklist, then start again.")
            io.say("ok: commit matches your checklist.")
        prev = self.state.get("commit")
        if prev and prev != commit:
            raise Stop(f"this ceremony was started at commit {prev[:12]} and the repo is now at {commit[:12]}. "
                       "Check out the original commit to resume, or use a new --work folder.")
        self.state["commit"] = commit
        r = subprocess.run([self.python, "-c", "import tuf, securesystemslib"], capture_output=True)
        if r.returncode:
            raise Stop("the python-tuf tools are missing. Install them BEFORE going offline: "
                       "python3 -m venv V && V/bin/pip install --require-hashes --only-binary :all: "
                       "-r os/update/requirements-tuf.txt, then run with PYTHON=V/bin/python (CEREMONY.md step 0).")
        io.say("ok: signing tools are installed.")

    def holders(self):
        io = self.io
        io.say("\nSTEP 2 of 7: who is here")
        io.say(D010)
        if self.solo:
            io.say(SOLO_WARNING, err=True)
            name = io.ask("Your name (you will act as holders A, B and C):", auto="Solo Operator") or "operator"
            names = {h: name for h in HOLDERS}
        else:
            names = {}
            for h in HOLDERS:
                n = io.ask(f"Holder {h}, type your own name (you are here in person):", auto=f"Rehearsal {h}")
                if not n:
                    raise Stop("every holder must type their name; stopping.")
                if n.lower() in (v.lower() for v in names.values()):
                    raise Stop("two holders cannot be the same person under D-010 "
                               f"(pass {SOLO_FLAG} only if the founder has accepted that). Stopping.")
                names[h] = n
        self.state["holders"] = names
        io.say("holders: " + ", ".join(f"{h}={n}" for h, n in names.items()))

    def on_work_disk(self, p):
        try:
            return os.stat(p).st_dev in (os.stat(self.work).st_dev, os.stat(self.repo).st_dev)
        except OSError as e:
            raise Stop(f"cannot read that folder: {e}")

    def stick_path(self, h, need_key, keep=()):
        """Ask for holder h's stick folder and check it is a safe place. Returns the folder.

        keep: holders whose sticks must STAY plugged in (signing needs both signers' sticks together)."""
        io, names = self.io, self.state["holders"]
        if self.rehearsal:
            p = os.path.join(self.work, "sticks", f"holder-{h.lower()}")
            os.makedirs(p, mode=0o700, exist_ok=True)
            return p
        who = names[h]
        if keep:
            kept = " and ".join(f"holder {k} ({names[k]})'s" for k in keep)
            io.say(f"\n  >> {who} (holder {h}): plug in YOUR OWN encrypted USB stick now, unlock it, and KEEP {kept} stick "
                   "PLUGGED IN. Do NOT remove it: both signers' sticks must be in at the same time. "
                   "Take out only sticks that belong to nobody signing.")
        else:
            io.say(f"\n  >> {who} (holder {h}): plug in YOUR OWN encrypted USB stick now, unlock it, and remove any other stick.")
        p = io.ask(f"  Type the folder where {who}'s stick is mounted (e.g. /Volumes/STICK-A or /media/user/STICK-A):")
        if not p or not os.path.isdir(p):
            raise Stop("that folder does not exist. Mount the stick, find its folder in your file manager, and try again.")
        p = os.path.realpath(p)
        if inside(p, self.repo) or inside(p, self.work):
            raise Stop("that folder is on this computer's disk, not on a stick. Plug in the stick and give its folder.")
        if self.on_work_disk(p):
            raise Stop("that folder is on the same disk as this computer's work folder, so it is not a separate stick.")
        if not os.access(p, os.W_OK):
            raise Stop("that stick is read-only or locked. Unlock it (write-enabled) and try again.")
        seen = self.state.setdefault("sticks_seen", {})
        ids = self.state.setdefault("stick_ids", {})
        sid, note = stick_identity(p)
        if note:
            io.say("  note: " + note)
        for other, op in seen.items():
            if other == h:
                continue
            oid = ids.get(other)
            same = (sid == oid) if (sid and oid) else (os.path.realpath(op) == p)   # ids when both known, else path
            if same:
                raise Stop(f"that is the same stick as holder {other}. Each holder needs their own stick, even in solo mode.")
        seen[h], ids[h] = p, sid
        io.confirm_word(f"  Is this stick encrypted (CEREMONY.md step 3) and does it belong to {who}?", "ENCRYPTED")
        has = os.path.exists(os.path.join(p, "root.key"))
        if need_key and not has:
            raise Stop(f"no root.key found on that stick; is it holder {h}'s stick?")
        return p

    def make_root_key(self, h):
        io = self.io
        p = self.stick_path(h, need_key=False)
        key, pub = os.path.join(p, "root.key"), os.path.join(p, "root.pub")
        if os.path.exists(key):
            io.say(f"  a root.key is already on holder {h}'s stick (probably an interrupted run).")
            io.confirm_word("  Keep it and carry on with it? (You must remember its passphrase.)", "KEEP")
        else:
            io.say(f"  Now {self.state['holders'][h]} chooses a passphrase (12+ characters). The next two prompts show NOTHING as you type; that is normal.")
            if self.run_script("root-key", p, "root") != 0:
                raise Stop(f"making holder {h}'s key failed (message above). Nothing was kept; fix the problem and run again.")
        self.verify_key_files(h, key, pub)
        os.makedirs(os.path.join(self.work, "pubs"), mode=0o700, exist_ok=True)
        shutil.copyfile(pub, os.path.join(self.work, "pubs", f"{h.lower()}.pub"))
        io.say(f"  ok: holder {h} has root.key (locked with a passphrase) and root.pub.")

    def verify_key_files(self, h, key, pub):
        if not (os.path.isfile(key) and os.path.isfile(pub)):
            raise Stop(f"holder {h}'s stick is missing root.key or root.pub after the step.")
        if b"ENCRYPTED PRIVATE KEY" not in open(key, "rb").read():
            raise Stop(f"holder {h}'s root.key is NOT passphrase-protected. Delete it from the stick and redo this holder.")
        if b"PRIVATE" in open(pub, "rb").read():
            raise Stop(f"holder {h}'s root.pub contains private material. Stop and tell the founder.")

    def keys(self):
        io = self.io
        io.say("\nSTEP 3 of 7: each holder makes their own root key")
        io.say("Each holder, one at a time, with only their own stick plugged in.")
        done = self.state.setdefault("keys_done", [])
        for h in HOLDERS:
            if h in done:
                io.say(f"  holder {h}: key already made."); continue
            io.say(f"\n--- holder {h}: {self.state['holders'][h]} ---")
            self.make_root_key(h)
            done.append(h); self.save()
            if not self.rehearsal:
                io.say("  Now unplug this stick and put it aside. It is the only home of this private key.")
                io.pause()

    def online_keys(self):
        io = self.io
        io.say("\nSTEP 4 of 7: the online keys (targets, snapshot, timestamp)")
        io.say("These three are different from the root keys. The release robot signs with them, so later they go into GitHub as secrets.")
        out = os.path.join(self.work, "online")
        if os.path.isdir(out) and os.listdir(out):
            shutil.rmtree(out)           # a half-made set from an interrupted run: remake it whole
        if self.run_script("online-keys", out) != 0:
            raise Stop("making the online keys failed (message above).")
        for r in ("targets", "snapshot", "timestamp"):
            for ext in ("key", "pub"):
                if not os.path.isfile(os.path.join(out, f"{r}.{ext}")):
                    raise Stop(f"online/{r}.{ext} is missing after the step.")
        io.say("ok: six online key files made.")

    def signers(self):
        io = self.io
        names = self.state["holders"]
        io.say("\nSTEP 5 of 7: choose the two holders who sign")
        if io.auto and not io.answers:
            pick = ["A", "B"]
        else:
            a = io.ask("Which two holders are signing? (default A and B; type two letters, e.g. AB):", auto="AB").upper()
            pick = [c for c in a if c in HOLDERS] or ["A", "B"]
        if len(set(pick)) != 2:
            raise Stop("pick exactly two different holders (the 2 in 2-of-3).")
        self.state["signers"] = sorted(set(pick))
        io.say("signers: " + ", ".join(f"{h}={names[h]}" for h in self.state["signers"]) +
               "; the third holder's stick stays in its safe place, untouched.")

    def sign(self):
        io = self.io
        io.say("\nSTEP 6 of 7: sign the root")
        sigs = self.state["signers"]
        paths = {}
        io.say("Both signers' sticks must be plugged in AT THE SAME TIME when the root is signed.")
        for h in sigs:
            io.say(f"\n--- signer {h}: {self.state['holders'][h]} ---")
            paths[h] = self.stick_path(h, need_key=True, keep=tuple(paths))
        io.say("\nBoth signers' sticks should now be plugged in. Leave them in until signing is finished.")
        pubs = os.path.join(self.work, "pubs")
        others = [os.path.join(pubs, f"{h.lower()}.pub") for h in HOLDERS if h not in sigs]
        online = os.path.join(self.work, "online")
        for ch in self.channels:
            out = os.path.join(self.work, f"out-{ch}")
            if os.path.exists(os.path.join(out, "root.json")):
                io.say(f"channel {ch}: root already made; checking it."); continue
            self.check_signer_keys(paths)       # every signer's key must be readable right now
            io.say(f"\nChannel {ch}: each signer now types their passphrase at the prompt that shows nothing.")
            args = ["create", out, ch, "2", *[os.path.join(paths[h], "root.key") for h in sigs], *others, "--",
                    os.path.join(online, "targets.pub"), os.path.join(online, "snapshot.pub"), os.path.join(online, "timestamp.pub")]
            if self.run_script(*args) != 0:
                self.check_signer_keys(paths)   # a stick pulled out meanwhile is named, not blamed on a passphrase
                raise Stop("signing failed (message above) although both root.key files are still readable, so a wrong "
                           "passphrase is the likely cause. Nothing was written. Run the guide again with the same --work "
                           "folder: it will ask both signers to plug in their sticks together, then retry this step.")
            if not os.path.isfile(os.path.join(out, "root.json")):
                raise Stop("signing reported success but root.json is missing.")

    def check_signer_keys(self, paths):
        """Each signer's root.key must exist and be readable now. Names the holder whose stick is missing."""
        names = self.state["holders"]
        for h, p in paths.items():
            key = os.path.join(p, "root.key")
            try:
                with open(key, "rb") as f:
                    f.read(1)
            except OSError:
                raise Stop(f"holder {h} ({names[h]})'s stick is not plugged in (or is locked): cannot read {key}. "
                           f"Plug it in and unlock it, KEEP the other signer's stick plugged in too (both are needed together), "
                           "then run the guide again with the same --work folder. Nothing was written.")

    def verify_and_sheet(self):
        io = self.io
        io.say("\nSTEP 7 of 7: check the result and print the sheet")
        sheets, solo_note = [], (SOLO_WARNING if self.solo else "")
        for ch in self.channels:
            out = os.path.join(self.work, f"out-{ch}")
            root = os.path.join(out, "root.json")
            if self.run_script("check", out, "2", "3", capture=True) != 0:
                raise Stop(f"the check of channel {ch} FAILED. Do not use these files. Tell the founder.")
            signed = json.load(open(root))["signed"]
            rk = signed["roles"]["root"]
            if rk["threshold"] != 2 or len(set(rk["keyids"])) != 3:
                raise Stop(f"channel {ch}: the root is not 2-of-3 with three different keys. Do not use it.")
            for role in ("targets", "snapshot", "timestamp"):
                if len(signed["roles"][role]["keyids"]) != 1:
                    raise Stop(f"channel {ch}: {role} does not have exactly one key. Do not use it.")
            sheets.append((ch, sha256_file(root), signed))
        lines = ["", "=" * 70, "THE SHEET: all three holders read these lines aloud from the screen, then sign the printout", "=" * 70]
        lines.append("commit:  " + self.state["commit"])
        lines.append("holders: " + ", ".join(f"{h}={n}" for h, n in self.state["holders"].items()) +
                     "   signed: " + "+".join(self.state["signers"]))
        for ch, sha, signed in sheets:
            lines.append(f"\nchannel {ch}   root.json sha256 {sha}")
            lines.append("  root keys (2 of 3 must sign): " + "  ".join(k[:16] for k in signed["roles"]["root"]["keyids"]))
            for role in ("targets", "snapshot", "timestamp"):
                lines.append(f"  {role.ljust(9)} key {signed['roles'][role]['keyids'][0][:16]}")
            lines.append("  expires " + signed["expires"] + "   (put the renewal date in a calendar, 90 days before)")
        if solo_note:
            lines += ["", *solo_note.rstrip().splitlines()]
        lines += ["", "WHAT TO DO WITH EACH STICK AND FILE", *self.custody_lines(),
                  "  Transfer stick    First carry out ONLY the public file(s): " + ", ".join(f"out-{c}/root.json" for c in self.channels) + ". Check",
                  "                    on the online computer that `shasum -a 256 root.json` matches the sha256 above (CEREMONY.md step 8).",
                  "  Online keys       online/*.key are PRIVATE. They go into the GitHub Environment tuf-signing (CEREMONY.md step 9) and",
                  "                    ride on the transfer stick only for that step; then wipe the stick and this computer (shut the live USB down).",
                  "                    Never put a holder's root.key on the transfer stick.",
                  "  Next              Commit root.json under os/rootfs/layers/base/usr/lib/onemind/tuf/<channel>/ in a PR (CEREMONY.md step 9).",
                  "=" * 70]
        text = "\n".join(lines)
        io.say(text)
        with open(os.open(os.path.join(self.work, "SHEET.txt"), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
            f.write(text + "\n")
        io.say(f"(the sheet is also saved in {os.path.join(self.work, 'SHEET.txt')}; it has public values only)")

    def custody_lines(self):
        return ["  Holder sticks     Each holder keeps their own stick in their own place: home, off-site, a trusted person (D-010).",
                "                    The stick is the only copy of the private key. Never copy root.key anywhere else.",
                "  Passphrases       Each holder keeps their own safe. Never in the repo, chat or email."]

    def release_proof(self):
        """Rehearsal only: the existing rehearsal signs a test release and checks it as a box would."""
        d = os.path.join(self.work, "release-proof")
        if os.path.exists(d):
            shutil.rmtree(d)
        if self.run_script("rehearse", d, capture=True, quiet=True) != 0:
            raise Stop("the release proof (a signed test release checked as a box would) FAILED.")

    # ---- the whole walk ----
    def run(self):
        io = self.io
        os.makedirs(self.work, mode=0o700, exist_ok=True)
        os.chmod(self.work, 0o700)
        io.open_log(os.path.join(self.work, "guide.log"))
        io.say(self.NEEDS)
        if self.rehearsal:
            io.say("REHEARSAL: throwaway keys in " + self.work + ". Nothing here is ever used for real.\n")
        if self.solo:
            io.say(SOLO_WARNING, err=True)
        if self.load_state():
            io.say("Resuming an earlier run: finished steps are skipped.\n")
        else:
            io.pause("Press Enter to begin")
        self.preflight()          # every run, including a resume: the network must be off NOW
        self.save()
        self.step("holders", self.holders)
        self.step("keys", self.keys)
        self.step("online", self.online_keys)
        self.step("signers", self.signers)
        self.step("sign", self.sign)
        self.step("sheet", self.verify_and_sheet)
        if self.rehearsal:
            self.step("release-proof", self.release_proof)
            io.say(f"\n== REHEARSAL PASSED: guided 3-holder walk ({self.MODE}), 2-of-3 root, online keys, a signed release verified. Delete {self.work}.")
        else:
            io.say("\nCEREMONY COMPLETE. Thank you. Follow the list above, then wipe this computer.")


def yubico_ca(environ):
    """The Yubico PIV attestation CA file for a REAL YubiKey ceremony, or Stop. Required: without it the check
    that each key was made on a real YubiKey proves nothing (any software can mint an f9-style certificate for
    an imported key). The spare-trial bypass of scripts/tuf-bootstrap-root.sh is refused here."""
    if environ.get("ONEMIND_ATTEST_WITHOUT_CA"):
        raise Stop("ONEMIND_ATTEST_WITHOUT_CA is set. Skipping Yubico's CA is for the spare trial only, never the "
                   "ceremony: unset it and run again.")
    ca = environ.get("YUBICO_PIV_CA", "")
    if not ca or not os.path.isfile(ca) or not os.path.getsize(ca):
        raise Stop("set YUBICO_PIV_CA to Yubico's PIV attestation CA file, downloaded and compared (sha256 on the "
                   "checklist) BEFORE going offline (CEREMONY.md). Without it the check that each key was made on a "
                   "real YubiKey proves nothing.")
    return ca



# ======================================================================================================================
# The YubiKey ceremony (D-031): CEREMONY-CHECKLIST.md part Y, Y0 to Y13, as one guided walk.
#
# The checklist stays the source of truth and the paper sheet; this walk runs its commands in its order and checks each
# result before it goes on. Offline part (the Debian live laptop, network off): Y0 to Y9. Online part (the Mac, a
# separate run with --online <transfer drive>): Y10 to Y13. A rehearsal (--rehearsal) runs the SAME code end to end on
# throwaway SoftHSM tokens, with stand-ins for ykman and gh (os/update/rehearsal-standins.py) and temp folders for the
# sticks and the drive.
#
# Every tool that asks for a PIN, PUK or passphrase (ykman, tuf-bootstrap-root.sh, openssl, age) runs on its own
# pseudo-terminal: your keystrokes go straight to the tool, which hides them; this program never reads, stores, logs or
# prints one. What the tool shows is scanned in memory for the expected result (for example "attestation OK") and
# then dropped; it never reaches guide.log.
# ======================================================================================================================
ROLES = ("targets", "snapshot", "timestamp")
TUF_SECRETS = {"targets": "ONEMIND_TUF_TARGETS_KEY", "snapshot": "ONEMIND_TUF_SNAPSHOT_KEY",
               "timestamp": "ONEMIND_TUF_TIMESTAMP_KEY"}
GH_REPO = "onemindos/ONEMINDOS"
RAUC_CA = os.path.join(REPO, "scripts", "rauc-ca.sh")
OFFLINE_SH = os.path.join(REPO, "scripts", "ceremony-offline.sh")
CLOCK_CHECK = os.path.join(REPO, "os", "update", "clock-check.sh")
STANDINS = os.path.join(REPO, "os", "update", "rehearsal-standins.py")
STANDIN_MARKER = "ONEMIND-REHEARSAL-STAND-IN"
REHEARSAL_SERIALS = ("11111111", "22222222", "33333333")
ATTEST_OK = "attestation OK: the key was made on this YubiKey and cannot leave it"
POLICY_OK = "PIN policy always, touch policy always"
# Exactly what Y8 copies, public files as they are, private files only as age files (CEREMONY.md step 3).
PUBLIC_FILES = (["out/root.json", "out/1.root.json"]
                + [f"pubs/{x}{s}" for x in "abc" for s in (".pub", "-attest.pem", "-f9.pem", "-ykman.pub")]
                + [f"online/{r}.pub" for r in ROLES] + ["rauc-ca/rauc-ca.pem", "rauc/signer.pem"])
PRIVATE_FILES = [f"online/{r}.key" for r in ROLES] + ["rauc/signer.key"]      # never rauc-ca.key
DRIVE_DIRS = ("out", "pubs", "online", "rauc", "rauc-ca", "sb")
# The optional Secure Boot part of Y7c (KEYS.md "Secure Boot keys", Proposed, needs Zeus; D-043 "the one key ceremony
# makes every key, Secure Boot keys included"). Generation only: enrolling the keys into a box's firmware is a later,
# separate owner step (os/secureboot/README.md). Debian 13 tools only: openssl, efitools, uuid-runtime (sbctl is not
# in trixie). PK and KEK are passphrase-protected files that live on the two LUKS CA sticks (option B); db signs every
# UKI in CI with no person present, so it travels to the GitHub environment secureboot-signing like the online keys
# (age-encrypted on the drive) and keeps one passphrase-protected backup on the sticks.
SB_KEYS = ("PK", "KEK", "db")
SB_AUTH = (("PK", "PK", "PK", False), ("KEK", "PK", "KEK", False), ("db", "KEK", "db", False),
           ("KEK-append", "PK", "KEK", True), ("db-append", "KEK", "db", True))     # (file, signed by, list, append)
SB_PUBLIC = ([f"sb/{k}{e}" for k in SB_KEYS for e in (".crt", ".cer", ".esl")]
             + [f"sb/{a[0]}.auth" for a in SB_AUTH] + ["sb/owner-guid.txt"])
SB_PRIVATE = ["sb/db.key"]
SB_ON_STICKS = ("PK.key", "KEK.key", "db.key.enc", "PK.crt", "KEK.crt", "db.crt", "owner-guid.txt")
SB_TRUST = ("db.crt", "PK.crt", "KEK.crt", "PK.esl", "KEK.esl", "db.esl", "PK.auth", "KEK.auth", "db.auth")
SB_TOOLS = ("openssl", "uuidgen", "cert-to-efi-sig-list", "sign-efi-sig-list")
SB_SECRETS = {"ONEMIND_SB_DB_KEY": ("age", "sb/db.key.age"), "ONEMIND_SB_DB_CERT": ("file", "sb/db.crt")}
SECRET_ENVS = (PASSPHRASE_ENV, PIN_ENV, "ONEMIND_ATTEST_WITHOUT_CA", "ONEMIND_CEREMONY_ALLOW_NETWORK",
               "ONEMIND_RAUC_REHEARSAL_ONLINE")
PROMPT_RE = re.compile(rb"(pass ?phrase|password)[^\n]*:\s*$", re.I)
SLOT_9C_RE = re.compile(r"slot[ \t]+9c|\(9c\)|^[ \t]*9c([ \t]|:)", re.I | re.M)

NEEDS_YUBIKEY = """\
WHAT YOU NEED AND HOW LONG IT TAKES  (YubiKey ceremony, CEREMONY-CHECKLIST.md part Y; read it before you start)

  Time      About 2 hours the first time (offline part), then about 30 minutes on the Mac (online part).
            Rehearsal (SoftHSM tokens, nothing real): a few minutes.
  People    You alone (D-031: the founder is the sole key holder). Two YubiKeys sign, all three make a key; the three
            YubiKeys are kept in three different places afterwards.
  Things    - 3 YubiKeys (YubiKey 5 series, PIV), new or holding nothing you need. You have NO spare: the trial (Y1)
              runs on one of the three and the guide resets it afterwards; nothing from the trial is kept.
            - This laptop booted from the Debian live USB, network OFF (Wi-Fi, Bluetooth, cable).
            - The exFAT transfer drive and two LUKS CA sticks, made before the day (CEREMONY.md "Before the day").
            - ykman, ykcs11 (libykcs11), pcscd, softhsm2, age, openssl and the pinned python-tuf venv, installed
              BEFORE going offline; PYKCS11LIB and YUBICO_PIV_CA set, the CA's sha256 written on paper.
            - The printed checklist part Y and a pen; a phone to compare the clock.
  You       type every PIN, PUK and passphrase yourself at the tool's own prompt, which shows nothing. Touch the
            YubiKey when it blinks. Three wrong PINs lock the PIN (the PUK unlocks it). A PIN is never stored with
            its YubiKey. This program never sees what you type.
  You can stop at any time (Ctrl+C) and continue later: run the same command with the same --work folder.
"""

TRIAL_TEXT = """\
  Why a trial on a production key is safe (you have no spare): the trial proves, on this exact model and firmware,
  that the PIN, the touch, the attestation and signing work, BEFORE any real key exists. Its key and the two
  throwaway file keys are only used for a throwaway root that is deleted at once; then the YubiKey is RESET, which
  erases every PIV key and sets the default PIN, PUK and management key again. In Y2 it is prepared like the other
  two and in Y4 a NEW key is made on it. Nothing from the trial is kept anywhere."""

SB_TEXT = """\
  OPTIONAL: the Secure Boot owner keys (KEYS.md "Secure Boot keys", PROPOSED, not yet your decision).
    Made now, here, while everything is set up: PK (owns the firmware's key lists), KEK (may change them) and db (signs
    every OneMind kernel). PK and KEK go onto your two CA sticks, each locked with a Secure Boot passphrase you type;
    db goes to GitHub (environment secureboot-signing, main only) for the nightly builds, plus a locked backup on the
    sticks. Only public files go into the repo.
    NOT done today: putting them into the Dell's (or any box's) firmware ("enrolment"). That is a separate, later step
    once the box runs stable, because a mistake there can stop a computer from starting; making the keys cannot.
  You type the Secure Boot passphrase about ten times (openssl and sign-efi-sig-list each ask). Use ONE passphrase
  for all of them and keep it with your PINs, never with the sticks."""

OPTION_B_TEXT = """\
  KEYS.md decision 1 (where the RAUC CA lives) is PROPOSED, not yet your decision:
    Option B now: one RAUC CA key, made here as an encrypted file (you type its passphrase at openssl's prompt),
    copied onto your two LUKS CA sticks kept in two different places, never online. Option A (the CA on YubiKeys)
    later, when the tool for it exists. Option C (no CA) is refused.
  Only you can confirm it. If you are not ready to, stop here: the root made so far stays in the work folder and the
  guide continues at this step when you run it again."""


def _isatty(fd):
    try:
        return os.isatty(fd)
    except OSError:
        return False


def _wait_no_echo(fd, limit=3.0):
    """Wait until the tool has switched echo off on its terminal (it does that before reading a passphrase)."""
    end = time.monotonic() + limit
    while time.monotonic() < end:
        try:
            if not termios.tcgetattr(fd)[3] & termios.ECHO:
                return
        except termios.error:
            return
        time.sleep(0.02)


def run_tty(argv, env, feed=None, stdout_fd=None, timeout=900):
    """Run argv on its own pseudo-terminal. Returns (exit code, what the screen showed).

    Real run (feed None): your keystrokes go straight to the tool; a tool reading a PIN or passphrase switches echo
    off, so what you type never appears on the screen nor in the returned text. The text is kept in memory only so the
    guide can look for the expected result; it is never logged or stored.
    Rehearsal (feed = the throwaway passphrase): this program types it at each passphrase prompt, once echo is off.
    stdout_fd: the tool's standard output goes there instead of the screen (age -d piped into gh secret set)."""
    try:
        pid, fd = pty.fork()
    except OSError as e:
        raise Stop(f"could not open a terminal for {argv[0]}: {e}")
    if pid == 0:                                                   # the child: the tool
        try:
            if stdout_fd is not None:
                os.dup2(stdout_fd, 1)
            os.execvpe(argv[0], argv, env)
        except BaseException as e:                                 # noqa: BLE001  (report, then leave)
            os.write(2, f"cannot run {argv[0]}: {e}\r\n".encode())
        os._exit(127)
    out, mark = bytearray(), 0
    interactive = feed is None and _isatty(0)
    saved = None
    if interactive:
        saved = termios.tcgetattr(0)
        try:
            import fcntl, struct
            ws = fcntl.ioctl(1, termios.TIOCGWINSZ, b"\0" * 8)
            fcntl.ioctl(fd, termios.TIOCSWINSZ, ws)
            struct.unpack("HHHH", ws)
        except Exception:                                           # noqa: BLE001  (window size is cosmetic)
            pass
        tty.setraw(0)
    deadline = time.monotonic() + timeout if feed is not None else None
    secret = feed.encode() if feed else None
    try:
        while True:
            try:
                r, _w, _x = select.select([fd] + ([0] if interactive else []), [], [], 0.1)
            except InterruptedError:
                continue
            if fd in r:
                try:
                    data = os.read(fd, 4096)
                except OSError:
                    data = b""
                if not data:
                    break
                out += data
                os.write(1, data.replace(secret, b"[throwaway]") if secret else data)
            if interactive and 0 in r:
                data = os.read(0, 1024)
                if data:
                    os.write(fd, data)
                else:
                    interactive = False
            if secret and PROMPT_RE.search(bytes(out[mark:])):
                _wait_no_echo(fd)
                os.write(fd, secret + b"\n")
                mark = len(out)
            if deadline and time.monotonic() > deadline:
                os.kill(pid, signal.SIGKILL)
                break
    finally:
        if saved is not None:
            termios.tcsetattr(0, termios.TCSADRAIN, saved)
        os.close(fd)
    _pid, status = os.waitpid(pid, 0)
    rc = os.waitstatus_to_exitcode(status)
    text = out.decode(errors="replace").replace("\r\n", "\n")
    return rc, (text.replace(feed, "[throwaway]") if feed else text)


def big(label, hexstr):
    """A sha256 printed large enough to compare with the paper, four characters at a time."""
    groups = [hexstr[i:i + 4] for i in range(0, len(hexstr), 4)]
    rows = [" ".join(groups[i:i + 4]) for i in range(0, len(groups), 4)]
    bar = "#" * 44
    return "\n".join(["", bar, f"#  {label}", "#", *[f"#     {r}" for r in rows], "#", bar, ""])


def pem_fingerprint(path):
    """sha256 fingerprint of a PEM certificate as openssl prints it (AA:BB:...), without openssl."""
    import base64
    body = "".join(l for l in open(path).read().splitlines() if l and not l.startswith("-----"))
    d = hashlib.sha256(base64.b64decode(body)).hexdigest().upper()
    return ":".join(d[i:i + 2] for i in range(0, 64, 2))


def slot_9c_used(info):
    return bool(SLOT_9C_RE.search(info))


def check_attested(rc, text, pub):
    """yubikey-key's result is accepted only with exit 0, Yubico-CA attestation OK, both policies "always" and a
    public key file that holds no private material. Anything else stops the ceremony."""
    if "attestation FAILED" in text:
        return f"the attestation FAILED (yubikey-key exit {rc})"
    if rc != 0:
        return f"yubikey-key failed (exit {rc})"
    if ATTEST_OK not in text:
        return "yubikey-key did not print `" + ATTEST_OK + "`"
    if "WITHOUT Yubico" in text:
        return "the attestation was checked WITHOUT Yubico's CA; that never counts"
    if POLICY_OK not in text:
        return "yubikey-key did not print `" + POLICY_OK + "`"
    if not os.path.isfile(pub):
        return f"{pub} is missing"
    with open(pub, "rb") as f:
        if b"PRIVATE" in f.read():
            return f"{pub} holds private material"
    return None


def transfer_problems(t):
    """What is wrong with the transfer drive at t (CEREMONY.md step 3, Y8): every public file present; every private
    file ONLY as a passphrase-encrypted age file; no plain .key and no plain private key anywhere on the drive; nothing
    else inside the ceremony's folders. Empty list = good."""
    problems = []
    sb = os.path.isdir(os.path.join(t, "sb"))
    public, private = PUBLIC_FILES + (SB_PUBLIC if sb else []), PRIVATE_FILES + (SB_PRIVATE if sb else [])
    allowed = set(public) | {p + ".age" for p in private}
    for rel in public:
        if not os.path.isfile(os.path.join(t, rel)):
            problems.append(f"missing public file {rel}")
    for rel in private:
        p = os.path.join(t, rel + ".age")
        if not os.path.isfile(p):
            problems.append(f"missing {rel}.age")
            continue
        with open(p, "rb") as f:
            head = f.read(300)
        if not head.startswith(b"age-encryption.org/v1\n") or b"\n-> scrypt " not in head:
            problems.append(f"{rel}.age is not a passphrase-encrypted age file")
    for dp, _dirs, files in os.walk(t):
        for n in files:
            p = os.path.join(dp, n)
            rel = os.path.relpath(p, t)
            if n.endswith(".key"):
                problems.append(f"PLAIN KEY FILE on the drive: {rel}")
            if rel.split(os.sep)[0] in DRIVE_DIRS and rel.replace(os.sep, "/") not in allowed:
                problems.append(f"unexpected file in the ceremony folders: {rel}")
            if not n.endswith(".age"):
                try:
                    with open(p, "rb") as f:
                        if b"PRIVATE KEY" in f.read():
                            problems.append(f"PLAIN PRIVATE KEY inside {rel}")
                except OSError as e:
                    problems.append(f"cannot read {rel}: {e}")
    return problems


def listing(t):
    """`ls -R` of the drive, as lines."""
    lines = []
    for dp, dirs, files in os.walk(t):
        dirs.sort()
        lines.append(os.path.relpath(dp, t) + ":")
        lines += ["  " + n for n in sorted(files)]
    return lines


def media_mounts(kind):
    """Folders under /media or /run/media where a stick is mounted now (Linux): kind "exfat" = an exFAT file system,
    "crypt" = a file system on an unlocked LUKS device. Empty where findmnt is missing (macOS)."""
    ok, out, _e = _probe(["findmnt", "-rn", "-o", "TARGET,SOURCE,FSTYPE"])
    found = []
    for line in out.splitlines() if ok else ():
        parts = line.split(" ")
        if len(parts) != 3:
            continue
        target, source, fstype = (x.replace("\\x20", " ") for x in parts)
        if not target.startswith(("/media/", "/run/media/")):
            continue
        if target in found:
            continue
        if kind == "exfat" and fstype == "exfat":
            found.append(target)
        elif kind == "crypt":
            ok2, t, _e2 = _probe(["lsblk", "-n", "-o", "TYPE", source])
            if ok2 and t.split()[:1] == ["crypt"]:
                found.append(target)
    return found


def _findmnt(field, p):
    ok, out, _e = _probe(["findmnt", "-n", "-o", field, "-T", p])
    lines = out.strip().splitlines() if ok else []
    return lines[0].strip() if lines else ""            # one answer even when mounts are stacked on the folder


def paper_sheet(v):
    """The paper sheet: public values only (serials, key IDs, fingerprints, sha256s) and blanks for your handwriting."""
    off = "(on the offline sheet)" if v.get("online_sheet") else "(not recorded)"
    g = lambda k, d=None: v.get(k) or (off if d is None else d)            # noqa: E731
    ids, ser = v.get("keyids", {}), v.get("serials", {})
    sha = g("root_sha256", "")
    rows = [" ".join(sha[i:i + 4] for i in range(j, j + 16, 4)) for j in range(0, len(sha), 16)] or ["(not recorded)"]
    lines = ["=" * 78,
             "ONEMIND ROOT KEY CEREMONY (D-031) - THE PAPER SHEET   public values only: no PIN, PUK, passphrase or key",
             "Compare every line with CEREMONY-CHECKLIST.md part Y; the checklist is the source of truth.",
             "=" * 78,
             f"Date (UTC): {g('date')}          Place: ______________________________",
             f"Reviewed commit: {g('commit')}",
             f"Yubico PIV CA file sha256 (Y3): {g('ca_sha256')}",
             f"Trial (Y1): production YubiKey {g('trial_serial')}: attestation OK, create + check passed, RESET after: "
             f"{off if v.get('online_sheet') else ('yes' if v.get('trial_reset') else 'NO')}",
             "",
             "YubiKeys (Y4)   serial          root key ID (first 16)",
             *[f"   {h}            {ser.get(h, '____________'):<15} {ids.get(h, '')[:16]}" for h in HOLDERS],
             "",
             f"root.json (Y6/Y7): channel {g('channel', 'security')}, threshold 2 of 3, signed by A and B, expires "
             f"{g('expires')}",
             "  sha256:",
             *["      " + r for r in rows],
             f"Test-sign (Y7b): B and C: {'TEST-SIGN PASSED' if v.get('test_signed') else '(not done)'}",
             "Online keys: " + "  ".join(f"{r} {v.get('online', {}).get(r, '')[:16]}" for r in ROLES),
             f"KEYS.md decision 1, option B confirmed at the table (Y7c): {g('option_b')}",
             f"RAUC CA sha256 fingerprint: {g('rauc_ca_fp')}",
             f"Signer sha256 fingerprint:  {g('signer_fp')}",
             f"Signer expires: {g('signer_expiry')}      CA sticks: copy 1 {g('stick1')}  copy 2 {g('stick2')}",
             *([f"Secure Boot keys (Y7c, optional): owner GUID {v.get('sb_guid', '')}",
                *[f"  {k:<4} sha256 fingerprint: {v.get('sb_fps', {}).get(k, '')}" for k in SB_KEYS],
                "  NOT enrolled in any firmware yet (a later, separate step)"] if v.get("sb") == "yes" else
               [f"Secure Boot keys (Y7c, optional): {v.get('sb') or 'not made'}"]),
             f"Transfer drive (Y8): public files + age files only, no plain .key: {'checked' if v.get('drive_ok') else '____'}",
             "",
             "WRITTEN BY HAND (never type these into a computer):",
             "  Initials (Y7): ______     Transfer passphrase (only here; destroy this line at Y13): ____________________",
             "  YubiKeys stored in three different places (Y16): ______________ / ______________ / ______________",
             "  PINs and PUKs kept apart from every YubiKey: ______________   Succession note sealed, where: __________",
             "  Dry run ID (Y14): ______________   Publish run (Y15): ______________",
             "  Calendar: root renewal 90 days before the expiry above (part B); signer renewal (part C): __________",
             "=" * 78]
    return "\n".join(lines)


class _Walk:
    """What the offline and the online walk share: talking, the state file for resume, the environment, the tools."""
    MODE = None

    def __init__(self, io, work, repo=REPO, rehearsal=False, python=None, stop_after=None, rdir=None):
        self.io, self.work, self.repo, self.rehearsal = io, os.path.abspath(work), repo, rehearsal
        self.python = python or os.environ.get("PYTHON") or "python3"
        self.stop_after = stop_after
        self.rdir = rdir or os.path.join(self.work, "rehearsal")
        self.state_path = os.path.join(self.work, "state.json")
        self.state = {"v": STATE_VERSION, "mode": self.MODE, "rehearsal": rehearsal, "done": []}
        self.net_present = False

    # ---- state ----
    def load_state(self):
        if not os.path.exists(self.state_path):
            return False
        s = json.load(open(self.state_path))
        if s.get("v") != STATE_VERSION or s.get("mode", "sticks") != self.MODE or s.get("rehearsal") != self.rehearsal:
            raise Stop("the work folder holds a ceremony started in a different mode; use a new --work folder")
        self.state = s
        return True

    def save(self):
        tmp = self.state_path + ".tmp"
        with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
            json.dump(self.state, f, indent=1)
        os.replace(tmp, self.state_path)

    def step(self, name, fn):
        if name in self.state["done"]:
            self.io.say(f"[skip] {name}: already done earlier")
            return
        fn()
        self.state["done"].append(name)
        self.save()
        if self.stop_after == name:
            raise Stop(f"stopped after {name} as asked (--stop-after); run again with the same --work to resume")

    # ---- environment and tools ----
    def env(self, **extra):
        env = {k: v for k, v in os.environ.items() if k not in SECRET_ENVS}
        env["PYTHON"] = self.python
        if self.rehearsal:
            r = self.rdir
            env.update(PATH=os.path.join(r, "bin") + os.pathsep + env.get("PATH", "/usr/bin:/bin"),
                       SOFTHSM2_CONF=os.path.join(r, "softhsm2.conf"), PYKCS11LIB=self.softhsm_lib(),
                       YUBICO_PIV_CA=os.path.join(r, "state", "ca.pem"), ONEMIND_STANDIN_STATE=os.path.join(r, "state"),
                       **{PIN_ENV: REHEARSAL_PIN})
            if self.net_present:                       # throwaway tokens only: the scripts then warn instead of refusing
                env.update(ONEMIND_CEREMONY_ALLOW_NETWORK="yes", ONEMIND_RAUC_REHEARSAL_ONLINE="yes")
        env.update(extra)
        return env

    def softhsm_lib(self):
        for c in (os.environ.get("SOFTHSM2_LIB", ""), "/usr/lib/softhsm/libsofthsm2.so",
                  "/usr/lib/x86_64-linux-gnu/softhsm/libsofthsm2.so", "/usr/lib/aarch64-linux-gnu/softhsm/libsofthsm2.so",
                  "/usr/local/lib/softhsm/libsofthsm2.so", "/opt/homebrew/lib/softhsm/libsofthsm2.so"):
            if c and os.path.exists(c):
                return c
        raise Stop("the rehearsal needs SoftHSM (apt-get install softhsm2, or brew install softhsm).")

    def tty(self, argv, stdout_fd=None, **extra):
        return run_tty(argv, self.env(**extra), feed=REHEARSAL_PASS if self.rehearsal else None, stdout_fd=stdout_fd)

    def capture(self, argv, **extra):
        r = subprocess.run(argv, env=self.env(**extra), capture_output=True, text=True, timeout=900)
        return r.returncode, r.stdout + r.stderr

    def which(self, tool):
        return shutil.which(tool, path=self.env().get("PATH"))

    def need_tools(self, tools):
        missing = [t for t in tools if not self.which(t)]
        if missing:
            raise Stop("missing tools: " + ", ".join(missing) + ". Install them while still online "
                       "(CEREMONY.md \"Before the day\"), then run this again.")

    def refuse_standins(self, tools):
        """A real run never uses the rehearsal stand-ins: a stand-in `ykman` would fake the YubiKeys."""
        for t in tools:
            p = self.which(t)
            if p:
                try:
                    with open(p, "rb") as f:
                        head = f.read(4096)
                except OSError:
                    continue
                if STANDIN_MARKER.encode() in head:
                    raise Stop(f"`{t}` on PATH ({p}) is the REHEARSAL stand-in, not the real tool. Remove that folder from "
                               "PATH (open a new shell), then run this again.")

    def check_tuf(self):
        r = subprocess.run([self.python, "-c", "import tuf, securesystemslib"], capture_output=True)
        if r.returncode:
            raise Stop("the python-tuf tools are missing. Install them BEFORE going offline: python3 -m venv V && "
                       "V/bin/pip install --require-hashes --only-binary :all: -r os/update/requirements-tuf.txt, then run "
                       "with PYTHON=V/bin/python (CEREMONY.md).")

    def py(self, code, *args):
        r = subprocess.run([self.python, "-I", "-c", code, *args], capture_output=True, text=True)
        if r.returncode:
            raise Stop(f"could not read a public value: {r.stderr.strip()}")
        return r.stdout.strip()

    def keyid(self, pub):
        return self.py("import sys\nfrom cryptography.hazmat.primitives import serialization as s\n"
                       "from securesystemslib.signer import SSlibKey\n"
                       "print(SSlibKey.from_crypto(s.load_pem_public_key(open(sys.argv[1],'rb').read())).keyid)", pub)

    def attested_serial(self, attest):
        return self.py("import sys\nfrom cryptography import x509\n"
                       "c = x509.load_pem_x509_certificate(open(sys.argv[1],'rb').read())\n"
                       "raw = c.extensions.get_extension_for_oid(x509.ObjectIdentifier('1.3.6.1.4.1.41482.3.7')).value.value\n"
                       "print(int.from_bytes(raw[2:], 'big'))", attest)

    def enddate(self, pem):
        rc, out = self.capture(["openssl", "x509", "-in", pem, "-noout", "-enddate"])
        if rc:
            raise Stop(f"openssl could not read {pem}")
        return out.strip().split("=", 1)[-1]

    def root_facts(self, root_path):
        md = json.load(open(root_path))
        signed = md["signed"]
        exp = datetime.datetime.strptime(signed["expires"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc)
        days = round((exp - datetime.datetime.now(datetime.timezone.utc)).total_seconds() / 86400)
        return md, signed, days

    def ask_match(self, what, value, n, where="from your paper"):
        """Ask for the first n characters of a value as written on paper; stop on a mismatch."""
        a = self.io.ask(f"  Type the first {n} characters of the {what} {where}:", auto=value[:n])
        a = a.replace(" ", "").replace(":", "").lower()
        if len(a) < n or not value.replace(":", "").lower().startswith(a[:n]):
            raise Stop(f"that does not match the {what} shown here. Do not go on: check the paper and the file. "
                       "Nothing was changed; run the guide again with the same --work when it is sorted out.")


class YubiKeyCeremony(_Walk):
    """CEREMONY-CHECKLIST.md part Y, offline part Y0 to Y9, on the Debian live laptop with the network off."""
    MODE = "yubikey"

    def __init__(self, io, work, repo=REPO, rehearsal=False, expect_commit=None, stop_after=None, python=None,
                 channel="security"):
        super().__init__(io, work, repo=repo, rehearsal=rehearsal, python=python, stop_after=stop_after)
        self.expect_commit, self.channel = expect_commit, channel
        self.state.update(serials={}, prepared=[], made=[], keyids={}, sticks={}, channel=channel)

    def p(self, *rel):
        return os.path.join(self.work, *rel)

    def ref(self, h):
        return f"hsm:2?yubikey={self.state['serials'][h]}"

    def script(self, *args, **extra):
        return self.tty(["sh", SCRIPT, *args], **extra)

    # ---- the person's hands, and what ykman sees ----
    def hands(self, serials, text):
        """Real run: tell you what to plug in and wait. Rehearsal: "plug in" the stand-in tokens."""
        if self.rehearsal:
            with open(os.path.join(self.rdir, "state", "plugged.json"), "w") as f:
                json.dump(list(serials), f)
            self.io.say("  (rehearsal: " + text + ")")
            return
        self.io.say("\n  >> " + text)
        self.io.pause("  Press Enter when that is done")

    def plugged(self):
        # Serials come from stdout only: ykman prints its warnings on stderr and still exits 0 (Debian 13, ykman 5.6.1;
        # the 2026-12-06 dress rehearsal read "WARNING: PC/SC not available" as two YubiKeys).
        r = subprocess.run(["ykman", "list", "--serials"], env=self.env(), capture_output=True, text=True, timeout=120)
        if re.search(r"PC/SC not available|Unable to list devices", r.stderr, re.I):
            raise Stop("the smart-card service (pcscd) does not answer this terminal, so the YubiKeys' PIV part cannot be "
                       "reached. Run the guide in a terminal on the laptop's own desktop (Debian's pcscd refuses remote "
                       "and inactive sessions), and if that is already so: `sudo systemctl restart pcscd`, unplug and "
                       f"replug the YubiKey, then run the guide again with the same --work. (ykman said: {r.stderr.strip()})")
        if r.returncode:
            raise Stop(f"ykman could not list the YubiKeys: {(r.stdout + r.stderr).strip()}. Check that pcscd is running "
                       "(sudo systemctl start pcscd), then run the guide again with the same --work.")
        serials = [x.strip() for x in r.stdout.splitlines() if x.strip()]
        odd = [x for x in serials if not x.isdigit()]
        if odd:
            raise Stop(f"ykman listed something that is not a YubiKey serial: {' '.join(odd)}. Stop and ask.")
        return serials

    def one_plugged(self):
        seen = self.plugged()
        if len(seen) != 1:
            raise Stop(f"exactly one YubiKey must be plugged in (seen {len(seen)}: {' '.join(seen) or 'none'}). "
                       "Unplug the others, then run the guide again with the same --work.")
        return seen[0]

    def expect_plugged(self, want):
        seen = self.plugged()
        if sorted(seen) != sorted(want):
            raise Stop(f"plugged in now: {' '.join(seen) or 'none'}; needed exactly {' and '.join(want)}. "
                       "Fix that, then run the guide again with the same --work.")

    def piv_info(self, ser):
        rc, out = self.capture(["ykman", "--device", ser, "piv", "info"])
        if rc:
            raise Stop(f"`ykman piv info` failed for YubiKey {ser}: {out.strip()}. Nothing was changed.")
        return out

    def reset(self, ser):
        self.io.say(f"  Resetting YubiKey {ser} (`ykman --device {ser} piv reset`): ykman asks you to confirm; type y.")
        rc, _t = self.tty(["ykman", "--device", ser, "piv", "reset"])
        if rc:
            raise Stop(f"the reset of YubiKey {ser} did not finish (ykman exit {rc}). Run the guide again with the "
                       "same --work: it starts this step over.")
        if slot_9c_used(self.piv_info(ser)):
            raise Stop(f"YubiKey {ser} still shows a key in slot 9c after the reset. Do not use it; stop and ask.")

    def prepare(self, ser, what):
        """Y2 for one YubiKey: PIN, PUK, management key (generated, PIN-protected), slot 9c empty."""
        io = self.io
        info = self.piv_info(ser)
        if slot_9c_used(info):
            raise Stop(f"YubiKey {ser} already holds a key in slot 9c. A brand-new YubiKey does not. If you are SURE "
                       f"nothing on it is needed, reset it (`ykman --device {ser} piv reset`), then run the guide again "
                       "with the same --work.")
        io.say(f"  Preparing {what} (serial {ser}). ykman asks; you type. After a reset or on a new YubiKey the current "
               "PIN is 123456 and the PUK 12345678. Choose your own: PIN 6 to 8 digits, PUK 8 digits. Write them on "
               "your PIN paper, which is never kept with this YubiKey.")
        for args, name in ((["piv", "access", "change-pin"], "PIN"), (["piv", "access", "change-puk"], "PUK"),
                           (["piv", "access", "change-management-key", "--generate", "--protect"], "management key")):
            io.say(f"\n  -- {name}: `ykman --device {ser} {' '.join(args)}`")
            rc, _t = self.tty(["ykman", "--device", ser, *args])
            if rc:
                raise Stop(f"ykman could not change the {name} of YubiKey {ser} (exit {rc}). Three wrong PINs lock the "
                           "PIN and three wrong PUKs block the PIV part: slow down. Run the guide again with the same "
                           "--work; this YubiKey is prepared again from the start.")
        info = self.piv_info(ser)
        io.say(info.rstrip())
        if re.search(r"using default", info, re.I):
            raise Stop(f"`ykman piv info` still reports a default PIN, PUK or management key on YubiKey {ser}. "
                       "Run the guide again with the same --work to prepare it again.")
        if slot_9c_used(info):
            raise Stop(f"slot 9c of YubiKey {ser} is not empty after preparing it. Stop and ask.")
        if "protected by pin" not in info.lower():
            io.confirm_word("  ykman did not print 'protected by PIN' for the management key. Read the lines above: if "
                            "they say the management key is stored on the YubiKey and protected by your PIN,", "PROTECTED")

    # ---- the walk ----
    def setup_rehearsal(self):
        r = self.rdir
        if os.path.exists(os.path.join(r, "state", "ca.pem")):
            return
        if not shutil.which("softhsm2-util"):
            raise Stop("the rehearsal needs SoftHSM (apt-get install softhsm2, or brew install softhsm).")
        for d in ("bin", "state/tokens", "transfer-drive", "ca-stick-1", "ca-stick-2"):
            os.makedirs(os.path.join(r, d), mode=0o700, exist_ok=True)
        with open(os.path.join(r, "softhsm2.conf"), "w") as f:
            f.write(f"directories.tokendir = {os.path.join(r, 'state', 'tokens')}\nobjectstore.backend = file\n"
                    "log.level = ERROR\n")
        for tool in ("ykman", "gh"):
            p = os.path.join(r, "bin", tool)
            with open(p, "w") as f:
                f.write(f"#!/bin/sh\n# {STANDIN_MARKER}: rehearsal only, never a real {tool}\n"
                        f"exec \"{self.python}\" -I \"{STANDINS}\" {tool} \"$@\"\n")
            os.chmod(p, 0o700)
        rc, out = self.capture([self.python, "-I", STANDINS, "setup", os.path.join(r, "state"), *REHEARSAL_SERIALS])
        if rc:
            raise Stop("could not set up the rehearsal stand-ins (python-pkcs11 and cryptography from "
                       f"os/update/requirements-tuf.txt are needed): {out.strip()}")

    def preflight(self):
        """Y3 (and the safety checks of the Rehearsal checklist), on every run including a resume."""
        io = self.io
        io.say("\nPREFLIGHT (Y3): network off, the reviewed commit, the clock, the tools and Yubico's CA")
        if os.environ.get("CI") or os.environ.get("GITHUB_ACTIONS"):
            raise Stop("refusing: a root key is made by people, offline, never in CI.")
        if not self.rehearsal:
            for k in SECRET_ENVS:
                if os.environ.get(k):
                    raise Stop(f"{k} is set in this shell. A real ceremony types every secret and checks every "
                               "attestation: `unset " + k + "`, then run this again.")
        net = default_route()
        sh_net = subprocess.run(["sh", "-c", '. "$1"; online', "sh", OFFLINE_SH], env=self.env(),
                                capture_output=True).returncode == 0
        if net or sh_net:
            msg = _ROUTE_REASON or ("this computer can reach a network (scripts/ceremony-offline.sh and the guide's own "
                                    "check see a default route). Switch off Wi-Fi and Bluetooth, unplug the cable")
            if not self.rehearsal:
                raise Stop("refusing: " + msg + ", then run this again. The real keys are made only with NO network.")
            self.net_present = True
            io.say("note (rehearsal only): " + msg + "; throwaway keys, so the rehearsal goes on.")
        else:
            io.say("ok: no network route (scripts/ceremony-offline.sh agrees).")
        if inside(self.work, self.repo):
            raise Stop("--work must be OUTSIDE the repository (the repo has to stay clean). Pick a folder elsewhere.")
        commit = git(self.repo, "rev-parse", "HEAD")
        dirty = git(self.repo, "status", "--porcelain")
        if dirty and not self.rehearsal:
            raise Stop("the repository has uncommitted changes (`git status`). The ceremony runs from a clean, reviewed "
                       "commit. Undo the changes, then start again.")
        io.say(f"repository commit: {commit}" + ("   (note, rehearsal only: the tree is not clean)" if dirty else ""))
        if not self.rehearsal:
            want = self.expect_commit or io.ask("Type the first 12 characters of the commit hash written on your checklist:")
            if not want or len(want) < 12 or not commit.startswith(want.lower()):
                raise Stop("that does not match the commit on this computer. Check out the commit on your checklist, "
                           "then start again.")
            io.say("ok: commit matches your checklist.")
        prev = self.state.get("commit")
        if prev and prev != commit:
            raise Stop(f"this ceremony was started at commit {prev[:12]} and the repo is now at {commit[:12]}. Check out "
                       "the original commit to resume, or use a new --work folder.")
        self.state["commit"] = commit
        self.check_tuf()
        if self.rehearsal:
            self.setup_rehearsal()
            self.need_tools(["age", "openssl", "softhsm2-util", "ykman"])
        else:
            self.need_tools(["ykman", "age", "openssl", "shred", "softhsm2-util", "findmnt", "lsblk"])
            self.refuse_standins(["ykman"])
            lib = os.environ.get("PYKCS11LIB", "")
            if not lib or not os.path.exists(lib):
                raise Stop("set PYKCS11LIB to the full path of Yubico's PKCS#11 module (libykcs11.so; `dpkg -L ykcs11`).")
        ca = self.env()["YUBICO_PIV_CA"] if self.rehearsal else yubico_ca(os.environ)
        ca_sha = sha256_file(ca)
        io.say(big("Yubico PIV CA file sha256 (compare with your paper)", ca_sha))
        if self.state.get("ca_sha256") != ca_sha:
            self.ask_match("CA sha256", ca_sha, 16)
            self.state["ca_sha256"] = ca_sha
        io.say(f"ok: Yubico's CA ({ca}) matches the paper.")
        rc, out = self.capture(["sh", CLOCK_CHECK, self.repo])
        io.say(out.strip())
        if rc:
            raise Stop("the clock is wrong (message above). Set it with `sudo date -u -s 'YYYY-MM-DD HH:MM:SS'` from your "
                       "phone's UTC time, then run this again.")
        if not self.state.get("clock_ok") or not self.rehearsal:
            a = io.ask("  Does this UTC time match your phone within a minute? Type SAME (anything else stops):", auto="SAME")
            if a != "SAME":
                raise Stop("set the clock with `sudo date -u -s 'YYYY-MM-DD HH:MM:SS'` (UTC, from your phone), then run "
                           "this again. The root's expiry comes from this clock.")
            self.state["clock_ok"] = True
        os.umask(0o077)
        io.say("ok: tools, module, CA and clock checked; umask 077.")

    def y0(self):
        io = self.io
        io.say("\nY0  SOFTWARE REHEARSALS on this machine (throwaway keys; they must print REHEARSAL PASSED)")
        tmp = tempfile.mkdtemp(prefix="onemind-y0-", dir=self.work)
        try:
            for argv, what in ((["sh", SCRIPT, "rehearse-tokens", os.path.join(tmp, "tokens")], "rehearse-tokens"),
                               (["sh", RAUC_CA, "rehearse", os.path.join(tmp, "rauc")], "rauc-ca.sh rehearse")):
                rc, out = self.capture(argv)
                if rc or "REHEARSAL PASSED" not in out:
                    raise Stop(f"{what} did not print REHEARSAL PASSED (exit {rc}):\n{out.strip()}\nFix the cause "
                               "(usually a missing tool or module) before touching a YubiKey.")
                io.say(f"ok: {what}: REHEARSAL PASSED")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        if not self.rehearsal:
            io.confirm_word("  Did `python3 scripts/ceremony-guide.py --yubikey --rehearsal` print REHEARSAL PASSED on "
                            "this machine?", "PASSED")

    def y1_trial(self):
        io = self.io
        io.say("\nY1  THE TRIAL, on one of your three production YubiKeys (you have no spare)")
        io.say(TRIAL_TEXT)
        self.hands([REHEARSAL_SERIALS[0]], "Plug in ONLY the YubiKey you choose for the trial; unplug every other one.")
        ser = self.one_plugged()
        typed = io.ask(f"  The YubiKey plugged in has serial {ser}. Type that serial (printed on its back) to choose it "
                       "for the trial:", auto=ser)
        if typed != ser:
            raise Stop("that is not the serial of the YubiKey plugged in. Nothing was changed.")
        io.confirm_word(f"  YubiKey {ser} is RESET now and again after the trial (every PIV key on it is erased; nothing "
                        "from the trial is kept).", "TRIAL")
        self.state["trial_serial"], self.state["trial_reset"] = ser, False
        self.save()
        R = self.p("trial")
        shutil.rmtree(R, ignore_errors=True)
        self.reset(ser)
        self.prepare(ser, "the trial YubiKey")
        io.say("\n  -- the trial key ON the YubiKey, attested against Yubico's CA (YUBICO_PIV_CA is set; a run without it "
               "does not count). ykman asks for your PIN; touch the YubiKey when it blinks.")
        rc, t = self.script("yubikey-key", R, "trial", ser)
        why = check_attested(rc, t, os.path.join(R, "trial.pub"))
        if why:
            raise Stop(f"the trial failed: {why}. Stop and diagnose (PC/SC, the module, the CA, the serial) before any "
                       "production key; nothing from the trial is used. Run the guide again with the same --work to "
                       "start the trial over.")
        io.say(f"ok: {ATTEST_OK}; {POLICY_OK}.")
        io.say("\n  -- a throwaway 2-of-3 root with the trial key and two throwaway file keys (CEREMONY.md step 2). The "
               "file keys use a random passphrase the guide makes and forgets; they are deleted in a minute. You type "
               "only the YubiKey PIN, then touch it.")
        throwaway = {PASSPHRASE_ENV: REHEARSAL_PASS if self.rehearsal else secrets.token_urlsafe(24)}
        for args in (("root-key", os.path.join(R, "b"), "root"), ("root-key", os.path.join(R, "c"), "root"),
                     ("online-keys", os.path.join(R, "online")),
                     ("create", os.path.join(R, "out"), self.channel, "2", f"hsm:2?yubikey={ser}",
                      os.path.join(R, "b", "root.key"), os.path.join(R, "c", "root.pub"), "--",
                      *[os.path.join(R, "online", f"{r}.pub") for r in ROLES])):
            rc, t = self.script(*args, **throwaway)
            if rc:
                raise Stop(f"the trial's `{args[0]}` failed (exit {rc}, message above). Diagnose it; run the guide again "
                           "with the same --work to start the trial over.")
        rc, t = self.capture(["sh", SCRIPT, "check", os.path.join(R, "out"), "2", "3"])
        io.say(t.rstrip())
        if rc or "FAIL" in t:
            raise Stop("the trial root's `check 2 3` failed. Stop and diagnose before any production key.")
        shutil.rmtree(R)
        io.say("ok: the trial root passed `check 2 3`; it and its throwaway keys are deleted.")
        self.reset(ser)
        self.state["trial_reset"] = True
        io.say(f"ok: YubiKey {ser} is reset. It is prepared again in Y2 like the other two.")

    def y2_prepare(self):
        io = self.io
        io.say("\nY2  PREPARE A, B AND C, one at a time (PIN, PUK, management key, slot 9c empty)")
        serials, prepared = self.state["serials"], self.state["prepared"]
        for i, h in enumerate(HOLDERS):
            if h in prepared:
                io.say(f"  YubiKey {h}: already prepared."); continue
            self.hands([REHEARSAL_SERIALS[i]], f"Plug in ONLY the YubiKey you will call {h}; unplug every other one.")
            ser = self.one_plugged()
            for k, v in serials.items():
                if k != h and v == ser:
                    raise Stop(f"that YubiKey ({ser}) is already {k}. Each of A, B and C is a different YubiKey.")
            io.confirm_word(f"  YubiKey serial {ser} becomes {h}. Write '{h} = {ser}' on the checklist (public).", h)
            serials[h] = ser
            self.save()
            self.prepare(ser, f"YubiKey {h}")
            prepared.append(h)
            self.save()
            io.say(f"ok: YubiKey {h} ({ser}) is prepared. Unplug it.")

    def y4_keys(self):
        io = self.io
        io.say("\nY4  THE ROOT KEYS, made ON each YubiKey, each attested against Yubico's CA")
        pubs = self.p("pubs")
        os.makedirs(pubs, mode=0o700, exist_ok=True)
        made, keyids = self.state["made"], self.state["keyids"]
        for h in HOLDERS:
            if h in made:
                io.say(f"  YubiKey {h}: key already made."); continue
            ser, n = self.state["serials"][h], h.lower()
            self.hands([ser], f"Plug in ONLY YubiKey {h} (serial {ser}).")
            self.expect_plugged([ser])
            if os.path.exists(os.path.join(pubs, f"{n}-attestation-FAILED")):
                raise Stop(f"YubiKey {h} failed its attestation earlier (evidence in {pubs}/{n}-attestation-FAILED). Do "
                           "not use it for a root key; stop and ask.")
            left = [f for f in (f"{n}-attest.pem", f"{n}-f9.pem", f"{n}-ykman.pub", f".{n}.pub.unattested")
                    if os.path.exists(os.path.join(pubs, f))]
            if left and not os.path.exists(os.path.join(pubs, f"{n}.pub")):
                keep = os.path.join(pubs, f"interrupted-{n}-{int(time.time())}")
                os.makedirs(keep)
                for f in left:
                    os.replace(os.path.join(pubs, f), os.path.join(keep, f))
                io.say(f"  note: files from an interrupted run were moved to {keep} (public evidence only).")
            io.say(f"  ykman asks for YubiKey {h}'s PIN (it protects the management key); touch it when it blinks.")
            rc, t = self.script("yubikey-key", pubs, n, ser)
            why = check_attested(rc, t, os.path.join(pubs, f"{n}.pub"))
            if why:
                if "already holds a key in slot 9c" in t:
                    self.state["prepared"].remove(h)
                    if "y2" in self.state["done"]:
                        self.state["done"].remove("y2")
                    self.save()
                    raise Stop(f"YubiKey {h} ({ser}) holds a key from an interrupted run that was never attested; nothing "
                               f"has used it. Start this YubiKey over: `ykman --device {ser} piv reset`, then run the "
                               "guide again with the same --work: it prepares it (Y2) and makes the key again.")
                raise Stop(f"YubiKey {h}: {why}. If the attestation failed, do not use this YubiKey; keep the evidence "
                           f"in {pubs} for review and stop. Otherwise fix the cause and run the guide again with the same "
                           "--work.")
            keyids[h] = self.keyid(os.path.join(pubs, f"{n}.pub"))
            made.append(h)
            self.save()
            io.say(f"ok: YubiKey {h}: {ATTEST_OK}.\n  Write on the checklist (Y4): {h} serial {ser}, root key ID "
                   f"{keyids[h][:16]}. Unplug it.")

    def y5_online(self):
        self.io.say("\nY5  THE ONLINE KEYS (targets, snapshot, timestamp)")
        out = self.p("online")
        if os.path.isdir(out):
            shutil.rmtree(out)                        # a half-made set from an interrupted run: remake it whole
        rc, _t = self.script("online-keys", out)
        if rc:
            raise Stop("making the online keys failed (message above). Run the guide again with the same --work.")
        for r in ROLES:
            for ext in ("key", "pub"):
                if not os.path.isfile(os.path.join(out, f"{r}.{ext}")):
                    raise Stop(f"online/{r}.{ext} is missing after the step.")
        self.io.say("ok: six online key files made.")

    def y6_create(self):
        io = self.io
        io.say("\nY6  SIGN THE ROOT with YubiKeys A and B plugged in together")
        s = self.state["serials"]
        self.hands([s["A"], s["B"]], f"Plug in YubiKeys A ({s['A']}) and B ({s['B']}) TOGETHER. C stays away.")
        self.expect_plugged([s["A"], s["B"]])
        out = self.p("out")
        if os.path.isdir(out) and not os.path.exists(os.path.join(out, "root.json")):
            shutil.rmtree(out)
        io.say(f"  You type A's PIN, then B's: each prompt shows the YubiKey's serial (A is {s['A']}, B is {s['B']}). "
               "Touch each YubiKey when it blinks.")
        rc, _t = self.script("create", out, self.channel, "2", self.ref("A"), self.ref("B"), self.p("pubs", "c.pub"), "--",
                             *[self.p("online", f"{r}.pub") for r in ROLES])
        if rc or not os.path.isfile(os.path.join(out, "root.json")):
            raise Stop("signing failed (message above): a wrong PIN, a missed touch or an unplugged YubiKey. Nothing was "
                       "written. Three wrong PINs lock a PIN: slow down. Run the guide again with the same --work.")
        io.say("ok: root.json and 1.root.json written.")

    def y7_check(self):
        io = self.io
        io.say("\nY7  CHECK THE ROOT as a box would (`check 2 3`)")
        root = self.p("out", "root.json")
        rc, t = self.capture(["sh", SCRIPT, "check", self.p("out"), "2", "3"])
        io.say(t.rstrip())
        if rc or "FAIL" in t:
            raise Stop("`check 2 3` FAILED. Do not use these files; stop and ask.")
        md, signed, days = self.root_facts(root)
        rk = signed["roles"]["root"]
        if rk["threshold"] != 2 or set(rk["keyids"]) != set(self.state["keyids"].values()):
            raise Stop("the root is not 2 of 3 with exactly the three key IDs from Y4. Do not use it; stop and ask.")
        for r in ROLES:
            if len(signed["roles"][r]["keyids"]) != 1:
                raise Stop(f"{r} does not have exactly one key. Do not use it.")
        if len(md["signatures"]) != 2:
            raise Stop("the root does not carry exactly two signatures (A and B). Do not use it.")
        if not 360 <= days <= 366:
            raise Stop(f"the root has {days} days left, not about 365: this clock is wrong. Do not use it.")
        sha = sha256_file(root)
        self.state.update(root_sha256=sha, expires=signed["expires"],
                          online={r: signed["roles"][r]["keyids"][0] for r in ROLES})
        io.say(big("sha256 of root.json: write it on the checklist at Y7", sha))
        io.say(f"  threshold 2 of 3; key IDs A {self.state['keyids']['A'][:16]}  B {self.state['keyids']['B'][:16]}  "
               f"C {self.state['keyids']['C'][:16]} (they match Y4); {days} days left.")
        a = io.ask("  When it is written, type its LAST 4 characters from your paper:", auto=sha[-4:])
        if a.replace(" ", "").lower() != sha[-4:]:
            raise Stop("that does not match. Copy the sha256 again carefully, then run the guide again with the same --work.")

    def y7b_test_sign(self):
        io = self.io
        io.say("\nY7b TEST-SIGN with YubiKeys B and C (C has never signed yet)")
        s = self.state["serials"]
        self.hands([s["B"], s["C"]], f"Plug in YubiKeys B ({s['B']}) and C ({s['C']}) TOGETHER. A stays away.")
        self.expect_plugged([s["B"], s["C"]])
        scratch = self.p("test-sign")
        shutil.rmtree(scratch, ignore_errors=True)
        io.say(f"  You type B's PIN, then C's: each prompt shows the serial (B is {s['B']}, C is {s['C']}). Touch each "
               "when it blinks.")
        rc, t = self.script("test-sign", self.p("out", "root.json"), scratch, self.ref("B"), self.ref("C"))
        if rc or "TEST-SIGN PASSED" not in t or os.path.exists(scratch):
            raise Stop("test-sign did not print TEST-SIGN PASSED (message above). C is not usable as the third key: stop "
                       "and ask.")
        self.state["test_signed"] = True
        io.say("ok: TEST-SIGN PASSED; the scratch copy is destroyed. Unplug B and C.")

    def y7c_rauc(self):
        io = self.io
        io.say("\nY7c THE RAUC CA AND THIS YEAR'S SIGNER (KEYS.md decision 1)")
        if not self.state.get("option_b"):
            io.say(OPTION_B_TEXT)
            a = io.ask("  Type OPTION-B to confirm option B now (anything else stops here; nothing is made):", auto="OPTION-B")
            if a != "OPTION-B":
                raise Stop("KEYS.md decision 1 (option B) is not confirmed, so no RAUC CA is made. Everything up to Y7b is "
                           "kept in the work folder. When you have decided, run the guide again with the same --work; it "
                           "continues here.")
            self.state["option_b"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
            self.save()
        ca, rauc = self.p("rauc-ca"), self.p("rauc")
        if not all(os.path.isfile(os.path.join(ca, f)) for f in ("rauc-ca.key", "rauc-ca.pem")):
            shutil.rmtree(ca, ignore_errors=True)
            shutil.rmtree(rauc, ignore_errors=True)
            io.say("  openssl asks for a NEW CA passphrase twice, then once more. Keep it with your PINs, never with the "
                   "CA sticks.")
            rc, t = self.tty(["sh", RAUC_CA, "ca", ca])
            if rc or "RAUC CA (write on the sheet)" not in t:
                raise Stop("making the RAUC CA failed (message above). Run the guide again with the same --work.")
        with open(os.path.join(ca, "rauc-ca.key"), "rb") as f:
            if b"BEGIN ENCRYPTED PRIVATE KEY" not in f.read():
                raise Stop("the RAUC CA key is not encrypted. Stop and ask.")
        if not all(os.path.isfile(os.path.join(rauc, f)) for f in ("signer.key", "signer.pem")):
            shutil.rmtree(rauc, ignore_errors=True)
            year = str(datetime.datetime.now(datetime.timezone.utc).year)
            io.say(f"  The signer for {year}: openssl asks for the CA passphrase once.")
            rc, t = self.tty(["sh", RAUC_CA, "signer", ca, rauc, year])
            if rc or len(re.findall(r"^ok:", t, re.M)) < 2:
                raise Stop("the signer was not issued, or did not print `ok:` twice (message above). Run the guide again "
                           "with the same --work.")
        self.state.update(rauc_ca_fp=pem_fingerprint(os.path.join(ca, "rauc-ca.pem")),
                          signer_fp=pem_fingerprint(os.path.join(rauc, "signer.pem")),
                          signer_expiry=self.enddate(os.path.join(rauc, "signer.pem")))
        self.save()
        io.say(f"\n  Write on the checklist (Y7c):\n    RAUC CA SHA-256 fingerprint: {self.state['rauc_ca_fp']}\n"
               f"    Signer SHA-256 fingerprint:  {self.state['signer_fp']}\n    Signer expires: {self.state['signer_expiry']}")
        if not self.state["sticks"]:                     # the SB keys ride on the same two sticks, so decide first
            self.sb_offer()
        if self.state.get("sb") == "yes":
            self.sb_make()
        for i in (1, 2):
            if str(i) not in self.state["sticks"]:
                self.ca_stick(i)

    def drive_lists(self):
        """What Y8 copies: the checklist's list, plus the Secure Boot files when that optional part was done."""
        sb = self.state.get("sb") == "yes"
        return PUBLIC_FILES + (SB_PUBLIC if sb else []), PRIVATE_FILES + (SB_PRIVATE if sb else [])

    def sb_offer(self):
        """Ask once whether the optional Secure Boot part runs; a rehearsal runs it whenever efitools is installed."""
        io = self.io
        if self.state.get("sb"):
            return
        missing = [t for t in SB_TOOLS if not self.which(t)]
        io.say("\n" + SB_TEXT)
        if self.rehearsal and missing:
            self.state["sb"] = "skipped (rehearsal machine has no " + ", ".join(missing) + ")"
            io.say(f"  note (rehearsal only): {', '.join(missing)} not installed (apt-get install efitools uuid-runtime); "
                   "the Secure Boot part is skipped here.")
            self.save()
            return
        a = io.ask("  Type SB to make the Secure Boot keys now as well, or SKIP to leave them for another day:", auto="SB")
        if a not in ("SB", "SKIP"):
            raise Stop("type SB or SKIP. Nothing was made; run the guide again with the same --work.")
        if a == "SB" and missing:
            raise Stop(f"the Secure Boot part needs {', '.join(missing)}, installed while online (`sudo apt-get install "
                       "efitools uuid-runtime`, or scripts/ceremony-live-prepare.sh). Run the guide again with the same "
                       "--work and type SKIP to go on without it.")
        self.state["sb"] = "yes" if a == "SB" else "skipped at the table"
        self.save()

    def sb_make(self):
        """PK, KEK, db with their .cer, .esl and the five signed .auth files (CEREMONY.md "Secure Boot keys", the real
        run), then the db certificate checked by the release pipeline's own rule (os/assemble/sbrelease.py)."""
        io, d = self.io, self.p("sb")
        need = [d + "/" + f for f in ("PK.key", "KEK.key", "db.key", "db.key.enc")] + [self.p(*r.split("/")) for r in SB_PUBLIC]
        if self.state.get("sb_fps") and all(os.path.isfile(f) for f in need):
            return
        shutil.rmtree(d, ignore_errors=True)
        os.makedirs(d, mode=0o700)
        rc, guid = self.capture(["uuidgen"])
        guid = guid.strip()
        if rc or not re.fullmatch(r"[0-9a-f-]{36}", guid):
            raise Stop("uuidgen did not give an owner GUID. Run the guide again with the same --work.")
        with open(os.path.join(d, "owner-guid.txt"), "w") as f:
            f.write(guid + "\n")
        days, tag = ("1", " REHEARSAL (throwaway)") if self.rehearsal else ("3650", "")
        io.say(f"\n  -- Secure Boot keys. Owner GUID (public): {guid}")
        for k in SB_KEYS:
            lock = k != "db"                  # db must sign in CI without a person: no passphrase on its working copy
            io.say(f"  {k}: " + ("openssl asks for the Secure Boot passphrase twice." if lock else
                                 "no passphrase (the nightly signs with it); it goes to GitHub age-encrypted."))
            rc, _t = self.tty(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-sha256", "-days", days,
                               "-subj", f"/O=OneMind/CN=OneMind Secure Boot {k}{tag}", *([] if lock else ["-nodes"]),
                               "-keyout", os.path.join(d, f"{k}.key"), "-out", os.path.join(d, f"{k}.crt")])
            if rc:
                raise Stop(f"openssl could not make the {k} key (message above). Run the guide again with the same --work.")
            for argv in (["openssl", "x509", "-in", os.path.join(d, f"{k}.crt"), "-outform", "DER", "-out",
                          os.path.join(d, f"{k}.cer")],
                         ["cert-to-efi-sig-list", "-g", guid, os.path.join(d, f"{k}.crt"), os.path.join(d, f"{k}.esl")]):
                rc, out = self.capture(argv)
                if rc:
                    raise Stop(f"`{argv[0]}` failed for {k}: {out.strip()}")
        io.say("  Now the five signed lists: sign-efi-sig-list asks for the Secure Boot passphrase once each.")
        for name, signer, var, append in SB_AUTH:
            rc, _t = self.tty(["sign-efi-sig-list", *(["-a"] if append else []), "-g", guid,
                               "-k", os.path.join(d, f"{signer}.key"), "-c", os.path.join(d, f"{signer}.crt"),
                               var, os.path.join(d, f"{var}.esl"), os.path.join(d, f"{name}.auth")])
            if rc or not os.path.isfile(os.path.join(d, f"{name}.auth")):
                raise Stop(f"signing {name}.auth failed (usually a mistyped passphrase). Run the guide again with the same "
                           "--work; the Secure Boot part starts over.")
        io.say("  The locked backup of db for the CA sticks: openssl asks for the Secure Boot passphrase twice.")
        rc, _t = self.tty(["openssl", "pkey", "-in", os.path.join(d, "db.key"), "-aes256", "-out", os.path.join(d, "db.key.enc")])
        if rc:
            raise Stop("openssl could not lock the db backup. Run the guide again with the same --work.")
        for k in ("PK", "KEK"):
            with open(os.path.join(d, f"{k}.key"), "rb") as f:
                if b"ENCRYPTED PRIVATE KEY" not in f.read():
                    raise Stop(f"{k}.key is not passphrase-protected. Stop and ask.")
        with open(os.path.join(d, "db.key.enc"), "rb") as f:
            if b"ENCRYPTED PRIVATE KEY" not in f.read():
                raise Stop("the db backup is not passphrase-protected. Stop and ask.")
        mode = "rehearsal" if self.rehearsal else "release"
        rc, out = self.capture([self.python, "-I", os.path.join(self.repo, "os", "assemble", "sbrelease.py"), "check-cert",
                                "--cert", os.path.join(d, "db.crt"), "--mode", mode,
                                *(["--pin", os.path.join(d, "db.crt")] if mode == "release" else [])])   # it becomes the pin
        if rc:
            raise Stop(f"the release pipeline would refuse this db certificate: {out.strip()}. Stop and ask.")
        fps = {k: pem_fingerprint(os.path.join(d, f"{k}.crt")) for k in SB_KEYS}
        if len(set(fps.values())) != 3:
            raise Stop("PK, KEK and db do not have three different fingerprints. Stop and ask.")
        self.state.update(sb_guid=guid, sb_fps=fps)
        self.save()
        io.say("\n  Write on the checklist (Secure Boot, optional part of Y7c):\n    owner GUID: " + guid + "\n" +
               "\n".join(f"    {k:<4} SHA-256 fingerprint: {fps[k]}" for k in SB_KEYS) +
               "\nok: Secure Boot PK, KEK and db made; 17 files; the release pipeline accepts the db certificate. They "
               "are NOT enrolled in any firmware.")

    def stick_checks(self, p, what):
        """A real stick: an existing, writable folder on a separate device, not on this computer's disk."""
        if not p or not os.path.isdir(p):
            raise Stop(f"that folder does not exist. Mount the {what} and give the folder it is mounted at.")
        p = os.path.realpath(p)
        if inside(p, self.repo) or inside(p, self.work):
            raise Stop(f"that folder is on this computer's disk, not on the {what}.")
        if os.stat(p).st_dev == os.stat(self.work).st_dev:
            raise Stop(f"that folder is on the same device as the work folder, so it is not the {what}.")
        if not sys.platform.startswith("linux"):
            raise Stop(f"the {what} is checked on the Debian live laptop (Linux) only.")
        if os.statvfs(p).f_flag & os.ST_RDONLY:
            raise Stop(f"the {what} is mounted read-only. Eject it in the Files window, plug it in again, and run the "
                       "guide again with the same --work.")
        self.ensure_writable(p, what)
        return p

    def ensure_writable(self, p, what):
        """The stick folder p must be writable by this user; offer to take ownership when it is not."""
        if not os.access(p, os.W_OK):
            # A stick freshly formatted on this laptop (GNOME Disks, LUKS + Ext4) is mounted owned by root, so the live
            # user cannot write to it (found in the 2026-12-06 dress rehearsal). The fix is to take ownership.
            cmd = ["sudo", "chown", f"{os.getuid()}:{os.getgid()}", p]
            self.io.say(f"  The {what} is mounted, but this user may not write to it yet (a stick just formatted on this "
                        f"laptop belongs to the administrator). The fix is: {' '.join(cmd)}")
            if self.io.ask("  Type FIX and the guide runs that command for you (anything else stops):") == "FIX":
                subprocess.run(cmd)
            if not os.access(p, os.W_OK):
                raise Stop(f"this user still may not write to the {what}. Run `{' '.join(cmd)}` yourself, then run the "
                           "guide again with the same --work.")

    def ask_mount(self, what, kind):
        """Ask where a stick is mounted, offering the one mounted stick of that kind when there is exactly one."""
        found = media_mounts(kind)
        if len(found) == 1:
            a = self.io.ask(f"  The {what} seems to be mounted at {found[0]}. Press Enter to use it, or type another "
                            "folder:")
            return a or found[0]
        if found:
            self.io.say(f"  Sticks of that kind mounted now: {', '.join(found)}")
        return self.io.ask(f"  Type the folder where the {what} is mounted:")

    def ca_stick(self, i):
        io = self.io
        io.say(f"\n  -- CA stick {i} of 2 (LUKS)")
        src = {f: self.p("rauc-ca", f) for f in ("rauc-ca.key", "rauc-ca.pem")}
        sb_src = {f: self.p("sb", f) for f in SB_ON_STICKS} if self.state.get("sb") == "yes" else {}
        if self.rehearsal:
            p = os.path.join(self.rdir, f"ca-stick-{i}")
            io.say(f"  (rehearsal: CA stick {i} is the folder {p})")
            mp, sid = p, f"rehearsal-{i}"
        else:
            io.say(f"  Plug in CA stick {i} ONLY, unlock it (LUKS passphrase in the desktop's prompt or "
                   "`sudo cryptsetup open`), and mount it.")
            p = self.stick_checks(self.ask_mount(f"CA stick {i}", "crypt"), f"CA stick {i}")
            source = _findmnt("SOURCE", p)
            ok, out, _e = _probe(["lsblk", "-n", "-o", "TYPE", source]) if source else (False, "", "")
            if not ok or out.split()[:1] != ["crypt"]:
                raise Stop(f"that folder is not on a LUKS-encrypted device (lsblk says {out.strip() or 'nothing'} for "
                           f"{source or '?'}). The CA key goes only onto the two LUKS sticks.")
            mp = _findmnt("TARGET", p) or p
            sid, _note = stick_identity(p)
            for k, v in self.state["sticks"].items():
                if v.get("id") and v["id"] == sid:
                    raise Stop(f"that is CA stick {k} again. The two copies go onto two different sticks.")
        dest = os.path.join(p, "onemind-rauc-ca")
        sb_dest = os.path.join(p, "onemind-secureboot")
        plan = [(os.path.join(dest, f), s) for f, s in src.items()] + [(os.path.join(sb_dest, f), s) for f, s in sb_src.items()]
        for d, s in plan:
            os.makedirs(os.path.dirname(d), mode=0o700, exist_ok=True)
            if os.path.exists(d) and sha256_file(d) != sha256_file(s):
                raise Stop(f"{d} already holds a DIFFERENT file. Use an empty CA stick; never overwrite a key.")
            if not os.path.exists(d):
                shutil.copyfile(s, d)
        os.sync()
        for d, s in plan:
            a, b = sha256_file(s), sha256_file(d)
            io.say(f"  sha256 {os.path.relpath(d, p)}: here {a}\n      {' ' * len(os.path.relpath(d, p))}stick {b}")
            if a != b:
                raise Stop(f"the copy of {os.path.relpath(d, p)} on CA stick {i} differs from the original. Do not use that stick.")
        io.say(f"ok: CA stick {i} holds rauc-ca.key and rauc-ca.pem" + (", and the Secure Boot PK, KEK and db backup"
                                                                        if sb_src else "") + ", compared.")
        if not self.rehearsal:
            io.say(f"  Now eject it: in the Files window click the eject arrow next to the stick (that also locks it). "
                   f"From a terminal instead: `udisksctl unmount -b <device>` then `udisksctl lock -b <LUKS device>`, "
                   f"or `sudo umount {mp}` then `sudo cryptsetup close <its mapper name>`. Then unplug it and put it aside.")
            io.pause("  Press Enter when it is unmounted")
            if os.path.ismount(mp) or os.path.exists(os.path.join(dest, "rauc-ca.key")) or \
                    os.path.exists(os.path.join(sb_dest, "PK.key")):
                raise Stop(f"CA stick {i} is still mounted at {mp}. Unmount it, then run the guide again with the same "
                           "--work.")
        self.state["sticks"][str(i)] = {"id": sid}
        self.state[f"stick{i}"] = "sha256 compared"
        self.save()

    def y8_transfer(self):
        io = self.io
        io.say("\nY8  COPY TO THE exFAT TRANSFER DRIVE (before any reboot: this live system keeps the work in RAM)")
        if self.rehearsal:
            t = os.path.join(self.rdir, "transfer-drive")
            io.say(f"  (rehearsal: the transfer drive is the folder {t})")
        else:
            io.say("  Plug in the exFAT transfer drive and mount it.")
            t = self.stick_checks(self.ask_mount("transfer drive", "exfat"), "transfer drive")
            fstype = _findmnt("FSTYPE", t)
            if fstype != "exfat":
                raise Stop(f"the transfer drive is {fstype or 'unknown'}, not exFAT (CEREMONY.md \"Before the day\"). Use "
                           "the exFAT drive made for the day.")
        for d in DRIVE_DIRS:
            if os.path.exists(os.path.join(t, d)):
                if self.state.get("drive") == t:
                    shutil.rmtree(os.path.join(t, d))      # this guide's own copy from an interrupted Y8: redo it whole
                else:
                    raise Stop(f"the drive already has a folder '{d}'. Use the freshly erased exFAT transfer drive.")
        self.state["drive"] = t
        self.save()
        public, private = self.drive_lists()
        for rel in public:
            s = self.p(*rel.split("/"))
            if not os.path.isfile(s):
                raise Stop(f"{rel} is missing in the work folder; an earlier step did not finish.")
            os.makedirs(os.path.dirname(os.path.join(t, rel)), exist_ok=True)
            shutil.copyfile(s, os.path.join(t, rel))
        io.say("ok: public files copied: " + ", ".join(public))
        io.say(f"\n  Now the {len(private)} PRIVATE files, each only as an age file. age asks for the TRANSFER passphrase "
               f"twice per file: use the SAME one for all {len(private)}, and never leave it empty (age would invent one). "
               "Write it only on the paper sheet; that line is destroyed at Y13.")
        for rel in private:
            dst = os.path.join(t, rel + ".age")
            io.say(f"\n  -- age -p -o {rel}.age  ({rel})")
            rc, out = self.tty(["age", "-p", "-o", dst, self.p(*rel.split("/"))])
            if re.search(r"autogenerated passphrase", out, re.I):
                if os.path.exists(dst):
                    os.remove(dst)
                raise Stop("age made up a passphrase because the prompt was left empty. That file was deleted. Run the "
                           "guide again with the same --work and TYPE the transfer passphrase.")
            if rc or not os.path.isfile(dst):
                if os.path.exists(dst):
                    os.remove(dst)
                raise Stop(f"age did not encrypt {rel} (exit {rc}). Run the guide again with the same --work.")
        os.sync()
        problems = transfer_problems(t)
        io.say("\n  ls -R of the transfer drive:\n    " + "\n    ".join(listing(t)))
        if problems:
            raise Stop("the transfer drive is NOT right: " + "; ".join(problems) + ". Do not take it to the online "
                       "computer. Run the guide again with the same --work: Y8 is redone from the start.")
        sha = sha256_file(os.path.join(t, "out", "root.json"))
        if sha != self.state["root_sha256"]:
            raise Stop("root.json on the drive does not match Y7. Do not use the drive; run the guide again with the same --work.")
        self.state["drive_ok"] = True
        io.say(f"ok: no plain .key on the drive; the {len(private)} private files are age files; root.json sha256 {sha} "
               "matches Y7.")
        if not self.rehearsal:
            io.say(f"  Eject the drive now: the eject arrow next to it in the Files window (or "
                   f"`sudo umount {_findmnt('TARGET', t) or t}`), then unplug it.")
            io.pause("  Press Enter when it is unmounted")

    def y9_shred(self):
        io = self.io
        io.say("\nY9  SECURE DELETION on this machine")
        files = [self.p(*r.split("/")) for r in PRIVATE_FILES] + [self.p("rauc-ca", "rauc-ca.key")] + \
            [self.p("sb", f) for f in ("PK.key", "KEK.key", "db.key", "db.key.enc")]
        there = [f for f in files if os.path.exists(f)]
        if there:
            if shutil.which("shred"):
                if subprocess.run(["shred", "-u", *there]).returncode:
                    raise Stop("shred failed (message above). Run the guide again with the same --work.")
            elif self.rehearsal:
                for f in there:                       # a rehearsal on a machine without shred (macOS)
                    n = os.path.getsize(f)
                    with open(f, "r+b") as fh:
                        fh.write(secrets.token_bytes(n)); fh.flush(); os.fsync(fh.fileno())
                    os.remove(f)
                io.say("  note (rehearsal only): no shred here; the guide overwrote and deleted the throwaway files.")
            else:
                raise Stop("shred is missing; it is part of coreutils on Debian.")
        left = [f for f in files if os.path.exists(f)]
        if left:
            raise Stop("still on this machine: " + ", ".join(left) + ". Run the guide again with the same --work.")
        io.say("ok: shred -u online/*.key, rauc/signer.key, rauc-ca/rauc-ca.key (and sb/*.key): gone. (shred is not reliable on flash; "
               "that is why the drive only ever held age files and the live system forgets its RAM at power-off.)")

    def sheet(self):
        v = dict(self.state, date=datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d"))
        text = paper_sheet(v)
        self.io.say("\n" + text)
        path = self.p("PAPER-SHEET.txt")
        with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
            f.write(text + "\n")
        self.io.say(f"(saved as {path}: public values only. Print it now if a printer is attached (`lp {path}`), or copy "
                    "the values onto your checklist by hand.)")

    def run(self):
        io = self.io
        os.makedirs(self.work, mode=0o700, exist_ok=True)
        os.chmod(self.work, 0o700)
        io.open_log(os.path.join(self.work, "guide.log"))
        io.say(NEEDS_YUBIKEY)
        io.say(YUBIKEY_DIFFERS)
        if self.rehearsal:
            io.say("REHEARSAL: SoftHSM tokens and stand-ins for ykman and gh in " + self.work + ". Nothing here is ever "
                   "used for real.\n")
        if self.load_state():
            io.say("Resuming an earlier run: finished steps are skipped.\n")
        else:
            io.pause("Press Enter to begin")
        self.preflight()                                  # every run, including a resume: the network must be off NOW
        self.save()
        for name, fn in (("y0", self.y0), ("y1", self.y1_trial), ("y2", self.y2_prepare), ("y4", self.y4_keys),
                         ("y5", self.y5_online), ("y6", self.y6_create), ("y7", self.y7_check),
                         ("y7b", self.y7b_test_sign), ("y7c", self.y7c_rauc), ("y8", self.y8_transfer),
                         ("y9", self.y9_shred)):
            self.step(name, fn)
        self.sheet()
        io.say("\nCUSTODY: the three YubiKeys go to three different places; PINs and PUKs apart from every YubiKey; the two "
               "CA sticks in two of those places. D-010's sealed succession note still applies.")
        if self.rehearsal:
            io.say("\n--- the online part (Y10 to Y13), rehearsed on the throwaway drive with the stand-in gh ---")
            OnlineHandoff(io, os.path.join(self.rdir, "transfer-drive"), self.p("online-handoff"), repo=self.repo,
                          rehearsal=True, python=self.python, rdir=self.rdir, channel=self.channel,
                          records_root=os.path.join(self.rdir, "repo-copy"), stop_after=self.stop_after).run()
            io.say(f"\n== REHEARSAL PASSED: guided 3-holder walk (yubikey), part Y Y0 to Y13 on SoftHSM stand-ins: the "
                   "trial key reset, three attested keys, a 2-of-3 root, the test-sign by C, the RAUC CA and signer on two "
                   "stick folders, the transfer drive with age files only, shred, then the online check, the records, the "
                   f"secrets (stand-in gh) and the wipe. Delete {self.work}.")
        else:
            io.say("\nOFFLINE PART COMPLETE (Y0 to Y9). Now power this machine off (`systemctl poweroff`): the live system "
                   "forgets everything. Then, on the online computer, with the transfer drive:\n"
                   "  PYTHON=<venv>/bin/python <venv>/bin/python scripts/ceremony-guide.py --yubikey --online <drive folder>\n"
                   "  (on a Mac make the venv with uv and Python 3.12: macOS's own python3 is too old for the pinned "
                   "tools; CEREMONY.md online step 1)")


class OnlineHandoff(_Walk):
    """CEREMONY-CHECKLIST.md part Y, online part Y10 to Y13, on the Mac (or Linux) with the transfer drive."""
    MODE = "yubikey-online"

    def __init__(self, io, drive, work, repo=REPO, rehearsal=False, python=None, rdir=None, channel="security",
                 records_root=None, date=None, stop_after=None):
        super().__init__(io, work, repo=repo, rehearsal=rehearsal, python=python, stop_after=stop_after, rdir=rdir)
        self.drive, self.channel = os.path.abspath(drive), channel
        self.records_root = records_root or repo
        self.date = date or datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
        self.state.update(secrets_set=[], drive=self.drive)

    @property
    def sb(self):
        """The optional Secure Boot part came over on the drive."""
        return os.path.isdir(self.d("sb"))

    def envs(self):
        return ("tuf-signing", "rauc-signing") + (("secureboot-signing",) if self.sb else ())

    def d(self, rel):
        return os.path.join(self.drive, *rel.split("/"))

    def gh(self, *args, **kw):
        return subprocess.run(["gh", *args], env=self.env(), capture_output=True, **kw)

    def preflight(self):
        io = self.io
        io.say("\nPREFLIGHT (online): the tools and the transfer drive")
        if os.environ.get("CI") or os.environ.get("GITHUB_ACTIONS"):
            raise Stop("refusing: the ceremony hand-off is done by a person, never in CI.")
        if not self.rehearsal:
            for k in SECRET_ENVS:
                if os.environ.get(k):
                    raise Stop(f"{k} is set in this shell: `unset {k}`, then run this again.")
        if inside(self.work, self.repo):
            raise Stop("--work must be OUTSIDE the repository. Pick a folder elsewhere.")
        if not os.path.isdir(self.drive):
            raise Stop(f"{self.drive} is not a folder. Mount the transfer drive and give its folder.")
        self.check_tuf()
        self.need_tools(["age", "gh", "openssl"])
        if not self.rehearsal:
            self.refuse_standins(["gh"])
        io.say("ok: age, gh, openssl and python-tuf are here; the drive is mounted.")

    def o_verify(self):
        io = self.io
        io.say("\nY10 CHECK WHAT CAME OVER (the network-synced clock checks the offline one)")
        problems = transfer_problems(self.drive)
        io.say("  ls -R of the transfer drive:\n    " + "\n    ".join(listing(self.drive)))
        if problems:
            raise Stop("the transfer drive is NOT right: " + "; ".join(problems) + ". Do not go on; stop and ask.")
        root = self.d("out/root.json")
        sha = sha256_file(root)
        io.say(big("sha256 of root.json on the drive (compare with Y7 on your paper)", sha))
        self.ask_match("root.json sha256", sha, 16, "written at Y7")
        rc, t = self.capture(["sh", SCRIPT, "check", self.d("out"), "2", "3"])
        io.say(t.rstrip())
        if rc or "FAIL" in t:
            raise Stop("`check 2 3` FAILED on the online computer. Do not use this root; stop and ask.")
        _md, signed, days = self.root_facts(root)
        if not 360 <= days <= 366:
            raise Stop(f"the root has {days} days left by this computer's (network) clock, not about 365: the offline "
                       "clock was wrong. Stop: the root has to be made again (`create`) with a correct clock.")
        io.say(f"ok: `check 2 3` passed here; {days} days left by the network clock.")
        rc, t = self.capture(["sh", RAUC_CA, "check", self.d("rauc-ca/rauc-ca.pem"), self.d("rauc/signer.pem")])
        io.say(t.rstrip())
        if rc or len(re.findall(r"^ok:", t, re.M)) < 2:
            raise Stop("the RAUC check failed: the keyring must be the CA and the signer must chain to it. Stop and ask.")
        fp = pem_fingerprint(self.d("rauc-ca/rauc-ca.pem"))
        io.say(f"  RAUC CA SHA-256 fingerprint: {fp}")
        self.ask_match("RAUC CA fingerprint", fp.replace(":", ""), 8, "written at Y7c (colons do not matter)")
        if self.sb:
            dbfp = pem_fingerprint(self.d("sb/db.crt"))
            io.say(f"  Secure Boot db SHA-256 fingerprint: {dbfp}")
            self.ask_match("Secure Boot db fingerprint", dbfp.replace(":", ""), 8, "written at Y7c (colons do not matter)")
            rc, t = self.capture([self.python, "-I", os.path.join(self.repo, "os", "assemble", "sbrelease.py"), "check-cert",
                                  "--cert", self.d("sb/db.crt"),
                                  *(["--mode", "rehearsal"] if self.rehearsal else ["--mode", "release", "--pin", self.d("sb/db.crt")])])
            if rc:
                raise Stop(f"the release pipeline would refuse this db certificate: {t.strip()}. Stop and ask.")
        self.state.update(root_sha256=sha, expires=signed["expires"])

    def o_records(self):
        io = self.io
        io.say("\nY10 THE ROOT PR FILES (public evidence; you open the PR yourself)")
        commit = io.ask("  Type the reviewed commit from your paper (at least 12 characters):",
                        auto=git(self.repo, "rev-parse", "HEAD"))
        if len(commit) < 12 or not re.fullmatch(r"[0-9a-fA-F]+", commit):
            raise Stop("that is not a commit hash (12 or more hex characters). Nothing was written.")
        R = self.records_root
        rec = os.path.join(R, "os", "update", "ceremony-records", self.date)
        targets = {os.path.join(R, "os", "rootfs", "layers", "base", "usr", "lib", "onemind", "tuf", self.channel,
                                "root.json"): self.d("out/root.json"),
                   os.path.join(R, "os", "update", "rauc-signer.pem"): self.d("rauc/signer.pem"),
                   os.path.join(R, "os", "update", "rauc-ca.pem"): self.d("rauc-ca/rauc-ca.pem")}
        for x in "abc":
            for s in (".pub", "-attest.pem", "-f9.pem", "-ykman.pub"):
                targets[os.path.join(rec, x + s)] = self.d(f"pubs/{x}{s}")
        targets[os.path.join(rec, "rauc-ca.pem")] = self.d("rauc-ca/rauc-ca.pem")
        targets[os.path.join(rec, "signer.pem")] = self.d("rauc/signer.pem")
        if self.sb:          # os/secureboot/trust/README.md: db.crt pins the pipeline; the rest goes on the installer stick
            for f in SB_TRUST:
                targets[os.path.join(R, "os", "secureboot", "trust", f)] = self.d(f"sb/{f}")
            for f in ("PK.cer", "KEK.cer", "db.cer", "KEK-append.auth", "db-append.auth", "owner-guid.txt"):
                targets[os.path.join(rec, "sb-" + f)] = self.d(f"sb/{f}")
        for dst, src in targets.items():
            if os.path.exists(dst) and sha256_file(dst) != sha256_file(src):
                raise Stop(f"{os.path.relpath(dst, R)} already exists with different content. Nothing was overwritten; "
                           "stop and ask.")
        root = self.d("out/root.json")
        signed = json.load(open(root))["signed"]
        v = {"date": self.date, "commit": commit, "channel": self.channel, "root_sha256": sha256_file(root),
             "expires": signed["expires"], "online": {r: signed["roles"][r]["keyids"][0] for r in ROLES},
             "serials": {}, "keyids": {}, "test_signed": True, "drive_ok": True, "online_sheet": True,
             "rauc_ca_fp": pem_fingerprint(self.d("rauc-ca/rauc-ca.pem")),
             "signer_fp": pem_fingerprint(self.d("rauc/signer.pem")), "signer_expiry": self.enddate(self.d("rauc/signer.pem"))}
        for h in HOLDERS:
            x = h.lower()
            v["serials"][h] = self.attested_serial(self.d(f"pubs/{x}-attest.pem"))
            v["keyids"][h] = self.keyid(self.d(f"pubs/{x}.pub"))
        if set(v["keyids"].values()) != set(signed["roles"]["root"]["keyids"]):
            raise Stop("the three public keys on the drive are not the three root keys in root.json. Stop and ask.")
        for dst, src in targets.items():
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copyfile(src, dst)
        sheet = ["<!-- SPDX-License-Identifier: Apache-2.0 -->", f"# Ceremony sheet, {self.date} (public values only)", "",
                 "Written by `scripts/ceremony-guide.py --yubikey --online` from the public files on the transfer drive.",
                 "", "| What | Value |", "|---|---|", f"| Date (UTC) | {self.date} |", f"| Reviewed commit | `{commit}` |",
                 f"| Channel | {self.channel} |"]
        sheet += [f"| YubiKey {h} serial, root key ID | {v['serials'][h]}, `{v['keyids'][h]}` |" for h in HOLDERS]
        sheet += [f"| root.json sha256 | `{v['root_sha256']}` |", f"| root.json expires | {v['expires']} |",
                  "| Root threshold | 2 of 3 (signed by A and B; B and C test-signed) |",
                  *[f"| {r} key ID | `{v['online'][r]}` |" for r in ROLES],
                  f"| RAUC CA SHA-256 fingerprint | `{v['rauc_ca_fp']}` |", f"| Signer SHA-256 fingerprint | `{v['signer_fp']}` |",
                  f"| Signer expires | {v['signer_expiry']} |"]
        if self.sb:
            sheet += [f"| Secure Boot owner GUID | `{open(self.d('sb/owner-guid.txt')).read().strip()}` |",
                      *[f"| Secure Boot {k} SHA-256 fingerprint | `{pem_fingerprint(self.d(f'sb/{k}.crt'))}` |" for k in SB_KEYS],
                      "| Secure Boot enrolment | not done at the ceremony; a later owner step per box |"]
        sheet += [""]
        with open(os.path.join(rec, "SHEET.md"), "w") as f:
            f.write("\n".join(sheet))
        need = [f"{h}{s}" for h in "abc" for s in (".pub", "-attest.pem", "-f9.pem")] + ["rauc-ca.pem", "signer.pem", "SHEET.md"]
        for n in need:
            if not os.path.isfile(os.path.join(rec, n)):
                raise Stop(f"the records folder lacks {n}.")
        for n in os.listdir(rec):
            with open(os.path.join(rec, n), "rb") as f:
                if n.endswith((".key", ".age")) or b"PRIVATE KEY" in f.read():
                    raise Stop(f"{n} must never be in the records folder. Stop and ask.")
        if self.sb:
            v.update(sb="yes", sb_guid=open(self.d("sb/owner-guid.txt")).read().strip(),
                     sb_fps={k: pem_fingerprint(self.d(f"sb/{k}.crt")) for k in SB_KEYS})
        self.state["sheet"] = v
        rel = lambda p: os.path.relpath(p, R)                               # noqa: E731
        io.say("ok: written (all public):\n    " + "\n    ".join(sorted(rel(p) for p in targets) + [rel(os.path.join(rec, "SHEET.md"))]))
        io.say("\n  Open the root PR yourself when you are ready (the guide does not run these):\n"
               f"    git switch -c ceremony/{self.date}\n"
               f"    git add os/update/ceremony-records/{self.date} os/update/rauc-signer.pem os/update/rauc-ca.pem "
               f"os/rootfs/layers/base/usr/lib/onemind/tuf/{self.channel}/root.json"
               + (" os/secureboot/trust" if self.sb else "") + "\n"
               f"    git commit -s -m 'feat(update): {self.channel} root.json and ceremony records {self.date}'\n"
               f"    git push -u origin ceremony/{self.date} && gh pr create -R {GH_REPO} --fill")

    def verify_env(self, env):
        r = self.gh("api", f"repos/{GH_REPO}/environments/{env}", "-q", ".deployment_branch_policy", text=True)
        try:
            pol = json.loads(r.stdout) if r.returncode == 0 else None
        except ValueError:
            pol = None
        r2 = self.gh("api", f"repos/{GH_REPO}/environments/{env}/deployment-branch-policies", "-q",
                     ".branch_policies[].name", text=True)
        names = [x.strip() for x in r2.stdout.splitlines() if x.strip()] if r2.returncode == 0 else None
        if not pol or pol.get("custom_branch_policies") is not True or pol.get("protected_branches") is not False \
                or names != ["main"]:
            raise Stop(f"the environment {env} is not set to Selected branches and tags = main only (policy "
                       f"{pol}, branches {names}). Fix it in Settings -> Environments -> {env}, then run the guide again "
                       "with the same --work. No secret was set.")
        self.io.say(f"ok: {env}: custom_branch_policies true, protected_branches false, branches: main")

    def o_envs(self):
        io = self.io
        io.say(f"\nY11 / Y12b THE {len(self.envs())} GITHUB ENVIRONMENTS (your yes; the guide only checks them)")
        for env in self.envs():
            io.say(f"\n  {env}: GitHub -> onemindos/ONEMINDOS -> Settings -> Environments -> New environment (or open it): "
                   f"name exactly `{env}`.\n    Deployment branches and tags -> Selected branches and tags (NOT \"Protected "
                   "branches\") -> Add deployment branch rule -> `main`. Required reviewers: OFF (a reviewer would stop "
                   "the nightly).\n  The same from a terminal, if you prefer (run it yourself; the guide does not):\n"
                   f"    gh api -X PUT repos/{GH_REPO}/environments/{env} --input - <<'EOF'\n"
                   "    {\"deployment_branch_policy\": {\"protected_branches\": false, \"custom_branch_policies\": true}}\n"
                   "    EOF\n"
                   f"    gh api -X POST repos/{GH_REPO}/environments/{env}/deployment-branch-policies -f name=main -f type=branch")
        io.confirm_word(f"\n  When all {len(self.envs())} environments are set up like that,", "DONE")
        for env in self.envs():
            self.verify_env(env)

    def secret_from_age(self, name, env, agefile):
        r, w = os.pipe()
        p = subprocess.Popen(["gh", "secret", "set", name, "--env", env, "-R", GH_REPO], stdin=r, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, env=self.env())
        os.close(r)
        try:
            rc, _t = self.tty(["age", "-d", agefile], stdout_fd=w)
        finally:
            os.close(w)
        out, err = p.communicate(timeout=300)
        if rc or p.returncode:
            raise Stop(f"{name} was NOT set (age exit {rc}, gh exit {p.returncode}: {err.decode(errors='replace').strip()}). "
                       "A wrong transfer passphrase is the usual cause. Run the guide again with the same --work; secrets "
                       "already set are skipped.")
        self.io.say(out.decode(errors="replace").strip() or f"ok: {name} set in {env}")

    def secret_from_file(self, name, env, path):
        with open(path, "rb") as f:
            p = subprocess.run(["gh", "secret", "set", name, "--env", env, "-R", GH_REPO], stdin=f, env=self.env(),
                               capture_output=True)
        if p.returncode:
            raise Stop(f"{name} was NOT set (gh: {p.stderr.decode(errors='replace').strip()}). Run the guide again with "
                       "the same --work.")
        self.io.say(p.stdout.decode(errors="replace").strip() or f"ok: {name} set in {env}")

    def o_secrets(self):
        io = self.io
        io.say("\nY12 / Y12b THE SECRETS: each private file goes `age -d ... | gh secret set ...`, so the plain key never "
               "lands on this computer's disk. age asks for the transfer passphrase each time.")
        if sha256_file(self.d("rauc-ca/rauc-ca.pem")) == sha256_file(self.d("rauc/signer.pem")):
            raise Stop("rauc-ca.pem and signer.pem are the same file: ONEMIND_RAUC_KEYRING_CERT must be the CA, never the "
                       "signer. Stop and ask.")
        if not self.state["secrets_set"]:
            io.confirm_word(f"  This sets 3 secrets in tuf-signing and 3 in rauc-signing" +
                            (" and 2 in secureboot-signing" if self.sb else "") + f" of {GH_REPO}. Your yes:", "SET")
        done = self.state["secrets_set"]
        jobs = [(TUF_SECRETS[r], "tuf-signing", "age", f"online/{r}.key.age") for r in ROLES] + [
            ("ONEMIND_RAUC_SIGNING_KEY", "rauc-signing", "age", "rauc/signer.key.age"),
            ("ONEMIND_RAUC_SIGNING_CERT", "rauc-signing", "file", "rauc/signer.pem"),
            ("ONEMIND_RAUC_KEYRING_CERT", "rauc-signing", "file", "rauc-ca/rauc-ca.pem")] + (
            [(n, "secureboot-signing", how, rel) for n, (how, rel) in SB_SECRETS.items()] if self.sb else [])
        for name, env, how, rel in jobs:
            if f"{env}/{name}" in done:
                io.say(f"  {name}: already set."); continue
            io.say(f"\n  -- {name} ({env}) from {rel}")
            (self.secret_from_age if how == "age" else self.secret_from_file)(name, env, self.d(rel))
            done.append(f"{env}/{name}")
            self.save()
        for env, names in (("tuf-signing", list(TUF_SECRETS.values())),
                           ("rauc-signing", ["ONEMIND_RAUC_SIGNING_KEY", "ONEMIND_RAUC_SIGNING_CERT",
                                             "ONEMIND_RAUC_KEYRING_CERT"])) + (
                (("secureboot-signing", list(SB_SECRETS)),) if self.sb else ()):
            r = self.gh("secret", "list", "--env", env, "-R", GH_REPO, text=True)
            have = {l.split()[0] for l in r.stdout.splitlines() if l.strip()} if r.returncode == 0 else set()
            missing = [n for n in names if n not in have]
            if missing:
                raise Stop(f"`gh secret list --env {env}` does not show {', '.join(missing)}. Do NOT wipe the drive. Run "
                           "the guide again with the same --work after checking the environment name.")
            io.say(f"ok: gh secret list --env {env}: " + ", ".join(names))

    def o_wipe(self):
        io = self.io
        io.say("\nY13 THE WIPE, last (all six secrets are listed)")
        private = PRIVATE_FILES + (SB_PRIVATE if self.sb else [])
        io.confirm_word(f"  This deletes the {len(private)} .age files from the transfer drive. After that the signer key "
                        "exists only in GitHub" + (" (and db in GitHub plus its locked backup on the CA sticks)" if self.sb
                                                   else "") + ".", "WIPE")
        for rel in private:
            p = self.d(rel + ".age")
            if os.path.exists(p):
                os.remove(p)
            if os.path.exists(p):
                raise Stop(f"{p} is still there.")
        io.say("ok: the .age files are deleted.\n  Now erase the whole drive (Mac: Disk Utility -> Erase -> ExFAT; Linux: "
               "mkfs.exfat), and destroy the transfer-passphrase line on the paper sheet.")
        io.confirm_word("  When the drive is erased and the line destroyed,", "ERASED")

    def o_sheet(self):
        text = paper_sheet(self.state.get("sheet", {}))
        self.io.say("\n" + text)
        path = os.path.join(self.work, "PAPER-SHEET.txt")
        with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
            f.write(text + "\n")
        self.io.say(f"(also saved as {path}; public values only. Compare it with the offline sheet and print it.)\n"
                    "NEXT (CEREMONY.md online steps 3 to 8; the guide does not run them): the root PR and #1320's installer job "
                    "on main, then the dry run (Y14):\n"
                    f"  gh workflow run security-nightly.yml --ref main -R {GH_REPO} -f force_rebuild=true -f dry_run=true")

    def run(self):
        io = self.io
        os.makedirs(self.work, mode=0o700, exist_ok=True)
        os.chmod(self.work, 0o700)
        io.open_log(os.path.join(self.work, "guide.log"))
        io.say("THE ONLINE PART OF THE YUBIKEY CEREMONY (CEREMONY-CHECKLIST.md part Y, Y10 to Y13). You type every "
               "passphrase at age's own prompt; the guide never sees it and never writes a plain key to this disk.")
        if self.load_state():
            io.say("Resuming an earlier run: finished steps are skipped.\n")
        self.preflight()
        self.save()
        for name, fn in (("y10", self.o_verify), ("y10-records", self.o_records), ("y11", self.o_envs),
                         ("y12", self.o_secrets), ("y13", self.o_wipe)):
            self.step(name, fn)
        self.o_sheet()
        io.say("\nONLINE PART COMPLETE (Y10 to Y13).")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Guided root-key ceremony. Run it on the offline machine.")
    ap.add_argument("--rehearsal", action="store_true", help="throwaway keys in a temp directory; ends with REHEARSAL PASSED")
    ap.add_argument("--work", help="work folder outside the repo (resume by giving the same one again); default: a new temp folder")
    ap.add_argument("--channel", action="append", help="update channel to make a root for (repeatable; default: security)")
    ap.add_argument("--expect-commit", help="commit hash from your checklist (otherwise you are asked to type it)")
    ap.add_argument(SOLO_FLAG, dest="solo", action="store_true",
                    help="ONE person does all three holders' parts. NOT what D-010 requires: the founder must accept it")
    ap.add_argument(YUBIKEY_FLAG, dest="yubikey", action="store_true",
                    help="the D-031 ceremony on three YubiKeys, CEREMONY-CHECKLIST.md part Y (offline part Y0 to Y9; "
                         "with --rehearsal: SoftHSM tokens and stand-ins, offline and online part)")
    ap.add_argument("--online", metavar="DRIVE",
                    help="with --yubikey: the online part (Y10 to Y13) on the online computer, from the mounted transfer drive")
    ap.add_argument("--stop-after", help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    io = Io(auto=a.rehearsal)
    try:
        if os.environ.get("CI") or os.environ.get("GITHUB_ACTIONS"):
            raise Stop("refusing: a root key is made by people, offline, never in CI.")
        if a.solo and a.rehearsal:
            raise Stop("--rehearsal already uses three throwaway holders; do not combine it with the solo flag.")
        if a.yubikey and a.solo:
            raise Stop("--yubikey is already a one-person ceremony (D-031); the solo flag is only for the stick ceremony.")
        if a.online and not a.yubikey:
            raise Stop("--online is the online part of the YubiKey ceremony: use --yubikey --online <drive folder>.")
        if a.online and a.rehearsal:
            raise Stop("--yubikey --rehearsal already rehearses the online part on its own throwaway drive.")
        if a.yubikey and a.channel and len(a.channel) != 1:
            raise Stop("the YubiKey ceremony makes one channel's root per run (CEREMONY-CHECKLIST.md part Y).")
        if os.environ.get(PIN_ENV) and not a.rehearsal:
            raise Stop(f"{PIN_ENV} is set in this shell. A real PIN is typed, never kept in the environment: unset it and run again.")
        if os.environ.get(PASSPHRASE_ENV) and not a.rehearsal:
            raise Stop(f"{PASSPHRASE_ENV} is set in this shell. A real passphrase is typed, never kept in the environment: unset it and run again.")
        if not a.rehearsal and not (sys.stdin.isatty() and sys.stdout.isatty()):
            raise Stop("the real ceremony needs a person at a terminal (PINs and passphrases are typed at no-echo prompts).")
        if a.online:
            work = a.work or tempfile.mkdtemp(prefix="onemind-online-handoff-")
            io.say(f"(work folder: {work}; to resume after an interruption, run the same command with --work {work})")
            OnlineHandoff(io, a.online, work, channel=(a.channel or ["security"])[0], stop_after=a.stop_after).run()
            return 0
        work = a.work or os.path.join(tempfile.mkdtemp(prefix="onemind-ceremony-"), "work")
        if a.yubikey:
            if not a.work:
                io.say(f"(work folder: {work}; to resume after an interruption, run the same command with --work {work})")
            YubiKeyCeremony(io, work, rehearsal=a.rehearsal, expect_commit=a.expect_commit, stop_after=a.stop_after,
                            channel=(a.channel or ["security"])[0]).run()
            return 0
        Guide(io, work, rehearsal=a.rehearsal, solo=a.solo, channels=a.channel or ["security"],
              expect_commit=a.expect_commit, stop_after=a.stop_after).run()
    except Stop as e:
        io.say(f"\nSTOP: {e}", err=True)
        return 1
    except KeyboardInterrupt:
        io.say("\nInterrupted. Run the guide again with the same --work folder to continue; nothing unsafe is left behind.", err=True)
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
