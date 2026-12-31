# SPDX-License-Identifier: Apache-2.0
"""Private, short-lived form for the desktop Chromium profile."""

from contextlib import ExitStack, contextmanager
import http.client
import fcntl
import json
import math
import os
from pathlib import Path
import re
import stat
import tempfile
import time

DIRECTORY = Path("/run/onemind-session/handoff")
FORM = DIRECTORY / "start.html"
STATE = "/v1/auth/screen/handoff/state"
UNLOCK = "/v1/auth/screen/handoff/unlock"
OPEN = "/v1/auth/screen/handoff/open"
CLEANUP = "/v1/auth/screen/handoff/cleanup"
REDEEM = "/v1/auth/screen/handoff/redeem"
CODE = re.compile(r"[A-Za-z0-9_-]{43}")
NONCE = re.compile(r"[0-9a-f]{32}")
TAIL = re.compile(r"[A-Za-z0-9_-]{21}")
LIFETIME = 30


def boot_seconds():
    return time.clock_gettime(getattr(time, "CLOCK_BOOTTIME", time.CLOCK_MONOTONIC))


def ask(path, body=None, timeout=1):
    connection = http.client.HTTPConnection("127.0.0.1", 8080, timeout=timeout)
    try:
        headers = {"Content-Type": "application/x-www-form-urlencoded"} if body is not None else {}
        connection.request("GET" if body is None else "POST", path, body, headers)
        response = connection.getresponse()
        return response.status, json.loads(response.read(8192) or b"{}")
    except (OSError, ValueError, http.client.HTTPException):
        return 0, {}
    finally:
        connection.close()


def private_directory(directory=DIRECTORY, *, create=True):
    parent = directory.parent.lstat()
    if not stat.S_ISDIR(parent.st_mode) or parent.st_uid != os.geteuid() or parent.st_mode & 0o022:
        raise OSError("unsafe dashboard runtime directory")
    if create:
        directory.mkdir(mode=0o700, exist_ok=True)
    st = directory.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.geteuid() or st.st_mode & 0o077:
        raise OSError("unsafe dashboard handoff directory")


def write_marker(path, value):
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, encoding="ascii", delete=False) as stream:
        stream.write(value)
    os.replace(stream.name, path)


def prepare_switch(env, nonce, code, cleanup, request=ask):
    """The keeper runs cleanup while the accepted person switch is still covered."""
    if not NONCE.fullmatch(nonce) or not CODE.fullmatch(code):
        return False
    directory = Path(env["ONEMIND_SCREEN_READY"]).parent
    pending = directory / "desktop-switch-pending"
    accepted = directory / "desktop-switch-accepted"
    ready = Path(env["ONEMIND_SCREEN_READY"])
    with publication_lock(ready, "desktop-switch-keeper"):
        if not end_is_clear(ready):
            return False
        status, state = request(STATE)
        if status != 200 or state.get("switch") != nonce:
            return False
        for marker in (pending, accepted):
            write_marker(marker, nonce)
        if not cleanup({**env, "ONEMIND_DESKTOP_SWITCH_ID": nonce}):
            return False
        status, _ = request(CLEANUP, "grant=" + code)
        if status != 204:
            return False
        for marker in (accepted, pending):
            if marker.read_text(encoding="ascii") == nonce:
                marker.unlink()
        return True


def end_is_clear(ready, expected=None):
    directory = Path(ready).parent
    for name in ("desktop-ending", "desktop-restart-in-flight"):
        try:
            (directory / name).lstat()
            return False
        except FileNotFoundError:
            pass
        except OSError:
            return False
    if expected is None:
        return True
    try:
        return bool(NONCE.fullmatch(expected) and
                    (directory / "desktop-end-complete").read_text(encoding="ascii") == expected)
    except (OSError, ValueError):
        return False


def handoff_tail(path):
    return path.with_name(".tail")


def owned_file(info):
    return stat.S_ISREG(info.st_mode) and info.st_uid == os.geteuid() and not info.st_mode & 0o077


def private_text(path, length):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "r", encoding="ascii") as stream:
        if not owned_file(os.fstat(stream.fileno())):
            raise OSError("unsafe dashboard handoff file")
        return stream.read(length)


def read_private_marker(path, pattern):
    value = private_text(path, 44)
    if not pattern.fullmatch(value):
        raise ValueError("invalid dashboard handoff marker")
    return value


@contextmanager
def publication_lock(path, name, nonblocking=False):
    fd = os.open(path.with_name(name), os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    with os.fdopen(fd, "r+") as lock:
        if not owned_file(os.fstat(lock.fileno())):
            raise OSError("unsafe dashboard handoff lock")
        fcntl.flock(lock, fcntl.LOCK_EX | (fcntl.LOCK_NB if nonblocking else 0))
        yield


def issuance(path):
    manifest = path.with_name(".issuance")
    try:
        value = json.loads(private_text(manifest, 2048))
    except FileNotFoundError:
        return None
    if not isinstance(value, dict):
        raise ValueError("invalid dashboard handoff record")
    deadline, entries = value.get("deadline"), value.get("files")
    targets = (path, handoff_tail(path), path.with_suffix(".profile"))
    if (type(deadline) not in (int, float) or not math.isfinite(deadline) or deadline <= 0
            or not isinstance(entries, list) or len(entries) != len(targets)):
        raise ValueError("invalid dashboard handoff record")
    artifacts = {}
    for target, entry in zip(targets, entries):
        if (not isinstance(entry, list) or len(entry) != 3 or not isinstance(entry[0], str)
                or not re.fullmatch(r"\.stage-[a-z0-9_]{8}", entry[0])
                or any(type(number) is not int or number <= 0 for number in entry[1:])):
            raise ValueError("invalid dashboard handoff provenance")
        staged = path.with_name(entry[0])
        if staged in artifacts:
            raise ValueError("duplicate dashboard handoff file")
        artifacts[target] = artifacts[staged] = tuple(entry[1:])
    return deadline, artifacts, value.get("seat")


def matching(path, identity):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    if not owned_file(info) or (info.st_dev, info.st_ino) != identity:
        raise OSError("dashboard handoff artifact changed")
    return True


def retire_issuance(path, *, now=None):
    record = issuance(path)
    if record is None or (now is not None and now < record[0]):
        return False
    # Validate every existing name before deleting any part, including an interrupted work-in-progress.
    present = [(artifact, identity) for artifact, identity in record[1].items() if matching(artifact, identity)]
    for artifact, identity in present:
        if matching(artifact, identity):
            artifact.unlink()
    path.with_name(".issuance").unlink()
    return True


def expire_abandoned(path=FORM, now=boot_seconds):
    """Recover after interruption in the same native supervisor, without touching live or unknown files."""
    try:
        private_directory(path.parent, create=False)
        with publication_lock(path, ".publisher", nonblocking=True), publication_lock(path, ".consumer"):
            return retire_issuance(path, now=now())
    except (OSError, ValueError, OverflowError):
        return False


def private_launch(path, candidate, now=boot_seconds, *, seat=None):
    """Take only the matching private part and erase it before launching Chromium."""
    private_directory(path.parent, create=False)
    with publication_lock(path, ".consumer"):
        record = issuance(path)
        if record is None or record[2] != seat or now() >= record[0]:
            raise OSError("dashboard handoff is unavailable")
        current = path.lstat()
        if (current.st_ino, current.st_mtime_ns) != candidate or not matching(path, record[1][path]):
            raise OSError("dashboard handoff changed")
        tail, tag = handoff_tail(path), path.with_suffix(".profile")
        if not matching(tail, record[1][tail]) or not matching(tag, record[1][tag]):
            raise OSError("dashboard handoff parts are unavailable")
        profile = read_private_marker(tag, NONCE)
        second_part = read_private_marker(tail, TAIL)
        if not matching(path, record[1][path]) or not matching(tail, record[1][tail]):
            raise OSError("dashboard handoff changed")
        tail.unlink()
        if now() >= record[0]:
            raise OSError("dashboard handoff is unavailable")
        return path.as_uri() + "#" + second_part, profile


def deliver(code, deadline, profile, path=FORM, request=ask, now=boot_seconds, *, seat=None):
    """One native publisher owns its pair and the record used for interrupted cleanup."""
    if not CODE.fullmatch(code) or not NONCE.fullmatch(profile) or not 0 < deadline - now() <= LIFETIME:
        return False
    try:
        private_directory(path.parent)
        with publication_lock(path, ".publisher", nonblocking=True):
            return publish_handoff(code, deadline, profile, path, request, now, seat)
    except (OSError, ValueError, OverflowError):
        return False


def publish_handoff(code, deadline, profile, path, request, now, seat):
    status, _ = request(OPEN, "grant=" + code)
    if status != 204 or deadline <= now():
        return False
    csp = "default-src 'none'; form-action http://localhost:8080; script-src 'unsafe-inline'"
    # Dark, as the lock in front of it and the page after it: a covered window keeps its first drawing until it is seen.
    html = ("<!doctype html><meta charset=utf-8><meta name=referrer content=no-referrer><meta name=color-scheme content=dark>"
            f'<meta http-equiv="Content-Security-Policy" content="{csp}">'
            "<title>Opening OneMind</title><body bgcolor=#0d0e10>"
            f'<form action="http://localhost:8080{REDEEM}" method="post">'
            f'<input type=hidden name=grant value="{code[:22]}"></form>'
            "<script>"
            "const tail = location.hash.slice(1);"
            "history.replaceState(null, '', location.href.split('#')[0]);"
            "if (/^[A-Za-z0-9_-]{21}$/.test(tail)) {"
            "const form = document.forms[0]; form.elements.grant.value += tail; form.submit();"
            "}"
            "</script>")
    targets = (path, handoff_tail(path), path.with_suffix(".profile"))
    try:
        with publication_lock(path, ".consumer"):
            retire_issuance(path)
            if any(os.path.lexists(target) for target in targets):
                return False   # absent provenance: preserve the files and refuse a new publication
            with ExitStack() as files:
                staged, entries = [], []
                for _target in targets:
                    stream = files.enter_context(tempfile.NamedTemporaryFile(
                        mode="w", dir=path.parent, prefix=".stage-", encoding="ascii", delete=False,
                    ))
                    info = os.fstat(stream.fileno())
                    staged.append(stream)
                    entries.append((Path(stream.name).name, info.st_dev, info.st_ino))
                write_marker(path.with_name(".issuance"), json.dumps({"deadline": deadline, "files": entries, "seat": seat}))
                for stream, value in zip(staged, (html, code[22:], profile)):
                    stream.write(value)
                    stream.flush()
                if deadline <= now():
                    return False
                # A reader can observe the form only after its private sidecar and tag are ready.
                for index in (1, 2, 0):
                    os.link(staged[index].name, targets[index], follow_symlinks=False)
                    Path(staged[index].name).unlink()
        while (remaining := deadline - now()) > 0:
            status, state = request(STATE, timeout=min(remaining, 0.15))
            if status == 200 and state.get("pending") is False:
                break
            time.sleep(min(0.15, max(0, deadline - now())))
        return True
    finally:
        with publication_lock(path, ".consumer"):
            retire_issuance(path)
