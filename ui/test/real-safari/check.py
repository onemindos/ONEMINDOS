# SPDX-License-Identifier: Apache-2.0
"""WK-1 check in REAL Safari (macOS, or the iOS simulator) through safaridriver's WebDriver API.
Usage: python3 -I check.py <driver-port> <mac|ios> <rounds>
Each round: open Home (fresh), count animation frames for 1 s, click the Apps link in the main nav,
check the URL becomes #/apps within 10 s, count frames on Apps. Prints one line per round and a summary."""
import json, sys, time, urllib.request

PORT, TARGET, ROUNDS = int(sys.argv[1]), sys.argv[2], int(sys.argv[3])
BASE = f"http://127.0.0.1:{PORT}"
URL = "http://127.0.0.1:4173/"


def call(method, path, body=None, timeout=60):
    req = urllib.request.Request(BASE + path, method=method,
                                 data=None if body is None else json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read() or b"{}").get("value")


caps = {"browserName": "Safari"}
if TARGET == "ios":
    caps.update({"platformName": "iOS", "safari:useSimulator": True})
sid = call("POST", "/session", {"capabilities": {"alwaysMatch": caps}}, timeout=300)["sessionId"]
S = f"/session/{sid}"
FRAMES = ("const done = arguments[arguments.length-1]; let n = 0; const t0 = performance.now();"
          "function f(t){ n++; if (t - t0 < 1000) requestAnimationFrame(f); else done(n); }"
          "requestAnimationFrame(f); setTimeout(() => done(n), 3000);")
CLICK = ("const nav = [...document.querySelectorAll('nav')].find(n => (n.getAttribute('aria-label')||'') === 'Main');"
         "const a = nav && [...nav.querySelectorAll('a')].find(x => /^Apps/.test(x.textContent.trim()));"
         "if (!a) return 'no-link'; a.click(); return 'clicked';")
bad = 0
try:
    call("POST", S + "/timeouts", {"script": 10000, "pageLoad": 30000})
    for i in range(1, ROUNDS + 1):
        call("POST", S + "/url", {"url": "about:blank"})
        call("POST", S + "/url", {"url": URL + "?theme=light#/home"})
        time.sleep(1.5)
        home = call("POST", S + "/execute/async", {"script": FRAMES, "args": []})
        how = call("POST", S + "/execute/sync", {"script": CLICK, "args": []})
        ok = False
        for _ in range(20):
            if call("GET", S + "/url").endswith("#/apps"):
                ok = True
                break
            time.sleep(0.5)
        apps = call("POST", S + "/execute/async", {"script": FRAMES, "args": []}) if ok else 0
        stalled = home < 20 or not ok
        bad += stalled
        print(f"round {i:3d}: home {home:3d} fps | click {how} -> {'apps' if ok else 'NO NAV'} | apps {apps:3d} fps{'  <-- STALL' if stalled else ''}", flush=True)
finally:
    call("DELETE", S)
print(f"SUMMARY {TARGET}: {bad} stalled of {ROUNDS}")
