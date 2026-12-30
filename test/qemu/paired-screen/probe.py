# SPDX-License-Identifier: Apache-2.0
"""Isolated stock wizard probe. Exposes neither display content nor browser data."""
import hashlib
import http.client
import ipaddress
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from setup_fault import PREFLIGHT_FAILURES, SetupFault, check, operation
from stage import BOARD, require
from display import frontend
from runtime import executable, firmware, root_path, verify_linkage

PORT = 18080
DEVNULL = subprocess.DEVNULL
SCRIPT = Path(__file__).resolve()
TOOL_KEYS = ("PROBE_NODE", "PROBE_FIREFOX", "PROBE_DRIVER")
ENV = {"PATH": "/usr/bin:/bin", **{key: os.environ[key] for key in TOOL_KEYS if key in os.environ}}
CAPS = ["setpriv", "--no-new-privs", "--bounding-set=-all", "--inh-caps=-all", "--ambient-caps=-all"]


def run(args, *, timeout=15, output=False):
    return subprocess.run(args, env=ENV, check=True, timeout=timeout, stdin=DEVNULL,
                          stdout=subprocess.PIPE if output else DEVNULL, stderr=DEVNULL).stdout


def namespace():
    return os.readlink("/proc/self/ns/net")


def verify_isolation(parent, links, routes):
    require(namespace() != parent and set(links) == {"lo"})
    for route in routes:
        require(route.get("dev") == "lo" and route.get("type") in {"local", "broadcast", "unicast"}
                and ipaddress.ip_network(route["dst"], strict=False).is_loopback)


def isolation(parent):
    require(namespace() != parent)
    # Hide common host runtime sockets. These mounts exist only in this private mount namespace.
    for path in ("/run", "/tmp"):
        run(["mount", "-t", "tmpfs", "-o", "mode=1777,nosuid,nodev,noexec", "tmpfs", path])
    run(["ip", "link", "set", "lo", "up"])
    links = {row["ifname"] for row in json.loads(run(["ip", "-j", "link", "show"], output=True))}
    routes = []
    for family in ("-4", "-6"):
        routes.extend(json.loads(run(["ip", family, "-j", "route", "show", "table", "all"], output=True)))
    verify_isolation(parent, links, routes)


def qemu_command(board, directory):
    prefix = directory.parent / "runtime"
    arm = board == "arm64-efi"
    return executable(prefix, board, "qemu-system-" + BOARD[board][0]) + ["-L", str(prefix / "usr/share/qemu"), "-nodefaults", "-no-reboot", "-machine", "virt" if arm else "q35",
            "-accel", "tcg,thread=multi" if arm else "kvm", "-cpu", "max" if arm else "host",
            "-smp", "2", "-m", "3072",
            "-display", "sdl", "-device", "virtio-gpu-pci" if arm else "VGA",
            "-serial", "none", "-parallel", "none", "-monitor", "none",
            "-drive", f"if=pflash,format=raw,readonly=on,file={directory / 'code.fd'}",
            "-drive", f"if=pflash,format=raw,file={directory / 'vars.fd'}",
            "-drive", f"if=virtio,format=qcow2,file={directory / 'guest.qcow2'}",
            "-nic", f"user,model=virtio-net-pci,restrict=on,ipv6=off,hostfwd=tcp:127.0.0.1:{PORT}-:8080"]


def digest(path):
    sha = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            sha.update(block)
    return sha.hexdigest()


def verify_disk(board, directory):
    wanted = json.loads(SCRIPT.with_name("assembled-images.json").read_text())["boards"][board]
    raw = directory / "base.raw"
    require(raw.is_file() and not raw.is_symlink() and raw.stat().st_size == wanted["raw_bytes"]
            and raw.stat().st_mode & 0o777 == 0o400 and digest(raw) == wanted["raw_sha256"])
    for system, name in zip(firmware(directory.parent / "runtime", board), ("code.fd", "vars.fd")):
        staged = directory / name
        require(staged.is_file() and not staged.is_symlink() and digest(system) == digest(staged))
    overlay = directory / "guest.qcow2"
    require(overlay.is_file() and not overlay.is_symlink())
    info = json.loads(run(executable(directory.parent / "runtime", board, "qemu-img") + ["info", "--output=json", "-f", "qcow2", str(overlay)], output=True))
    require(info["format"] == "qcow2" and info["virtual-size"] == wanted["raw_bytes"]
            and info["full-backing-filename"] == str(raw) and info["backing-filename-format"] == "raw"
            and not info.get("snapshots"))


def await_http(guest):
    deadline = time.monotonic() + 480
    while time.monotonic() < deadline and guest.poll() is None:
        # Stock BaseHTTPRequestHandler rejects HEAD without running the wizard's GET or POST.
        connection = http.client.HTTPConnection("127.0.0.1", PORT, timeout=2)
        try:
            connection.request("HEAD", "/")
            if connection.getresponse().status == 501:
                return
        except (OSError, http.client.HTTPException):
            pass
        finally:
            connection.close()
        time.sleep(2)
    raise ValueError


def browser_tools(board):
    tools = tuple(Path(ENV[key]).resolve(strict=True) for key in TOOL_KEYS)
    require(all(Path(ENV[key]).is_absolute() and path.is_file() and os.access(path, os.X_OK)
                and not path.is_relative_to("/snap") for key, path in zip(TOOL_KEYS, tools)))
    node, firefox, driver = map(str, tools)
    node_version = run(CAPS + [node, "--version"], output=True).decode().strip()
    firefox_version = run(CAPS + [firefox, "--version"], output=True).decode().split()[-1]
    driver_version = run(CAPS + [driver, "--version"], output=True).decode().splitlines()[0].split()[1]
    require(node_version.startswith("v22.") and firefox_version.split(".")[0] ==
            ("161" if board == "x86_64-efi" else "162") and driver_version == "0.37.1")
    return node, firefox, driver


def run_browser(tools, mode):
    node, firefox, driver = tools
    run(CAPS + [node, str(SCRIPT.with_name("browser.mjs")), mode, firefox, driver], timeout=50)


def probe(board, directory, tools):
    verify_disk(board, directory)
    # Never reuse a boot overlay in a retry. No attempt marker is removed.
    (directory / "boot-attempt").touch(exist_ok=False)
    prefix = directory.parent / "runtime"
    modules = prefix / "usr/lib" / (BOARD[board][0] + "-linux-gnu") / "qemu"
    with frontend(prefix, board, CAPS) as (display_env, witness), subprocess.Popen(
        CAPS + qemu_command(board, directory), env={**ENV, **display_env, "QEMU_MODULE_DIR": str(modules)},
                          stdin=DEVNULL, stdout=DEVNULL, stderr=DEVNULL) as guest:
        try:
            await_http(guest)
            require(witness.visible())
            print("virtual-frontend-mapped stock-screen-identity-unknown", flush=True)
            run_browser(tools, "wizard")
            require(guest.poll() is None)
        finally:
            if guest.poll() is None:
                guest.terminate()
                try:
                    guest.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    guest.kill()


def namespace_command(action, board, location, parent):
    return ["unshare", "--user", "--map-current-user", "--net", "--mount", "--propagation", "private",
            "--pid", "--fork", "--mount-proc", "--kill-child=SIGKILL",
            sys.executable, "-E", "-s", "-B", str(SCRIPT), action, board, location, parent]


def main():
    action, board, location, *parent = sys.argv[1:]
    directory = Path(location)
    require(board in BOARD and directory == directory.resolve() and directory.is_dir()
            and directory.stat().st_uid == os.getuid() and directory.stat().st_mode & 0o777 == 0o700)
    if not parent:
        require(action in {"preflight", "boot"})
        check(board != "x86_64-efi" or os.access("/dev/kvm", os.R_OK | os.W_OK),
              "kvm-access", "emulator")

        if action == "boot":
            result = subprocess.run(namespace_command(action, board, location, namespace()), timeout=575,
                                    env=ENV, stdin=DEVNULL, stdout=subprocess.PIPE, stderr=DEVNULL)
            mapped = b"virtual-frontend-mapped stock-screen-identity-unknown\n"
            if result.stdout in (mapped, mapped + b"stock-lan-wizard-ready\n"):
                print(mapped.decode(), end="")
            require(result.returncode == 0 and result.stdout == mapped + b"stock-lan-wizard-ready\n")
            print("stock-lan-wizard-ready")
        else:
            result = subprocess.run(namespace_command(action, board, location, namespace()), timeout=575,
                                    env=ENV, stdin=DEVNULL, stdout=DEVNULL, stderr=DEVNULL)
            if result.returncode in PREFLIGHT_FAILURES:
                raise SetupFault(*PREFLIGHT_FAILURES[result.returncode])
            result.check_returncode()
        return
    require(len(parent) == 1)
    with operation("namespace", "isolation"):
        isolation(parent[0])
    with operation("browser-tools", "browser"):
        tools = browser_tools(board)
    if action == "boot":
        probe(board, directory, tools)
        print("stock-lan-wizard-ready")
    else:
        require(action == "preflight")
        prefix = directory.parent / "runtime"
        names = ("qemu-system-" + BOARD[board][0], "qemu-img", "Xvfb")
        for name in names:
            verify_linkage(prefix, executable(prefix, board, name))
        modules = prefix / "usr/lib" / (BOARD[board][0] + "-linux-gnu") / "qemu"
        module = root_path(prefix, modules.relative_to(prefix) / "ui-sdl.so", "display-module")
        verify_linkage(prefix, executable(prefix, board, names[0])[:-1] + [str(module)])
        with operation("xkb-identity", "xkb"):
            check(digest(Path("/usr/bin/xkbcomp")) == digest(root_path(prefix, "usr/bin/xkbcomp")),
                  "xkb-identity", "xkb")
        with operation("display", "display"), frontend(prefix, board, CAPS) as (_, witness):
            check(not witness.visible(), "display", "display")
            with operation("blank-browser", "browser"):
                run_browser(tools, "blank")


if __name__ == "__main__":
    os.umask(0o077)
    try:
        main()
    except SetupFault as error:
        if len(sys.argv) > 1 and sys.argv[1] == "preflight":
            for status, fault in PREFLIGHT_FAILURES.items():
                if fault == (error.reason, error.category):
                    sys.exit(status)
        sys.exit("isolated-wizard-probe-rejected")
    except Exception:
        sys.exit("isolated-wizard-probe-rejected")
