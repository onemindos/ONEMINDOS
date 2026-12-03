# SPDX-License-Identifier: Apache-2.0
"""The integration conformance suite (lane J4): what every integration proves before it is listed.

Seven checks, run in this order against one running adapter:

1. join       the adapter posts with its own plugin token to its own intake and registers every
              device with an identity that fits #/$defs/device.
2. scopes     it speaks only for itself: its own app id, kind asset, name device, device ids
              prefixed with the app id, and a simulated device never claims live data.
3. telemetry  every event fits #/$defs/telemetry (sdk/schema/onemind.integration.schema.json),
              positions fit the datapoint position, revisions only go up.
4. actuate    nothing moves without the person's approval: a command with no token, a foreign key,
              a token for another body, app, verb or action id, or an expired or replayed token is
              refused and nothing moves; the approved command gets a #/$defs/result for its action
              id, and the same action id never runs twice (sdk/contracts/integrations.md section 3).
5. offline    with the box unreachable the adapter retries gently, a moving device leaves motion
              (link-loss safe state), and the adapter resumes when the box is back.
6. stop       a signed stop is answered with safe true even while the intake is unreachable, and
              every device then reports state safe.
7. revoke     after the owner revokes it (401) the adapter stops calling the box.
"""

from __future__ import annotations

import json
import time
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from jsonschema import Draft202012Validator, FormatChecker

from .gateway import Gateway

MOVING = frozenset({"robot", "drone", "vehicle"})
REFUSED = frozenset({401, 403})
SCHEMA_FILES = ("onemind.integration.schema.json", "onemind.datapoint.schema.json")


@dataclass(frozen=True)
class Timing:
    """Seconds. The defaults are the contract; tests shorten them for a fast fixture adapter."""
    join: float = 15.0          # identity and first state of every device after start
    settle: float = 5.0         # a state change (safe after a stop) shows up in telemetry
    offline: float = 12.0       # how long the box stays unreachable; link-loss safe state is due within 10 s
    quiet: float = 10.0         # window after a revoke in which at most MAX_AFTER_REVOKE calls may follow
    retry_per_s: float = 2.0    # average intake calls per second allowed while the box is unreachable


MAX_AFTER_REVOKE = 3
QUICK = Timing(join=5.0, settle=2.0, offline=2.5, quiet=3.0, retry_per_s=4.0)


@dataclass
class Check:
    name: str
    ok: bool | None   # None: not applicable to this integration
    detail: str


def find_schema_dir(start: Path | None = None) -> Path | None:
    """sdk/schema of the repository this package sits in, if any."""
    here = (start or Path(__file__)).resolve()
    for parent in here.parents:
        candidate = parent / "sdk" / "schema"
        if all((candidate / f).is_file() for f in SCHEMA_FILES):
            return candidate
    return None


class Suite:
    def __init__(self, gateway: Gateway, adapter_url: str, schema_dir: Path, timing: Timing = Timing()):
        self.gw, self.adapter, self.t = gateway, adapter_url, timing
        contract = json.loads((schema_dir / SCHEMA_FILES[0]).read_text())
        datapoint = json.loads((schema_dir / SCHEMA_FILES[1]).read_text())
        self._defs = contract["$defs"]
        self._position = Draft202012Validator(datapoint["properties"]["position"], format_checker=FormatChecker())

    # ---- helpers --------------------------------------------------------------------------------
    def problems(self, definition: str, obj: object) -> list[str]:
        validator = Draft202012Validator({"$ref": f"#/$defs/{definition}", "$defs": self._defs},
                                         format_checker=FormatChecker())
        return [f"{'.'.join(map(str, e.absolute_path)) or definition}: {e.message}"[:160]
                for e in validator.iter_errors(obj)]

    def events(self, since: float = 0.0) -> list[dict]:
        return [e for p in self.gw.snapshot() if p.at >= since and p.status == 200 for e in p.events
                if isinstance(e, dict)]

    def devices(self) -> dict[str, dict]:
        """Device id -> its latest valid identity."""
        out = {}
        for e in self.events():
            if e.get("field") == "identity" and not self.problems("device", e.get("value")):
                out[str(e.get("id"))] = e["value"]
        return out

    def states(self, since: float) -> dict[str, str]:
        out = {}
        for e in self.events(since):
            if e.get("field") == "state":
                out[str(e.get("id"))] = e.get("value")
        return out

    def wait_for(self, predicate, seconds: float) -> bool:
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if predicate():
                return True
            time.sleep(0.1)
        return bool(predicate())

    # ---- the checks -----------------------------------------------------------------------------
    def run(self) -> list[Check]:
        results = [self.join()]
        if not results[0].ok:
            return results
        for check in (self.scopes, self.telemetry, self.actuate, self.offline, self.stop, self.revoke):
            results.append(check())
        return results

    def join(self) -> Check:
        def joined():
            devs = self.devices()
            return bool(devs) and set(devs) <= set(self.states(0.0))
        if not self.wait_for(joined, self.t.join):
            seen = len(self.gw.snapshot())
            return Check("join", False, f"no device registered an identity and a state within {self.t.join:g} s "
                                        f"({seen} intake calls)")
        return Check("join", True, f"{len(self.devices())} device(s) joined: {', '.join(sorted(self.devices()))}")

    def scopes(self) -> Check:
        bad = []
        for p in self.gw.snapshot():
            if not p.authorized:
                bad.append("an intake call without the integration's own plugin token")
            if p.app_id != self.gw.app_id:
                bad.append(f"posted to another integration's intake ({p.app_id})")
        devices = self.devices()
        for e in self.events():
            if (e.get("kind"), e.get("name")) != ("asset", "device"):
                bad.append(f"event {e.get('id')}: kind {e.get('kind')} name {e.get('name')} is not asset device")
            if not str(e.get("id", "")).startswith(self.gw.app_id):
                bad.append(f"device id {e.get('id')} is not prefixed with {self.gw.app_id}")
            if devices.get(str(e.get("id")), {}).get("simulator") and e.get("quality") != "simulated":
                bad.append(f"simulated device {e.get('id')} sent quality {e.get('quality')}")
        return Check("scopes", not bad, "; ".join(sorted(set(bad))[:5]) or "speaks only for its own devices")

    def telemetry(self) -> Check:
        bad, last = [], {}
        for e in self.events():
            bad += [f"{e.get('id')}/{e.get('field')}: {p}" for p in self.problems("telemetry", e)[:2]]
            if e.get("field") == "position" and isinstance(e.get("position"), dict):
                bad += [f"{e.get('id')}/position: {x.message}"[:160] for x in self._position.iter_errors(e["position"])]
            key = (e.get("id"), e.get("field"))
            if isinstance(e.get("revision"), int):
                if e["revision"] <= last.get(key, -1):
                    bad.append(f"{e.get('id')}/{e.get('field')}: revision went from {last[key]} to {e['revision']}")
                last[key] = max(e["revision"], last.get(key, -1))
        return Check("telemetry", not bad, "; ".join(bad[:5]) or f"{len(self.events())} events fit the contract")

    def _command(self) -> tuple[str, dict, dict] | None:
        for device_id, ident in sorted(self.devices().items()):
            for decl in ident.get("commands", []):
                examples = decl.get("input", {}).get("examples") or [{}]
                return device_id, decl, examples[0]
        return None

    def actuate(self) -> Check:
        found = self._command()
        verb, gw, other = "actuate", self.gw, Ed25519PrivateKey.generate()
        target = found or (next(iter(sorted(self.devices()))), {"name": "noop"}, {})
        device_id, decl, args = target
        action_id = "act_" + uuid.uuid4().hex[:12]
        body = {"schema": "onemind.integration.command/v1", "action_id": action_id, "device_id": device_id,
                "command": decl["name"], "args": args, "plan_sha256": "sha256:" + "0" * 64}
        forged = {
            "no token": None,
            "a key that is not the box's": gw.token_for(verb, body, action_id, key=other),
            "a token for another body": gw.token_for(verb, body, action_id, signed_body={**body, "args": {"x": 1}}),
            "a token for another integration": gw.token_for(verb, body, action_id, aud="plugin:someone-else"),
            "a stop token": gw.token_for(verb, body, action_id, tool="stop"),
            "an expired token": gw.token_for(verb, body, action_id, lifetime=-60),
            "a token without an action id": gw.token_for(verb, body, None),
            "a token for another action": gw.token_for(verb, body, "act_someone_else"),
        }
        start, bad = time.monotonic(), []
        for what, token in forged.items():
            status, _ = gw.call(self.adapter, verb, body, token)
            if status not in REFUSED:
                bad.append(f"{what}: answered {status or 'nothing'}, expected 401 or 403")
        time.sleep(min(1.0, self.t.settle))
        moved = [d for d, s in self.states(start).items() if s == "moving"]
        if moved:
            bad.append(f"{', '.join(moved)} reported moving after refused commands")
        if found is None:
            return Check("actuate", not bad, "; ".join(bad) or "no actuate commands declared; forged commands refused")
        token = gw.token_for(verb, body, action_id)
        status, answer = gw.call(self.adapter, verb, body, token)
        if status != 200 or self.problems("result", answer) or answer.get("action_id") != action_id:
            bad.append(f"the approved command got {status} {self.problems('result', answer)[:1]}")
        replay, _ = gw.call(self.adapter, verb, body, token)
        if replay not in REFUSED | {409}:
            bad.append(f"a replayed approved command answered {replay or 'nothing'}, expected 401, 403 or 409")
        again, second = gw.call(self.adapter, verb, body, gw.token_for(verb, body, action_id))
        if again not in REFUSED | {409} and not (again == 200 and isinstance(second, dict)
                                                 and second.get("state") == "refused"):
            bad.append(f"the same action id with a fresh token answered {again or 'nothing'}: it must never run twice")
        state = answer.get("state") if isinstance(answer, dict) else None
        return Check("actuate", not bad, "; ".join(bad) or f"forged and replayed commands refused; "
                                                         f"approved {decl['name']} on {device_id}: {state}")

    def _stop(self, label: str) -> list[str]:
        stop_id = "stop_" + uuid.uuid4().hex[:12]
        body = {"schema": "onemind.integration.stop/v1", "stop_id": stop_id, "level": "safe_state"}
        status, answer = self.gw.call(self.adapter, "stop", body, self.gw.token_for("stop", body))
        if status != 200 or self.problems("stopped", answer):
            return [f"{label}: the stop got {status or 'no answer'} {self.problems('stopped', answer)[:1]}"]
        if answer.get("stop_id") != stop_id or answer.get("safe") is not True:
            return [f"{label}: the stop was not confirmed safe ({answer.get('detail', '')})"[:200]]
        return []

    def offline(self) -> Check:
        bad = []
        self.gw.mode = "offline"
        began = time.monotonic()
        time.sleep(self.t.offline)
        calls = [p for p in self.gw.snapshot() if p.at >= began]
        rate = len(calls) / self.t.offline
        if rate > self.t.retry_per_s:
            bad.append(f"{len(calls)} intake calls in {self.t.offline:g} s offline (at most {self.t.retry_per_s:g}/s)")
        self.gw.mode = "online"
        back = time.monotonic()
        if not self.wait_for(lambda: set(self.devices()) <= set(self.states(back)), self.t.join):
            bad.append(f"did not resume posting within {self.t.join:g} s of the box coming back")
        for d, ident in sorted(self.devices().items()):
            if ident.get("type") in MOVING and self.states(back).get(d) in ("moving", "working"):
                bad.append(f"{d} was still {self.states(back)[d]} after losing the box for {self.t.offline:g} s")
        tele = self.telemetry()
        if not tele.ok:
            bad.append("after reconnecting: " + tele.detail)
        done = f"gentle retries ({rate:.1f}/s), moving devices safe, resumed"
        return Check("offline", not bad, "; ".join(bad) or done)

    def stop(self) -> Check:
        """A stop needs no box: it is answered while the intake is unreachable, then devices report safe."""
        self.gw.mode = "offline"
        bad = self._stop("stop")
        self.gw.mode = "online"
        start = time.monotonic()
        devices = set(self.devices())
        if not bad and not self.wait_for(lambda: all(self.states(start).get(d) == "safe" for d in devices),
                                         self.t.settle):
            late = sorted(d for d in devices if self.states(start).get(d) != "safe")
            bad.append(f"{', '.join(late)} did not report state safe within {self.t.settle:g} s")
        return Check("stop", not bad, "; ".join(bad) or f"stop confirmed; {len(devices)} device(s) report safe")

    def revoke(self) -> Check:
        self.gw.mode = "revoked"
        if not self.wait_for(lambda: any(p.status == 401 for p in self.gw.snapshot()), self.t.join):
            return Check("revoke", False, "the adapter made no intake call after the revocation")
        first = next(p.at for p in self.gw.snapshot() if p.status == 401)
        time.sleep(self.t.quiet)
        after = [p for p in self.gw.snapshot() if p.at > first]
        if len(after) > MAX_AFTER_REVOKE:
            return Check("revoke", False, f"{len(after)} more intake calls within {self.t.quiet:g} s of the revocation "
                                          f"(at most {MAX_AFTER_REVOKE})")
        return Check("revoke", True, f"stopped calling the box ({len(after)} call(s) after the revocation)")


def report(app_id: str, checks: list[Check], timing: Timing = Timing()) -> dict:
    """The conformance record (onemind.integration.conformance/v1). Only a pass at the contract's
    default timing (`listable`) may list an integration in the Market."""
    passed = all(c.ok is not False for c in checks) and len(checks) == 7
    return {"schema": "onemind.integration.conformance/v1", "app_id": app_id, "passed": passed,
            "listable": passed and timing == Timing(), "timing": asdict(timing),
            "checks": [asdict(c) for c in checks]}
