#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Which browser runs on the box's screen, and did it reach the dashboard (CRITERIA-FIRSTBOOT.md section 74)?

firstboot.py sends this file into the guest for F36, F44 (g) and F96, and uses its pure functions for the verdict.
As root in the guest it reads the kernel's process and socket tables and the hub's log (the gateway's journal), and
prints one line, SCREENBROWSER={json}. It asks the hub for nothing itself.

  screen_browser.py look SECONDS           until the browser reached the dashboard, at most SECONDS
  screen_browser.py younger SINCE SECONDS  F96: until the old session's browser is gone and one that was started after
                                           SINCE runs, at most SECONDS after SINCE (seconds since boot)
  screen_browser.py watch HUB_S PAGE_S GO  F96: make the file GO (the hub may start), then until the hub's first answer
                                           (HUB_S at most) and until the browser opened the dashboard (PAGE_S at most)
"""
import json, os, re, subprocess, sys, time

USER, CHROMIUM = "onemind-kiosk", "/usr/lib/chromium/chromium"
STARTING_PAGE = "file:///usr/share/onemind/screen/starting.html"
KIOSK_STARTING_URL = STARTING_PAGE + "?next=%2F%3Fkiosk%3D1"         # onemind_kiosk.STARTING_URL, what the kiosk opens
STARTING_ARG = "--app=" + KIOSK_STARTING_URL + "%26waybar%3D1"       # section 78: the desktop's, onemind-desktop's managed_dashboard_url
SCRIPT_S = 30
# journalctl -o short-monotonic, then uvicorn's access line: [  12.345678] host python3[1]: INFO:  127.0.0.1:5 - "GET / HTTP/1.1" 200 OK
LINE = re.compile(r'^\[\s*(\d+\.\d+)\] .*? 127\.0\.0\.1:(\d+) - "GET (\S+) HTTP/[\d.]+" (\d{3})')
SCRIPT = re.compile(r"/assets/[^?]+\.js")


# ---- pure: test/unit feeds these -------------------------------------------------------------------------------------
def browsers(processes):
    """The main browser processes among [{pid, ppid, start, argv}]: no --type=, and not a child of another one."""
    main = {p["pid"]: p for p in processes
            if p["argv"] and p["argv"][0] == CHROMIUM and not any(a.startswith("--type=") for a in p["argv"])}
    # Evidence needs only the fixed starting-page argument. A private handoff
    # app URL can carry part of a one-time value in its fragment.
    return [{**p, "argv": [CHROMIUM] + [a for a in p["argv"] if a == STARTING_ARG], "address": addresses(p["argv"])}
            for p in main.values() if p["ppid"] not in main]


def addresses(argv):
    """Evidence (section 78): each --app= address that is the starting page's; of any other, only that there was one."""
    given = [a.removeprefix("--app=") for a in argv if a.startswith("--app=")]
    return [a if a.startswith(STARTING_PAGE) else "another address" for a in given]


def all_younger(found, since):
    """A browser runs, and none of them is older than `since`: the old session's browser never counts."""
    return bool(found) and all(b["start"] > since for b in found)


def requests(log):
    """[[seconds since boot, client port, path, status]] of the requests from this box in the hub's log."""
    found = (LINE.match(line) for line in log.splitlines())
    return [[float(m[1]), int(m[2]), m[3], int(m[4])] for m in found if m]


def opened(asked, since, ports=None):
    """When the dashboard was opened after `since`: the time of a GET / answered 200 that one of the dashboard's scripts
    follows within SCRIPT_S, or None. With `ports`, only a GET / over one of these connections counts."""
    ok = [(t, port, path) for t, port, path, status in asked if status == 200 and t >= since]
    return next((t for t, port, path in ok if path == "/" and (ports is None or port in ports)
                 and any(t <= later <= t + SCRIPT_S and SCRIPT.fullmatch(p) for later, _, p in ok)), None)


def reached(look):
    """Section 74, "it reached the dashboard": one browser, started with the starting page, and the hub's log shows it."""
    found = look.get("browsers") or []
    return (len(found) == 1 and STARTING_ARG in found[0]["argv"]
            and opened(look.get("asked") or [], found[0]["start"]) is not None)


def telling(asked, since):
    """The few requests a verdict needs: the first three /healthz, every /, and the first scripts after each."""
    out, health, scripts = [], 0, 0
    for r in asked:
        t, _, path, status = r
        if t < since:
            continue
        if path == "/healthz" and status == 200 and health < 3:
            health += 1
        elif path == "/":
            scripts = 0
        elif SCRIPT.fullmatch(path) and scripts < 2:
            scripts += 1
        else:
            continue
        out.append(r)
    return out[:60]


# ---- in the guest ----------------------------------------------------------------------------------------------------
def processes(uid):
    """The processes of `uid`. Chromium may write its arguments again with spaces, so both kinds of gap are read."""
    out, tick = [], os.sysconf("SC_CLK_TCK")
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            if os.stat(f"/proc/{pid}").st_uid != uid:
                continue
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                argv = f.read().decode("utf-8", "replace").replace("\0", " ").split()
            with open(f"/proc/{pid}/stat") as f:
                stat = f.read().rpartition(")")[2].split()
        except OSError:
            continue                                  # it ended meanwhile
        out.append({"pid": int(pid), "ppid": int(stat[1]), "start": int(stat[19]) / tick, "argv": argv})
    return out


def hub_log():
    r = subprocess.run(["journalctl", "-b", "-u", "onemind-gateway.service", "--no-pager", "-o", "short-monotonic"],
                       stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, timeout=60, check=True)
    return requests(r.stdout.decode("utf-8", "replace"))


def ports_of(pid, uid):
    """The local ports of the connections to the hub (127.0.0.1:8080) that `pid` or a process below it holds."""
    parent = {p["pid"]: p["ppid"] for p in processes(uid)}
    family = {pid}
    while more := {c for c, p in parent.items() if p in family} - family:
        family |= more
    inodes = set()
    for p in family:
        try:
            for fd in os.listdir(f"/proc/{p}/fd"):
                target = os.readlink(f"/proc/{p}/fd/{fd}")
                if target.startswith("socket:["):
                    inodes.add(target[8:-1])
        except OSError:
            pass                                      # the process or the descriptor is gone
    ports = set()
    for table in ("/proc/net/tcp", "/proc/net/tcp6"):
        with open(table) as f:
            for row in (line.split() for line in f.readlines()[1:]):
                if row[2].endswith("0100007F:1F90") and row[9] in inodes:
                    ports.add(int(row[1].rpartition(":")[2], 16))
    return ports


def now():
    return time.clock_gettime(time.CLOCK_BOOTTIME)


def look(uid, seconds):
    end = now() + seconds
    while True:
        found = browsers(processes(uid))
        asked = hub_log()
        answer = {"browsers": found, "asked": telling(asked, min((b["start"] for b in found), default=now()))}
        if reached(answer) or now() >= end:
            return answer
        time.sleep(2)


def younger(uid, since, seconds):
    """F96: the new session's browser. The screen starts again on its own time, so the old browser may still run.
    `in_time` is true only when the look that saw it had ended by the deadline; `browsers` is what the last look saw."""
    while True:
        found = browsers(processes(uid))
        seen = now()                                  # after the look: a slow one may not reach back over the deadline
        if all_younger(found, since) or seen >= since + seconds:
            return {"browsers": found, "seen": seen, "in_time": all_younger(found, since) and seen <= since + seconds}
        time.sleep(1)


def watch(uid, hub_s, page_s, go):
    """F96: which connections the session's browser holds, sampled from before the hub answers until it opened the
    dashboard. A connection stays open some seconds after its last answer, so a sample every 0.2 s sees each one."""
    start, first, ports, asked, read = now(), None, set(), [], 0.0
    pid = next((b["pid"] for b in browsers(processes(uid))), 0)
    open(go, "w").close()
    while True:
        ports |= ports_of(pid, uid) if pid else set()
        if now() - read >= 2:
            asked, read = [r for r in hub_log() if r[0] >= start], now()
            first = next((r[0] for r in asked if r[2] == "/healthz" and r[3] == 200), None)
            limit = start + hub_s if first is None else first + page_s + SCRIPT_S
            if (first is not None and opened(asked, first, ports) is not None) or now() >= limit:
                break
        time.sleep(0.2)
    return {"browsers": browsers(processes(uid)), "asked": telling(asked, start), "first": first, "ports": sorted(ports)}


def main(argv):
    import pwd
    uid = pwd.getpwnam(USER).pw_uid
    if argv[0] == "look":
        answer = look(uid, float(argv[1]))
    elif argv[0] == "younger":
        answer = younger(uid, float(argv[1]), float(argv[2]))
    else:
        answer = watch(uid, float(argv[1]), float(argv[2]), argv[3])
    print("SCREENBROWSER=" + json.dumps(answer), flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
