# SPDX-License-Identifier: Apache-2.0
"""Control the native work started by one managed desktop seat."""

from contextlib import contextmanager
import fcntl
import hashlib
import os
from pathlib import Path
import re
import secrets
import socket
import stat
import subprocess
import sys
import time
from urllib.parse import urlsplit
from uuid import UUID


NONCE = re.compile(r"[0-9a-f]{32}")
PENDING = "desktop-switch-pending"
ACCEPTED = "desktop-switch-accepted"
SCOPE = "managed-app-scope"
ENDING = "desktop-ending"
END_COMPLETE = "desktop-end-complete"
# On Wayland Chromium names an --app window after the address it was opened with (chrome-<host>_<path>-<profile>, every
# "/" as "_") and keeps that name when the page moves on. The three addresses the dashboard's window is opened with:
# the hub, the starting page of a slow hub, and the form of a sign-in at the lock. rc.xml has the same three.
DASHBOARD_WINDOWS = (
    "chrome-localhost__-Default",
    "chrome-__usr_share_onemind_screen_starting.html-Default",
    "chrome-__run_onemind-session_handoff_start.html-Default",
)
# A window that the dashboard's page opens for an installed app has the same name, so only the title tells OneMind's own:
# the dashboard's, and those of the two pages before it. onemind-panel asks for the same three.
DASHBOARD_TITLES = ("OneMind", "OneMind is starting", "Opening OneMind")
UNIT = ["/usr/bin/systemctl", "--user"]
DISCONNECT = ["/usr/bin/python3", "-I", "/usr/lib/onemind/onemind_desktop_lifecycle.py", "--disconnect-files"]
RECOVERED = Path("/run/onemind-desktop-recovered")
BOOT_ID_PATH = Path("/proc/sys/kernel/random/boot_id")
PROGRAM_UNIT = re.compile(r"onemind-(?:program-(?:[a-z0-9:.-]+-)?|flatpak-)[0-9a-f]{16}\.service")


def seat_directory(env):
    ready = env.get("ONEMIND_SCREEN_READY")
    if not ready:
        raise OSError("missing local seat directory")
    path = Path(ready)
    if path.name != "screen-ready" or not path.is_absolute() or not path.parent.name.startswith("onemind-desktop-"):
        raise OSError("invalid local seat directory")
    if path.parent.stat().st_uid != os.getuid() or path.parent.stat().st_mode & 0o077:
        raise OSError("public local seat directory")
    return path.parent


def marker(path):
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    try:
        with os.fdopen(os.open(path, flags), "rb") as stream:
            data = stream.read(34)
    except FileNotFoundError:
        return None
    value = data.decode("ascii").removesuffix("\n")
    if not NONCE.fullmatch(value):
        raise ValueError("invalid local seat marker")
    return value


def write_marker(path, value):
    temporary = path.with_name("." + path.name)
    with os.fdopen(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600), "w") as stream:
        stream.write(value)
    os.replace(temporary, path)


@contextmanager
def seat_operation(env, lock_name="managed-app-lock"):
    directory = seat_directory(env)
    with os.fdopen(os.open(directory / lock_name, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600), "rb+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield directory


def pending(env):
    directory = seat_directory(env)
    return marker(directory / PENDING) is not None or marker(directory / ENDING) is not None


def managed_scope(directory):
    path = directory / SCOPE
    value = marker(path)
    if value is None:
        value = secrets.token_hex(16)
        write_marker(path, value)
    return f"onemind-seat-{value}.slice"


def managed_program_count(env, run=subprocess.run):
    """Take a seat-scoped snapshot of running program services without reading their metadata."""
    def query(*args):
        result = run([*UNIT, "show", "--no-pager", *args], env=env, timeout=0.35,
                     capture_output=True, check=False, encoding="ascii")
        if result.returncode:
            raise OSError("managed program status unavailable")
        return result.stdout

    try:
        with seat_operation(env) as directory:
            scope = marker(directory / SCOPE)
            if scope is None:
                return 0
            members = query("--property=ConsistsOf", "--value", f"onemind-seat-{scope}.slice").split()
            units = {unit for unit in members if PROGRAM_UNIT.fullmatch(unit)}
            if not units:
                return 0
            status = {}
            for block in query("--property=Id,ActiveState,SubState", *sorted(units)).strip().split("\n\n"):
                props = dict(line.split("=", 1) for line in block.splitlines())
                unit = props["Id"]
                if unit not in units or unit in status or props["ActiveState"] not in ("active", "inactive", "failed"):
                    return None
                status[unit] = props["ActiveState"] == "active" and props["SubState"] == "running"
            return sum(status.values()) if status.keys() == units else None
    except (OSError, UnicodeError, ValueError, KeyError, subprocess.SubprocessError):
        return None


def cleanup_for_switch(env: dict[str, str]) -> bool:
    nonce = env.get("ONEMIND_DESKTOP_SWITCH_ID", "")
    if not NONCE.fullmatch(nonce):
        return False
    try:
        with seat_operation(env) as directory:
            if marker(directory / PENDING) != nonce or marker(directory / ACCEPTED) != nonce:
                return False
            done = directory / f"desktop-switch-done-{nonce}"
            if marker(done) == nonce:
                return True
            if marker(directory / SCOPE) != nonce:
                if not recovered_seat(nonce) and not cleanup_managed_work(directory, env):
                    return False
                # The accepted nonce is also the next slice generation. If
                # interrupted here, retry records completion without teardown.
                write_marker(directory / SCOPE, nonce)
            write_marker(done, nonce)
            return True
    except (OSError, UnicodeError, ValueError, subprocess.SubprocessError):
        return False


def thunar_cgroup(env, run, root):
    """Resolve the screen user manager's own Thunar group, even after a failed unit lost its group metadata."""
    def show(*args):
        result = run([*UNIT, "show", *args], env=env, timeout=1, check=False, capture_output=True, text=True)
        if result.returncode:
            raise OSError("user manager state is unavailable")
        return result.stdout

    manager = Path(show("--property=ControlGroup", "--value").strip())
    if (not manager.is_absolute() or ".." in manager.parts
            or manager.name != f"user@{os.getuid()}.service"):
        raise ValueError("unexpected screen user manager cgroup")
    parent = root / manager.relative_to("/")
    group = parent / "app.slice/thunar.service"
    expected = "/" + str(group.relative_to(root))
    properties = dict(line.split("=", 1) for line in show(
        "--property=KillMode,Slice,ControlGroup", "thunar.service",
    ).splitlines())
    if (properties.get("KillMode") != "control-group" or properties.get("Slice") != "app.slice"
            or properties.get("ControlGroup") not in ("", expected)):
        raise ValueError("unexpected Thunar unit configuration")
    return group, parent


def cgroup_empty(group, parent):
    # Verify the delegated hierarchy is readable before interpreting a missing unit directory.
    (parent / "cgroup.events").read_text(encoding="ascii")
    try:
        group.stat()
    except FileNotFoundError:
        return True
    events = (group / "cgroup.events").read_text(encoding="ascii").splitlines()
    return [line for line in events if line.startswith("populated ")] == ["populated 0"]


def recovery_fingerprint(nonce):
    boot = UUID(BOOT_ID_PATH.read_text(encoding="ascii").strip())
    if boot.int == 0:
        raise ValueError("empty boot identity")
    return hashlib.sha256(f"{boot.hex}:{nonce}".encode("ascii")).hexdigest()


def recovered_seat(nonce, path=RECOVERED):
    """Only the existing root recovery service can acknowledge a verified account drain."""
    try:
        with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
            info = os.fstat(stream.fileno())
            return (stat.S_ISREG(info.st_mode) and info.st_uid == 0 and not info.st_mode & 0o022
                    and stream.read(65) == recovery_fingerprint(nonce).encode("ascii"))
    except (OSError, ValueError):
        return False


def desktop_quiescent(parent, generation, env, run):
    # No Flatpak launch admission gate covers the office export. Even an empty snapshot
    # is insufficient while an installed app can still activate on this user manager.
    try:
        apps = run(["/usr/bin/flatpak", "list", "--app", "--columns=application"], env=env, timeout=1,
                   check=False, capture_output=True)
    except FileNotFoundError:
        pass  # Still look for residual scopes from a previous launch.
    else:
        if apps.returncode or apps.stdout.strip() or apps.stderr.strip():
            return False
    if generation is not None:
        scope = parent / "onemind.slice/onemind-seat.slice" / f"onemind-seat-{generation}.slice"
        if not cgroup_empty(scope, parent):
            return False
    app_slice = parent / "app.slice"
    try:
        for scope in app_slice.iterdir():
            if scope.match("app-flatpak-*.scope") and not cgroup_empty(scope, parent):
                return False
    except FileNotFoundError:
        if app_slice.exists():
            return False
    jobs = run([*UNIT, "list-jobs", "--no-legend", "--no-pager"], env=env, timeout=1,
               check=False, capture_output=True)
    return jobs.returncode == 0 and not jobs.stdout.strip()


def cleanup_managed_work(directory, env, run=subprocess.run, cgroups=Path("/sys/fs/cgroup")):
    generation = marker(directory / SCOPE)
    # Debian's FileManager D-Bus activation can own Thunar outside the managed seat slice.
    units = [f"onemind-seat-{generation}.slice"] if generation is not None else []
    units.append("thunar.service")

    def stopped_states():
        state = run([*UNIT, "show", "--property=ActiveState", "--value", *units],
                    env=env, timeout=1, check=False, capture_output=True)
        values = state.stdout.split()
        return (state.returncode == 0 and len(values) == len(units)
                and values[:-1] == [b"inactive"] * (len(units) - 1)
                and values[-1] in (b"inactive", b"failed"))

    try:
        group, parent = thunar_cgroup(env, run, cgroups)
        was_empty = stopped_states() and cgroup_empty(group, parent)
    except (OSError, ValueError, subprocess.SubprocessError):
        return False
    stopped = run([*UNIT, "stop", *units], env=env, timeout=4, check=False, capture_output=True)
    # Even an inactive unit can have an activation job waiting to run.
    try:
        if (stopped.returncode and not was_empty) or not stopped_states() or not cgroup_empty(group, parent):
            return False
        return (run(DISCONNECT, env=env, timeout=4, check=False, capture_output=True).returncode == 0
                and desktop_quiescent(parent, generation, env, run) and cgroup_empty(group, parent))
    except (OSError, ValueError, subprocess.SubprocessError):
        return False


CLOSING_TIMEOUT = 20


def closing_deadline(directory, nonce, now):
    """Retain the bound across a display watcher restart inside this private compositor."""
    path = directory / f"desktop-close-until-{nonce}"
    try:
        with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
                raise OSError("unsafe desktop close deadline")
            raw = stream.read(32)
        if not re.fullmatch(rb"[0-9]{1,16}\.[0-9]{6}", raw):
            raise ValueError("invalid desktop close deadline")
        return float(raw)
    except FileNotFoundError:
        deadline = now + CLOSING_TIMEOUT
        write_marker(path, f"{deadline:.6f}")
        return deadline


class SeatEnd:
    """Network loss leaves the open desktop alone; an authoritative end closes its work."""

    def __init__(self, env, now=time.monotonic, restart=None):
        self.env = env
        self.now = now
        self.restart = restart
        self.restart_requested = None

    def observe(self, seat, cover, cleanup=cleanup_managed_work, *, cover_age=None):
        if not seat:
            return
        state = seat.get("state")
        if state == "locked" and seat.get("age_locked") is True:
            (cover_age or cover)(self.env)
        if state not in ("ended", "switching"):
            return
        nonce = seat.get("end" if state == "ended" else "switch")
        if not isinstance(nonce, str) or not NONCE.fullmatch(nonce):
            return
        try:
            # The display observer is the only writer of ENDING. Cover before
            # waiting on a previous launch's systemd request.
            directory = seat_directory(self.env)
            path = directory / ENDING
            ending = marker(path)
            receipt = directory / END_COMPLETE
            done = directory / f"desktop-end-done-{nonce}"
            if state == "ended":
                if ending not in (None, nonce) or (marker(done) == nonce and ending is None):
                    return  # The keeper may already have consumed the receipt.
                if ending is None:
                    write_marker(path, nonce)
            if not cover(self.env):
                return
            if self.restart_requested == nonce and marker(directory / "desktop-restart-in-flight") == nonce:
                return  # The prior compositor has committed to the supervised restart.
            deadline = closing_deadline(directory, nonce, self.now())
            drained = recovered_seat(nonce)
            if (not drained and self.now() >= deadline and self.restart is not None and self.restart_requested != nonce
                    and (state == "switching" or marker(receipt) != nonce)):
                if self.restart(state, nonce):
                    self.restart_requested = nonce
                return
            if state == "switching":
                return  # Only the native keeper runs the accepted switch cleanup.
            with seat_operation(self.env):
                if marker(receipt) != nonce:
                    if marker(directory / SCOPE) != nonce:
                        if not drained and not cleanup(directory, self.env):
                            return
                        write_marker(directory / SCOPE, nonce)
                    # Publish durable idempotence before the keeper can consume
                    # the receipt and reveal a subsequent authenticated seat.
                    write_marker(done, nonce)
                    write_marker(receipt, nonce)
                if path.exists():
                    path.unlink()
        except (OSError, UnicodeError, ValueError, subprocess.SubprocessError):
            pass  # A failed cleanup keeps its marker and retries behind the native lock.


def is_onemind_mount(uri, host):
    try:
        source = urlsplit(uri)
        path = source.path.rstrip("/")
        return source.scheme in ("dav", "davs") and source.hostname == host and path in ("/dav/Home", "/dav/Shared")
    except ValueError:
        return False


def disconnect_files():
    # System Python has Debian's Gio introspection bindings. Match the same
    # two bookmarks that seed_home installs, leaving other GVfs mounts alone.
    import gi
    gi.require_version("Gio", "2.0")
    from gi.repository import Gio, GLib

    host = f"{socket.gethostname().lower()}.local"
    monitor = Gio.VolumeMonitor.get()

    def mounts():
        return [mount for mount in monitor.get_mounts() if is_onemind_mount(mount.get_root().get_uri(), host)]

    for mount in mounts():
        loop = GLib.MainLoop()
        ok = False

        def finished(source, result):
            nonlocal ok
            try:
                ok = source.unmount_with_operation_finish(result)
            except GLib.Error:
                pass
            finally:
                loop.quit()

        mount.unmount_with_operation(Gio.MountUnmountFlags.NONE, None, None, finished)
        loop.run()
        if not ok:
            return 1
    return 1 if mounts() else 0


def restart_screen(run=subprocess.run, now=time.monotonic, sleep=time.sleep,
                   runfile=Path("/run/greetd.run"),
                   events=Path("/sys/fs/cgroup/user.slice/user-965.slice/cgroup.events"),
                   request=Path("/data/onemind/kiosk/restart"), receipt=RECOVERED):
    """The existing root screen apply unit restarts only after Debian drained the seat account."""
    systemctl = "/usr/bin/systemctl"
    loginctl = "/usr/bin/loginctl"
    try:
        nonce = marker(request)
    except (OSError, ValueError):
        nonce = None
    if run([systemctl, "stop", "greetd.service"], check=False).returncode:
        return 1

    def empty(timeout):
        try:
            state = run([systemctl, "show", "--property=ActiveState", "--value", "user-965.slice"],
                        timeout=timeout, capture_output=True, check=False, text=True)
            if state.returncode or state.stdout.strip() != "inactive":
                return False
            try:
                return "populated 0" in events.read_text(encoding="ascii").splitlines()
            except FileNotFoundError:
                return True
        except (OSError, UnicodeError, subprocess.SubprocessError):
            return False

    def wait_empty():
        deadline = now() + 10
        while (left := deadline - now()) > 0:
            if empty(min(1, left)):
                return True
            sleep(min(max(0, deadline - now()), 0.25))
        return False

    def tell_logind(*args):
        try:
            run([loginctl, *args, "onemind-kiosk"], check=False, timeout=2)
        except (OSError, subprocess.SubprocessError):
            pass  # An unsuccessful request never replaces the verified slice readback.

    tell_logind("terminate-user")
    drained = wait_empty()
    if not drained:
        tell_logind("kill-user", "--signal=SIGKILL")
        drained = wait_empty()
    if drained:
        if nonce is not None:
            try:
                write_marker(receipt, recovery_fingerprint(nonce))
                receipt.chmod(0o644)
            except (OSError, ValueError):
                drained = False
    if drained:
        runfile.unlink(missing_ok=True)
    else:
        # A runfile keeps greetd on the safe screen. Never start a second native desktop beside the old one.
        runfile.touch(mode=0o600, exist_ok=True)

    # One job transaction leaves greetd independent of the kiosk unit's ordering behind the gateway.
    result = run([systemctl, "restart", "greetd.service", "onemind-screen.service", "onemind-kiosk.service"], check=False)
    return result.returncode if drained else 1


if __name__ == "__main__":
    if sys.argv[1:] == ["--restart-screen"]:
        raise SystemExit(restart_screen() if os.geteuid() == 0 else 1)
    raise SystemExit(disconnect_files() if sys.argv[1:] == ["--disconnect-files"] else 1)
