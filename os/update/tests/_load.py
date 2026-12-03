# SPDX-License-Identifier: Apache-2.0
"""Load a hyphenated script from os/update/ as a module (the scripts run with python3 -I)."""
import importlib.util, os

UPDATE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")


def load(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), os.path.join(UPDATE, name + ".py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def fixture(name):
    return os.path.join(FIX, name)


# The ceremony scripts refuse a real key command on a machine with a network route (scripts/ceremony-offline.sh,
# V-1611-3). Tests run on networked machines, so they state the network themselves: stand-in `ip` (Linux) and
# `route` (macOS) on PATH that say "no route" or "a default route".
_NET_BINS = {}


def net_bin(online=False):
    if online not in _NET_BINS:
        import atexit, shutil, tempfile
        d = tempfile.mkdtemp(prefix="net-online-" if online else "net-offline-")
        atexit.register(shutil.rmtree, d, True)
        with open(os.path.join(d, "ip"), "w") as f:
            f.write('#!/bin/sh\n' + ('[ "$1" = -4 ] && echo "default via 192.0.2.1 dev eth0"\n' if online else "") + "exit 0\n")
        with open(os.path.join(d, "route"), "w") as f:
            f.write("#!/bin/sh\nexit %d\n" % (0 if online else 1))
        for n in ("ip", "route"):
            os.chmod(os.path.join(d, n), 0o755)
        _NET_BINS[online] = d
    return _NET_BINS[online]


def with_net(env, online=False):
    """env with the stand-in network first on PATH."""
    env["PATH"] = net_bin(online) + os.pathsep + env.get("PATH", "/usr/bin:/bin")
    return env
